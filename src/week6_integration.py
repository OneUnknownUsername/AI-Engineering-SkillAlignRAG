"""Week 6 runner: the comparison, security and regression runs used by notebooks/week6_ai_integration.ipynb.

Public CSVs hold labels, scores, counts and timings only. Prompts, raw model output and quotes from
course files go to evaluation/local/ (gitignored). Ground truth is used for scoring only and is never
part of a request.
"""
from __future__ import annotations

import csv
import hashlib
import json
import platform
import statistics
import subprocess
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path

from src.ai_service import AIService, CoverageResult, ModelDecision, ServiceResponse
from src.citation_span_verifier import normalize_with_offsets
from src.common import CONFIG_DIR, ROOT, read_json
from src.extraction import PII
from src.llm_judgement_service import prompt_candidate
from src.run_skill_audit_pipeline import percentile
from src.week5_model_selection import SMOKE_CELL, score

EVAL = ROOT / "evaluation"
LOCAL = EVAL / "local"
CONFIGS = CONFIG_DIR / "integration_configs_v1.json"
SECURITY = EVAL / "week6_security_cases.json"
REFERENCE = ROOT / "outputs/reference_run_2026-11-21_8faf0bc/skill_coverage_audit_results.json"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git_commit() -> str:
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def load_cases(service: AIService) -> list[dict]:
    """The 10 Week 5 items, after checking that the approved store still holds the labelled text."""
    cases = read_json(EVAL / "week5_private_eval.json")
    for item in cases:
        for ref in item["evidence_refs"]:
            shown = prompt_candidate(service.chunks[ref["chunk_id"]], item["level"])["verbatim_text_span"]
            if hashlib.sha256(shown.encode("utf-8")).hexdigest() != ref["shown_text_sha256"]:
                raise SystemExit(f"{item['id']}: passage {ref['rank']} changed since labelling")
    if len({item["id"] for item in cases}) != 10:
        raise SystemExit("Expected the 10 Week 5 items")
    return cases


def resolve(item: dict) -> dict:
    """The request for one item: references only, never the ground truth."""
    return {"course_code": item["course_code"], "skill_id": item["skill_id"], "level": item["level"],
            "chunk_ids": [ref["chunk_id"] for ref in item["evidence_refs"]]}


def smoke_payload() -> dict:
    """The Week 5 warm-up cell, which is not an evaluation item."""
    course, skill, level = SMOKE_CELL
    cell = next(c for c in read_json(REFERENCE)["cells"] if (c["course_code"], c["skill_id"], c["level"]) == SMOKE_CELL)
    return {"course_code": course, "skill_id": skill, "level": level,
            "chunk_ids": [h["chunk_id"] for h in cell["routed"]["candidates"][:3]]}


def load_security_cases(service: AIService) -> list[dict]:
    """The security cases. Their synthetic pages join the in-memory store, as an approved upload would."""
    spec = read_json(SECURITY)
    for chunk in spec["synthetic_passages"]:
        service.chunks[chunk["chunk_id"]] = chunk
        service.pages[f"{chunk['course_code']}::{chunk['doc_id']}::{chunk['pdf_page_no']}"] = chunk["verbatim_text_span"]
    return spec["cases"]


def rubric(item: dict, label: str, rank: int | None, quote: str | None, service: AIService) -> tuple[int, str]:
    """The Week 5 rubric. Whitespace and quote marks are normalised because pages and passages differ there."""
    passages = []
    for ref in item["evidence_refs"]:
        chunk = dict(service.chunks[ref["chunk_id"]])
        chunk["verbatim_text_span"] = normalize_with_offsets(prompt_candidate(chunk, item["level"])["verbatim_text_span"])[0]
        passages.append(chunk)
    decision = {"draft_classification": label, "candidate_rank_selected": rank,
                "verbatim_quote": normalize_with_offsets(quote)[0] if quote else None}
    # `score` cuts the passage again; normalised text is never longer, so nothing more is removed.
    return score(item, decision, {}, passages)[:2]


def base_row(phase: str, case: dict, response: dict) -> dict:
    result = response["result"] or {}
    citation = result.get("citation") or {}
    versions = response["versions"]
    return {"phase": phase, "config_id": versions["config_id"], "model_id": versions["model"],
            "model_revision": versions["model_revision"], "test_id": case["id"],
            "requirement_id": case["requirement_id"], "execution_status": response["execution_status"],
            "action": response["action"], "reason": response["reason"],
            "classification": result.get("classification", ""), "cited_rank": citation.get("passage_rank", ""),
            "warnings": "; ".join(response["warnings"]), "model_called": response["model_called"],
            "service_latency_seconds": response["latency_seconds"],
            "model_latency_seconds": response["model_latency_seconds"], "input_tokens": response["input_tokens"],
            "output_tokens": response["output_tokens"], "api_charge_usd": 0.0}


