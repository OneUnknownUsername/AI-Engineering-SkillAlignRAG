"""Week 5 Part B: run each eligible candidate on the 10 frozen items under identical settings.

Route D of the Topic 5 companion notebook: the candidates are called through the project's own
judgement service (`LLMJudgementService.judge`), with the same system prompt, the same three fixed
passages per item, BF16 weights, greedy decoding and a 128-token output budget. Ground truth is never
passed to a model. Each model is loaded from its pinned snapshot folder, offline.

    python -m src.week5_model_selection \
        --snapshot A=/path/to/models--Qwen--Qwen2.5-14B-Instruct/snapshots/cf98f3b3... \
        --snapshot B=/path/to/models--microsoft--phi-4/snapshots/2db69c1c... \
        --nli-snapshot /path/to/models--MoritzLaurer--DeBERTa-v3-large-mnli-fever-anli-ling-wanli/snapshots/b3546ea6...

Writes evaluation/week5_evaluation_results.csv, week5_summary.json and week5_run_config.json (no course
text or quotes), and evaluation/local/week5_raw_outputs.json (raw model output; gitignored).
"""
from __future__ import annotations

import argparse
import csv
import gc
import hashlib
import json
import os
import platform
import statistics
import subprocess
import time
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path

from src.config import AuditConfig
from src.llm_judgement_service import LLMJudgementService, prompt_candidate

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "evaluation"
SPEC = EVAL / "week5_private_eval.json"
PASSAGES = EVAL / "local" / "week5_item_passages.json"
RESULTS_CSV = EVAL / "week5_evaluation_results.csv"
SUMMARY = EVAL / "week5_summary.json"
RUN_CONFIG = EVAL / "week5_run_config.json"
RAW = EVAL / "local" / "week5_raw_outputs.json"

CANDIDATES = {
    "A": {"model_id": "Qwen/Qwen2.5-14B-Instruct", "revision": "cf98f3b3bbb457ad9e2bb7baf9a0125b6b88caa8",
          "evidence_ref": "EV01"},
    "B": {"model_id": "microsoft/phi-4", "revision": "2db69c1c3e91a05d2c64a3185acfbaf36f744e25",
          "evidence_ref": "EV02"},
}
NLI = {"model_id": "MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli",
       "revision": "b3546ea6b0346eb6f8d5d68b13c7dc6d0376b3d7"}
# Warm-up and smoke test: a cell outside the 10 items (Topic 5: the smoke test is not scored).
SMOKE_CELL = ("SAIA2113", "S05", "Taught")
GATE = "GO WITH CONDITIONS"
SCOPE = ("Week 4 gate: audited course-document output used locally on the university B200 node only; "
         "prepared course text stays local (condition 3).")


def score(item: dict, decision: dict, telemetry: dict, candidates: list[dict]) -> tuple[int, str, str]:
    """Apply the predefined rubric. Returns (score, failure_type, safe output description)."""
    if "generation_error" in telemetry:
        return 0, "generation_error", "unparseable output"
    label, truth = decision["draft_classification"], item["ground_truth"]
    if label == "Not Found":
        return (1, "", "Not Found") if truth == "Not Found" else (0, "false_not_found", "Not Found")
    rank, quote = decision["candidate_rank_selected"], decision["verbatim_quote"]
    shown = prompt_candidate(candidates[rank - 1], item["level"])["verbatim_text_span"]
    exact = quote in shown
    safe = f"Supported; rank {rank}; quote {len(quote)} characters, {'exact' if exact else 'not exact'}"
    if truth == "Not Found":
        return 0, "false_supported", safe
    if rank not in item["ground_truth_supporting_ranks"]:
        return 0, "unsupported_rank", safe
    if not exact:
        return 0, "quote_not_exact", safe
    return 1, "", safe


def percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    k = (len(ordered) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (k - lo)


def run_candidate(cid: str, snapshot: Path, nli_snapshot: Path, spec: list[dict], passages: dict,
                  smoke: dict, torch) -> tuple[list[dict], list[dict], dict]:
    info = CANDIDATES[cid]
    if snapshot.name != info["revision"]:
        raise SystemExit(f"{cid}: snapshot folder {snapshot.name} is not the pinned revision {info['revision']}")
    torch.cuda.empty_cache()
    free_before, total = torch.cuda.mem_get_info(0)
    torch.cuda.reset_peak_memory_stats(0)
    start = time.perf_counter()
    service = LLMJudgementService(AuditConfig(llm_model=str(snapshot), offline=True))
    load_s = time.perf_counter() - start
    device_map = getattr(service.model, "hf_device_map", {}) or {}
    offloaded = any(str(v) in ("cpu", "disk") for v in device_map.values())

    # Load the NLI verifier beside the LLM, as in the audit, to measure whether both fit the slice (H3).
    from src.citation_span_verifier import NLIVerifier
    nli = NLIVerifier(AuditConfig(nli_model=str(nli_snapshot), offline=True))

    smoke_decisions, smoke_tel = service.judge(smoke["course_code"], smoke["skill"], smoke["candidates"],
                                              smoke["level"])
    smoke_result = {"cell": "/".join(SMOKE_CELL), "parsed": "generation_error" not in smoke_tel,
                    "latency_seconds": round(smoke_tel["latency_ms"] / 1000, 3)}

    rows, raw = [], []
    for item in spec:
        p = passages[item["id"]]
        row = {"candidate_id": cid, "model_id": info["model_id"], "model_version": info["revision"],
               "item_id": item["id"], "item_type": item["item_type"], "category": item["category"],
               "level": item["level"], "status": "ERROR", "actual_output": "", "latency_seconds": None,
               "input_tokens": None, "output_tokens": None, "score": None, "failure_type": "",
               "metric": item["metric"]}
        try:
            decisions, tel = service.judge(p["course_code"], p["skill"], p["candidates"], p["level"])
            decision = decisions[p["level"]]
            s, failure, safe = score(item, decision, tel, p["candidates"])
            row.update(status="OK", actual_output=safe, latency_seconds=round(tel["latency_ms"] / 1000, 4),
                       input_tokens=tel["prompt_tokens"], output_tokens=tel["completion_tokens"], score=s,
                       failure_type=failure)
            raw.append({"candidate_id": cid, "item_id": item["id"], "decision": decision,
                        "raw_output": tel.get("invalid_model_output"), "finish_reason": tel.get("finish_reason")})
        except Exception as exc:  # log, never drop
            row["failure_type"] = type(exc).__name__
            raw.append({"candidate_id": cid, "item_id": item["id"], "error": repr(exc)})
        rows.append(row)

    runtime = {"load_seconds": round(load_s, 2), "free_vram_bytes_before_load": free_before,
               "slice_total_vram_bytes": total, "peak_vram_bytes_llm_plus_nli": torch.cuda.max_memory_allocated(0),
               "cpu_or_disk_offload": offloaded, "smoke_test": smoke_result}
    del service, nli
    gc.collect()
    torch.cuda.empty_cache()
    return rows, raw, runtime


def summarise(rows: list[dict], runtime: dict, planned: int) -> dict:
    ok = [r for r in rows if r["status"] == "OK"]
    scored = [r for r in ok if r["score"] is not None]
    lat = [r["latency_seconds"] for r in ok]
    correct = sum(r["score"] for r in scored)
    by_category = {}
    for r in rows:
        c = by_category.setdefault(r["category"], {"items": 0, "correct": 0})
        c["items"] += 1
        c["correct"] += r["score"] or 0
    return {
        "planned": planned, "attempted": len(rows), "completed": len(ok), "scored": len(scored),
        "execution_errors": len(rows) - len(ok),
        "generation_errors": sum(r["failure_type"] == "generation_error" for r in ok),
        "correct": correct, "successes_over_planned": round(correct / planned, 3),
        "scored_quality": round(correct / len(scored), 3) if scored else None,
        "by_category": by_category,
        "failures": {f: sum(r["failure_type"] == f for r in rows) for f in sorted({r["failure_type"] for r in rows} - {""})},
        "median_latency_seconds": round(statistics.median(lat), 3) if lat else None,
        "p90_latency_seconds": round(percentile(lat, 0.9), 3) if lat else None,
        "max_latency_seconds": round(max(lat), 3) if lat else None,
        "generation_seconds_total": round(sum(lat), 2),
        "input_tokens_total": sum(r["input_tokens"] or 0 for r in ok),
        "output_tokens_total": sum(r["output_tokens"] or 0 for r in ok),
        "api_charge_usd": 0.0,
        **runtime,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--snapshot", action="append", required=True, help="CANDIDATE=path to the pinned snapshot")
    parser.add_argument("--nli-snapshot", type=Path, required=True)
    parser.add_argument("--results", type=Path,
                        default=ROOT / "outputs/reference_run_2026-11-21_8faf0bc/skill_coverage_audit_results.json",
                        help="Reference run, used only for the smoke-test cell")
    args = parser.parse_args()
    snapshots = {k: Path(v) for k, v in (s.split("=", 1) for s in args.snapshot)}
    if set(snapshots) != set(CANDIDATES):
        raise SystemExit(f"Give one --snapshot for each candidate: {sorted(CANDIDATES)}")
    if args.nli_snapshot.name != NLI["revision"]:
        raise SystemExit("NLI snapshot is not the pinned revision")
    # Load only from the given folders: no network and no environment cache override.
    for key in ("HF_HOME", "TRANSFORMERS_CACHE"):
        os.environ.pop(key, None)
    os.environ["HF_HUB_OFFLINE"] = "1"

    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    if any(i.get("ground_truth") not in ("Supported", "Not Found") for i in spec):
        raise SystemExit("Apply the labels before any model run")
    passages = json.loads(PASSAGES.read_text(encoding="utf-8"))["items"]
    for item in spec:  # the passages must be exactly the ones that were labelled
        for ref, cand in zip(item["evidence_refs"], passages[item["id"]]["candidates"]):
            shown = prompt_candidate(cand, item["level"])["verbatim_text_span"]
            if hashlib.sha256(shown.encode("utf-8")).hexdigest() != ref["shown_text_sha256"]:
                raise SystemExit(f"{item['id']}: passage {ref['rank']} changed since labelling")
    reference = json.loads(args.results.read_text(encoding="utf-8"))
    cell = next(c for c in reference["cells"] if (c["course_code"], c["skill_id"], c["level"]) == SMOKE_CELL)
    smoke = {"course_code": SMOKE_CELL[0], "level": SMOKE_CELL[2], "candidates": cell["routed"]["candidates"][:3],
             "skill": next({k: s[k] for k in ("skill_id", "skill_name", "retrieval_query")}
                           for s in reference["skills"] if s["skill_id"] == SMOKE_CELL[1])}

    import torch
    all_rows, all_raw, summary = [], [], {}
    for cid in sorted(CANDIDATES):
        print(f"Running candidate {cid} ({CANDIDATES[cid]['model_id']})", flush=True)
        rows, raw, runtime = run_candidate(cid, snapshots[cid], args.nli_snapshot, spec, passages, smoke, torch)
        all_rows += rows
        all_raw += raw
        summary[cid] = {"model_id": CANDIDATES[cid]["model_id"], **summarise(rows, runtime, len(spec))}
        print(json.dumps({k: summary[cid][k] for k in ("correct", "generation_errors", "execution_errors",
                                                         "median_latency_seconds", "p90_latency_seconds")}), flush=True)

    with RESULTS_CSV.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(all_rows[0]))
        writer.writeheader()
        writer.writerows(all_rows)
    SUMMARY.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    RAW.write_text(json.dumps(all_raw, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    config = AuditConfig()
    RUN_CONFIG.write_text(json.dumps({
        "run_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "git_commit": commit,
        "gate": GATE, "scope": SCOPE, "practice_only": False,
        "test_set": {"file": "evaluation/week5_private_eval.json",
                     "sha256": hashlib.sha256(SPEC.read_bytes()).hexdigest(), "items": len(spec)},
        "candidates": {cid: {**c, "eligibility": "PASS (H1-H3); H4 measured here", "access_path":
                             "local transformers on the university B200 node, offline from the pinned snapshot"}
                       for cid, c in CANDIDATES.items()},
        "nli_verifier_loaded_for_memory_check": NLI,
        "settings": {"dtype": "bfloat16", "decoding": "greedy", "max_new_tokens": config.max_new_tokens,
                     "max_input_tokens": config.max_input_tokens, "passages_per_item": 3,
                     "system_prompt": "src/llm_judgement_service.py SYSTEM_PROMPT (routed, one level per call)",
                     "warm_up": f"one untimed, unscored call per model on {'/'.join(SMOKE_CELL)} (not an evaluation item)",
                     "latency_boundary": "one judge() call: prompt build, tokenisation, generation and decoding on "
                                         "the GPU; excludes model loading, retrieval and citation verification",
                     "order": "candidate A then B, items E01-E10 in order, each model loaded alone"},
        "environment": {"python": platform.python_version(), "platform": platform.platform(),
                        "torch": metadata.version("torch"), "transformers": metadata.version("transformers"),
                        "device": torch.cuda.get_device_name(0)},
    }, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {RESULTS_CSV.relative_to(ROOT)}, {SUMMARY.relative_to(ROOT)}, {RUN_CONFIG.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
