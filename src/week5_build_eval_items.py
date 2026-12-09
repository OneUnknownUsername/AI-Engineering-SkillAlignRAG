"""Week 5 Part B: freeze the 10-item private evaluation and merge the author's labels.

Build (before labelling):
    python -m src.week5_build_eval_items build \
        --results outputs/reference_run_2026-11-21_8faf0bc/skill_coverage_audit_results.json

Writes:
- evaluation/week5_private_eval.json: the committed specification (references and labels, no course text).
- evaluation/week5_labels.csv: the label sheet to fill in (no course text).
- evaluation/local/week5_item_passages.json: the fixed passages every model receives (course text; gitignored).
- evaluation/local/week5_labelling_sheet.md: the same passages, readable, for labelling (gitignored).

Apply labels (after filling evaluation/week5_labels.csv, before any model run):
    python -m src.week5_build_eval_items apply-labels
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from datetime import date
from pathlib import Path

from src.llm_judgement_service import prompt_candidate

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "evaluation"
LOCAL = EVAL / "local"
SPEC = EVAL / "week5_private_eval.json"
LABELS = EVAL / "week5_labels.csv"
PASSAGES = LOCAL / "week5_item_passages.json"
SHEET = LOCAL / "week5_labelling_sheet.md"

# Chosen by course, level and the skill's pre-set expected_primary_courses, never by model output.
# Categories: expected_primary (skill expected in this course), curriculum_gap_probe (skill not expected
# here, including the Bucket D gap-test skills), risk_case (Malay-language page or a skill whose primary
# course is a different one).
ITEMS = [
    ("E01", "SAIA2143", "S03", "CLO", "expected_primary", "ordinary"),
    ("E02", "SAIA2113", "S06", "Taught", "expected_primary", "ordinary"),
    ("E03", "SAIA2143", "S01", "Assessed", "expected_primary", "ordinary"),
    ("E04", "SAIA1013", "S09", "CLO", "expected_primary", "ordinary"),
    ("E05", "SAIA1013", "S12", "Assessed", "curriculum_gap_probe", "ordinary"),
    ("E06", "SAIA2113", "S11", "Taught", "curriculum_gap_probe", "ordinary"),
    ("E07", "SAIA2143", "S07", "CLO", "curriculum_gap_probe", "challenging: skill from another course's area"),
    ("E08", "SAIA1013", "S08", "Taught", "risk_case", "challenging: a page from the Malay-language module (SRC07)"),
    ("E09", "SAIA2113", "S10", "Taught", "risk_case", "challenging: skill whose primary course is SAIA1013"),
    ("E10", "SAIA2143", "S08", "Assessed", "risk_case", "challenging: skill whose primary course is SAIA1013"),
]
LABEL_VALUES = ("Supported", "Not Found")
LEVEL_RULES = {
    "CLO": "an official course learning outcome or course synopsis statement covers it",
    "Taught": "the passage teaches it (concepts, methods, steps, algorithms or techniques); a table of contents, "
              "agenda, heading or passing keyword alone does not count",
    "Assessed": "an assessed task, question or rubric criterion requires it",
}
GROUND_TRUTH_SOURCE = ("Project author's reading of the three fixed passages, labelled before any Week 5 model run. "
                       "Rule: Supported if at least one passage covers at least one component (atomic hypothesis) of "
                       "the skill at this level (CLO: " + LEVEL_RULES["CLO"] + "; Taught: " + LEVEL_RULES["Taught"] +
                       "; Assessed: " + LEVEL_RULES["Assessed"] + "); otherwise Not Found.")
SCORING_NOTE = ("1 if the model's classification equals ground_truth and, for Supported, the selected rank is one of "
                "ground_truth_supporting_ranks and the quote is an exact substring of that passage; 0 otherwise. "
                "Unparseable output scores 0 (failure_type generation_error).")


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def build(results_path: Path) -> None:
    results = json.loads(results_path.read_text(encoding="utf-8"))
    # The audit passes the run's own skill records to the model; freeze the same fields.
    skills = {s["skill_id"]: s for s in results["skills"]}
    # Never discard labels that were already applied.
    previous = {i["id"]: i for i in json.loads(SPEC.read_text(encoding="utf-8"))} if SPEC.exists() else {}
    cells = {(c["course_code"], c["skill_id"], c["level"]): c for c in results["cells"]}
    run_ref = f"{results_path.parent.name} (commit {results['code_version']['commit'][:7]})"

    spec, passages, sheet = [], {}, [
        "# Week 5 labelling sheet (local only: contains course text, never commit)", "",
        "For each item, read the three passages exactly as both models will see them, then fill in "
        "`evaluation/week5_labels.csv`:", "",
        "- `label`: **Supported** if at least one passage covers at least one of the skill components listed, "
        "at the item's level; otherwise **Not Found**. What counts at each level:",
        *[f"  - **{lvl}:** {rule}." for lvl, rule in LEVEL_RULES.items()],
        "- `supporting_ranks`: for Supported, every passage rank (1, 2 or 3) that supports it, separated by `;`. "
        "Leave empty for Not Found.",
        "- `note`: optional, one short reason.", "",
        "Label from the passages alone, before any model is run.", ""]
    for item_id, course, skill_id, level, category, risk in ITEMS:
        cell = cells[(course, skill_id, level)]
        candidates = cell["routed"]["candidates"][:3]
        if len(candidates) != 3:
            raise SystemExit(f"{item_id}: expected 3 fixed passages, found {len(candidates)}")
        skill = skills[skill_id]
        shown = [prompt_candidate(c, level)["verbatim_text_span"] for c in candidates]
        refs = [{"rank": i + 1, "chunk_id": c["chunk_id"], "doc_id": c["doc_id"], "pdf_page_no": c["pdf_page_no"],
                 "shown_text_sha256": sha(t)} for i, (c, t) in enumerate(zip(candidates, shown))]
        spec.append({
            "id": item_id, "requirement_id": "FR2, NFR2, FR3", "item_type": "skill_coverage_judgement",
            "category": category, "difficulty_or_risk": risk,
            "course_code": course, "skill_id": skill_id, "skill_name": skill["skill_name"], "level": level,
            "question": f"Do the three fixed {level} passages from {course} show that the course covers "
                        f"{skill_id} ({skill['skill_name']})?",
            "evidence": f"Fixed top-3 {level} passages from {run_ref}; identified in evidence_refs, text kept local.",
            "evidence_refs": refs,
            "input_reference": f"evaluation/local/week5_item_passages.json#{item_id}",
            "ground_truth": None, "ground_truth_supporting_ranks": [],
            "ground_truth_source": GROUND_TRUTH_SOURCE, "scoring_note": SCORING_NOTE, "metric": "correctness",
        })
        old = previous.get(item_id, {})
        if old.get("ground_truth") is not None and old.get("evidence_refs") == refs:
            spec[-1].update({k: old[k] for k in ("ground_truth", "ground_truth_supporting_ranks",
                                                 "ground_truth_labelled_on") if k in old})
        passages[item_id] = {"course_code": course, "level": level, "candidates": candidates,
                             "skill": {k: skill[k] for k in ("skill_id", "skill_name", "retrieval_query")}}
        sheet += [f"## {item_id}: {course} / {skill_id} {skill['skill_name']} / {level}", "",
                  f"Category: {category} ({risk})", "", f"Counts at {level}: {LEVEL_RULES[level]}.", "",
                  "Skill components (one is enough for Supported):", ""]
        sheet += [f"- {h}" for h in skill["atomic_hypotheses"]] + [""]
        for ref, text in zip(refs, shown):
            sheet += [f"**Passage {ref['rank']}:** `{ref['doc_id']}`, page {ref['pdf_page_no']}", "",
                      "> " + text.replace("\n", "\n> "), ""]

    EVAL.mkdir(exist_ok=True)
    LOCAL.mkdir(exist_ok=True)
    SPEC.write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    PASSAGES.write_text(json.dumps({"source": run_ref, "items": passages}, indent=2, ensure_ascii=False) + "\n",
                        encoding="utf-8")
    SHEET.write_text("\n".join(sheet), encoding="utf-8")
    if not LABELS.exists():
        with LABELS.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["id", "course_code", "skill_id", "level", "label", "supporting_ranks", "note"])
            w.writerows([i[0], i[1], i[2], i[3], "", "", ""] for i in ITEMS)
    print(f"Wrote {SPEC.relative_to(ROOT)}, {PASSAGES.relative_to(ROOT)}, {SHEET.relative_to(ROOT)}; "
          f"labels go in {LABELS.relative_to(ROOT)}")


def apply_labels() -> None:
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    with LABELS.open(encoding="utf-8-sig", newline="") as f:
        rows = {r["id"]: r for r in csv.DictReader(f)}
    errors = []
    for item in spec:
        row = rows.get(item["id"])
        if row is None or (row["course_code"], row["skill_id"], row["level"]) != \
                (item["course_code"], item["skill_id"], item["level"]):
            errors.append(f"{item['id']}: missing or mismatched row")
            continue
        label = row["label"].strip()
        ranks = [int(r) for r in row["supporting_ranks"].replace(",", ";").split(";") if r.strip()]
        if label not in LABEL_VALUES:
            errors.append(f"{item['id']}: label must be Supported or Not Found")
        elif label == "Supported" and (not ranks or any(r not in (1, 2, 3) for r in ranks)):
            errors.append(f"{item['id']}: Supported needs supporting_ranks from 1-3")
        elif label == "Not Found" and ranks:
            errors.append(f"{item['id']}: Not Found must have no supporting_ranks")
        item["ground_truth"], item["ground_truth_supporting_ranks"] = label, sorted(set(ranks))
        item["ground_truth_labelled_on"] = date.today().isoformat()
    if errors:
        raise SystemExit("Labels not applied:\n" + "\n".join(errors))
    SPEC.write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    counts = {v: sum(i["ground_truth"] == v for i in spec) for v in LABEL_VALUES}
    print(f"Applied {len(spec)} labels: {counts}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build")
    b.add_argument("--results", type=Path,
                   default=ROOT / "outputs/reference_run_2026-11-21_8faf0bc/skill_coverage_audit_results.json")
    sub.add_parser("apply-labels")
    args = parser.parse_args()
    build(args.results) if args.command == "build" else apply_labels()


if __name__ == "__main__":
    main()
