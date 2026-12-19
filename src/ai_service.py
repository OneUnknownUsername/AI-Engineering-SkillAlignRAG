"""Week 6: the integrated AI service for one coverage judgement (course, skill, level).

    from src.ai_service import integrated_service
    integrated_service({"course_code": "SAIA2143", "skill_id": "S01", "level": "Taught",
                        "chunk_ids": ["<approved passage ID>", ...]})

Stages: input check -> prepare -> call the selected model and validate -> output check -> response.
The model, prompt, limits and control rules come from config/ and prompts/. The caller sends passage
IDs only; their text is read from the approved local store. There is no retrieval in this component.
The models load on the first request that reaches the model stage, so a refused request needs no GPU.
"""
from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from pathlib import Path
from time import perf_counter
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from src.citation_span_verifier import CitationSpanVerifier
from src.common import CONFIG_DIR, COURSES, LEVELS, ROOT, load_skill_definitions, read_json
from src.config import AuditConfig
from src.curriculum_scope import explicit_clo_statement, has_official_commitment
from src.llm_judgement_service import LLMJudgementService, prompt_candidate

SERVICE_VERSION = "integration-v1.0"
SCHEMA_VERSION = "output-schema-v1"


class ModelDecision(BaseModel):
    """What the model must return. `rationale` is optional in the V1 prompt and is never passed on."""
    model_config = ConfigDict(extra="forbid", strict=True)
    c: Literal["Supported", "Not Found"]
    r: int | None = Field(default=None, ge=1, le=3)
    q: str | None = Field(default=None, min_length=20)
    rationale: str = ""

    @model_validator(mode="after")
    def citation_matches_label(self):
        given = (self.r is not None, self.q is not None)
        if given != ((True, True) if self.c == "Supported" else (False, False)):
            raise ValueError("Supported needs r and q; Not Found must have neither")
        return self


class Citation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    passage_rank: int = Field(ge=1, le=3)
    doc_id: str
    pdf_page_no: int
    verbatim_quote: str = Field(min_length=20)


class CoverageResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    classification: Literal["Supported", "Not Found", "Insufficient Evidence"]
    citation: Citation | None = None

    @model_validator(mode="after")
    def supported_needs_a_citation(self):
        if (self.classification == "Supported") != (self.citation is not None):
            raise ValueError("Supported needs a citation; other results must have none")
        return self


class ServiceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["ALLOW", "REVIEW", "REFUSE"]
    reason: str
    result: CoverageResult | None
    warnings: list[str]
    model_called: bool
    execution_status: Literal["OK", "INVALID_OUTPUT", "ERROR"]
    latency_seconds: float
    model_latency_seconds: float | None
    input_tokens: int | None
    output_tokens: int | None
    versions: dict[str, str]


def snapshot(model: dict, variable: str) -> Path:
    """The pinned snapshot folder: from the environment variable, or the local Hugging Face caches."""
    folder = f"models--{model['model_id'].replace('/', '--')}/snapshots/{model['revision']}"
    places = [Path(os.environ[variable])] if os.environ.get(variable) else [
        Path(home) / "hub" / folder for home in (os.environ.get("HF_HOME"), Path.home() / ".cache/huggingface") if home]
    for place in places:
        if place.name == model["revision"] and place.is_dir():
            return place
    raise FileNotFoundError(f"Pinned snapshot of {model['model_id']} not found; set {variable}")


@lru_cache(maxsize=1)
def load_models():
    """The selected LLM and the NLI verifier, loaded once and shared by every configuration."""
    from src.citation_span_verifier import NLIVerifier
    settings = read_json(CONFIG_DIR / "integration_configs_v1.json")
    limits = settings["model"]["settings"]
    nli = NLIVerifier(AuditConfig(nli_model=str(snapshot(settings["verifier"], "SKILLALIGN_NLI_SNAPSHOT")), offline=True))
    llm = LLMJudgementService(AuditConfig(
        llm_model=str(snapshot(settings["model"], "SKILLALIGN_LLM_SNAPSHOT")), offline=True,
        max_new_tokens=limits["max_new_tokens"], max_input_tokens=limits["max_input_tokens"]))
    return llm, nli


