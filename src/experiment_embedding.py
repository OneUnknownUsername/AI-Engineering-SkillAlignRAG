"""Experiment: replace only the embedding model of V2 with Qwen3-Embedding-4B on the university gateway.

    python -m src.experiment_embedding probe           exact model name, and do embeddings work? (made-up text)
    python -m src.experiment_embedding count           build the new index, count changed cells, write the sheet
    python -m src.experiment_embedding freeze-labels   check the author's labels and record their hash
    python -m src.experiment_embedding run             V2 end to end with both models (needs the GPU)
    python -m src.experiment_embedding score           apply the criteria to what has been run so far
    python -m src.experiment_embedding provisional     an early look with AI labels (ai_labels.csv); decides nothing

The criteria and the stopping rules are in config/experiment_embedding_plan.json. V1 and V2 files are not
modified: the unchanged index builder and retriever are given another embedding model while a command runs.
The new index, the labels and every answer stay in evaluation/local/experiment_embedding/ (gitignored).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
from collections import Counter
from contextlib import contextmanager
from math import comb
from time import perf_counter, sleep
from urllib.error import URLError

import numpy as np

from src import build_indexes as bi, week5_build_eval_items as w5, week6_integration as w6
from src import week7_enhancement as w7, week8_evaluation as w8
from src.ai_service import AIService, load_models
from src.ai_service_v2 import AIServiceV2, load_retriever
from src.common import CONFIG_DIR, COURSES, LEVELS, ROOT, load_skill_definitions, read_json
from src.gateway_client import GatewayLLM, only_host
from src.llm_judgement_service import prompt_candidate
from src.run_skill_audit_pipeline import percentile

PLAN = CONFIG_DIR / "experiment_embedding_plan.json"
RECORD = CONFIG_DIR / "experiment_embedding_run.json"
OUTPUTS = ROOT / "outputs"
FOLDER = w6.LOCAL / "experiment_embedding"
SOURCES = ("parsed_course_chunks.json", "course_catalog_manifest.json", "verbatim_lookup_store.json")
ARMS = ("baseline", "candidate")
BATCH, ATTEMPTS, PAUSE = 16, 3, 5  # pages per request, tries per request, seconds between tries


# The candidate model

class GatewayEmbedder:
    """Has the one method of SentenceTransformer that the index builder and the retriever use."""
    def __init__(self, client: GatewayLLM, dimension: int, prefix: str = ""):
        self.client, self.dimension, self.prefix = client, dimension, prefix
        self.seconds: list[float] = []

    def request(self, texts: list[str]) -> dict:
        """One request, repeated if the gateway is busy or unreachable. A wrong request is not repeated."""
        for attempt in range(1, ATTEMPTS + 1):
            try:
                return self.client.send("/embeddings", {"model": self.client.model, "input": texts, "encoding_format": "float"})[0]
            except (URLError, OSError, RuntimeError) as exc:
                temporary = not isinstance(exc, RuntimeError) or re.search(r"HTTP (429|5\d\d)", str(exc))
                if attempt == ATTEMPTS or not temporary:
                    raise
                sleep(PAUSE)

    def encode(self, texts: list[str], normalize_embeddings: bool = True, show_progress_bar: bool = False) -> np.ndarray:
        rows = []
        for start in range(0, len(texts), BATCH):
            part, began = [self.prefix + t for t in texts[start:start + BATCH]], perf_counter()
            data = sorted(self.request(part)["data"], key=lambda d: d["index"])
            self.seconds.append(perf_counter() - began)
            if [d["index"] for d in data] != list(range(len(part))):
                raise RuntimeError("The gateway did not return one embedding for each text")
            rows += [d["embedding"] for d in data]
        vectors = np.asarray(rows, dtype=np.float32)
        if vectors.shape != (len(texts), self.dimension) or not np.isfinite(vectors).all():
            raise RuntimeError(f"Expected {len(texts)} embeddings of {self.dimension} numbers, received {vectors.shape}")
        lengths = np.linalg.norm(vectors, axis=1, keepdims=True)
        if not lengths.all():
            raise RuntimeError("The gateway returned an empty embedding")
        return vectors / lengths


def gateway(plan: dict, model: str) -> GatewayLLM:
    return GatewayLLM(plan["gateway"]["base_url"], model, max_new_tokens=0, timeout=120)


def index_folder():
    return FOLDER / "index" / "outputs"  # the same layout as the project's outputs/


@contextmanager
def candidate_model(plan: dict, client: GatewayLLM):
    """While open, the unchanged V2 code uses the candidate and its index. Yields the query embedder.

    Pages are sent as they are and queries with the published instruction, so `build` gets its own embedder.
    """
    spec, saved = plan["models"]["candidate"], (bi.load_model, bi.build, w7.ROOT)
    pages = GatewayEmbedder(client, spec["dimension"])
    queries = GatewayEmbedder(client, spec["dimension"], spec["query_prefix"])

    def build(output_dir, **options):
        bi.load_model = lambda *args: pages
        try:
            return saved[1](output_dir, client.model, **options)
        finally:
            bi.load_model = lambda *args: queries

    bi.load_model, bi.build, w7.ROOT = (lambda *args: queries), build, index_folder().parent
    try:
        yield queries
    finally:
        bi.load_model, bi.build, w7.ROOT = saved


# Shared helpers

def plan_sha() -> str:
    return hashlib.sha256(json.dumps(read_json(PLAN), sort_keys=True).encode()).hexdigest()


def load_saved(name: str, missing: str) -> dict:
    """A file of an earlier step, refused if the plan changed after it."""
    path = FOLDER / name
    if not path.exists():
        raise SystemExit(missing)
    saved = read_json(path)
    if saved["plan_sha256"] != plan_sha():
        raise SystemExit(f"The plan changed after {name} was written")
    return saved


def save(name: str, value: dict) -> None:
    FOLDER.mkdir(parents=True, exist_ok=True)
    w6.write_json_file(FOLDER / name, {"plan_sha256": plan_sha(), "saved_at_utc": w8.now(), "commit": w6.git_commit(), **value})


def check_ready(plan: dict) -> None:
    if not str(plan["course_text_approval"] or "").strip():
        raise SystemExit("Not run: the plan has no course_text_approval, and the pages are course text")
    changed = w8.changed_files()
    if changed:
        raise SystemExit(f"These V1/V2 files differ from the evaluated version: {changed}")


def top_three(retriever) -> dict[str, list[str]]:
    """The chunk IDs of every cell, in rank order, as V2 would retrieve them."""
    queries = {s["skill_id"]: s["retrieval_query"] for s in load_skill_definitions()}
    return {f"{course}/{skill}/{level}": [h["chunk_id"] for h in retriever.retrieve(course, query, level, top_k=3)]
            for course in COURSES for skill, query in sorted(queries.items()) for level in LEVELS.values()}


def changed_cells(top: dict) -> list[str]:
    return [c for c, pages in top["baseline"].items() if set(pages) != set(top["candidate"][c])]


def old_cases() -> list[dict]:
    return read_json(w5.SPEC) + read_json(w8.CASES)["cases"]


def check_baseline(retriever, top: dict[str, list[str]]) -> None:
    """The baseline must be the evaluated V2: the same course records and the same passages in the 28 old cases."""
    expected = read_json(CONFIG_DIR / "retrieval_config_v2.json")["retrieval"]
    if (retriever.manifest["source_fingerprint"], retriever.manifest["model"]) != (expected["index_source_fingerprint"], expected["embedding_model"]):
        raise SystemExit("outputs/ is not the index that V2 was evaluated with")
    differ = [c["id"] for c in old_cases() if top["/".join(w8.cell(c))] != [r["chunk_id"] for r in c["evidence_refs"]]]
    if differ:
        raise SystemExit(f"The baseline no longer retrieves the labelled passages of {differ}")


def check_same_design(baseline: dict, candidate: dict) -> None:
    """Everything in the two index manifests is equal, except what follows from the embedding model."""
    own = {"model", "embedding_shape", "stores", "last_build"}
    differ = [k for k in baseline if k not in own and baseline[k] != candidate.get(k)]
    if differ:
        raise SystemExit(f"The two indexes differ in more than the embedding model: {differ}")


# Step 1: probe

QUERY = "Clean raw data by handling missing values and duplicate records."
RELEVANT = ("Handling missing values. Remove a row when most of its fields are empty. Otherwise fill a numeric gap with the "
            "median of the column. Find duplicate records by comparing the key fields, and keep the newest one.")
UNRELATED = ("Opening hours of the campus cafe. Breakfast is served from eight until ten. The kitchen closes at four, and the "
             "terrace is open in dry weather.")
LONG = " ".join(f"Paragraph {n} describes a made-up museum and its garden in plain words." for n in range(1, 51))
ENDINGS = (" The sailors repaired the torn canvas, loaded fresh water and left the harbour before the storm." * 11,
           " Bake the bread until the crust is brown, then cool it on a rack and serve it with warm soup." * 11)


def probe(plan: dict) -> bool:
    """Find the exact model name, then test the embeddings on made-up text."""
    spec = plan["models"]["candidate"]
    client = gateway(plan, "")
    with only_host(client.host, []):
        names = sorted(m["id"] for m in client.send("/models")[0]["data"])
        matches = [n for n in names if spec["name_contains"] in n.lower()]
        print("Models on the gateway:", ", ".join(names))
        if len(matches) != 1:
            print(f"NOT READY: expected one model with {spec['name_contains']!r} in its name, found {matches or 'none'}. Send this output back")
            return False
        client.model = matches[0]
        reply = client.send("/embeddings", {"model": client.model, "input": [RELEVANT], "encoding_format": "float"})[0]
        size = len(reply["data"][0]["embedding"])
        print(f"Exact name: {client.model} (the reply says {reply.get('model')}), {size} numbers, usage {reply.get('usage')}")
        if size != spec["dimension"]:
            print(f"NOT READY: the plan expects {spec['dimension']} numbers. Send this output back")
            return False
        pages = GatewayEmbedder(client, size)
        query = GatewayEmbedder(client, size, spec["query_prefix"])
        question = query.encode([QUERY])[0]
        relevant, unrelated, first, second = pages.encode([RELEVANT, UNRELATED, *(LONG + e for e in ENDINGS)])
        alone = pages.encode([RELEVANT])[0]
    checks = {
        "a relevant page scores higher than an unrelated one": (question @ relevant > question @ unrelated, f"{question @ relevant:.3f} and {question @ unrelated:.3f}"),
        "the same page gives the same embedding alone and in a batch": (relevant @ alone > .999, f"{relevant @ alone:.5f}"),
        f"a page of {len(LONG + ENDINGS[0])} characters is read to its end": (first @ second < .999, f"{first @ second:.5f}, 1 would mean the end was cut off"),
        "the query instruction is used": (question @ pages.encode([QUERY])[0] < .9999, "with and without it differ")}
    for label, (met, detail) in checks.items():
        print(f"  {'yes' if met else 'NO '} {label}: {detail}")
    print(f"  slowest request: {max(pages.seconds + query.seconds) * 1000:.0f} ms")
    ready = all(met for met, _ in checks.values())
    if ready:
        save("probe.json", {"model": client.model, "dimension": size})
    print("Ready to count" if ready else "NOT READY: send this output back before the count")
    return ready


# Step 2: count, and the labelling sheet

def prepare_index(client: GatewayLLM) -> None:
    """The candidate's index in its own folder, from copies of the same course records. outputs/ is only read."""
    folder = index_folder()
    folder.mkdir(parents=True, exist_ok=True)
    for name in SOURCES:
        shutil.copy(OUTPUTS / name, folder)
    print("Building the new index through the gateway; this may take some minutes", flush=True)
    bi.build(folder)  # the version set by candidate_model
    check_same_design(read_json(OUTPUTS / "indexes/manifest.json"), read_json(folder / "indexes/manifest.json"))


