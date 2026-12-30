"""Week 8 evaluation: case selection, label checks, scoring and readiness. No model or index is used."""
import csv
import socket

import pytest

from src import week8_evaluation as w8
from src.common import COURSES, LEVELS, load_skill_definitions, read_json

CASE = {"id": "N01", "course_code": "SAIA2143", "skill_id": "S01", "level": "Taught"}


def test_selection_follows_the_plan_and_matches_the_saved_cases():
    skills = load_skill_definitions()
    cells = w8.select_cells(skills, w8.used_cells(), "week8")
    assert len(set(cells)) == 18 and not {c[:3] for c in cells} & w8.used_cells()
    assert {(c, l) for c, _, l, _ in cells} == {(c, l) for c in COURSES for l in LEVELS.values()}
    expected = {s["skill_id"]: s["expected_primary_courses"] for s in skills}
    assert all((course in expected[skill]) == (category == "expected_primary") for course, skill, _, category in cells)
    assert [w8.cell(c) for c in read_json(w8.CASES)["cases"]] == [c[:3] for c in cells]


def test_public_case_file_holds_no_labels():
    assert not any("ground_truth" in key or "label" in key for c in read_json(w8.CASES)["cases"] for key in c)


def write_labels(path, label, ranks):
    with path.open("w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows([["id", "course_code", "skill_id", "level", "label", "supporting_ranks", "note"],
                                 [*CASE.values(), label, ranks, "x"]])


@pytest.mark.parametrize("label, ranks, valid", [("Supported", "1; 3", True), ("Not Found", "", True), ("Supported", "", False),
                                                 ("Not Found", "2", False), ("Supported", "4", False), ("", "", False)])
def test_labels_are_checked(tmp_path, monkeypatch, label, ranks, valid):
    monkeypatch.setattr(w8, "LABELS", tmp_path / "labels.csv")
    write_labels(w8.LABELS, label, ranks)
    if valid:
        labels, digest = w8.read_labels([CASE])
        assert labels["N01"]["ground_truth"] == label and len(digest) == 64
    else:
        with pytest.raises(SystemExit):
            w8.read_labels([CASE])


def judged(level, truth, answer):
    return {"level": level, "truth": truth, "answer": answer}


def test_f1_counts_every_other_answer_as_no_and_skips_undefined_levels():
    result = w8.f1_by_level([
        judged("CLO", "Supported", "Supported"), judged("CLO", "Not Found", "Supported"), judged("CLO", "Supported", "none"),
        judged("Taught", "Supported", "Supported"), judged("Assessed", "Not Found", "Not Found")])
    assert result["levels"]["CLO"]["f1"] == pytest.approx(.5) and result["levels"]["Taught"]["f1"] == 1
    assert result["levels"]["Assessed"]["f1"] is None and result["macro_f1"] == pytest.approx(.75)


def test_readiness_rule():
    criteria = {f"E{i}": (True, "") for i in range(1, 12)}
    assert w8.readiness(criteria) == "READY"
    assert w8.readiness({**criteria, "E10": (False, "")}) == "PROVISIONAL: E10 not met"
    assert w8.readiness({**criteria, "E8": (False, "")}).startswith("BLOCKED")


def test_network_guard_blocks_and_counts_outside_connections():
    attempts, original = [], socket.socket.connect
    with w8.no_network(attempts), socket.socket() as sock, pytest.raises(ConnectionRefusedError):
        sock.connect(("192.0.2.1", 80))
    assert attempts == ["AF_INET"] and socket.socket.connect is original


def test_quote_must_be_on_the_cited_page():
    response = {"result": {"citation": {"doc_id": "a.pdf", "pdf_page_no": 1, "verbatim_quote": "clean the data"}}}
    assert w8.quote_on_page(response, "SAIA2143", {"SAIA2143::a.pdf::1": "First, clean  the\ndata."}) == 1
    assert w8.quote_on_page(response, "SAIA2143", {"SAIA2143::a.pdf::1": "Other text"}) == 0
    assert w8.quote_on_page({"result": None}, "SAIA2143", {}) == ""


def test_the_evaluated_files_are_the_topic7_version():
    assert w8.changed_files() == []


def test_public_rows_do_not_show_the_answer_for_privately_labelled_cells():
    row = {"test_id": "N01", "classification": "Supported", "cited_rank": 1, "reason": "citation_verified", "warnings": "",
           "output_tokens": 30, "quote_on_cited_page": 1, "service_latency_seconds": 1.2345, "task_score": 1}
    for phase in ("new_cases", "coverage"):
        public = w8.public_rows([{**row, "phase": phase}])[0]
        assert not {"classification", "cited_rank", "reason", "output_tokens", "quote_on_cited_page"} & set(public)
        assert public["latency_ms"] == 1234 and public["task_score"] == 1
    assert w8.public_rows([{**row, "phase": "items_v2"}])[0]["classification"] == "Supported"