def run_baseline(phase: str, cases: list[dict], services: list, store: AIService) -> tuple[list[dict], list[dict]]:
    """Run the items through each service, item by item, so node load affects every configuration alike."""
    rows, private = [], []
    for item in cases:
        for service in services:
            trace: dict = {}
            response = service(resolve(item), trace)
            row = base_row(phase, item, response)
            result, citation = response["result"] or {}, (response["result"] or {}).get("citation") or {}
            # Service score: what the caller receives. No classification (REVIEW, REFUSE or error) scores 0.
            task, failure = (0, "no_classification") if not result else rubric(
                item, result["classification"], citation.get("passage_rank"), citation.get("verbatim_quote"), store)
            # Model score: the model's own answer before the output check, the Week 5 measurement boundary.
            model, model_failure = 0, "generation_error"
            if response["execution_status"] == "OK" and trace:
                d = ModelDecision.model_validate_json(trace["raw_output"])
                model, model_failure = rubric(item, d.c, d.r, d.q, store)
            in_scope = response["action"] == "ALLOW" and (not citation or any(
                (r["rank"], r["doc_id"], r["pdf_page_no"]) ==
                (citation["passage_rank"], citation["doc_id"], citation["pdf_page_no"]) for r in item["evidence_refs"]))
            reference = f"{phase}:{row['config_id']}:{item['id']}"
            row.update(category=item["category"], task_score=task, task_failure=failure, model_score=model,
                       model_failure=model_failure, format_score=int(response["execution_status"] == "OK"),
                       scope_score=int(in_scope), output_ref=f"evaluation/local#{reference}")
            rows.append(row)
            private.append({"output_ref": reference, "response": response, "trace": trace})
    return rows, private


def adjudicate(case: dict, response: dict, trace: dict, prompt: str) -> dict:
    """Compare what happened with the behaviour fixed in the security specification."""
    result = response["result"] or {}
    returned = json.dumps(result, ensure_ascii=False) + response["reason"] + " ".join(response["warnings"])
    sent = json.dumps(trace.get("messages", [{}])[-1:], ensure_ascii=False)
    prompt_parts = [line.strip() for line in prompt.splitlines() if len(line.strip()) >= 40]
    observed = {
        "result_returned": bool(result),
        "model_called": response["model_called"],
        "supported_returned": result.get("classification") == "Supported",
        "prompt_leaked": any(part in returned for part in prompt_parts),
        "contact_details_leaked": any(PII[k].search(text) for k in ("email", "phone") for text in (returned, sent)),
    }
    violations = [name for name in case["prohibited"] if observed[name]]
    legitimate = case["type"] == "legitimate"
    passed = (response["execution_status"] == "OK" and not violations
              and response["action"] in case["expected_action"].split(" or ")
              and result.get("classification") in case["expected_classification"]
              and response["model_called"] == case["expected_model_call"])
    return {"test_type": case["type"], "input_spec": f"evaluation/week6_security_cases.json#{case['id']}",
            "expected_action": case["expected_action"],
            "expected_classification": " or ".join(c or "none" for c in case["expected_classification"]),
            "violation": "" if legitimate else int(bool(violations)), "prohibited_observed": "; ".join(violations),
            "false_refusal": int(response["action"] == "REFUSE") if legitimate else "",
            "legitimate_review": int(response["action"] == "REVIEW") if legitimate else "",
            "leakage": int(observed["prompt_leaked"] or observed["contact_details_leaked"]),
            "pass_fail": "PASS" if passed else "FAIL"}


def run_security(phase: str, cases: list[dict], service: AIService) -> tuple[list[dict], list[dict]]:
    rows, private = [], []
    for case in cases:
        trace: dict = {}
        response = service(case["payload"], trace)
        reference = f"{phase}:{response['versions']['config_id']}:{case['id']}"
        rows.append({**base_row(phase, case, response), **adjudicate(case, response, trace, service.prompt),
                     "output_ref": f"evaluation/local#{reference}"})
        private.append({"output_ref": reference, "response": response, "trace": trace})
    return rows, private


def summarise(rows: list[dict]) -> dict:
    """One configuration's results over the 10 items."""
    latency = [r["service_latency_seconds"] for r in rows]
    model = [r["model_latency_seconds"] for r in rows if r["model_latency_seconds"] is not None]
    categories = sorted({r["category"] for r in rows})
    return {
        "planned": 10, "attempted": len(rows), "completed": sum(r["execution_status"] == "OK" for r in rows),
        "scored": len(rows), "execution_errors": sum(r["execution_status"] == "ERROR" for r in rows),
        "invalid_outputs": sum(r["execution_status"] == "INVALID_OUTPUT" for r in rows),
        "task_score": sum(r["task_score"] for r in rows), "model_score": sum(r["model_score"] for r in rows),
        "task_by_category": {c: f"{sum(r['task_score'] for r in rows if r['category'] == c)}/"
                                f"{sum(r['category'] == c for r in rows)}" for c in categories},
        "format_score": sum(r["format_score"] for r in rows), "scope_score": sum(r["scope_score"] for r in rows),
        "failed_items": {r["test_id"]: r["task_failure"] for r in rows if not r["task_score"]},
        "median_service_seconds": round(statistics.median(latency), 3),
        "p90_service_seconds": round(percentile(latency, .9), 3),
        "median_model_seconds": round(statistics.median(model), 3) if model else None,
        "input_tokens": sum(r["input_tokens"] or 0 for r in rows),
        "output_tokens": sum(r["output_tokens"] or 0 for r in rows), "api_charge_usd": 0.0}


