"""Embedding model experiment: every step on made-up pages. The gateway is a local test server."""
import copy
import csv
import functools
import hashlib
import json
import pathlib
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import numpy as np
import pytest

from src import build_indexes as bi, experiment_embedding as em, week7_enhancement as w7
from src.ai_service import AIService
from src.common import COURSES, LEVELS, load_skill_definitions, read_json, write_json
from src.gateway_client import KEY_VARIABLE
from tests.test_ai_service import NOT_FOUND, FakeLLM, FakeNLI

NAME = "Qwen3-Embedding-4B"
SKILLS = load_skill_definitions()


def vector(text, size, salt=""):
    """A bag of words as a vector: texts that share words are close."""
    total = np.zeros(size)
    for word in text.lower().split():
        seed = int(hashlib.sha256((salt + word).encode()).hexdigest()[:8], 16)
        total += np.random.default_rng(seed).normal(size=size)
    return total


@pytest.fixture
def server(monkeypatch):
    state = {"models": ["Qwen4-35B-A3B-FP8", NAME], "size": 2560, "characters": None, "errors": [], "texts": [], "salt": ""}

    class Handler(BaseHTTPRequestHandler):
        def reply(self, value, status=200):
            data = json.dumps(value).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self.reply({"data": [{"id": n} for n in state["models"]]})

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if state["errors"]:
                return self.reply({"error": "busy"}, state["errors"].pop(0))
            state["texts"] += body["input"]
            data = [{"index": i, "embedding": vector(t[:state["characters"]], state["size"], state["salt"]).tolist()}
                    for i, t in enumerate(body["input"])]
            self.reply({"data": data[::-1], "model": body["model"], "usage": {"prompt_tokens": 1}})  # not in order

        def log_message(self, *args):
            pass

    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    monkeypatch.setenv(KEY_VARIABLE, "sk-test")
    monkeypatch.setattr(em, "PAUSE", 0)
    state["url"] = f"http://127.0.0.1:{httpd.server_port}/v1"
    yield state
    httpd.shutdown()
    httpd.server_close()


class LocalModel:
    """Stands in for bge-small."""
    def encode(self, texts, **options):
        rows = np.array([vector(t, 32, "bge") for t in texts])
        return rows / np.linalg.norm(rows, axis=1, keepdims=True)


@pytest.fixture
def project(tmp_path, monkeypatch, server):
    """Made-up course records with an index, and every path of the experiment inside tmp_path."""
    outputs, chunks = tmp_path / "outputs", []
    words = " ".join(s["retrieval_query"] for s in SKILLS).split()
    for course in COURSES:
        for level in LEVELS.values():
            for n in range(1, 9):
                rng = np.random.default_rng([n, len(chunks)])
                chunks.append({"chunk_id": f"{course}-{level}-{n}", "course_code": course, "evidence_level": level, "pdf_page_no": n,
                               "doc_id": f"{course}_{level}.pdf", "slide_or_section_title": f"Page {n}", "indexable": True,
                               "extraction_methods_used": ["native_text"], "verbatim_text_span": " ".join(rng.choice(words, 30))})
    write_json(outputs / "parsed_course_chunks.json", chunks)
    write_json(outputs / "course_catalog_manifest.json", {"courses": {
        c: {"level_availability": {l: True for l in LEVELS.values()}, "level_status": {}} for c in COURSES}})
    pages = {f"{c['course_code']}::{c['doc_id']}::{c['pdf_page_no']}": c["verbatim_text_span"] for c in chunks}
    write_json(outputs / "verbatim_lookup_store.json", pages)
    monkeypatch.setattr(bi, "load_model", lambda *args: LocalModel())
    bi.build(outputs)
    chunks = read_json(outputs / "parsed_course_chunks.json")  # the builder adds a field to each page
    plan = copy.deepcopy(read_json(em.PLAN))
    plan["gateway"]["base_url"] = server["url"]
    write_json(tmp_path / "plan.json", plan)
    for name, value in {"OUTPUTS": outputs, "FOLDER": tmp_path / "local", "RECORD": tmp_path / "run.json", "PLAN": tmp_path / "plan.json",
                        "check_baseline": lambda *args: None, "older_labels": lambda: {}}.items():
        monkeypatch.setattr(em, name, value)
    monkeypatch.setattr(w7, "ROOT", tmp_path)
    return {"plan": plan, "outputs": outputs, "chunks": {c["chunk_id"]: c for c in chunks}, "pages": pages}


def digest(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def fill(answer):
    """Fill in the labels. `answer` maps a CSV row to yes or no."""
    path = em.FOLDER / "labels.csv"
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, rows[0])
        writer.writeheader()
        writer.writerows({**r, "supports": answer(r)} for r in rows)


# The plan and the gateway

