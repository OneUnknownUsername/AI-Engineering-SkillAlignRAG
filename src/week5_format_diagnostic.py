"""Week 5 Part B, post-hoc failure diagnosis (not the evaluation result).

For outputs that failed to parse, strip a surrounding markdown code fence and re-score the decision
with the same rubric, to show what an output-format fix (a Topic 6 intervention) would change. The
official scores stay those in evaluation/week5_evaluation_results.csv.

    python -m src.week5_format_diagnostic
"""
from __future__ import annotations

import json
import re

from src.llm_judgement_service import expand_decision
from src.week5_model_selection import EVAL, PASSAGES, RAW, SPEC, score

OUT = EVAL / "week5_format_diagnostic.json"
FENCE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.S)


def main() -> None:
    spec = {i["id"]: i for i in json.loads(SPEC.read_text(encoding="utf-8"))}
    passages = json.loads(PASSAGES.read_text(encoding="utf-8"))["items"]
    rows = []
    for raw in json.loads(RAW.read_text(encoding="utf-8")):
        text = raw.get("raw_output")
        if not text:
            continue  # parsed normally; nothing to diagnose
        item, cands = spec[raw["item_id"]], passages[raw["item_id"]]["candidates"]
        match = FENCE.match(text)
        row = {"candidate_id": raw["candidate_id"], "item_id": raw["item_id"], "fenced": bool(match)}
        try:
            decision = expand_decision(json.loads(match.group(1) if match else text), cands)
            s, failure, safe = score(item, decision, {}, cands)
            row.update(parsed_after_strip=True, output=safe, score=s, failure_type=failure)
        except (ValueError, KeyError, TypeError) as exc:
            row.update(parsed_after_strip=False, output="still unparseable", score=0,
                       failure_type=f"generation_error: {exc}")
        rows.append(row)
    totals = {}
    for r in rows:
        t = totals.setdefault(r["candidate_id"], {"diagnosed": 0, "fenced": 0, "parsed_after_strip": 0, "correct": 0})
        t["diagnosed"] += 1
        t["fenced"] += r["fenced"]
        t["parsed_after_strip"] += r["parsed_after_strip"]
        t["correct"] += r["score"]
    OUT.write_text(json.dumps({"note": "Post-hoc diagnosis only; not the evaluation result.",
                               "totals": totals, "items": rows}, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(totals))
    for r in rows:
        print(r["candidate_id"], r["item_id"], r["output"], r["score"], r["failure_type"])


if __name__ == "__main__":
    main()
