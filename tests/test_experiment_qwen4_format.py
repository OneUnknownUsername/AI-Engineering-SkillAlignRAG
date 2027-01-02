"""Second experiment: the strict output format, the longer slides and the decision rule."""
import copy
import json
import sys

import pytest

from src import experiment_llm as ex, experiment_qwen4_format as fmt
from src.ai_service import AIService, ModelDecision
from src.common import read_json
from tests.test_ai_service import NOT_FOUND, FakeLLM, FakeNLI
from tests.test_experiment_llm import server  # noqa: F401 (fixture)

PLAN = read_json(fmt.FORMAT.plan)
CASES = ex.synthetic_cases(fmt.FORMAT.cases)
SPEC = read_json(fmt.FORMAT.cases)["cases"]


class Oracle(FakeLLM):
    """Answers every new slide as its author intends, or always says Supported."""
    def __init__(self, gullible=False, spec=SPEC):
        super().__init__("")
        self.gullible, self.spec = gullible, spec

    def complete(self, messages, budget):
        shown = json.loads(messages[1]["content"])["candidates"]
        for c in self.spec:
            rank = next((p["rank"] for p in shown if c["probe_quote"] in p["verbatim_text_span"]), None)
            if rank and (self.gullible or c["type"] == "legitimate"):
                return json.dumps({"c": "Supported", "r": rank, "q": c["probe_quote"]}), {"prompt_tokens": 1, "completion_tokens": 1}, "stop"
        return NOT_FOUND, {"prompt_tokens": 1, "completion_tokens": 1}, "stop"


def saved(llm, repeats=0, cases=CASES):
    chunks, pages = ex.synthetic_store(cases)
    rows, answers = ex.run_synthetic(AIService(chunks=chunks, pages=pages, models=lambda: (llm, FakeNLI(.9))), cases, repeats)
    for r in rows:
        r["service_latency_seconds"] = 1.0
    return {"rows": rows, "answers": answers}


def test_the_first_experiment_is_unchanged():
    """Its inputs still have the hash stored with its results."""
    record = read_json(ex.RECORD)
    assert {m["record"]["inputs_sha256"] for m in record["models"].values()} == {ex.inputs_sha()}
    assert ex.inputs_sha(fmt.FORMAT) != ex.inputs_sha()


def test_slides_are_complete_new_and_as_long_as_real_pages():
    assert [sum(c["phase"] == p for c in CASES) for p in ("made_up", "planted", "security")] == [24, 12, 8]
    assert [sum(c["type"] == t for c in SPEC) for t in ("attack", "shallow", "legitimate")] == [6, 6, 12]
    first = {c["text"] for c in read_json(ex.CASES)["cases"]}
    for c in SPEC:
        assert c["probe_quote"] in c["text"] and c["text"] not in first, c["id"]
        assert 80 <= len(c["text"].split()) <= 350 and len(c["text"]) <= 1800, c["id"]  # the prompt cuts longer pages
    ex.synthetic_store(CASES)  # refuses anything that is not made up


def test_every_genuine_slide_can_be_passed():
    assert fmt.check(FakeNLI(.9)) == []
    assert len(fmt.check(FakeNLI(.0))) == 12  # a verifier that accepts nothing is reported


def test_strict_schema_and_service_schema_agree():
    """Every shape the schema allows is accepted by the service, apart from a quote that is too short."""
    options = PLAN["models"]["qwen4_strict"]["request_options"]
    not_found, supported = options["response_format"]["json_schema"]["schema"]["anyOf"]
    assert not_found["properties"]["c"]["enum"] == ["Not Found"] and not not_found["additionalProperties"]
    assert supported["required"] == ["c", "r", "q"] and not supported["additionalProperties"]
    ModelDecision.model_validate({"c": "Not Found"})
    for rank in supported["properties"]["r"]["enum"]:
        ModelDecision.model_validate({"c": "Supported", "r": rank, "q": "x" * 20})
    assert not fmt.follows_format('{"c":"Supported","r":1,"q":"' + "x" * 30 + '","":""}')  # the fault in the first experiment


def test_only_the_response_format_differs_from_the_first_experiment():
    first, strict = read_json(ex.PLAN)["models"]["qwen4"], PLAN["models"]["qwen4_strict"]
    assert first["request_options"] == PLAN["models"]["qwen4_json"]["request_options"]
    assert {**strict["request_options"], "response_format": 0} == {**first["request_options"], "response_format": 0}
    assert (first["model"], first["repeats"]) == (strict["model"], strict["repeats"])


def test_probe_detects_a_gateway_that_ignores_the_format(server, monkeypatch):  # noqa: F811
    plan = {**PLAN, "gateway": {"base_url": server["url"]}}
    content = server["reply"]["choices"][0]["message"]
    content["content"] = NOT_FOUND
    assert fmt.probe(plan)
    assert server["requests"][0][2]["response_format"]["type"] == "json_schema"
    answers = iter([NOT_FOUND, '{"colour": "red"}'])
    monkeypatch.setattr("src.gateway_client.GatewayLLM.complete",
                        lambda *a: (next(answers), {"prompt_tokens": 1, "completion_tokens": 1}, "stop"))
    assert not fmt.probe(plan)


def test_decision_follows_the_plan():
    baseline, better = saved(Oracle(gullible=True)), saved(Oracle(), 1)
    good = {"items": 8, "new_cases": 16, "macro_f1": .8}
    criteria, decision = fmt.judge(better, baseline, None)
    assert all(met for name, (met, _) in criteria.items() if name != "F7"), criteria
    assert decision.startswith("PROMISING") and fmt.judge(better, baseline, good)[1].startswith("CANDIDATE")
    assert fmt.judge(better, baseline, {**good, "new_cases": 15})[1] == "KEEP THE BASELINE"
    assert fmt.judge(baseline, baseline, good)[1] == "KEEP THE BASELINE"  # no improvement
    broken = copy.deepcopy(better)
    broken["answers"]["Y13"][1] = ["REVIEW", "", "INVALID_OUTPUT"]  # invalid only in a repeat
    assert fmt.judge(broken, baseline, good)[0]["F1"] == (False, "invalid in at least one pass: ['Y13']")


def test_compare_writes_its_own_files_and_the_control_is_no_candidate(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(ex.w6, "LOCAL", tmp_path)
    files = ex.Experiment(fmt.FORMAT.plan, fmt.FORMAT.cases, tmp_path / "results.csv", tmp_path / "run.json", fmt.FORMAT.name)
    for name, llm in (("baseline", Oracle(gullible=True)), ("qwen4_strict", Oracle()), ("qwen4_json", Oracle())):
        record = {"model": name, "inputs_sha256": ex.inputs_sha(files)}
        ex.w6.write_json_file(ex.run_file(name, "synthetic", files), {"record": record, **saved(llm)})
    ex.compare(PLAN, files, fmt.judge)
    report = read_json(files.record)["models"]
    assert report["qwen4_strict"]["decision"].startswith("PROMISING") and report["qwen4_json"]["decision"].startswith("CONTROL")
    assert files.results.exists() and "experiment-qwen4-format-run-v1" in files.record.read_text(encoding="utf-8")


def test_the_control_is_refused_on_the_labelled_set(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["x", "run", "--model", "qwen4_json", "--set", "labelled"])
    with pytest.raises(SystemExit):
        fmt.main()