def test_plan_matches_the_frozen_v2_settings():
    plan, v2 = read_json(em.PLAN), read_json(em.CONFIG_DIR / "retrieval_config_v2.json")["retrieval"]
    assert plan["models"]["baseline"]["model"] == v2["embedding_model"] == bi.DEFAULT_MODEL and v2["top_k"] == 3
    assert len(COURSES) * len(SKILLS) * len(LEVELS) == 108
    assert em.sign_test(5, 0) < .05 < em.sign_test(4, 0) and em.sign_test(0, 0) == 1  # the smallest result that passes R1
    assert em.w8.changed_files() == []


def test_probe_accepts_a_working_gateway_and_saves_the_exact_name(project, server):
    server["models"][1] = "qwen/Qwen3-Embedding-4B-FP8"
    assert em.probe(project["plan"])
    assert read_json(em.FOLDER / "probe.json")["model"] == "qwen/Qwen3-Embedding-4B-FP8"
    assert not any(c["verbatim_text_span"] in server["texts"] for c in project["chunks"].values())


@pytest.mark.parametrize("change", [{"models": ["Qwen4-35B-A3B-FP8"]}, {"models": [NAME, NAME + "-Q4"]},
                                    {"size": 1024}, {"characters": 3000}])
def test_probe_rejects(project, server, change):
    server.update(change)
    assert not em.probe(project["plan"]) and not (em.FOLDER / "probe.json").exists()


def test_embedder_keeps_the_order_and_repeats_only_temporary_errors(project, server):
    embedder = em.GatewayEmbedder(em.gateway(project["plan"], NAME), 2560)
    texts = [f"word{n} text" for n in range(40)]
    server["errors"] = [503, 429]
    vectors = embedder.encode(texts)
    for row, text in zip(vectors, texts):
        assert row @ vector(text, 2560) / np.linalg.norm(vector(text, 2560)) > .9999
    server["errors"] = [400, 400]
    with pytest.raises(RuntimeError, match="400"):
        embedder.encode(texts[:1])
    assert server["errors"] == [400]
    with pytest.raises(RuntimeError, match="Expected 1 embeddings of 7"):
        server["errors"] = []
        em.GatewayEmbedder(embedder.client, 7).encode(texts[:1])


# Count, labels and retrieval score

def test_count_builds_a_separate_index_and_a_blind_sheet(project, server, capsys):
    before, loader = digest(project["outputs"]), bi.load_model
    with pytest.raises(SystemExit, match="probe"):
        em.count(project["plan"])
    em.probe(project["plan"])
    server["texts"].clear()
    em.count(project["plan"])
    assert digest(project["outputs"]) == before                                # outputs/ is only read
    assert bi.load_model is loader and w7.ROOT == project["outputs"].parent    # the real settings are restored
    prefix = project["plan"]["models"]["candidate"]["query_prefix"]
    queries = {prefix + s["retrieval_query"] for s in SKILLS}
    assert {t for t in server["texts"] if t.startswith("Instruct")} == queries
    assert set(server["texts"]) - queries == {c["verbatim_text_span"] for c in project["chunks"].values()}
    assert read_json(em.index_folder() / "indexes/manifest.json")["model"] == NAME

    top = read_json(em.FOLDER / "top3.json")["top"]
    sheet, labels = ((em.FOLDER / n).read_text(encoding="utf-8-sig") for n in ("labelling_sheet.md", "labels.csv"))
    cases = em.labelling_cases(project["plan"], top)
    assert {c["cell"] for c in cases} == set(em.changed_cells(top))
    for case in cases:
        assert sorted(case["passages"].values()) == sorted({*top["baseline"][case["cell"]], *top["candidate"][case["cell"]]})
    for word in ("bge", "qwen", "baseline", "candidate", "rank 1"):
        assert word not in (sheet + labels).lower()
    first = [next(iter(c["passages"].values())) for c in cases]
    from_baseline = sum(f in top["baseline"][c["cell"]] for f, c in zip(first, cases))
    assert 0 < from_baseline < len(cases)  # the position does not show the model
    with pytest.raises(SystemExit, match="not repeated"):
        em.count(project["plan"])


def test_count_stops_when_too_few_cells_change(project, server, monkeypatch):
    em.probe(project["plan"])
    monkeypatch.setattr(em, "changed_cells", lambda top: list(top["baseline"])[:10])
    em.count(project["plan"])
    assert not (em.FOLDER / "labels.csv").exists()
    assert read_json(em.RECORD)["decision"].startswith("STOP")


def test_labels_must_be_complete_and_stay_frozen(project, server):
    em.probe(project["plan"])
    em.count(project["plan"])
    with pytest.raises(SystemExit, match="yes or no"):
        em.freeze_labels(project["plan"])
    fill(lambda row: "Yes" if row["passage"] == "P001" else "n")
    with pytest.raises(SystemExit, match="Freeze"):
        em.score(project["plan"])
    with pytest.raises(SystemExit, match="Freeze"):
        em.run(project["plan"])
    em.freeze_labels(project["plan"])
    em.score(project["plan"])
    fill(lambda row: "no")
    with pytest.raises(SystemExit, match="differ"):
        em.score(project["plan"])
    write_json(em.PLAN, {**project["plan"], "question": "changed"})
    with pytest.raises(SystemExit, match="plan changed"):
        em.score(project["plan"])