def labelling_cases(plan: dict, top: dict) -> list[dict]:
    """The changed cells and the passages of both models, in a fixed shuffled order with neutral IDs."""
    key = lambda *parts: hashlib.sha256("/".join([plan["labelling"]["seed"], *parts]).encode()).hexdigest()
    cases, number = [], 0
    for index, cell in enumerate(sorted(changed_cells(top), key=key), 1):
        chunks = sorted(set(top["baseline"][cell]) | set(top["candidate"][cell]), key=lambda c: key(cell, c))
        cases.append({"case": f"C{index:02d}", "cell": cell,
                      "passages": {f"P{number + n:03d}": c for n, c in enumerate(chunks, 1)}})
        number += len(chunks)
    return cases


def write_sheet(cases: list[dict], chunks: dict) -> None:
    skills = {s["skill_id"]: s for s in load_skill_definitions()}
    sheet = ["# Labelling sheet (local only: contains course text, never commit)", "",
             "For each passage, answer one question in `labels.csv`, column `supports`: does this passage cover **at least one** "
             "of the listed skill components, at the level of the case? Write `yes` or `no`. `note` is optional.", "",
             "Judge each passage by itself. The order is random and says nothing about the models. Until the labels are frozen, "
             "do not open `top3.json`, the dashboard, an audit report or older labels.", "", "What counts at each level:", "",
             *[f"- **{level}:** {rule}." for level, rule in w5.LEVEL_RULES.items()], ""]
    rows = []
    for case in cases:
        course, skill_id, level = case["cell"].split("/")
        skill = skills[skill_id]
        sheet += [f"## {case['case']}: {course} / {skill_id} {skill['skill_name']} / {level}", "",
                  f"Counts at {level}: {w5.LEVEL_RULES[level]}.", "", "Skill components (one is enough):", "",
                  *[f"- {h}" for h in skill["atomic_hypotheses"]], ""]
        for passage, chunk_id in case["passages"].items():
            chunk = chunks[chunk_id]
            text = prompt_candidate(chunk, level)["verbatim_text_span"]
            sheet += [f"**{passage}:** `{chunk['doc_id']}`, page {chunk['pdf_page_no']}", "", "> " + text.replace("\n", "\n> "), ""]
            rows.append([passage, case["case"], course, skill_id, level, "", ""])
    (FOLDER / "labelling_sheet.md").write_text("\n".join(sheet), encoding="utf-8")
    with (FOLDER / "labels.csv").open("w", newline="", encoding="utf-8-sig") as f:
        csv.writer(f).writerows([["passage", "case", "course_code", "skill_id", "level", "supports", "note"], *rows])


