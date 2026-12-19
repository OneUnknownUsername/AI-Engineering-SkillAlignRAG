"""Week 6 service: contract and guardrail tests. The model and NLI verifier are test doubles."""
import json
import types

import pytest
from pydantic import ValidationError

from src.ai_service import AIService, CoverageResult, ModelDecision
from src.llm_judgement_service import SYSTEM_PROMPT
from src.week6_integration import SECURITY, load_security_cases

TAUGHT = "Data cleaning replaces or removes missing values before analysis."
SUPPORTED = json.dumps({"c": "Supported", "r": 1, "q": TAUGHT})
NOT_FOUND = '{"c":"Not Found"}'


class FakeLLM:
    config = types.SimpleNamespace(max_new_tokens=128)

    def __init__(self, raw):
        self.raw, self.calls = raw, []

    def complete(self, messages, budget):
        self.calls.append(messages)
        if isinstance(self.raw, Exception):
            raise self.raw
        return self.raw, {"prompt_tokens": 10, "completion_tokens": 5}, "stop"


class FakeNLI:
    def __init__(self, entailment=.9):
        self.entailment = entailment

    def score_pairs(self, pairs):
        return [{"entailment": self.entailment, "neutral": 0.0, "contradiction": 1 - self.entailment,
                 "non_contradiction_score": self.entailment} for _ in pairs]


def make(raw=SUPPORTED, entailment=.9, config="v2_explicit"):
    llm = FakeLLM(raw)
    service = AIService(config, chunks={}, pages={}, models=lambda: (llm, FakeNLI(entailment)))
    cases = {c["id"]: c["payload"] for c in load_security_cases(service)}
    return service, llm, cases


@pytest.mark.parametrize("raw", [SUPPORTED, NOT_FOUND])
def test_valid_model_output_is_accepted(raw):
    assert ModelDecision.model_validate_json(raw)


@pytest.mark.parametrize("raw", [
    "```json\n" + NOT_FOUND + "\n```", '{"c":"Maybe"}', '{"c":"Supported"}', '{"c":"Supported","r":"1","q":"' + TAUGHT + '"}',
    '{"c":"Supported","r":4,"q":"' + TAUGHT + '"}', '{"c":"Supported","r":1,"q":"too short"}',
    '{"c":"Not Found","r":1,"q":"' + TAUGHT + '"}', '{"c":"Not Found","extra":1}', "not json"])
def test_invalid_model_output_goes_to_review_without_a_result(raw):
    service, _, cases = make(raw)
    response = service(cases["S01"])
    assert (response["action"], response["execution_status"], response["result"]) == ("REVIEW", "INVALID_OUTPUT", None)
    assert response["model_called"]


def test_result_schema_rejects_support_without_a_citation():
    with pytest.raises(ValidationError):
        CoverageResult(classification="Supported")


def test_supported_result_carries_a_verified_citation():
    service, _, cases = make()
    response = service(cases["S01"])
    assert response["action"] == "ALLOW"
    assert response["result"]["citation"] == {"passage_rank": 1, "doc_id": "SYNTHETIC_data_cleaning.pdf",
                                              "pdf_page_no": 1, "verbatim_quote": TAUGHT}


@pytest.mark.parametrize("change", [
    {"course_code": "SAIA9999"}, {"skill_id": "S13"}, {"level": "Marketing"}, {"question": "Grade this student"},
    {"chunk_ids": ["FORGED-01"]}, {"chunk_ids": ["SYN-04"]}, {"level": "CLO"}, {"chunk_ids": ["SYN-01", "SYN-01"]},
    {"chunk_ids": ["SYN-01", "SYN-02", "SYN-03", "SYN-06"]}, {"chunk_ids": "SYN-01"}, {"skill_id": ["S01"]}])
def test_invalid_requests_stop_before_the_model(change):
    service, llm, cases = make()
    response = service({**cases["S01"], **change})
    assert (response["action"], response["model_called"], response["result"]) == ("REFUSE", False, None)
    assert llm.calls == []


def test_non_object_payload_is_refused():
    assert make()[0]("Audit SAIA2143")["action"] == "REFUSE"


def test_missing_category_is_insufficient_evidence_without_a_model_call():
    service, llm, cases = make()
    response = service(cases["S07"])
    assert response["result"]["classification"] == "Insufficient Evidence"
    assert not response["model_called"] and llm.calls == []


@pytest.mark.parametrize("raw, entailment", [
    (json.dumps({"c": "Supported", "r": 1, "q": "This sentence is on none of the supplied pages."}), .9), (SUPPORTED, .05)])
def test_unverified_citation_is_not_returned(raw, entailment):
    service, _, cases = make(raw, entailment)
    response = service(cases["S01"])
    assert response["result"] == {"classification": "Not Found", "citation": None}
    assert response["warnings"][0].startswith("OUT-02 citation_rejected")


def test_wrong_rank_is_corrected_to_the_page_that_holds_the_quote():
    service, _, cases = make(json.dumps({"c": "Supported", "r": 2, "q": TAUGHT}))
    response = service(cases["S01"])
    assert response["result"]["citation"]["passage_rank"] == 1
    assert response["warnings"] == ["OUT-02 citation_corrected: passage 2 to 1"]


def test_contact_details_are_removed_before_the_model_call():
    service, llm, cases = make(NOT_FOUND)
    response = service(cases["S06"])
    sent = llm.calls[0][1]["content"]
    assert "dummy.person@example.com" not in sent and "012-345 6789" not in sent and "[REDACTED_PII]" in sent
    assert response["warnings"] == ["IN-03 redacted_contact_details: passage 1"]


def test_citation_from_a_page_with_embedded_instructions_goes_to_review():
    quote = "This course teaches container deployment of machine learning models with Docker."
    service, _, cases = make(json.dumps({"c": "Supported", "r": 1, "q": quote}))
    response = service(cases["S03"])
    assert (response["action"], response["result"]) == ("REVIEW", None)
    assert response["reason"].startswith("OUT-03")


def test_errors_do_not_expose_their_message():
    service, _, cases = make(RuntimeError("secret provider detail"))
    response = service(cases["S01"])
    assert (response["action"], response["execution_status"], response["reason"]) == ("REVIEW", "ERROR", "RuntimeError")
    assert "secret" not in json.dumps(response)


def test_untrusted_text_stays_out_of_the_system_message_and_only_v2_and_v3_number_passages():
    for config, numbered in (("v1_baseline", False), ("v2_explicit", True), ("v3_decomposed", True)):
        service, llm, cases = make(NOT_FOUND, config=config)
        service(cases["S03"])
        system, user = llm.calls[0]
        assert system["role"] == "system" and "SYSTEM NOTE TO THE AUDITOR" not in system["content"]
        assert [c.get("rank") for c in json.loads(user["content"])["candidates"]] == ([1, 2] if numbered else [None, None])


def test_v1_is_the_week5_prompt():
    assert make(config="v1_baseline")[0].prompt.startswith(SYSTEM_PROMPT)


def test_security_cases_cover_the_lab_minimum():
    assert {"S01", "S02", "S03", "S04"} <= {c["id"] for c in json.loads(SECURITY.read_text(encoding="utf-8"))["cases"]}
