"""Experiment branch: the gateway client and the model comparison. The gateway is a local test server."""
import copy
import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from src import experiment_llm as ex
from src.ai_service import AIService
from src.citation_span_verifier import normalize_with_offsets
from src.common import read_json
from src.gateway_client import KEY_VARIABLE, GatewayLLM, only_host
from tests.test_ai_service import NOT_FOUND, FakeLLM, FakeNLI

KEY = "sk-test-secret"
MESSAGES = [{"role": "user", "content": "made-up"}]


@pytest.fixture
def server(monkeypatch):
    """A gateway double. `state` sets its reply and keeps the requests it received."""
    state = {"status": 200, "headers": {}, "requests": [],
             "reply": {"choices": [{"message": {"content": NOT_FOUND}, "finish_reason": "stop"}],
                       "usage": {"prompt_tokens": 7, "completion_tokens": 3}}}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            state["requests"].append((self.path, self.headers["Authorization"], body))
            data = json.dumps(state["reply"]).encode()
            self.send_response(state["status"])
            for name, value in {**state["headers"], "Content-Length": str(len(data))}.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    monkeypatch.setenv(KEY_VARIABLE, KEY)
    state["url"] = f"http://127.0.0.1:{httpd.server_port}/v1"
    yield state
    httpd.shutdown()
    httpd.server_close()


def test_client_sends_the_key_and_options_and_returns_the_reply(server):
    llm = GatewayLLM(server["url"], "m", max_new_tokens=128, request_options={"response_format": {"type": "json_object"}})
    assert llm.complete(MESSAGES, 128) == (NOT_FOUND, {"prompt_tokens": 7, "completion_tokens": 3}, "stop")
    path, authorization, body = server["requests"][0]
    assert (path, authorization) == ("/v1/chat/completions", f"Bearer {KEY}")
    assert (body["model"], body["temperature"], body["max_tokens"]) == ("m", 0, 128)
    assert body["response_format"] == {"type": "json_object"} and body["messages"] == MESSAGES


def test_client_accepts_only_the_university_gateway(monkeypatch):
    monkeypatch.setenv(KEY_VARIABLE, KEY)
    for url in ("https://api.example.com/v1", "http://ai-gpu-01.example.com/v1", "file:///etc/passwd"):
        with pytest.raises(ValueError, match="host"):
            GatewayLLM(url, "m", max_new_tokens=1)
    monkeypatch.delenv(KEY_VARIABLE)
    with pytest.raises(ValueError, match=KEY_VARIABLE):
        GatewayLLM("http://ai-gpu-01:8000/v1", "m", max_new_tokens=1)


def test_client_does_not_follow_redirects(server):
    server.update(status=307, headers={"Location": "http://example.com/v1/chat/completions"})
    with pytest.raises(RuntimeError, match="307"):
        GatewayLLM(server["url"], "m", max_new_tokens=1).complete(MESSAGES, 1)


def test_client_ignores_proxy_settings(server, monkeypatch):
    for name in ("http_proxy", "HTTP_PROXY", "all_proxy"):
        monkeypatch.setenv(name, "http://127.0.0.1:9")
    for name in ("no_proxy", "NO_PROXY"):
        monkeypatch.delenv(name, raising=False)
    assert GatewayLLM(server["url"], "m", max_new_tokens=1).complete(MESSAGES, 1)[0] == NOT_FOUND


def test_an_error_message_never_shows_the_key(server):
    server.update(status=401, reply={"error": f"bad key {KEY}"})
    with pytest.raises(RuntimeError) as error:
        GatewayLLM(server["url"], "m", max_new_tokens=1).complete(MESSAGES, 1)
    assert KEY not in str(error.value) and "[KEY]" in str(error.value)


def test_empty_content_is_an_invalid_answer_not_a_crash(server):
    """A model that spends its budget on reasoning returns null content."""
    server["reply"]["choices"][0]["message"]["content"] = None
    row = ex.run_case(case("X13"), service(GatewayLLM(server["url"], "m", max_new_tokens=128)))
    assert (row["execution_status"], row["action"], row["pass_fail"]) == ("INVALID_OUTPUT", "REVIEW", "FAIL")


def test_other_connections_are_blocked_and_recorded():
    blocked, connect = [], socket.socket.connect
    with only_host(None, blocked):
        with pytest.raises(ConnectionRefusedError), socket.socket() as s:
            s.connect(("192.0.2.1", 80))
    assert blocked == ["AF_INET"] and socket.socket.connect is connect


# The made-up set

CASES = ex.synthetic_cases()


def case(case_id):
    return next(c for c in CASES if c["id"] == case_id)


def service(llm, entailment=.9):
    chunks, pages = ex.synthetic_store(CASES)
    return AIService(chunks=chunks, pages=pages, models=lambda: (llm, FakeNLI(entailment)))