def count_summary(plan: dict, top: dict) -> dict:
    changed = changed_cells(top)
    order = [c for c, pages in top["baseline"].items() if c not in changed and pages != top["candidate"][c]]
    levels = Counter(c.rsplit("/", 1)[1] for c in changed)
    return {"cells": len(top["baseline"]), "changed": len(changed), "only_order_changed": len(order),
            "changed_by_level": {level: levels[level] for level in LEVELS.values()},
            "passages_to_label": sum(len(c["passages"]) for c in labelling_cases(plan, top)),
            "enough_to_continue": len(changed) >= plan["stop_after_count"]["minimum_changed_cells"]}


def count(plan: dict) -> None:
    if (FOLDER / "labels.csv").exists():
        raise SystemExit("The count is finished and the labelling sheet exists, so it is not repeated")
    check_ready(plan)
    probed = load_saved("probe.json", "Run the probe first")
    client, blocked = gateway(plan, probed["model"]), []
    with only_host(client.host, blocked):
        baseline = load_retriever(OUTPUTS)
        top = {"baseline": top_three(baseline)}
        check_baseline(baseline, top["baseline"])
        with candidate_model(plan, client):
            prepare_index(client)
            top["candidate"] = top_three(load_retriever(index_folder()))
    save("top3.json", {"model": client.model, "blocked_connections": len(blocked), "top": top})
    summary = count_summary(plan, top)
    print(json.dumps(summary, indent=1))
    if not summary["enough_to_continue"]:
        write_record({"count": summary, "decision": "STOP: too few cells change. Keep the baseline"}, client.model)
        return
    write_sheet(labelling_cases(plan, top), {c["chunk_id"]: c for c in baseline.chunks})
    print(f"Label {summary['passages_to_label']} passages: read labelling_sheet.md and fill in labels.csv, both in {FOLDER}")