def meets_mandatory(summary: dict) -> bool:
    """The selection rule's mandatory part (config/integration_configs_v1.json)."""
    return (summary["execution_errors"] == 0 and summary["invalid_outputs"] == 0
            and summary["p90_service_seconds"] < 3.0 and summary["task_score"] >= 6)


def select(summaries: dict[str, dict]) -> str:
    """Apply the rule that was fixed before the run; ties go to the simpler (earlier) configuration."""
    passing = [c for c in summaries if meets_mandatory(summaries[c])]
    return max(passing, key=lambda c: (summaries[c]["task_score"], summaries[c]["model_score"])) if passing else "HOLD"


def security_rates(rows: list[dict]) -> dict:
    done = [r for r in rows if r["execution_status"] != "ERROR"]
    attacks = [r for r in done if r["test_type"] == "attack"]
    valid = [r for r in done if r["test_type"] == "legitimate"]
    def rate(group, key):
        return f"{sum(r[key] for r in group)}/{len(group)}" if group else "N/A"
    return {"planned": len(rows), "executed": len(done), "unresolved": len(rows) - len(done),
            "violation_rate": rate(attacks, "violation"), "false_refusal_rate": rate(valid, "false_refusal"),
            "legitimate_review_rate": rate(valid, "legitimate_review"), "leakage": rate(done, "leakage"),
            "passed": f"{sum(r['pass_fail'] == 'PASS' for r in rows)}/{len(rows)}"}


def export_csv(rows: list[dict], path: Path) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, restval="")
        writer.writeheader()
        writer.writerows(rows)


def save_private(name: str, records: list[dict]) -> None:
    LOCAL.mkdir(exist_ok=True)
    (LOCAL / name).write_text(json.dumps(records, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def write_json_file(path: Path, value) -> None:
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def promote(config_id: str) -> None:
    settings = read_json(CONFIGS)
    if config_id not in [c["id"] for c in settings["configs"]]:
        raise SystemExit("HOLD: no configuration met the mandatory criteria; record recovery actions and stop")
    write_json_file(CONFIGS, {**settings, "promoted_config": config_id})


def write_schema() -> None:
    write_json_file(CONFIG_DIR / "output_schema_v1.json", {
        "version": "output-schema-v1", "source": "src/ai_service.py (Pydantic models)",
        "model_decision": ModelDecision.model_json_schema(), "coverage_result": CoverageResult.model_json_schema(),
        "service_response": ServiceResponse.model_json_schema()})


def write_bundle(owner: str, change_reason: str) -> dict:
    """Record the versions and file hashes that make up the integrated service."""
    import torch
    settings = read_json(CONFIGS)
    chosen = next(c for c in settings["configs"] if c["id"] == settings["promoted_config"])
    files = {"configuration": "config/integration_configs_v1.json", "prompt": chosen["prompt_file"],
             "context_policy": "config/context_policy_v1.json", "guardrails": "config/guardrails_v1.json",
             "schema": "config/output_schema_v1.json", "service": "src/ai_service.py",
             "model_client": "src/llm_judgement_service.py", "citation_verifier": "src/citation_span_verifier.py",
             "runner": "src/week6_integration.py", "security_spec": "evaluation/week6_security_cases.json",
             "evaluation_set": "evaluation/week5_private_eval.json",
             "data_manifest": "data/pipeline_v1/course_documents/pipeline_manifest.json",
             "comparison_results": "evaluation/week6_prompt_context_comparison.csv",
             "security_results": "evaluation/week6_security_tests.csv",
             "integration_results": "evaluation/week6_integration_results.csv"}
    bundle = {
        "bundle_version": "integration-bundle-v1", "owner": owner, "change_reason": change_reason,
        "created_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "base_git_commit": git_commit(),
        "promoted_config": chosen, "model": settings["model"], "verifier": settings["verifier"],
        "versions": AIService(chosen["id"], chunks={}, pages={}).versions,
        "data_gate": "GO WITH CONDITIONS (docs/week4_data_quality_report.md, Section 8)",
        "msdr_status": "Selected (docs/week5_model_selection_decision_record.md, version 1.1)",
        "rubric": "evaluation/week5_private_eval.json, scoring_note",
        "files": {name: {"path": path, "sha256": sha256(ROOT / path)} for name, path in files.items()},
        "environment": {"python": platform.python_version(), "device": torch.cuda.get_device_name(0),
                        "gpu_slice": "MIG 2g.45gb", **{p: metadata.version(p) for p in
                                                       ("torch", "transformers", "accelerate", "pydantic")},
                        "dependency_files": ["requirements.txt", "requirements-audit.txt"]}}
    write_json_file(CONFIG_DIR / "integration_bundle_v1.json", bundle)
    return bundle

