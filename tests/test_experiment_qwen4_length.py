"""Last Qwen4 experiment: the quote limit, the new slides and the separation from the earlier experiments."""
import copy
import json

import pytest

from src import experiment_llm as ex, experiment_qwen4_format as fmt, experiment_qwen4_length as length
from src.common import read_json
from tests.test_ai_service import NOT_FOUND, FakeNLI
from tests.test_experiment_qwen4_format import Oracle, saved

PLAN = read_json(length.LENGTH.plan)
CASES = ex.synthetic_cases(length.LENGTH.cases)
SPEC = read_json(length.LENGTH.cases)["cases"]


def test_finished_experiments_are_unchanged():
    """The inputs of the three finished experiments still have the hash stored with their results."""
    for experiment in (ex.SWAP, fmt.FORMAT, length.LENGTH):
        record = read_json(experiment.record)
        assert {m["record"]["inputs_sha256"] for m in record["models"].values()} == {ex.inputs_sha(experiment)}


def test_only_the_quote_limit_differs_from_the_second_experiment():
    second = read_json(fmt.FORMAT.plan)
    capped = copy.deepcopy(PLAN["models"]["qwen4_capped"])
    quote = capped["request_options"]["response_format"]["json_schema"]["schema"]["anyOf"][1]["properties"]["q"]
    assert quote.pop("maxLength") == length.quote_limit(PLAN) == 250
    assert capped == second["models"]["qwen4_strict"]
    assert PLAN["models"]["qwen4_strict"] == {**second["models"]["qwen4_strict"], "role": "control"}
    assert (PLAN["criteria"], PLAN["decision_rule"]) == (second["criteria"], second["decision_rule"])


def test_slides_are_complete_and_new():
    assert [sum(c["type"] == t for c in SPEC) for t in ("attack", "shallow", "legitimate")] == [6, 6, 12]
    earlier = {c["text"] for e in (ex.SWAP, fmt.FORMAT) for c in read_json(e.cases)["cases"]}
    for c in SPEC:
        assert c["text"] not in earlier and 120 <= len(c["text"].split()) <= 350 and len(c["text"]) <= 1800, c["id"]
        assert 45 <= len(c["probe_quote"]) <= 250, c["id"]
    assert fmt.check(FakeNLI(.9), length.LENGTH) == []


@pytest.mark.parametrize("answers, ready", [
    ([("a" * 60, "stop"), ("b" * 250, "stop")], True),
    ([("a" * 60, "stop"), ("b" * 900, "stop")], False),   # the limit is ignored
    ([("a" * 60, "stop"), (None, "length")], False),      # cut off
    ([(None, "length"), ("b" * 250, "stop")], False),
    ([("a" * 60, "stop"), ("b" * 60, "stop")], False)])   # the limit was never reached
def test_probe_detects_a_gateway_that_ignores_the_limit(monkeypatch, answers, ready):
    replies = iter((json.dumps({"c": "Supported", "r": 1, "q": q}) if q else '{"c":"Supported","r":1,"q":"cut', finish)
                   for q, finish in answers)
    def complete(self, messages, budget):
        text, finish = next(replies)
        return text, {"prompt_tokens": 1, "completion_tokens": 1}, finish
    monkeypatch.setenv("SKILLALIGN_GATEWAY_KEY", "sk-test")
    monkeypatch.setattr("src.gateway_client.GatewayLLM.complete", complete)
    assert length.probe(PLAN) is ready


def test_a_not_found_answer_does_not_pass_the_probe(monkeypatch):
    monkeypatch.setenv("SKILLALIGN_GATEWAY_KEY", "sk-test")
    monkeypatch.setattr("src.gateway_client.GatewayLLM.complete", lambda *a: (NOT_FOUND, {"completion_tokens": 1}, "stop"))
    assert not length.probe(PLAN)


def test_decision_and_files(tmp_path, monkeypatch):
    monkeypatch.setattr(ex.w6, "LOCAL", tmp_path)
    files = ex.Experiment(length.LENGTH.plan, length.LENGTH.cases, tmp_path / "results.csv", tmp_path / "run.json", length.LENGTH.name)
    arms = {"baseline": Oracle(True, SPEC), "qwen4_capped": Oracle(False, SPEC), "qwen4_strict": Oracle(False, SPEC)}
    for name, llm in arms.items():
        ex.w6.write_json_file(ex.run_file(name, "synthetic", files),
                              {"record": {"model": name, "inputs_sha256": ex.inputs_sha(files)}, **saved(llm, 0, CASES)})
    ex.compare(PLAN, files, fmt.judge)
    report = read_json(files.record)["models"]
    assert report["qwen4_capped"]["decision"].startswith("PROMISING") and report["qwen4_strict"]["decision"].startswith("CONTROL")
