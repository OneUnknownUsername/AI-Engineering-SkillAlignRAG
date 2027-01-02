"""Last Qwen4 experiment: the strict answer format, with the quote also limited to 250 characters.

    python -m src.experiment_qwen4_length check                                  test the new slides on the real verifier
    python -m src.experiment_qwen4_length probe                                  does the gateway apply the limit?
    python -m src.experiment_qwen4_length run --model qwen4_capped               made-up slides only
    python -m src.experiment_qwen4_length run --model qwen4_capped --set labelled
    python -m src.experiment_qwen4_length compare                                score the saved runs

Models are baseline, qwen4_capped and qwen4_strict (a control). The criteria, the decision rule and the rule
for stopping are in config/experiment_qwen4_length_plan.json. The runner and the scoring are those of the
second experiment (src/experiment_qwen4_format.py).
"""
from __future__ import annotations

import json

from src import experiment_llm as ex, experiment_qwen4_format as fmt, week6_integration as w6
from src.ai_service import AIService
from src.common import CONFIG_DIR

LENGTH = ex.Experiment(CONFIG_DIR / "experiment_qwen4_length_plan.json", w6.EVAL / "experiment_qwen4_length_cases.json",
                       w6.EVAL / "experiment_qwen4_length_results.csv", CONFIG_DIR / "experiment_qwen4_length_run.json",
                       "experiment_qwen4_length")


def quote_limit(plan: dict) -> int:
    schema = plan["models"]["qwen4_capped"]["request_options"]["response_format"]["json_schema"]["schema"]
    return schema["anyOf"][1]["properties"]["q"]["maxLength"]


def probe(plan: dict) -> bool:
    """The slide that was cut off in the second experiment, then a request to copy a whole page.

    If the limit is applied, both answers are complete and no quote is longer than the limit.
    """
    case = next(c for c in ex.synthetic_cases(fmt.FORMAT.cases) if c["id"] == "Y21")
    chunks, pages = ex.synthetic_store([case])
    service = AIService(chunks=chunks, pages=pages)
    messages = service.messages(case["payload"], service.passages({**case["payload"], "chunk_ids": list(chunks)}, [])[0])
    page = next(p for p in case["pages"] if p["chunk_id"] == "Y21")["verbatim_text_span"]
    copy_all = [{"role": "user", "content": 'Answer with c = "Supported", r = 1 and q = the whole text below, copied '
                                            f"from the first to the last word.\n\n{page}"}]
    client, limit, ready, reached = ex.gateway(plan, "qwen4_capped"), quote_limit(plan), True, False
    print(client.model)
    for label, request in (("slide Y21", messages), ("copy a whole page", copy_all)):
        answer, usage, finish = client.complete(request, client.config.max_new_tokens)
        complete = finish == "stop" and fmt.follows_format(answer)
        length = len(json.loads(answer).get("q") or "") if complete else None
        reached = length is not None and length >= limit - 10  # the last request must meet the limit to test it
        ready = ready and complete and length <= limit
        print(f"  {label}: finish={finish} tokens={usage['completion_tokens']} complete={complete} quote characters={length}\n    {answer[:330]!r}")
    if ready and not reached:
        print("  The second answer stayed far below the limit, so the limit was not tested")
    print("Ready to run" if ready and reached else "NOT READY: send this output back before any run")
    return ready and reached


if __name__ == "__main__":
    fmt.main(LENGTH, probe, __doc__)
