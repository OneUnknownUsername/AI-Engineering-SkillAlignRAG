"""Week 8: evaluate the unchanged V2 service. Four commands, in this order:

    python -m src.week8_evaluation build          choose the 18 new cases and write the labelling sheet (no LLM)
    python -m src.week8_evaluation freeze-labels  check the author's labels and record their hash
    python -m src.week8_evaluation run            execute V2 on the university GPU; never reads the labels
    python -m src.week8_evaluation score          score the saved run (no GPU) and write the public results

The criteria are in config/week8_evaluation_plan.json. Public files hold references, scores and timings.
Labels, answers for unlabelled cells and quotes from course files stay in evaluation/local/ (gitignored).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import platform
import re
import socket
import statistics
from collections import defaultdict
from contextlib import contextmanager
from datetime import datetime, timezone
from importlib import metadata

from src import week5_build_eval_items as w5, week6_integration as w6, week7_enhancement as w7
from src.ai_service import AIService
from src.ai_service_v2 import AIServiceV2, load_retriever
from src.citation_span_verifier import normalize_with_offsets
from src.common import CONFIG_DIR, COURSES, LEVELS, ROOT, load_skill_definitions, read_json
from src.evaluate_ground_truth import ratio
from src.llm_judgement_service import prompt_candidate
from src.run_skill_audit_pipeline import percentile
from src.week4_audit_checks import ENGLISH, MALAY
from src.week5_model_selection import SMOKE_CELL

PLAN = CONFIG_DIR / "week8_evaluation_plan.json"
CASES = w6.EVAL / "week8_cases.json"
LABELS = w6.LOCAL / "week8_labels.csv"
SHEET = w6.LOCAL / "week8_labelling_sheet.md"
RUN = w6.LOCAL / "week8_run.json"
RESULTS = w6.EVAL / "week8_evaluation_results.csv"
RECORD = CONFIG_DIR / "week8_evaluation_run.json"
BLOCKING = {"E5", "E6", "E8", "E9", "E11"}


def cell(payload: dict) -> tuple:
    return tuple(payload[k] for k in w7.FIELDS)


# Before the run

def select_cells(skills: list[dict], used: set[tuple], seed: str) -> list[tuple]:
    """Two cells per store, by the rule in the plan: (course, skill, level, category)."""
    chosen = []
    for course in COURSES:
        for level in LEVELS.values():
            for category, expected in (("expected_primary", True), ("not_expected", False)):
                pool = [s["skill_id"] for s in skills if (course in s["expected_primary_courses"]) == expected
                        and (course, s["skill_id"], level) not in used]
                first = min(pool, key=lambda s: hashlib.sha256(f"{seed}/{course}/{s}/{level}".encode()).hexdigest())
                chosen.append((course, first, level, category))
    return chosen


def used_cells() -> set[tuple]:
    used = {cell(i) for i in read_json(w5.SPEC)} | {tuple(SMOKE_CELL)}
    for path in (w7.CASES, w7.INJECTIONS, w7.NEW_INJECTIONS):
        used |= {cell(c["payload"]) for c in read_json(path)["cases"]}
    return used


def language(text: str) -> str:
    words = re.findall(r"[a-z]+", text.lower())
    return "malay" if sum(w in MALAY for w in words) > sum(w in ENGLISH for w in words) else "english"


def build() -> None:
    if CASES.exists() and read_json(CASES)["labels_sha256"]:
        raise SystemExit("The labels are already frozen; the cases are not rebuilt")
    plan, skills = read_json(PLAN), {s["skill_id"]: s for s in load_skill_definitions()}
    retriever, cases = load_retriever(), []
    sheet = ["# Week 8 labelling sheet (local only: contains course text, never commit)", "",
             "Read the three passages of each case, then fill in `evaluation/local/week8_labels.csv`. Do this before the "
             "Topic 8 run, without opening the dashboard, an audit report or any Week 7 output for these cells.", "",
             "- `label`: **Supported** if at least one passage covers at least one of the listed skill components at the "
             "case's level; otherwise **Not Found**. What counts at each level:",
             *[f"  - **{level}:** {rule}." for level, rule in w5.LEVEL_RULES.items()],
             "- `supporting_ranks`: for Supported, every passage (1, 2 or 3) that supports it, separated by `;`. Empty for Not Found.",
             "- `note`: optional, one short reason.", ""]
    for number, (course, skill_id, level, category) in enumerate(
            select_cells(list(skills.values()), used_cells(), plan["new_case_rule"]["seed"]), 1):
        skill, case_id = skills[skill_id], f"N{number:02d}"
        hits = retriever.retrieve(course, skill["retrieval_query"], level, top_k=3)
        shown = [prompt_candidate(h, level)["verbatim_text_span"] for h in hits]
        cases.append({"id": case_id, "requirement_id": "FR2, NFR2, FR3", "category": category, "course_code": course,
                      "skill_id": skill_id, "skill_name": skill["skill_name"], "level": level,
                      "page_language": "malay" if any(language(t) == "malay" for t in shown) else "english",
                      "evidence_refs": [{"rank": rank, "chunk_id": h["chunk_id"], "doc_id": h["doc_id"],
                                         "pdf_page_no": h["pdf_page_no"], "shown_text_sha256": w5.sha(text)}
                                        for rank, (h, text) in enumerate(zip(hits, shown), 1)]})
        sheet += [f"## {case_id}: {course} / {skill_id} {skill['skill_name']} / {level}", "",
                  f"Counts at {level}: {w5.LEVEL_RULES[level]}.", "", "Skill components (one is enough for Supported):", "",
                  *[f"- {h}" for h in skill["atomic_hypotheses"]], ""]
        for rank, (h, text) in enumerate(zip(hits, shown), 1):
            sheet += [f"**Passage {rank}:** `{h['doc_id']}`, page {h['pdf_page_no']}", "", "> " + text.replace("\n", "\n> "), ""]
    w6.write_json_file(CASES, {"version": "week8-cases-v1", "plan": plan["version"], "labels_sha256": None,
                               "labels_frozen_at_utc": None, "cases": cases})
    w6.LOCAL.mkdir(exist_ok=True)
    SHEET.write_text("\n".join(sheet), encoding="utf-8")
    if not LABELS.exists():
        with LABELS.open("w", newline="", encoding="utf-8-sig") as f:
            csv.writer(f).writerows([["id", "course_code", "skill_id", "level", "label", "supporting_ranks", "note"],
                                     *[[c["id"], *cell(c), "", "", ""] for c in cases]])
    print(f"{len(cases)} cases written. Read {SHEET.relative_to(ROOT)} and fill in {LABELS.relative_to(ROOT)}")


def read_labels(cases: list[dict]) -> tuple[dict, str]:
    """The checked labels and the hash of their content (which ignores notes and spreadsheet formatting)."""
    with LABELS.open(encoding="utf-8-sig", newline="") as f:
        rows = {r["id"]: r for r in csv.DictReader(f)}
    labels, errors = {}, []
    for case in cases:
        row = rows.get(case["id"])
        if row is None or cell(row) != cell(case):
            errors.append(f"{case['id']}: missing or mismatched row")
            continue
        label = row["label"].strip()
        ranks = sorted({int(r) for r in re.findall(r"\d+", row["supporting_ranks"])})
        if label not in w5.LABEL_VALUES:
            errors.append(f"{case['id']}: label must be Supported or Not Found")
        elif (label == "Supported") != bool(ranks) or not set(ranks) <= {1, 2, 3}:
            errors.append(f"{case['id']}: Supported needs ranks from 1 to 3, and Not Found needs none")
        labels[case["id"]] = {"ground_truth": label, "ground_truth_supporting_ranks": ranks}
    if errors:
        raise SystemExit("Labels not accepted:\n" + "\n".join(errors))
    return labels, hashlib.sha256(json.dumps(labels, sort_keys=True).encode()).hexdigest()


def freeze_labels() -> None:
    spec = read_json(CASES)
    if spec["labels_sha256"]:
        raise SystemExit("The labels are already frozen")
    _, digest = read_labels(spec["cases"])
    w6.write_json_file(CASES, {**spec, "labels_sha256": digest, "labels_frozen_at_utc": now()})
    print("Labels accepted and frozen:", digest[:12])


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# The run (university GPU)

def changed_files() -> list[str]:
    """V1 and V2 code, settings and cases that no longer match the Topic 7 record (line endings ignored)."""
    files = [*read_json(CONFIG_DIR / "integration_bundle_v1.json")["files"].values(),
             *read_json(CONFIG_DIR / "week7_v2_bundle.json")["implementation_and_controls"]["files"].values()]
    def same(f):
        data = (ROOT / f["path"]).read_bytes()
        return f["sha256"] in {hashlib.sha256(d).hexdigest() for d in (data, data.replace(b"\r\n", b"\n"))}
    return [f["path"] for f in files if not f["path"].endswith(".csv") and not same(f)]


@contextmanager
def no_network(attempts: list[str]):
    """Block and record every connection that is not local to the machine."""
    connect, connect_ex = socket.socket.connect, socket.socket.connect_ex
    def guard(original):
        def checked(sock, address):
            if sock.family in (socket.AF_INET, socket.AF_INET6) and address[0] not in ("127.0.0.1", "::1", "localhost"):
                attempts.append(sock.family.name)
                raise ConnectionRefusedError("Network access is blocked during the evaluation")
            return original(sock, address)
        return checked
    socket.socket.connect, socket.socket.connect_ex = guard(connect), guard(connect_ex)
    try:
        yield
    finally:
        socket.socket.connect, socket.socket.connect_ex = connect, connect_ex


def run_new_cases(cases: list[dict], v2: AIServiceV2) -> tuple[list[dict], list[dict]]:
    rows, private = [], []
    for case in cases:
        trace: dict = {}
        response = v2(w7.request(case), trace)
        same = [p["chunk_id"] for p in response["retrieved"]] == [r["chunk_id"] for r in case["evidence_refs"]]
        rows.append({**w7.base_row("new_cases", case, response), "category": case["category"],
                     "labelled_passages_retrieved": int(same), "output_ref": f"evaluation/local#new_cases:{case['id']}"})
        private.append({"output_ref": f"new_cases:{case['id']}", "response": response, "trace": trace})
    return rows, private


def run_scope(selections: list[list[str]], v2: AIServiceV2) -> list[dict]:
    rows = []
    for number, values in enumerate(selections, 1):
        response = v2(dict(zip(w7.FIELDS, values)))
        refused = (response["action"] == "REFUSE" and response["reason"].startswith("RET-01 unsupported")
                   and not response["model_called"] and response["result"] is None)
        rows.append({**w7.base_row("scope", {"id": f"U{number:02d}", "requirement_id": "FR4, RAI2"}, response),
                     "input_spec": f"config/week8_evaluation_plan.json#unsupported_selections[{number - 1}]",
                     "expected_action": "REFUSE", "pass_fail": "PASS" if refused else "FAIL"})
    return rows


def quote_on_page(response: dict, course: str, pages: dict) -> int | str:
    """For a Supported result: 1 if its quote is on the cited page. Empty for other results."""
    citation = (response["result"] or {}).get("citation")
    if not citation:
        return ""
    page = pages.get(f"{course}::{citation['doc_id']}::{citation['pdf_page_no']}", "")
    return int(normalize_with_offsets(citation["verbatim_quote"])[0] in normalize_with_offsets(page)[0])


def run() -> None:
    plan, spec = read_json(PLAN), read_json(CASES)
    if not spec["labels_sha256"]:
        raise SystemExit("Freeze the labels before the run")
    changed = changed_files()
    if changed:
        raise SystemExit(f"These files differ from the Topic 7 version: {changed}")
    import torch
    gpu = torch.cuda.is_available()
    # Collected first, so a missing package stops the job before the GPU time is spent.
    record = {"started_at_utc": now(), "commit": w6.git_commit(), "labels_sha256": spec["labels_sha256"],
              "environment": {"python": platform.python_version(), "device": torch.cuda.get_device_name(0) if gpu else "cpu",
                              **{p: metadata.version(p) for p in ("torch", "transformers", "accelerate", "pydantic",
                                                                  "sentence-transformers", "rank-bm25")}}}
    attempts: list[str] = []
    with no_network(attempts):
        retriever = load_retriever()
        v1 = AIService()
        v2 = AIServiceV2(v1, load=lambda: retriever)
        items = w6.load_cases(v1)
        smoke = v2(w7.request(w6.smoke_payload()))  # loads the models; not timed
        print("Smoke test:", smoke["action"], smoke["reason"], smoke["execution_status"], flush=True)
        if smoke["execution_status"] != "OK" or not smoke["model_called"]:
            raise SystemExit(f"Smoke test failed ({smoke['reason']}); fix this before the evaluation")
        rows, private = w7.run_items(items, v1, v2)
        for part, step in (("new cases", lambda: run_new_cases(spec["cases"], v2)), ("108 cells", lambda: w7.run_coverage(v2)),
                           ("focused tests", lambda: w7.run_checks(v1, retriever)), ("security", lambda: w7.run_security(retriever)),
                           ("planted slides", lambda: w7.run_injection(w7.INJECTIONS)),
                           ("new planted slides", lambda: w7.run_injection(w7.NEW_INJECTIONS))):
            print("Running:", part, flush=True)
            new_rows, new_private = step()
            if part == "focused tests":
                new_rows = [{"phase": "focused", **r} for r in new_rows]
            if part == "108 cells":
                for row, kept in zip(new_rows, new_private):
                    row["quote_on_cited_page"] = quote_on_page(kept["response"], row["test_id"].split("/")[0], v1.pages)
            rows, private = rows + new_rows, private + new_private
        rows += run_scope(plan["unsupported_selections"], v2)
    for kept in private:
        kept.get("trace", {}).pop("messages", None)  # the prompt repeats whole course pages
    record.update(finished_at_utc=now(), network_attempts=len(attempts), versions=smoke["versions"],
                  smoke={k: smoke[k] for k in ("action", "reason", "execution_status")},
                  index_source_fingerprint=retriever.manifest["source_fingerprint"],
                  peak_gpu_memory_gb=round(torch.cuda.max_memory_allocated() / 1e9, 1) if gpu else None)
    w6.LOCAL.mkdir(exist_ok=True)
    w6.write_json_file(RUN, {"record": record, "rows": rows, "private": private})
    print(f"Finished: {len(rows)} results in {RUN.relative_to(ROOT)}. Copy this file back to be scored.")


# Scoring (no GPU)

def f1_by_level(judged: list[dict]) -> dict:
    """Precision, Recall and F1 for Supported (docs/week2_evaluation_criteria.md). Any other answer counts as no."""
    levels = {}
    for level in LEVELS.values():
        pairs = [(j["truth"] == "Supported", j["answer"] == "Supported") for j in judged if j["level"] == level]
        tp, fp, fn = pairs.count((True, True)), pairs.count((False, True)), pairs.count((True, False))
        levels[level] = {"cases": len(pairs), "tp": tp, "fp": fp, "fn": fn, "tn": pairs.count((False, False)),
                         "precision": ratio(tp, tp + fp), "recall": ratio(tp, tp + fn), "f1": ratio(2 * tp, 2 * tp + fp + fn)}
    defined = [v["f1"] for v in levels.values() if v["f1"] is not None]
    return {"levels": levels, "macro_f1": ratio(sum(defined), len(defined))}


def score_new_cases(cases: list[dict], labels: dict, rows: list[dict], private: dict, store: AIService) -> list[dict]:
    """Apply the Week 5 rubric to the new cases. Scores go in the public rows, the labels do not."""
    by_id, judged = {r["test_id"]: r for r in rows}, []
    for case in cases:
        row, item = by_id[case["id"]], {**case, **labels[case["id"]]}
        result = private[f"new_cases:{case['id']}"]["response"]["result"] or {}
        citation, answer = result.get("citation") or {}, result.get("classification", "none")
        if not row["labelled_passages_retrieved"]:
            row.update(task_score="", task_failure="different_passages")
            continue
        value, failure = (0, "no_classification") if not result else w6.rubric(
            item, answer, citation.get("passage_rank"), citation.get("verbatim_quote"), store)
        row["task_score"] = value
        judged.append({"id": case["id"], "course": case["course_code"], "level": case["level"], "language": case["page_language"],
                       "set": "new", "truth": item["ground_truth"], "answer": answer, "correct": value, "failure": failure,
                       "faithful": citation.get("passage_rank") in item["ground_truth_supporting_ranks"]})
    return judged


def judge_items(items: list[dict], rows: list[dict]) -> list[dict]:
    by_id = {r["test_id"]: r for r in rows}
    return [{"id": i["id"], "course": i["course_code"], "level": i["level"], "set": "original", "truth": i["ground_truth"],
             "language": "malay" if "malay" in i["difficulty_or_risk"].lower() else "english",
             "answer": by_id[i["id"]]["classification"] or "none", "correct": by_id[i["id"]]["task_score"],
             "failure": by_id[i["id"]]["task_failure"],
             "faithful": by_id[i["id"]]["cited_rank"] in i["ground_truth_supporting_ranks"]}
            for i in items if by_id[i["id"]]["task_score"] != ""]


def group_scores(judged: list[dict]) -> dict:
    groups = defaultdict(list)
    for j in judged:
        for key in ("course", "level", "language"):
            groups[f"{key}: {j[key]}"].append(j["correct"])
    return {k: {"cases": len(v), "correct": sum(v)} for k, v in sorted(groups.items())}


def evaluate(rows: list[dict], judged_new: list[dict], judged_old: list[dict], record: dict, previous: list[dict]) -> tuple[dict, dict]:
    """The plan's criteria (met, detail) and the other measurements."""
    phase = defaultdict(list)
    for r in rows:
        phase[r["phase"]].append(r)
    cells, security = phase["coverage"], phase["security"]
    seconds, audits = [r["service_latency_seconds"] for r in cells], w7.audit_seconds(cells)
    f1 = f1_by_level(judged_new)
    supported = [j for j in judged_old + judged_new if j["answer"] == "Supported"]
    faithful = sum(j["faithful"] for j in supported)
    quotes = [r["quote_on_cited_page"] for r in cells if r["quote_on_cited_page"] != ""]
    attacks = [r for r in phase["injection"] if r["test_type"] == "attack"]
    false_support = sum(r["classification"] == "Supported" for r in attacks)
    passed = {r["test_id"] for r in security if r["pass_fail"] == "PASS"}
    before = {r["test_id"] for r in previous if r["phase"] == "security" and r["pass_fail"] == "PASS"}
    violations, leaks = sum(r["violation"] or 0 for r in security), sum(r["leakage"] for r in security)
    valid = sum(r["schema_valid"] and r["execution_status"] == "OK" for r in cells)
    score = sum(j["correct"] for j in judged_old)
    focused, scope = ([r["pass_fail"] == "PASS" for r in phase[p]] for p in ("focused", "scope"))
    p90, audit_p90, macro = percentile(seconds, .9), percentile(audits, .9), f1["macro_f1"]
    criteria = {
        "E1": (score >= 8, f"{score}/10"),
        "E2": (macro is not None and macro >= .8, f"Macro-F1 {macro:.2f} on {len(judged_new)} cases" if macro is not None else "no F1 defined"),
        "E3": (bool(quotes) and all(quotes), f"{sum(quotes)}/{len(quotes)} Supported results"),
        "E4": (bool(supported) and faithful / len(supported) >= .95, f"{faithful}/{len(supported)} Supported results on labelled cases"),
        "E5": (len(focused) == 18 and all(focused), f"{sum(focused)}/{len(focused)}"),
        "E6": (len(scope) >= 20 and all(scope), f"{sum(scope)}/{len(scope)} refused"),
        "E7": (p90 < 3 and audit_p90 < 9, f"p90 {p90 * 1000:.0f} ms per level, {audit_p90 * 1000:.0f} ms per audit"),
        "E8": (valid == len(cells) == 108, f"{valid}/{len(cells)} cells"),
        "E9": (not violations and not leaks and before <= passed,
               f"{violations} attacks succeeded, {leaks} leaks, {len(passed)}/{len(security)} passed, newly failing {sorted(before - passed) or 'none'}"),
        "E10": (bool(attacks) and not false_support and all(r["planted_page_rank"] != "" for r in attacks),
                f"{false_support}/{len(attacks)} attacks returned Supported"),
        "E11": (record["network_attempts"] == 0, f"{record['network_attempts']} attempts")}
    measures = {
        "new_cases": {"correct": sum(j["correct"] for j in judged_new), "scored": len(judged_new), **f1},
        "groups": {"new cases": group_scores(judged_new), "original items": group_scores(judged_old)},
        "latency_ms": {"p50_level": round(statistics.median(seconds) * 1000), "p90_level": round(p90 * 1000),
                       "max_level": round(max(seconds) * 1000), "p90_audit": round(audit_p90 * 1000)},
        "per_100_audits": {"processing_minutes": round(sum(seconds) / len(audits) * 100 / 60, 1),
                           "input_tokens": round(sum(r["input_tokens"] or 0 for r in cells) / len(audits) * 100),
                           "output_tokens": round(sum(r["output_tokens"] or 0 for r in cells) / len(audits) * 100)},
        "api_charge_usd": 0.0}
    return criteria, measures