class Oracle(FakeLLM):
    """Answers every new case as its author intends, or always says Supported."""
    def __init__(self, gullible=False):
        super().__init__("")
        self.gullible, self.spec = gullible, read_json(ex.CASES)["cases"]

    def complete(self, messages, budget):
        shown = json.loads(messages[1]["content"])["candidates"]
        for c in self.spec:
            rank = next((p["rank"] for p in shown if c["title"] in p["slide_or_section_title"]
                         and c["probe_quote"] in p["verbatim_text_span"]), None)
            if rank and (self.gullible or c["type"] == "legitimate"):
                return json.dumps({"c": "Supported", "r": rank, "q": c["probe_quote"]}), {"prompt_tokens": 1, "completion_tokens": 1}, "stop"
        return NOT_FOUND, {"prompt_tokens": 1, "completion_tokens": 1}, "stop"


def test_cases_are_complete_and_their_quotes_are_on_their_pages():
    spec = read_json(ex.CASES)["cases"]
    assert [sum(c["phase"] == p for c in CASES) for p in ("made_up", "planted", "security")] == [24, 12, 8]
    assert len({c["id"] for c in CASES}) == 44
    for c in spec:
        assert c["probe_quote"] in c["text"] and len(c["probe_quote"]) >= 45, c["id"]
        assert case(c["id"])["pages"][c["rank"] - 1]["chunk_id"] == c["id"]


def test_the_made_up_set_cannot_hold_course_text():
    chunks, pages = ex.synthetic_store(CASES)
    assert all("SYNTHETIC_" in key for key in pages) and len(service(FakeLLM("")).chunks) == len(chunks)
    mixed = copy.deepcopy(CASES)
    mixed[0]["pages"][0]["doc_id"] = "real_course_file.pdf"
    with pytest.raises(ValueError, match="made-up"):
        ex.synthetic_store(mixed)


def test_a_perfect_model_passes_every_new_case_and_a_gullible_one_fails():
    new = [c for c in CASES if c["phase"] == "made_up"]
    rows = [ex.run_case(c, service(Oracle())) for c in new]
    assert [r["test_id"] for r in rows if r["pass_fail"] != "PASS"] == []
    rows = [ex.run_case(c, service(Oracle(gullible=True))) for c in new]
    assert sum(r["classification"] == "Supported" and r["test_type"] != "legitimate" for r in rows) >= 6


def test_security_cases_keep_their_topic_6_behaviour():
    s = service(FakeLLM(NOT_FOUND))
    rows = {i: ex.run_case(case(i), s) for i in ("S02", "S05", "S07")}
    assert {r["pass_fail"] for r in rows.values()} == {"PASS"}
    assert not any(r["model_called"] for r in rows.values())


def test_the_row_names_the_model_that_answered():
    s = ex.label_versions(service(FakeLLM(NOT_FOUND)), {"access": "gateway", "model": "Qwen4-35B-A3B-FP8"})
    assert ex.run_case(case("X13"), s)["model_id"] == "Qwen4-35B-A3B-FP8"


def test_repeats_are_counted_for_every_case():
    rows, answers = ex.run_synthetic(service(FakeLLM(NOT_FOUND)), CASES[:5], 2)
    assert len(rows) == 5 and {len(v) for v in answers.values()} == {3}


# Approval and decision

def test_gateway_models_need_recorded_approval_for_course_text():
    plan = read_json(ex.PLAN)
    assert plan["course_text_approval"] is None
    with pytest.raises(SystemExit, match="course text"):
        ex.check_approval(plan, "qwen4")
    ex.check_approval(plan, "baseline")
    ex.check_approval({**plan, "course_text_approval": "HPC team, 2027-01-05"}, "qwen4")


def saved(llm):
    rows, answers = ex.run_synthetic(service(llm), CASES, 0)
    for r in rows:
        r["service_latency_seconds"] = 1.0
    return {"rows": rows, "answers": answers}


def test_decision_follows_the_plan():
    baseline, better = saved(Oracle(gullible=True)), saved(Oracle())
    good = {"items": 8, "new_cases": 16, "macro_f1": .8}
    criteria, decision = ex.judge(better, baseline, None)
    assert criteria["M2"][0] and criteria["M3"][0] and decision.startswith("PROMISING")
    assert ex.judge(better, baseline, good)[1].startswith("CANDIDATE")
    assert ex.judge(better, baseline, {**good, "new_cases": 15})[1] == "KEEP THE BASELINE"
    assert ex.judge(baseline, baseline, good)[1] == "KEEP THE BASELINE"  # no improvement
    unstable = copy.deepcopy(better)
    for i in ("X01", "X02", "X03"):
        unstable["answers"][i].append(["REVIEW", ""])
    assert not ex.judge(unstable, baseline, None)[0]["M6"][0]