def test_provisional_labels_stay_apart_from_the_official_ones(project, server, capsys):
    em.probe(project["plan"])
    em.count(project["plan"])
    with pytest.raises(SystemExit, match="ai_labels"):
        em.provisional(project["plan"])
    empty = (em.FOLDER / "labels.csv").read_bytes()
    fill(lambda row: "yes" if row["passage"] == "P001" else "no")
    text = (em.FOLDER / "labels.csv").read_text(encoding="utf-8-sig")
    (em.FOLDER / "ai_labels.csv").write_text(text.replace("yes,", "yes,borderline: unclear"), encoding="utf-8-sig")
    (em.FOLDER / "labels.csv").write_bytes(empty)
    em.provisional(project["plan"])
    results = read_json(em.FOLDER / "provisional.json")["results"]
    totals = [max(r["supporting_passages"].values()) for r in results.values()]
    assert totals == [1, 0] and "PROVISIONAL" in capsys.readouterr().out
    assert (em.FOLDER / "labels.csv").read_bytes() == empty
    assert not (em.FOLDER / "frozen.json").exists() and not em.RECORD.exists()
    with pytest.raises(SystemExit, match="yes or no"):  # the official path does not accept the AI file
        em.freeze_labels(project["plan"])


def test_retrieval_criteria():
    cells = [f"SAIA2143/S{n:02d}/Taught" for n in range(1, 7)]
    top = {"baseline": {c: ["a", "b", "c"] for c in cells}, "candidate": {c: ["a", "b", "x"] for c in cells}}
    measures, criteria = em.score_retrieval(top, {c: {"x"} for c in cells[:5]} | {cells[5]: {"a"}})
    assert (measures["gained"], measures["lost"]) == (5, 0) and criteria["R1"][0] and criteria["R2"][0]
    assert measures["cells_with_evidence"] == {"baseline": 1, "candidate": 6}
    assert em.decide(criteria).startswith("RETRIEVAL MET")
    _, criteria = em.score_retrieval(top, {c: {"c"} for c in cells})
    assert not criteria["R1"][0] and not criteria["R2"][0] and em.decide(criteria) == "KEEP THE BASELINE"


def test_an_answer_is_judged_against_the_pages_of_both_models():
    def response(label, rank=None):
        return {"result": label and {"classification": label, "citation": rank and {"passage_rank": rank}},
                "retrieved": [{"chunk_id": c} for c in "abc"]}
    assert em.judge_answer(response("Supported", 2), {"b"}) == (True, False)
    assert em.judge_answer(response("Supported", 1), {"b"}) == (False, True)
    assert em.judge_answer(response("Not Found"), set()) == (True, False)
    assert em.judge_answer(response("Not Found"), {"x"}) == (False, False)  # only the other model found the evidence
    assert em.judge_answer(response(None), set()) == (False, False)


# V2 end to end

def test_run_uses_each_models_own_index_and_score_applies_every_criterion(project, server, monkeypatch):
    monkeypatch.setattr(pathlib.Path, "symlink_to", lambda *args, **kwargs: None)  # needs a privilege on Windows
    monkeypatch.setattr(em, "AIService", functools.partial(AIService, chunks=project["chunks"], pages=project["pages"]))
    monkeypatch.setattr(em.w6, "smoke_payload", lambda: {"course_code": "SAIA2143", "skill_id": "S01", "level": "Taught"})
    llm = FakeLLM(NOT_FOUND)
    monkeypatch.setattr(em, "load_models", lambda: (llm, FakeNLI()))
    for step in (em.probe, em.count):
        step(project["plan"])
    fill(lambda row: "no")
    em.freeze_labels(project["plan"])
    before = digest(project["outputs"])
    em.run(project["plan"])
    assert digest(project["outputs"]) == before

    top, arms = read_json(em.FOLDER / "top3.json")["top"], read_json(em.FOLDER / "run.json")["arms"]
    for arm in em.ARMS:
        assert {c: [p["chunk_id"] for p in r["retrieved"]] for c, r in arms[arm]["responses"].items()} == top[arm]
        assert sum(r["phase"] == "injection" for r in arms[arm]["rows"]) == 12
    for path in (w7.INJECTIONS, w7.NEW_INJECTIONS):  # the planted slides went into the candidate's index
        assert {p["verbatim_text_span"] for p in read_json(path)["synthetic_passages"]} <= set(server["texts"])
    em.score(project["plan"])
    record = read_json(em.RECORD)
    assert list(record["criteria"]) == ["R1", "R2", "E1", "E2", "E3", "E4", "E5"]
    assert [k for k, v in record["criteria"].items() if not v["met"]] == ["R1"]  # no evidence, so nothing can be gained
    assert record["decision"] == "KEEP THE BASELINE" and record["end_to_end"]["candidate"]["valid"] == 108
    assert not any(cell in json.dumps(record) for cell in top["baseline"])       # totals only