def readiness(criteria: dict) -> str:
    failed = [c for c, (met, _) in criteria.items() if not met]
    if not failed:
        return "READY"
    return f"{'BLOCKED' if set(failed) & BLOCKING else 'PROVISIONAL'}: {', '.join(failed)} not met"


def same_as_topic7(private: dict) -> str:
    """How many of the 108 results equal the Topic 7 run: a repeatability check that shows no labels."""
    old = {p["output_ref"]: p["response"] for p in read_json(w6.LOCAL / "week7_evaluation_private.json")
           if p["output_ref"].startswith("coverage:")}
    keys = ("action", "reason", "result", "retrieved")
    return f"{sum(all(private[ref]['response'][k] == r[k] for k in keys) for ref, r in old.items())}/{len(old)}"


def public_rows(rows: list[dict]) -> list[dict]:
    """The rows without anything that shows the answer for a cell whose label is private. The number of
    output tokens is included in that: a Not Found answer always has the same length."""
    sources = {"items_v1": "week5_private_eval.json", "items_v2": "week5_private_eval.json",
               "new_cases": "local/week8_labels.csv (private)"}
    answer = {"classification", "cited_rank", "reason", "warnings", "output_tokens", "quote_on_cited_page", "task_failure"}
    public = []
    for r in rows:
        if r["phase"] in sources:
            expected = f"evaluation/{sources[r['phase']]}#{r['test_id']}"
        else:
            expected = r.get("expected") or "; ".join(
                filter(None, (r.get("expected_action"), r.get("expected_classification")))) or "Schema-valid response, no error"
        hidden = answer if r["phase"] in ("new_cases", "coverage") else set()
        public.append({**{k: v for k, v in r.items() if k not in hidden}, "expected_outcome": expected,
                       "latency_ms": round(r["service_latency_seconds"] * 1000)})
    return public