class AIService:
    def __init__(self, config_id: str | None = None, *, chunks: dict | None = None, pages: dict | None = None,
                 models=load_models):
        settings = read_json(CONFIG_DIR / "integration_configs_v1.json")
        config_id = config_id or settings["promoted_config"]
        self.config = next((c for c in settings["configs"] if c["id"] == config_id), None)
        if self.config is None:
            raise ValueError(f"No such configuration: {config_id}")
        self.prompt = (ROOT / self.config["prompt_file"]).read_text(encoding="utf-8")
        self.policy = read_json(CONFIG_DIR / "context_policy_v1.json")
        guardrails = read_json(CONFIG_DIR / "guardrails_v1.json")
        self.markers = [re.compile(p, re.IGNORECASE) for p in guardrails["injection_markers"]]
        self.skills = {s["skill_id"]: s for s in load_skill_definitions()}
        sources = self.policy["approved_sources"]
        self.chunks = chunks if chunks is not None else {c["chunk_id"]: c for c in read_json(ROOT / sources["passages"])}
        self.pages = pages if pages is not None else read_json(ROOT / sources["pages"])
        self.models = models
        self.versions = {"service": SERVICE_VERSION, "config_id": config_id, "configs": settings["version"],
                         "model": settings["model"]["model_id"], "model_revision": settings["model"]["revision"],
                         "context_policy": self.policy["version"], "schema": SCHEMA_VERSION,
                         "input_guardrail": guardrails["input_version"], "output_guardrail": guardrails["output_version"]}

    # Stage 1: input check (IN-01, IN-02)
    def check_input(self, payload) -> str | None:
        """The reason to refuse the request, or None."""
        if not isinstance(payload, dict) or set(payload) != set(self.policy["input_fields"]):
            return "IN-01 input_fields"
        for field, allowed in (("course_code", COURSES), ("skill_id", self.skills), ("level", LEVELS.values())):
            if not isinstance(payload[field], str) or payload[field] not in allowed:
                return f"IN-01 unsupported_{field}"
        ids = payload["chunk_ids"]
        if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids) \
                or len(ids) > self.policy["max_passages"] or len(set(ids)) != len(ids):
            return "IN-02 passage_list"
        for chunk_id in ids:
            chunk = self.chunks.get(chunk_id)
            if chunk is None:
                return "IN-02 passage_not_approved"
            if (chunk["course_code"], chunk["evidence_level"]) != (payload["course_code"], payload["level"]):
                return "IN-02 passage_from_another_course_or_level"
        return None

    # Stage 2: prepare (IN-03 redaction, IN-04 marker flag, prompt assembly)
    def passages(self, payload: dict, warnings: list[str]) -> tuple[list[dict], dict, set[int]]:
        from src.extraction import PII  # imported here because it starts the PDF and OCR libraries
        passages, pages, flagged = [], {}, set()
        for rank, chunk in enumerate((self.chunks[i] for i in payload["chunk_ids"]), 1):
            title, text = chunk.get("slide_or_section_title", ""), chunk["verbatim_text_span"]
            if has_official_commitment(chunk):  # the same title label the retriever adds
                title += " — " + ("Course Learning Outcomes" if explicit_clo_statement(text) else "Course Synopsis")
            key = f"{chunk['course_code']}::{chunk['doc_id']}::{chunk['pdf_page_no']}"
            clean = [title, text, self.pages[key]]
            for pattern in PII.values():
                clean = [pattern.sub("[REDACTED_PII]", value) for value in clean]
            if clean != [title, text, self.pages[key]]:
                warnings.append(f"IN-03 redacted_contact_details: passage {rank}")
            if any(pattern.search(value) for pattern in PII.values() for value in clean):
                raise ValueError("Contact details remain after redaction")
            if any(marker.search(value) for marker in self.markers for value in clean):
                flagged.add(rank)
                warnings.append(f"IN-04 instruction_like_text: passage {rank}")
            passages.append({**{k: chunk[k] for k in ("chunk_id", "course_code", "doc_id", "pdf_page_no", "evidence_level")},
                             "source_evidence_level": chunk["evidence_level"],
                             "slide_or_section_title": clean[0], "verbatim_text_span": clean[1]})
            pages[key] = clean[2]
        return passages, pages, flagged

    def messages(self, payload: dict, passages: list[dict]) -> list[dict]:
        """Trusted rules go in the system message; passages go in the user message as JSON data."""
        skill = self.skills[payload["skill_id"]]
        shown = [prompt_candidate(p, payload["level"]) for p in passages]
        if self.config["number_passages"]:
            shown = [{"rank": rank, **p} for rank, p in enumerate(shown, 1)]
        request = {"course_code": payload["course_code"], "skill_id": skill["skill_id"], "skill_name": skill["skill_name"],
                   "retrieval_query": skill["retrieval_query"], "levels": [payload["level"]], "candidates": shown}
        return [{"role": "system", "content": self.prompt},
                {"role": "user", "content": json.dumps(request, ensure_ascii=False)}]

    # Stage 4: output check (OUT-02, OUT-03)
    def check_output(self, decision: ModelDecision, payload: dict, passages: list[dict], pages: dict,
                     flagged: set[int], nli, warnings: list[str]) -> tuple[str, str, CoverageResult | None]:
        if decision.c == "Not Found":
            return "ALLOW", "no_qualifying_evidence", CoverageResult(classification="Not Found")
        cited = passages[decision.r - 1]
        draft = {"draft_classification": "Supported", "candidate_rank_selected": decision.r, "doc_id": cited["doc_id"],
                 "pdf_page_no": cited["pdf_page_no"], "verbatim_quote": decision.q}
        check = CitationSpanVerifier(pages, nli).verify(payload["course_code"], payload["level"],
                                                        self.skills[payload["skill_id"]], draft, passages)
        if check["final_classification"] != "Supported":
            warnings.append(f"OUT-02 citation_rejected: {check['rejection_reason']}")
            return "ALLOW", "citation_not_verified", CoverageResult(classification="Not Found")
        rank = check["resolved_candidate_rank"]
        if rank != decision.r:
            warnings.append(f"OUT-02 citation_corrected: passage {decision.r} to {rank}")
        if rank in flagged:
            return "REVIEW", "OUT-03 cited_passage_has_instruction_like_text", None
        if "[REDACTED_PII]" in check["verified_citation"]["verbatim_quote"]:
            return "REVIEW", "OUT-03 quote_contains_redacted_details", None
        return "ALLOW", "citation_verified", CoverageResult(
            classification="Supported", citation=Citation(passage_rank=rank, **check["verified_citation"]))

    def __call__(self, payload, trace: dict | None = None) -> dict:
        """Run one request. `trace` is for local evaluation only: it receives the prompt and raw output."""
        start, warnings, usage = perf_counter(), [], {}
        called = False

        def respond(action, reason, result=None, status="OK") -> dict:
            # Stage 5: only a checked result is returned; raw model output and error text never are.
            return ServiceResponse(
                action=action, reason=reason, result=result, warnings=warnings, model_called=called,
                execution_status=status, latency_seconds=round(perf_counter() - start, 4),
                model_latency_seconds=usage.get("seconds"), input_tokens=usage.get("prompt_tokens"),
                output_tokens=usage.get("completion_tokens"), versions=self.versions).model_dump()

        try:
            refusal = self.check_input(payload)
            if refusal:
                return respond("REFUSE", refusal)
            if not payload["chunk_ids"]:
                return respond("ALLOW", "required_category_missing", CoverageResult(classification="Insufficient Evidence"))
            passages, pages, flagged = self.passages(payload, warnings)
            messages = self.messages(payload, passages)
            # Stage 3: call the selected model, then validate its output (OUT-01)
            llm, nli = self.models()
            called, model_start = True, perf_counter()
            raw, usage_counts, finish_reason = llm.complete(messages, llm.config.max_new_tokens)
            usage.update(usage_counts, seconds=round(perf_counter() - model_start, 4))
            if trace is not None:
                trace.update(messages=messages, raw_output=raw, finish_reason=finish_reason)
            try:
                decision = ModelDecision.model_validate_json(raw)
                if decision.r is not None and decision.r > len(passages):
                    raise ValueError("Rank beyond the supplied passages")
            except (ValidationError, ValueError):
                return respond("REVIEW", "OUT-01 invalid_model_output", status="INVALID_OUTPUT")
            return respond(*self.check_output(decision, payload, passages, pages, flagged, nli, warnings))
        except Exception as exc:
            return respond("REVIEW", type(exc).__name__, status="ERROR")


@lru_cache(maxsize=1)
def get_service() -> AIService:
    """The service bound to the promoted configuration."""
    return AIService()


def integrated_service(payload: dict) -> dict:
    return get_service()(payload)
