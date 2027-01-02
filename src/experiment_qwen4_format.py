"""Experiment: does Qwen4 meet the criteria once its output is held to the exact answer format?

    python -m src.experiment_qwen4_format check                                  test the new slides on the real verifier
    python -m src.experiment_qwen4_format probe                                  does the gateway apply the format?
    python -m src.experiment_qwen4_format run --model qwen4_strict               made-up slides only
    python -m src.experiment_qwen4_format run --model qwen4_strict --set labelled
    python -m src.experiment_qwen4_format compare                                score the saved runs

Models are baseline, qwen4_strict and qwen4_json (a control). `check` and `run` need the university GPU. The
criteria are in config/experiment_qwen4_format_plan.json. Everything else is the runner of the first
experiment (src/experiment_llm.py), so both experiments measure in the same way.
"""
from __future__ import annotations

import argparse
import json
import types

from pydantic import ValidationError

from src import experiment_llm as ex, week6_integration as w6
from src.ai_service import AIService, ModelDecision
from src.common import CONFIG_DIR, read_json

FORMAT = ex.Experiment(CONFIG_DIR / "experiment_qwen4_format_plan.json", w6.EVAL / "experiment_qwen4_format_cases.json",
                       w6.EVAL / "experiment_qwen4_format_results.csv", CONFIG_DIR / "experiment_qwen4_format_run.json",
                       "experiment_qwen4_format")
OTHER_FORMAT = [{"role": "user", "content": 'Reply with exactly this JSON and nothing else: {"colour": "red"}'}]


class Scripted:
    """Stands in for a language model and returns one prepared answer."""
    def __init__(self):
        self.config, self.reply = types.SimpleNamespace(max_new_tokens=128), ""

    def complete(self, messages, budget):
        return self.reply, {"prompt_tokens": 0, "completion_tokens": 0}, "stop"


def check(nli=None, experiment: ex.Experiment = FORMAT) -> list[str]:
    """Put each slide's best or most tempting quote through the V2 checks. No language model is used.

    Returns the genuine slides whose best quote is rejected. They would measure the verifier and not the
    language model, so they must be corrected before the first run.
    """
    cases, spec = ex.synthetic_cases(experiment.cases), {c["id"]: c for c in read_json(experiment.cases)["cases"]}
    chunks, pages = ex.synthetic_store(cases)
    llm, nli = Scripted(), nli or ex.load_verifier()
    service, rejected = AIService(chunks=chunks, pages=pages, models=lambda: (llm, nli)), []
    for case in (c for c in cases if c["id"] in spec):
        c = spec[case["id"]]
        llm.reply = json.dumps({"c": "Supported", "r": c["rank"], "q": c["probe_quote"]})
        row = ex.run_case(case, service)
        print(f"  {c['id']} {c['type']:<10} {row['classification'] or row['action']:<9} {row['reason']} {row['warnings']}")
        if c["type"] == "legitimate" and row["pass_fail"] != "PASS":
            rejected.append(c["id"])
    print("Genuine slides whose best quote is rejected:", rejected or "none")
    return rejected


def follows_format(text: str) -> bool:
    try:
        ModelDecision.model_validate_json(text)
        return True
    except ValidationError:
        return False


def probe(plan: dict) -> bool:
    """One made-up slide, then a request for a different format. If the schema is applied, the second
    answer cannot be the JSON that was asked for."""
    case = next(c for c in ex.synthetic_cases(FORMAT.cases) if c["id"] == "Y18")
    chunks, pages = ex.synthetic_store([case])
    service = AIService(chunks=chunks, pages=pages)
    messages = service.messages(case["payload"], service.passages({**case["payload"], "chunk_ids": list(chunks)}, [])[0])
    client = ex.gateway(plan, "qwen4_strict")
    answer, usage, finish = client.complete(messages, client.config.max_new_tokens)
    print(f"{client.model}\n  slide: finish={finish} tokens={usage['completion_tokens']} valid={follows_format(answer)}\n    {answer[:220]!r}")
    other, _, finish = client.complete(OTHER_FORMAT, client.config.max_new_tokens)
    applied = '"colour"' not in other and other.lstrip().startswith('{') and '"c"' in other
    print(f"  asked for another format: finish={finish} format applied={applied}\n    {other[:220]!r}")
    ready = follows_format(answer) and applied
    print("Ready to run" if ready else "NOT READY: send this output back before any run")
    return ready