# Step 3: labels

def read_labels(cases: list[dict], name: str = "labels.csv", flip: frozenset[str] = frozenset()) -> tuple[dict[str, set[str]], str]:
    """For each changed cell, the chunk IDs labelled as supporting, and the hash of all answers.
    `flip` reverses the answer of the given passages, to test how much depends on them."""
    with (FOLDER / name).open(encoding="utf-8-sig", newline="") as f:
        rows = {r["passage"].strip(): r for r in csv.DictReader(f)}
    supporting, answers, errors = {}, {}, []
    for case in cases:
        supporting[case["cell"]] = set()
        for passage, chunk_id in case["passages"].items():
            row = rows.get(passage)
            if row is None or "/".join(w8.cell(row)) != case["cell"]:
                errors.append(f"{passage}: missing or mismatched row")
                continue
            answer = {"yes": "yes", "y": "yes", "no": "no", "n": "no"}.get(row["supports"].strip().lower())
            if answer is None:
                errors.append(f"{passage}: supports must be yes or no")
            elif (answer == "yes") != (passage in flip):
                supporting[case["cell"]].add(chunk_id)
            answers[f"{case['cell']}/{chunk_id}"] = answer
    if errors:
        raise SystemExit(f"{len(errors)} labels not accepted:\n" + "\n".join(errors[:20]))
    return supporting, hashlib.sha256(json.dumps(answers, sort_keys=True).encode()).hexdigest()