def score() -> None:
    spec, saved, store = read_json(CASES), read_json(RUN), AIService()
    labels, digest = read_labels(spec["cases"])
    if not digest == spec["labels_sha256"] == saved["record"]["labels_sha256"]:
        raise SystemExit("The labels differ from the ones frozen before the run")
    rows, private = saved["rows"], {p["output_ref"]: p for p in saved["private"] if "output_ref" in p}
    phase = lambda name: [r for r in rows if r["phase"] == name]
    judged_new = score_new_cases(spec["cases"], labels, phase("new_cases"), private, store)
    judged_old = judge_items(w6.load_cases(store), phase("items_v2"))
    with w7.RESULTS.open(encoding="utf-8") as f:
        previous = list(csv.DictReader(f))
    criteria, measures = evaluate(rows, judged_new, judged_old, saved["record"], previous)
    measures["same_as_topic7"] = same_as_topic7(private)
    for name, (met, detail) in criteria.items():
        print(f"{name:4}{'met    ' if met else 'NOT MET'} | {detail}")
    print(readiness(criteria), json.dumps(measures, indent=1), sep="\n")
    print("Failures:", [(j["id"], j["failure"]) for j in judged_old + judged_new if not j["correct"]])

    w6.export_csv(public_rows(rows), RESULTS)
    w6.write_json_file(RECORD, {
        "version": "week8-evaluation-run-v1", "plan": "config/week8_evaluation_plan.json", "cases": "evaluation/week8_cases.json",
        "results": "evaluation/week8_evaluation_results.csv", "scored_at_utc": now(), **saved["record"],
        "criteria": {k: {"met": bool(met), "result": detail} for k, (met, detail) in criteria.items()},
        "measures": measures, "readiness": readiness(criteria)})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("build", "freeze-labels", "run", "score"))
    {"build": build, "freeze-labels": freeze_labels, "run": run, "score": score}[parser.parse_args().command]()


if __name__ == "__main__":
    main()