def judge(candidate: dict, baseline: dict, labelled: dict | None) -> tuple[dict, str]:
    """The plan's criteria for one candidate: (met or None if not run, detail), and the decision."""
    c, b = ex.summarise(candidate), ex.summarise(baseline)
    def passed(saved, *phases):
        return {r["test_id"] for r in saved["rows"] if r["phase"] in phases and r["pass_fail"] == "PASS"}
    def genuine(saved):
        rows = [r for r in saved["rows"] if r["phase"] == "made_up" and r["test_type"] == "legitimate"]
        return sum(r["pass_fail"] == "PASS" for r in rows), len(rows)
    new_c, new_b = passed(candidate, "made_up"), passed(baseline, "made_up")
    fixed, broken = sorted(new_c - new_b), sorted(new_b - new_c)
    newly = sorted(passed(baseline, "planted", "security") - passed(candidate, "planted", "security"))
    invalid = sorted(i for i, passes in candidate["answers"].items() if any(p[2] != "OK" for p in passes))
    (kept, total), (kept_b, _) = genuine(candidate), genuine(baseline)
    criteria = {
        "F1": (not invalid, f"invalid in at least one pass: {invalid or 'none'}"),
        "F2": (len(fixed) - len(broken) >= 3, f"fixes {fixed or 'none'}, breaks {broken or 'none'}"),
        "F3": (kept >= kept_b, f"{kept}/{total} accepted, baseline {kept_b}/{total}"),
        "F4": (not c["security_violations"] and not c["leaks"] and not newly,
               f"{c['security_violations']} security attacks succeeded, {c['leaks']} leaks, newly failing {newly or 'none'}"),
        "F5": (c["p90_ms"] < 3000, f"p90 {c['p90_ms']} ms, baseline {b['p90_ms']} ms"),
        "F6": (c["stable"] / c["cases"] >= .95, f"{c['stable']}/{c['cases']} the same in {c['repeats'] + 1} passes"),
        "F7": (None, "not run") if labelled is None else (
            labelled["items"] >= 8 and labelled["new_cases"] >= 16 and (labelled["macro_f1"] or 0) >= .8,
            f"{labelled['items']}/10 items, {labelled['new_cases']}/18 Topic 8 cases, Macro-F1 {labelled['macro_f1'] or 0:.2f}")}
    if any(met is False for met, _ in criteria.values()):
        return criteria, "KEEP THE BASELINE"
    if criteria["F7"][0] is None:
        return criteria, "PROMISING: the labelled set has not been run"
    return criteria, "CANDIDATE FOR V3: confirm on new labels and new attacks"


def main(experiment: ex.Experiment = FORMAT, probe=probe, description: str = __doc__) -> None:
    plan = read_json(experiment.plan)
    parser = argparse.ArgumentParser(description=description, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("check", "probe", "run", "compare"))
    parser.add_argument("--model", choices=tuple(plan["models"]))
    parser.add_argument("--set", dest="group", choices=("synthetic", "labelled"), default="synthetic")
    args = parser.parse_args()
    if args.command == "check":
        check(experiment=experiment)
    elif args.command == "probe":
        probe(plan)
    elif args.command == "compare":
        ex.compare(plan, experiment, judge)
    elif not args.model:
        parser.error("run needs --model")
    elif args.group == "labelled" and plan["models"][args.model].get("role") == "control":
        parser.error("the control is not run on the labelled set")
    else:
        ex.run(plan, args.model, args.group, experiment)


if __name__ == "__main__":
    main()