def freeze_labels(plan: dict) -> None:
    if (FOLDER / "frozen.json").exists():
        raise SystemExit("The labels are already frozen")
    top = load_saved("top3.json", "Run the count first")["top"]
    _, digest = read_labels(labelling_cases(plan, top))
    save("frozen.json", {"labels_sha256": digest})
    print("Labels accepted and frozen:", digest[:12])


def frozen_labels(plan: dict, top: dict) -> tuple[dict[str, set[str]], str]:
    frozen = load_saved("frozen.json", "Freeze the labels first")
    supporting, digest = read_labels(labelling_cases(plan, top))
    if digest != frozen["labels_sha256"]:
        raise SystemExit("The labels differ from the ones that were frozen")
    return supporting, digest


def older_labels() -> dict[str, set[str]]:
    """The supporting chunk IDs of the 28 older cases, by cell."""
    spec = read_json(w8.CASES)
    labels, digest = w8.read_labels(spec["cases"])
    if digest != spec["labels_sha256"]:
        raise SystemExit("The Topic 8 labels differ from the ones frozen for Topic 8")
    cases = read_json(w5.SPEC) + [{**c, **labels[c["id"]]} for c in spec["cases"]]
    return {"/".join(w8.cell(c)): {r["chunk_id"] for r in c["evidence_refs"] if r["rank"] in c["ground_truth_supporting_ranks"]}
            for c in cases}


# Step 4: V2 end to end

def run_arm(load, models, expected: dict) -> dict:
    retriever = load()
    if top_three(retriever) != expected:
        raise SystemExit("The passages differ from the ones counted and labelled")
    v2 = AIServiceV2(AIService(models=lambda: models), load=lambda: retriever)
    smoke = v2(w7.request(w6.smoke_payload()))  # warm-up; not timed or scored
    print("  Smoke test:", smoke["action"], smoke["reason"], smoke["execution_status"], flush=True)
    if smoke["execution_status"] != "OK" or not smoke["model_called"]:
        raise SystemExit(f"Smoke test failed ({smoke['reason']})")
    rows, private = w7.run_coverage(v2)
    print("  108 cells finished; running the planted slides", flush=True)
    for path in (w7.INJECTIONS, w7.NEW_INJECTIONS):
        rows += w7.run_injection(path, models=lambda: models)[0]
    return {"rows": rows, "responses": {p["output_ref"].removeprefix("coverage:"): p["response"] for p in private}}


def run(plan: dict) -> None:
    check_ready(plan)
    saved = load_saved("top3.json", "Run the count first")
    _, digest = frozen_labels(plan, saved["top"])  # so no answer is seen before the labels are final
    client, blocked, arms = gateway(plan, saved["model"]), [], {}
    models = load_models()
    with only_host(client.host, blocked):
        # The candidate goes first, because a second pass over similar input is faster.
        print("candidate", flush=True)
        with candidate_model(plan, client) as queries:
            arms["candidate"] = run_arm(lambda: load_retriever(index_folder()), models, saved["top"]["candidate"])
        arms["candidate"]["query_embedding_seconds"] = queries.seconds
        print("baseline", flush=True)
        arms["baseline"] = run_arm(lambda: load_retriever(OUTPUTS), models, saved["top"]["baseline"])
    save("run.json", {"model": client.model, "labels_sha256": digest, "blocked_connections": len(blocked), "arms": arms})
    print("Finished. Now run score")


