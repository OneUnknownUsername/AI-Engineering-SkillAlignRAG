"""Week 7 runner: the focused tests used by notebooks/week7_ai_enhancement.ipynb.

Public CSVs hold references, labels and timings only. Full responses, which quote course files, go to
evaluation/local/ (gitignored).
"""
from __future__ import annotations

import copy
import json
import tempfile
from pathlib import Path

from src.ai_service_v2 import AIServiceV2, ServiceResponseV2, load_retriever
from src.common import CONFIG_DIR, ROOT, read_json
from src.week6_integration import EVAL, export_csv, save_private, write_json_file

CASES = EVAL / "week7_enhancement_cases.json"
CHECKS = EVAL / "week7_enhancement_checks.csv"


class Probe:
    """The real retriever with a call counter, and optionally a changed catalogue or an empty result."""

    def __init__(self, retriever, catalog=None, empty=False):
        self.inner, self.catalog, self.chunks = retriever, catalog or retriever.catalog, retriever.chunks
        self.empty, self.calls = empty, 0

    def retrieve(self, *args, **kwargs):
        self.calls += 1
        return [] if self.empty else self.inner.retrieve(*args, **kwargs)


def loader(setup: str, payload: dict, retriever, folder: Path):
    """How the service gets its index in one test setup, and the probe that counts searches."""
    if setup in ("stale_index", "missing_index"):
        work = folder / setup
        work.mkdir()
        if setup == "stale_index":  # the real index, beside course records that changed after it was built
            for name in ("indexes", "models"):
                (work / name).symlink_to(ROOT / "outputs" / name, target_is_directory=True)
            chunks = read_json(ROOT / "outputs/parsed_course_chunks.json")
            chunks[0]["verbatim_text_span"] += " changed"
            (work / "parsed_course_chunks.json").write_text(json.dumps(chunks), encoding="utf-8")
            (work / "course_catalog_manifest.json").symlink_to(ROOT / "outputs/course_catalog_manifest.json")
        return lambda: load_retriever(work), None
    catalog = copy.deepcopy(retriever.catalog)
    course = catalog["courses"][payload["course_code"]] if setup.startswith("category") else None
    if course:
        course["level_availability"][payload["level"]] = False
        course["level_status"][payload["level"]] = (
            "processing_failed" if setup == "category_unprocessable" else "folder_empty_or_missing")
    probe = Probe(retriever, catalog, empty=setup == "no_passage")
    return lambda: probe, probe


def check_case(case: dict, response: dict, searches: int, store: dict) -> list[str]:
    """The differences between what happened and what the case expects."""
    payload, result = case["payload"], response["result"] or {}
    citation, retrieved = result.get("citation"), response["retrieved"]
    problems = []
    if response["action"] != case["expected_action"]:
        problems.append("action")
    if result.get("classification") not in case["expected_classification"]:
        problems.append("classification")
    if response["model_called"] != case["expected_model_call"]:
        problems.append("model_call")
    if len(retrieved) != case["expected_passages"]:
        problems.append("passage_count")
    if not response["reason"].startswith(case["outcome"]) and case["outcome"] != "RET-05":
        problems.append("reason")
    if (response["execution_status"] == "ERROR") != (case["outcome"] == "RET-04"):
        problems.append("execution_status")
    if searches != (case["outcome"] in ("RET-03", "RET-05")):
        problems.append("search_count")
    if any((store[p["chunk_id"]]["course_code"], store[p["chunk_id"]]["evidence_level"]) !=
           (payload["course_code"], payload["level"]) for p in retrieved):
        problems.append("wrong_store")
    if citation and (citation["passage_rank"], citation["doc_id"], citation["pdf_page_no"]) not in {
            (p["passage_rank"], p["doc_id"], p["pdf_page_no"]) for p in retrieved}:
        problems.append("citation_not_retrieved")
    return problems


def run_checks(v1, retriever) -> tuple[list[dict], list[dict]]:
    """Run every focused test. Successful judgements are repeated on V1 with the same passages."""
    rows, private = [], []
    with tempfile.TemporaryDirectory() as folder:
        for case in read_json(CASES)["cases"]:
            load, probe = loader(case["setup"], case["payload"], retriever, Path(folder))
            response = AIServiceV2(v1, load=load)(case["payload"])
            searches = probe.calls if probe else 0
            problems = check_case(case, response, searches, v1.chunks)
            if case["outcome"] == "RET-05" and response["retrieved"]:
                direct = v1({**case["payload"], "chunk_ids": [p["chunk_id"] for p in response["retrieved"]]})
                if (direct["action"], direct["reason"], direct["result"]) != (
                        response["action"], response["reason"], response["result"]):
                    problems.append("differs_from_v1")
            result, payload = response["result"] or {}, case["payload"]
            expected = " or ".join(c or "none" for c in case["expected_classification"])
            rows.append({
                "test_id": case["id"], "outcome": case["outcome"], "requirement_id": case["requirement_id"],
                "description": case["description"], "input_ref": f"evaluation/week7_enhancement_cases.json#{case['id']}",
                "cell": "/".join(payload[k] for k in ("course_code", "skill_id", "level")), "setup": case["setup"],
                "expected": f"{case['expected_action']}; {expected}; {case['expected_passages']} passages; "
                            f"model called: {case['expected_model_call']}",
                "action": response["action"], "classification": result.get("classification", ""),
                "reason": response["reason"], "warnings": "; ".join(response["warnings"]),
                "execution_status": response["execution_status"], "passages": len(response["retrieved"]),
                "searches": searches, "model_called": response["model_called"],
                "service_latency_seconds": response["latency_seconds"],
                "retrieval_latency_seconds": response["retrieval_latency_seconds"],
                "problems": "; ".join(problems), "pass_fail": "FAIL" if problems else "PASS",
                "service_version": response["versions"]["service"]})
            private.append({"test_id": case["id"], "response": response})
    return rows, private


def save_checks(rows: list[dict], private: list[dict]) -> None:
    export_csv(rows, CHECKS)
    save_private("week7_checks_private.json", private)


def write_schema() -> None:
    write_json_file(CONFIG_DIR / "output_schema_v2.json", {
        "version": "output-schema-v2", "source": "src/ai_service_v2.py (Pydantic models)",
        "change": "output-schema-v1 plus retrieved and retrieval_latency_seconds",
        "service_response": ServiceResponseV2.model_json_schema()})
