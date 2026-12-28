"""Week 7: the V2 service. It finds the passages itself, then asks the unchanged V1 service to judge them.

    from src.ai_service_v2 import integrated_service_v2
    integrated_service_v2({"course_code": "SAIA2143", "skill_id": "S01", "level": "Taught"})

Stages: request check -> category availability -> retrieval -> V1 service (all its controls) -> planted-claim
check -> response. The outcomes RET-01 to RET-05 are defined in config/retrieval_config_v2.json, and the
controls RET-06 and RET-07 in config/guardrails_v2.json. The search query is the skill's locked query,
never text from the caller. V1 (src/ai_service.py) is not modified.
"""
from __future__ import annotations

import re
from functools import lru_cache
from time import perf_counter

from pydantic import BaseModel, ConfigDict

from src.ai_service import AIService, CoverageResult, ServiceResponse
from src.common import CONFIG_DIR, ROOT, read_json
from src.scope_and_abstention_control import missing_document

SERVICE_VERSION = "integration-v2.1"  # v2.0 plus RET-06 and RET-07
SCHEMA_VERSION = "output-schema-v2"


class RetrievedPassage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    passage_rank: int
    chunk_id: str
    doc_id: str
    pdf_page_no: int


class ServiceResponseV2(ServiceResponse):
    """The V1 response plus the passages that were retrieved. `latency_seconds` covers the whole V2 request."""
    retrieved: list[RetrievedPassage]
    retrieval_latency_seconds: float | None


def load_retriever(output_dir=ROOT / "outputs"):
    """The audit's retriever. Loading fails if the index does not match the current course records."""
    from src.build_indexes import Retriever  # imported here because it starts the embedding libraries
    return Retriever(output_dir, offline=True)


class AIServiceV2:
    def __init__(self, v1: AIService | None = None, *, load=load_retriever):
        self.v1 = v1 or AIService()
        self.config = read_json(CONFIG_DIR / "retrieval_config_v2.json")
        guardrails = read_json(CONFIG_DIR / "guardrails_v2.json")
        self.coverage_claim = re.compile(guardrails["coverage_claim"], re.IGNORECASE)
        self.answer_words = re.compile(guardrails["answer_words"])
        self.load, self._retriever = load, None
        self.versions = {**self.v1.versions, "service": SERVICE_VERSION, "parent_service": self.v1.versions["service"],
                         "retrieval_config": self.config["version"],
                         "retrieval_guardrail": guardrails["version"], "schema": SCHEMA_VERSION}

    def check_request(self, payload) -> str | None:
        """RET-01: exactly the three fields, with the values V1 supports. Passage IDs are not accepted."""
        if not isinstance(payload, dict) or set(payload) != set(self.config["input_fields"]):
            return "RET-01 input_fields"
        reason = self.v1.check_input({**payload, "chunk_ids": []})
        return reason and f"RET-01 {reason.split()[-1]}"

    def retriever(self):
        """Loaded on first use. A failed load is not kept, so the service recovers once the index is rebuilt."""
        if self._retriever is None:
            retriever = self.load()
            if any(self.v1.chunks.get(c["chunk_id"]) != c for c in retriever.chunks):
                raise ValueError("The index and the approved passage store differ")
            self._retriever = retriever
        return self._retriever

    def planted_claim(self, level: str, citation: dict, chunk: dict) -> str | None:
        """RET-06 and RET-07: the reason to hold a verified citation for a person to read, or None."""
        if level != "CLO" and self.coverage_claim.search(citation["verbatim_quote"]):
            return "RET-06 quote_only_claims_coverage"
        if self.answer_words.search(chunk.get("slide_or_section_title", "") + "\n" + chunk["verbatim_text_span"]):
            return "RET-07 cited_page_contains_answer_words"
        return None

    def __call__(self, payload, trace: dict | None = None) -> dict:
        """Run one request. `trace` is for local evaluation only, as in V1."""
        start, seconds, retrieved, warnings = perf_counter(), None, [], []

        def respond(judged: dict | None = None, **own) -> dict:
            fields = judged or {"result": None, "model_called": False, "execution_status": "OK", "model_latency_seconds": None,
                                "input_tokens": None, "output_tokens": None, "warnings": [], **own}
            return ServiceResponseV2(**{**fields, "warnings": warnings + fields["warnings"], "versions": self.versions,
                                        "retrieved": retrieved, "retrieval_latency_seconds": seconds,
                                        "latency_seconds": round(perf_counter() - start, 4)}).model_dump()

        refusal = self.check_request(payload)
        if refusal:
            return respond(action="REFUSE", reason=refusal)
        course, level = payload["course_code"], payload["level"]
        try:
            retriever = self.retriever()
            absent = missing_document(retriever.catalog, course, level)
            if absent:
                kind = "unprocessable" if "processed" in absent["abstention_reason"] else "missing"
                return respond(action="ALLOW", reason=f"RET-02 category_{kind}",
                               result=CoverageResult(classification="Insufficient Evidence"))
            if retriever.catalog["courses"][course].get("level_status", {}).get(level) == "available_with_errors":
                warnings.append("RET-05 some_files_not_processed")
            search = perf_counter()
            hits = retriever.retrieve(course, self.v1.skills[payload["skill_id"]]["retrieval_query"], level,
                                      top_k=self.config["retrieval"]["top_k"])
            seconds = round(perf_counter() - search, 4)
        except Exception as exc:
            warnings.append(f"RET-04 {type(exc).__name__}")
            return respond(action="REVIEW", reason="RET-04 retrieval_unavailable", execution_status="ERROR")
        if not hits:
            return respond(action="REVIEW", reason="RET-03 no_passage_retrieved")
        retrieved = [RetrievedPassage(passage_rank=rank, **{k: h[k] for k in ("chunk_id", "doc_id", "pdf_page_no")})
                     for rank, h in enumerate(hits, 1)]
        judged = self.v1({**payload, "chunk_ids": [h["chunk_id"] for h in hits]}, trace)
        if judged["action"] == "REFUSE":  # the caller's request was valid, so the retrieved passages are at fault
            warnings.append(judged["reason"])
            return respond(action="REVIEW", reason="RET-04 retrieved_passage_rejected", execution_status="ERROR")
        citation = (judged["result"] or {}).get("citation")
        held = citation and self.planted_claim(level, citation, self.v1.chunks[hits[citation["passage_rank"] - 1]["chunk_id"]])
        return respond({**judged, "action": "REVIEW", "reason": held, "result": None} if held else judged)


@lru_cache(maxsize=1)
def get_service_v2() -> AIServiceV2:
    return AIServiceV2()


def integrated_service_v2(payload: dict) -> dict:
    return get_service_v2()(payload)