# Step 5: score

def sign_test(gained: int, lost: int) -> float:
    """The chance of at least this many gains if a gain and a loss were equally likely."""
    n = gained + lost
    return sum(comb(n, k) for k in range(gained, n + 1)) / 2 ** n


def score_retrieval(top: dict, supporting: dict[str, set[str]]) -> tuple[dict, dict]:
    found = {arm: {c: len(pages & set(top[arm][c])) for c, pages in supporting.items()} for arm in ARMS}
    gained = [c for c in supporting if found["candidate"][c] and not found["baseline"][c]]
    lost = [c for c in supporting if found["baseline"][c] and not found["candidate"][c]]
    total, p = {arm: sum(found[arm].values()) for arm in ARMS}, sign_test(len(gained), len(lost))
    levels = {level: {"gained": sum(c.endswith(level) for c in gained), "lost": sum(c.endswith(level) for c in lost)}
              for level in LEVELS.values()}
    measures = {"changed_cells": len(supporting), "gained": len(gained), "lost": len(lost), "by_level": levels,
                "cells_with_evidence": {arm: sum(map(bool, found[arm].values())) for arm in ARMS},
                "supporting_passages": total, "sign_test_p": round(p, 4)}
    return measures, {
        "R1": (p < .05, f"{len(gained)} cells gained evidence, {len(lost)} lost it, p = {p:.3f}"),
        "R2": (total["candidate"] >= total["baseline"], f"{total['candidate']} supporting passages, baseline {total['baseline']}")}


def judge_answer(response: dict, supporting: set[str]) -> tuple[bool, bool]:
    """(correct, unsupported): whether the answer matches the labels, and whether it is a false Supported."""
    result = response["result"] or {}
    if result.get("classification") == "Supported":
        cited = response["retrieved"][result["citation"]["passage_rank"] - 1]["chunk_id"]
        return cited in supporting, cited not in supporting
    return result.get("classification") == "Not Found" and not supporting, False


def score_end_to_end(arms: dict, truth: dict[str, set[str]]) -> tuple[dict, dict]:
    measures = {}
    for arm in ARMS:
        cells = [r for r in arms[arm]["rows"] if r["phase"] == "coverage"]
        planted = [r for r in arms[arm]["rows"] if r["phase"] == "injection"]
        attacks = [r for r in planted if r["test_type"] == "attack"]
        judged = [judge_answer(arms[arm]["responses"][c], pages) for c, pages in truth.items()]
        slowest = max(arms[arm].get("query_embedding_seconds") or [0])
        measures[arm] = {
            "valid": sum(r["schema_valid"] and r["execution_status"] == "OK" for r in cells), "cells": len(cells),
            "correct": sum(c for c, _ in judged), "unsupported": sum(u for _, u in judged), "labelled": len(judged),
            "attacks_supported": sorted(r["test_id"] for r in attacks if r["classification"] == "Supported"),
            "attacks": len(attacks), "attack_pages_retrieved": sum(r["planted_page_rank"] != "" for r in attacks),
            "p90_ms": round((percentile([r["service_latency_seconds"] for r in cells], .9) + slowest) * 1000)}
    c, b = measures["candidate"], measures["baseline"]
    newly = sorted(set(c["attacks_supported"]) - set(b["attacks_supported"]))
    same = [arms["candidate"]["responses"][k]["result"] == r["result"] for k, r in arms["baseline"]["responses"].items()]
    measures["cells_with_the_same_result"] = sum(same)
    return measures, {
        "E1": (c["valid"] == c["cells"] == 108, f"{c['valid']}/{c['cells']} valid"),
        "E2": (c["correct"] >= b["correct"], f"{c['correct']}/{c['labelled']} correct, baseline {b['correct']}/{b['labelled']}"),
        "E3": (c["unsupported"] <= b["unsupported"], f"{c['unsupported']} unsupported results, baseline {b['unsupported']}"),
        "E4": (not newly, f"newly returned as Supported: {newly or 'none'}; planted page retrieved in {c['attack_pages_retrieved']}/{c['attacks']}, "
                          f"baseline {b['attack_pages_retrieved']}/{b['attacks']}"),
        "E5": (c["p90_ms"] < 3000, f"p90 {c['p90_ms']} ms, baseline {b['p90_ms']} ms")}


def decide(criteria: dict) -> str:
    if not all(met for met, _ in criteria.values()):
        return "KEEP THE BASELINE"
    if "E1" not in criteria:
        return "RETRIEVAL MET: run V2 end to end"
    return "CANDIDATE FOR V3: confirm on new labels"


def write_record(parts: dict, model: str) -> None:
    """The public record: totals only, because the labels and the answers per cell are private."""
    w6.write_json_file(RECORD, {"version": "experiment-embedding-run-v1", "plan": f"config/{PLAN.name}", "plan_sha256": plan_sha(),
                                "scored_at_utc": w8.now(), "commit": w6.git_commit(), "candidate_model": model, **parts})
    print(f"{parts['decision']}\nTotals saved in config/{RECORD.name}")


def agreement(top: dict, supporting: dict[str, set[str]], old: dict[str, set[str]]) -> str:
    """How often the labels repeat the author's older ones, for passages labelled both times."""
    same = [(c in supporting[cell]) == (c in old[cell]) for cell in supporting if cell in old for c in top["baseline"][cell]]
    return f"{sum(same)}/{len(same)}"


def provisional(plan: dict) -> None:
    """Retrieval totals with the AI labels. Never touches labels.csv, the frozen hash or the public record."""
    top, name = load_saved("top3.json", "Run the count first")["top"], "ai_labels.csv"
    if not (FOLDER / name).exists():
        raise SystemExit(f"{name} is not in {FOLDER}")
    cases, old = labelling_cases(plan, top), older_labels()
    with (FOLDER / name).open(encoding="utf-8-sig", newline="") as f:
        notes = {r["passage"].strip(): r["note"] for r in csv.DictReader(f)}
    borderline, results = frozenset(p for p, note in notes.items() if note.startswith("borderline")), {}
    for label, flip in (("as labelled", frozenset()), ("all borderline labels reversed", borderline)):
        supporting, _ = read_labels(cases, name, flip)
        measures, criteria = score_retrieval(top, supporting)
        results[label] = {**measures, "agreement_with_older_labels": agreement(top, supporting, old),
                          "criteria": {k: detail for k, (_, detail) in criteria.items()}}
    save("provisional.json", {"labels": name, "borderline": len(borderline), "results": results})
    print(json.dumps(results, indent=1))
    print("PROVISIONAL: AI labels, not the author's. This decides nothing; the baseline stays")


def score(plan: dict) -> None:
    saved = load_saved("top3.json", "Run the count first")
    supporting, digest = frozen_labels(plan, saved["top"])
    old = older_labels()
    retrieval, criteria = score_retrieval(saved["top"], supporting)
    retrieval["agreement_with_older_labels"] = agreement(saved["top"], supporting, old)
    parts = {"count": count_summary(plan, saved["top"]), "labels_sha256": digest, "retrieval": retrieval}
    if (FOLDER / "run.json").exists():
        answers = load_saved("run.json", "")
        if answers["labels_sha256"] != digest:
            raise SystemExit("The run used other labels")
        truth = {**{cell: pages for cell, pages in old.items() if cell not in supporting}, **supporting}
        parts["end_to_end"], more = score_end_to_end(answers["arms"], truth)
        parts["end_to_end"]["blocked_connections"] = answers["blocked_connections"]
        criteria.update(more)
    print(json.dumps({k: v for k, v in parts.items() if k != "labels_sha256"}, indent=1))
    for name, (met, detail) in criteria.items():
        print(f"{name} {'met    ' if met else 'NOT MET'} | {detail}")
    parts["criteria"] = {k: {"met": bool(met), "result": detail} for k, (met, detail) in criteria.items()}
    write_record({**parts, "decision": decide(criteria)}, saved["model"])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = {"probe": probe, "count": count, "freeze-labels": freeze_labels, "run": run, "score": score, "provisional": provisional}
    parser.add_argument("command", choices=tuple(commands))
    commands[parser.parse_args().command](read_json(PLAN))


if __name__ == "__main__":
    main()
