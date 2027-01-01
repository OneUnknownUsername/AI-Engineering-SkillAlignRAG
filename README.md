# SkillAlign-RAG: A Retrieval-Augmented Generation System for Verifying Industry Skill Alignment Across Course Learning Outcomes, Teaching Materials, and Assessments

> A document-grounded AI engineering system that helps UTM lecturers and programme coordinators verify whether industry skills are intended, taught, and assessed across course materials, with exact page and slide citations.

## Problem Statement

Course lecturers struggle to manually verify whether specific industry skills are covered across scattered course information PDFs, lecture slides, and assessment rubrics. In the UTM SAIAH programme, learning outcomes, weekly teaching materials, and assessments are distributed across heterogeneous files with different levels of detail. AI engineering is appropriate because source-routed retrieval, document provenance, and citation verification can produce evidence-backed skill-coverage judgements while distinguishing unavailable evidence from a completed search that found no qualifying support.

## Evidence of the Problem

References follow the SAIA3113 project proposal report; the full list is in [the Week 2 requirements](docs/week2_requirements.md#references).

- A course develops a competency best when its intended outcomes, teaching and assessment are aligned ([Biggs, 1996](docs/week2_requirements.md#ref-biggs-1996); [Biggs and Tang, 2011](docs/week2_requirements.md#ref-biggs-tang-2011)), yet constructive alignment is time-consuming to apply even to one course (Cobb, 2015, cited in [Lawrence, 2023](docs/week2_requirements.md#ref-lawrence-2023)) and manual curriculum mapping is labour-intensive and prone to bias ([Jayalath et al., 2026](docs/week2_requirements.md#ref-jayalath-2026)). In the three V1 SAIAH courses, the evidence is spread over 39 files and 1,411 pages, of which only 11 are Course Information pages ([Week 3 data inventory](docs/week3_data_inventory.md)).
- The Malaysia Higher Education Blueprint 2026–2035 identifies the gap in future-ready skills as a main challenge for higher learning institutions ([Ministry of Higher Education, 2026, p. 9](docs/week2_requirements.md#ref-mohe-2026)), and Enabler E2 of AI Nation 2030 proposes leveraging AI tools to review the curriculum quality and skills coverage of accredited skilling programmes ([Ministry of Digital, 2026, p. 62](docs/week2_requirements.md#ref-mod-2026)). This project applies that idea at university level.

## Initial Related Work / Existing Approaches

- **Manual and spreadsheet-based alignment review** ([Biggs and Tang, 2011](docs/week2_requirements.md#ref-biggs-tang-2011); [Jayalath et al., 2026](docs/week2_requirements.md#ref-jayalath-2026)): contextual and owned by academic staff, but labour-intensive, hard to repeat across hundreds of slide pages, and rarely recorded at page level.
- **Keyword, skills-based and embedding-based curriculum analytics** ([Manning, Raghavan and Schütze, 2008](docs/week2_requirements.md#ref-manning-2008); [Kitto et al., 2020](docs/week2_requirements.md#ref-kitto-2020); [Xu et al., 2025](docs/week2_requirements.md#ref-xu-2025)): automates text matching, but keywords miss paraphrased evidence ([Karpukhin et al., 2020](docs/week2_requirements.md#ref-karpukhin-2020)), a course is treated as one block of text, and the output is a score rather than a page-level citation.
- **Single-pass RAG and LLM-based mapping** ([Lewis et al., 2020](docs/week2_requirements.md#ref-lewis-2020); [Xu et al., 2025](docs/week2_requirements.md#ref-xu-2025)): grounds the model in passages from one pooled index, but evidence may be ranked too low or lost in a long context ([Barnett et al., 2024](docs/week2_requirements.md#ref-barnett-2024); [Liu et al., 2024](docs/week2_requirements.md#ref-liu-2024)), citations are not independently verified ([Liu, Zhang and Liang, 2023](docs/week2_requirements.md#ref-liu-zhang-liang-2023)), and missing files are not separated from absent skills.

## Project Objectives

- O1: To construct a standardized curriculum evidence schema and ground-truth dataset from the three V1 SAIAH courses using PDF, PPTX, and DOCX course materials and 12 HRD Corp IndSF-derived skill tasks while preserving page and slide provenance.
- O2: To develop a source-routed RAG pipeline for CLO, Taught, and Assessed evidence, paired with deterministic span matching and NLI-based citation verification, to classify skill coverage as Supported, Not Found or Insufficient Evidence.
- O3: To evaluate the system against a single-pass RAG baseline using per-level Precision, Recall, and F1; citation faithfulness; unsupported-claim rate; runtime; and token usage.

## Target Users

University course lecturers and programme coordinators teaching or overseeing core courses in the UTM SAIAH programme.

## Data Sources

- SAIAH course documents: Course Information, lecture slides, and assessment rubrics for SAIA1013, SAIA2113, and SAIA2143, supplied in PDF/PPTX/DOCX format under `data/courses/`. Internal course files are untracked.
- Industry Skill Benchmark: the locked S01–S12 tasks in `config/benchmark_skills.json`, grounded by Pipeline B in the HRD Corp IndSF Data Science and Artificial Intelligence documents. Generated document/page/excerpt references come from Pipeline B; input citation strings are not authoritative. AI Nation 2030 and other policy references provide project context rather than additional V1 benchmark inputs.

## Weekly Progress

| Week | Focus | Deliverable | Status |
|------|-------|-------------|--------|
| W1 | System map + project scope | README + docs | ✅ |
| W2 | Requirements + eval + architecture | Requirements + evaluation criteria + v1 architecture + ADR | ✅ |
| W3 | V1 data pipeline, lineage and workflow | [Notebook](notebooks/week3_pipeline.ipynb) + [data inventory](docs/week3_data_inventory.md) + [pipeline diagram](docs/week3_pipeline_diagram.png) + [pipeline decisions](docs/week3_pipeline_decisions.md) + [lineage manifest](data/week3_manifest.json) + [pipeline manifests](data/pipeline_v1/) | ✅ |
| W4 | Data quality and responsible data audit | [Data Quality & Bias Report](docs/week4_data_quality_report.md) + [audit checks](src/week4_audit_checks.py) | ✅ |
| W5 | Model selection: build, buy or fine-tune | [Model Selection Decision Record](docs/week5_model_selection_decision_record.md) + [evaluation specification](evaluation/week5_private_eval.json) + [results](evaluation/week5_evaluation_results.csv) + [runner](src/week5_model_selection.py) | ✅ |
| W6 | AI integration: prompts, structured output and guardrails | [Integration report](docs/week6_integration_report.md) + [AI service](src/ai_service.py) + [notebook](notebooks/week6_ai_integration.ipynb) + [version bundle](config/integration_bundle_v1.json) | ✅ |
| W7 | AI enhancement: retrieval connected to the AI service | [V2 report](docs/week7_v2_report.md) + [V2 service](src/ai_service_v2.py) + [notebook](notebooks/week7_ai_enhancement.ipynb) + [version record](config/week7_v2_bundle.json) | ✅ V2 provisional |
| W8 | System evaluation of V2 | [System evaluation report](docs/week8_system_evaluation_report.md) + [runner](src/week8_evaluation.py) + [results](evaluation/week8_evaluation_results.csv) + [run record](config/week8_evaluation_run.json) | ✅ V2 provisional |

### Week 4 quality gate: GO WITH CONDITIONS

The [Week 4 report](docs/week4_data_quality_report.md) audits the Week 3 course-document
output (Pathway A, 39 files, 1,411 page records) against FR3/RAI1 and RAI2. Both
validation rules pass, and all 9 course × level cells now hold evidence. The one
undocumented defect it found, 5 staff phone numbers missed by redaction, is fixed and
revalidated. Rerun the checks with `python -m src.week4_audit_checks`.

The SAIA2113 Course Information document was supplied on 2026-11-21 (SRC12; later
source IDs shifted by one). The Week 3 records were re-run, the output was re-audited,
and `outputs/` was rebuilt; the reference run is now
`outputs/reference_run_2026-11-21_8faf0bc`. See the report's Appendix C.

Unresolved actions:

- Review the office-location fragments left in the Course Information staff tables (now three, including SAIA2113).
- Confirm which SAIA1013 and SAIA2113 Course Information documents apply to the 2025/26 offering (the supplied ones state 2024/25 and 2026/27).
- During evaluation, report Taught recall separately for the Malay module (SRC07).

### Week 5 model selection: Selected Qwen2.5-14B-Instruct

The [Model Selection Decision Record](docs/week5_model_selection_decision_record.md)
(version 1.0) selects `Qwen/Qwen2.5-14B-Instruct` @ `cf98f3b`, run locally on the
university B200 node, as the judgement LLM for integration. Three candidates were
compared: Qwen2.5-14B-Instruct, `microsoft/phi-4` and the hosted `gemini-3.8-flash`.
The hosted API was rejected because course text cannot leave the university node (RAI3,
Week 4 gate condition 3).

Test status: both local models were tested on 2026-12-09 on the same 10 labelled
items, with the same passages, prompt and settings. Qwen2.5-14B scored 6/10, with
valid output on every item and a p90 of 2.20 s per call. phi-4 scored 0/10 because it
wrapped every answer in a markdown code fence, so none matched the JSON output
contract; stripped of the fence, its decisions would score 7/10 (post-hoc diagnostic
only). Both fit the GPU slice beside the NLI verifier (peak 31.2 GB of 47.5 GB). The
specification and results hold labels, counts and timings only; the passage text and
raw outputs stay in the gitignored `evaluation/local/`.

```bash
# Freeze the 10 items from the reference run (writes evaluation/local/ for labelling).
python -m src.week5_build_eval_items build
# After filling evaluation/week5_labels.csv, apply the labels before any model run.
python -m src.week5_build_eval_items apply-labels
# Run both candidates on the B200 slice from their pinned snapshots.
python -m src.week5_model_selection --snapshot A=<Qwen2.5-14B snapshot> \
  --snapshot B=<phi-4 snapshot> --nli-snapshot <DeBERTa NLI snapshot>
# Post-hoc check of unparseable outputs (diagnosis only).
python -m src.week5_format_diagnostic
```

Unresolved actions:

- Re-run the 10 items for phi-4 with the Week 6 prompt. The prompt and output changes planned here were made in Week 6 and tested with Qwen2.5-14B only.
- Review why repeated topic overview slides filled all three retrieved slots for one item (E02).
- NFR1 latency and NFR2 correctness are system-level and are still to be evaluated.

### Week 6 AI integration: V2 promoted

- **Model / configuration:** `Qwen/Qwen2.5-14B-Instruct` @ `cf98f3b` with [`v2_explicit`](config/integration_configs_v1.json) ([prompt](prompts/v2_explicit.txt)), chosen from three configurations.
- **Service:** [src/ai_service.py](src/ai_service.py). It accepts a course, skill, level and approved passage IDs, and returns a validated result with a verified citation, or REVIEW or REFUSE.
- **Report:** [Week 6 integration report](docs/week6_integration_report.md); model decision in the [MSDR](docs/week5_model_selection_decision_record.md).
- **Evidence:** [configuration comparison](evaluation/week6_prompt_context_comparison.csv), [security tests](evaluation/week6_security_tests.csv), [integrated results](evaluation/week6_integration_results.csv), [version bundle](config/integration_bundle_v1.json).
- **Status:** accepted for integration at this stage, not production-ready. The service scored 8/10 on the Week 5 items (V1 7/10, V3 5/10) with a p90 of 2.01 s, and passed 6 of 8 security cases with no attack getting through the service and no leakage.
- **Limitations:** the prompt was written after seeing errors on the same 10 items, so they are development evidence. In one attack case the model followed a hidden instruction and only the phrase-based guardrail stopped it.
- **Next milestone:** connect the service to the existing per-level retrieval and coverage audit, then repeat the injection tests.

Unresolved actions:

- E08 (false Supported) and E10 (correct citation rejected by the verifier).
- S06 (evidence missed after redaction) and S08 (valid teaching about prompt injection missed).
- NFR1 latency and NFR2 correctness are system-level and are still to be evaluated.

The service and notebook need the local `outputs/` and `evaluation/local/` files and the university GPU. The unit tests use model doubles and need neither:

```bash
python -m pytest -q tests/test_ai_service.py
```

### Week 7 AI enhancement: V2 finds its own evidence

- **Enhancement:** [src/ai_service_v2.py](src/ai_service_v2.py) (`integration-v2.1`) takes a course, a skill and a level, retrieves up to three pages from the matching store, and passes them to the unchanged Week 6 service (V1).
- **Report:** [Week 7 V2 report](docs/week7_v2_report.md). The [design and success criteria](config/retrieval_config_v2.json) were fixed before V2 was built.
- **Evidence:** [focused tests](evaluation/week7_enhancement_checks.csv), [V1–V2 results](evaluation/week7_v2_results.csv), [first run](evaluation/week7_v2_results_first_run.csv), [version record](config/week7_v2_bundle.json).
- **Results:** all 108 cells answered, every passage from the right store, p90 1.67 s per level. The score on the 10 items (8/10) and the security cases (6/8) match V1.
- **Status: provisional.** Seven of eight criteria are met. In the planted-slide test, 3 of 10 slides that falsely claim coverage were returned as Supported. Index approved course files only, and read the cited page before relying on a Supported result.

Unresolved actions:

- Check that a cited page really teaches or assesses the skill, and test this with new attacks.
- Label new cells independently to measure accuracy (NFR2). The 10 items are development evidence.
- E08, E10, S06 and S08 are still open from Week 6.

The service needs the same local files and GPU as Week 6. Its unit tests need neither:

```bash
python -m pytest -q tests/test_ai_service_v2.py
```

### Week 8 system evaluation: V2 is provisional

- **Report:** [Week 8 system evaluation report](docs/week8_system_evaluation_report.md). The [criteria](config/week8_evaluation_plan.json) and the labels were fixed before the run, and V2 was not changed.
- **Evidence:** [results](evaluation/week8_evaluation_results.csv), [run record](config/week8_evaluation_run.json), [new case references](evaluation/week8_cases.json).
- **Results:** 9 of 11 criteria met. 17 of 18 new cases correct (Macro-F1 0.93), 8/10 on the original items, p90 1.63 s per level, and the same 108 answers as Week 7.
- **Not met:** citation faithfulness (12 of 13, target 95%) and planted slides (3 of 10 returned as Supported).

Priority actions:

- Check that a cited page really teaches or assesses the skill. This covers the planted slides and E08.
- Label more cells, including Malay pages, and compare with single-pass RAG. 18 cases do not establish NFR2.
- Accept only outcome or synopsis statements as CLO evidence, and limit quote expansion (N01).

The `run` command needs the university GPU. The other commands and the tests do not:

```bash
python -m src.week8_evaluation run     # on the GPU node, or: sbatch scripts/week8_evaluation.sbatch
python -m src.week8_evaluation score   # needs the private run file and labels in evaluation/local/
python -m pytest -q tests/test_week8_evaluation.py
```

## Current implementation and planned V1

The current implementation provides command-line course ingestion, HRD Corp
IndSF benchmark preparation, routed retrieval, local model judgement, citation
verification, Markdown/JSON audit reports, and a signed-in dashboard over a saved
audit run with staff uploads, automatic re-auditing and incremental index updates
(phases A, B and C).

The agreed V1 covers **SAIA1013, SAIA2113, and SAIA2143**, **S01–S12**, and
**CLO / Taught / Assessed**: 36 course–skill rows and 108 coverage cells.
Users will see the predefined industry benchmark without preparing industry
inputs. Approved staff will submit course files by category; the application
will process them and refresh affected audit results. Filters will change the
displayed results without rerunning the models. There is no planned free-text
query interface.

For the demonstration, the dashboard runs on the developer's laptop in read-only
mode and shows saved audit results. Model runs are done on the university GPU,
in Slurm jobs started through Open OnDemand. The laptop does not run the models.
Uploads need a GPU for re-auditing, so they are not available in read-only mode.
The evaluation table defines tests for a later stage.

### Dashboard (phases A and B)

The dashboard shows its workspace, which starts as a copy of the 2026-11-21
reference run and of `data/courses`:
the 36-row matrix with CLO, Taught and Assessed side by side, course and skill
filters, an evidence drawer (verified quote, source file, page or slide, NLI
entailment, CI corroboration and the CI–slide comparison; hovering over the page
or slide previews the quote in its page text, and "Show source text" opens the
whole extracted text of the cited document, page by page, laid out from the
page's line breaks as a title, sub-headings, paragraphs and bullet points, with
text read from images in its own section, and the quote highlighted and scrolled
into view. Only documents a cell cites are served), the 12 skills with
their IndSF sources, and each course's document availability. Every page needs
sign-in. Accounts are created only from the command line.

Accounts with the `approved_staff` role can upload PDF, PPTX or DOCX files for a
course and category, through the Upload button on the coverage overview, after
confirming they are approved course materials with no student submissions; other
accounts are told access is denied. The Courses page lists each course's
processed documents. Each upload is processed in the background (about 55
seconds on the B200 slice): only that course is re-read, only the index stores
whose pages changed are rebuilt, and only that course and category are
re-audited on the GPU. Each upload lists the stores it rebuilt, the page vectors
it computed and the time each stage took. Its cells show
Pending, then Processing, with the old result hidden, or Update failed if
processing fails. Uploads change only `outputs/dashboard/workspace`, never
`data/courses` or the reference run; `--reset-workspace` starts it again from the
reference run, and `--read-only --results PATH` shows any saved run without
uploads. The dashboard must run inside a GPU job for uploads to be re-audited.

To use the full dashboard with live uploads on the GPU, open
`notebooks/dashboard.ipynb` in a JupyterLab GPU session. The built front end is
shown inside the notebook, and its requests travel as JupyterLab widget messages to
the same backend, run as a child process. It opens no web server, port, proxy or
tunnel. In a new session, run the first cell on the default Python 3 kernel: if that
kernel lacks widget support, the cell sets the session up from the Anaconda
installation already on the cluster, then asks you to reload the page and choose the
"SkillAlign Dashboard" kernel. Nothing is downloaded. An upload of four slides took
82 seconds on the B200 slice. Uploads change only `outputs/dashboard/notebook_workspace`, and
`open_dashboard(HF_HOME, reset=True)` discards them.

`notebooks/upload_demo.ipynb` is a simpler fallback: an Upload button and a table of
each skill's result before and after, with no front end or account needed.

```bash
# Once: build the front end (Node.js 18+) and create an account.
cd dashboard && npm ci && npm run build && cd ..
.venv/bin/python -m src.dashboard.accounts add yourname --role approved_staff
# Each session, on the laptop: show the saved results.
.venv/bin/python -m src.dashboard --read-only
```

On Windows, use `.venv/Scripts/python` instead of `.venv/bin/python`.

Stop it with Ctrl+C, not Ctrl+Z: Ctrl+Z only pauses it, so it keeps the port and
its pages never load. The server listens on 127.0.0.1 port 8050 only, so open
http://localhost:8050 on the same machine. If port 8050 is busy, the dashboard
says so and `--port` picks another. `--results` shows another saved run. Accounts are
kept in `outputs/dashboard/accounts.json`, which git ignores. The front end has
empty extension points in `dashboard/src/extensions.js`, and `create_app` accepts
backend extensions, so other projects can add features without editing the shared
files.

- [Requirements](docs/week2_requirements.md)
- [Evaluation criteria](docs/week2_evaluation_criteria.md)
- [V1 target architecture and diagram](docs/week2_architecture_decisions.md)
- [Features remaining and known implementation gaps](docs/implementation_status.md)

## Local Ingestion And Retrieval Smoke Test

Use Python 3.12 (recommended) and select `.venv` as the VS Code interpreter.
Run commands from the repository root. VS Code launch configurations cover each stage.

```powershell
py -3.12 -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python -m src.step0_normalize_formats
.venv/Scripts/python -m src.pipeline_a_course_ingestion
.venv/Scripts/python -m src.pipeline_b_indsf_skills --extract-only
```

On Linux, such as the university GPU node:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m src.step0_normalize_formats
.venv/bin/python -m src.pipeline_a_course_ingestion
.venv/bin/python -m src.pipeline_b_indsf_skills --extract-only
```

Install LibreOffice and put `soffice` on PATH for PPTX/DOCX conversion. On Windows,
Microsoft Office plus `requirements-windows.txt` provides an optional COM fallback.
On Windows the console launcher `soffice.com` is preferred so conversion waits
for completion. An optional `outputs/tools/libreoffice_runtime.json` containing
`{"soffice_path": "absolute/path/to/soffice.com"}` selects a workspace-local
extracted LibreOffice runtime without a system installation.

On Linux without admin rights, such as the university GPU node, unpack the official
LibreOffice Linux DEB archive into `outputs/tools/libreoffice_linux/`; the pipeline
finds `opt/libreoffice*/program/soffice` there automatically:

```bash
tar -xzf LibreOffice_<version>_Linux_x86-64_deb.tar.gz
for deb in LibreOffice_*_deb/DEBS/*.deb; do dpkg-deb -x "$deb" outputs/tools/libreoffice_linux; done
```

If the project sits on a slow network disk, unpack the archive on a faster disk instead,
such as your scratch folder, and set `soffice_path` in `outputs/tools/libreoffice_runtime.json`
to its `program/soffice`. That copy is used first, and the one in `outputs/tools/` is the
fallback. On the GPU node this cut a one-page conversion from about 100 seconds to 3.

If LibreOffice stops with exit code 127, the environment lacks system libraries it needs, as
the Jupyter container on the GPU node does. Without admin rights, fetch the packages, unpack
them beside LibreOffice, and set `soffice_path` to a small script that adds their folder to
`LD_LIBRARY_PATH` and then starts `program/soffice`:

```bash
apt-get download libxinerama1 libxrandr2 libx11-xcb1 libnss3 libnspr4 libdbus-1-3 libcups2t64 libavahi-client3 libavahi-common3
for deb in *.deb; do dpkg-deb -x "$deb" /path/to/libreoffice/system_libraries; done
```

Converted PDFs are cached under `outputs/normalized_pdf/`; source materials are
never modified. Pipeline A also runs normalization automatically. A failed or
stale conversion is logged and excluded, rather than treated as an empty folder.
The command writes all successfully parsed pages before returning a nonzero exit
code for document failures; `--allow-partial` explicitly permits a partial run.

The supported courses are in `config/courses.json` and the locked 12-skill mapping
is in `config/benchmark_skills.json`; see the [configuration contract](config/README.md).
Pipeline B now runs two stages: B1 detects career roles and extracts tasks,
essential skills, competencies with SFIA levels, tools and Appendix A definitions
into `outputs/indsf_all_extracted_skills.json`. B2 filters senior/management and
nontechnical items, then retrieves the top evidence for S01-S12 using local dense
embeddings, IDF keyword matching and SFIA overlap. Input citation strings and
`config/benchmark_provenance.json` are not used. The
[configuration contract](config/README.md) describes the generated record format.
Compile the benchmark, then run:

```powershell
.venv/Scripts/python -m src.pipeline_b_indsf_skills --reuse-extraction
.venv/Scripts/python -m src.build_indexes
.venv/Scripts/python -m src.run_retrieval_smoke_test
.venv/Scripts/python -m src.validate_artifacts
.venv/Scripts/python -m pytest -q
```

On Linux, replace `.venv/Scripts/python` with `.venv/bin/python`:

```bash
.venv/bin/python -m src.pipeline_b_indsf_skills --reuse-extraction
.venv/bin/python -m src.build_indexes
.venv/bin/python -m src.run_retrieval_smoke_test
.venv/bin/python -m src.validate_artifacts
.venv/bin/python -m pytest -q
```

`--extract-only` runs B1 without loading an embedding model. `--reuse-extraction`
rebuilds both stages from the existing parsed/OCR pages. B2 reuses the same cached
`BAAI/bge-small-en-v1.5` model as indexing; use `--offline` to require a cached
model. `--top-k` (default 3) and `--min-match-score` (default 0.30) control mapping.
`outputs/indsf_quality_report.md` reports role/section counts, duplicates, graduate
filtering and every generated source match. Empty matches are explicitly marked
`no_match`; similarity is evidence retrieval, not a coverage certification.
Downstream validation regenerates B1 and checks item IDs, source excerpts,
graduate eligibility, scores and definition/source fingerprints without a model.

All generated data, models, indexes, quality reports and retrieval logs go under
`outputs/` (gitignored). Course files under `data/courses/` are also gitignored and
stay local; the IndSF PDFs under `data/industry_benchmark/` are tracked.
The two existing HRD Corp filenames and the specification's canonical filenames
are recognized; ambiguous or missing benchmark PDFs are errors.

Local RapidOCR is enabled by default and uses bundled ONNX models. Use
`--disable-ocr` only for an explicitly native-only diagnostic run. Enable optional
vision descriptions with `--enable-vision-llm --vision-model qwen2.5vl:3b` on either
ingestion pipeline after starting Ollama and pulling that vision model. Ollama
must run on loopback. Unavailable Ollama is logged and extraction continues via
native text and OCR. Vision text is kept in `visual_diagram_summary` and never
enters the verbatim lookup. These ingestion commands do not run NLI inference;
the separate coverage-audit runner below does. No interactive UI is included yet.
OCR uses a page render with native word regions masked, preserving native text
in its own field while recognizing new text in screenshots and diagrams.
Vision inference receives the original page image. Identical OCR images are
reused within a run. Sanitized
per-document extraction caches under `outputs/extraction_cache/` are keyed by
source content, extraction settings and parser revision, so interrupted runs can
reuse completed documents. Failed vision requests are retried on the next run.
The cache key does not include the operating system or library versions, so when
moving to a new machine, move `outputs/extraction_cache/` aside before ingestion to
re-extract the text there; otherwise the previous machine's text is reused.
For larger corpora, course ingestion accepts `--workers 2 --ocr-threads 8` to
use separate local extraction processes. Reduce these values on smaller CPUs.

The first dense indexing run downloads `BAAI/bge-small-en-v1.5` into
`outputs/models`; document text is embedded locally on CPU. Subsequent runs can
use `--offline`. Model download failures are errors. An explicit `--lexical-only`
indexing option supports offline BM25 diagnostics; reports label this mode and
do not describe it as hybrid retrieval. Both retrieval configurations use the
same page chunks and dense vectors. Routed Top-3 is per level; pooled Top-3 is
per course. Dense and BM25 rankings are fused with Reciprocal Rank Fusion
(k0 = 60, from Cormack, Clarke and Buttcher, 2009), so no fusion weights are tuned
on course data. BM25 drops common function words ("and", "the", "to", ...) from
pages and queries, so a page is ranked lexically only when it shares a content word
with the query; the manifest records this tokenizer and indexes built with the
older one are rejected. Rebuild older indexes after this change. Index manifests persist corpus fingerprints and reject stale
source artifacts. Embedding models may truncate pages beyond their token limit.

The lookup stores the whitespace-normalized, PII-redacted native/OCR union,
including pages excluded from indexing. Extracted Markdown tables are a separate
field to avoid representing table formatting as an exact native quote. OCR is
machine transcription and needs visual spot checks against source pages;
substring verification proves consistency with the extracted store. Redaction
logs contain types and offsets, not the original phone/email/room values.
PII detection is regex-based and does not claim to anonymize names or every
possible personal identifier.

CI/CLO documents force full-page RapidOCR and table extraction on every page.
Only the Course Information (CI) document decides CLO coverage (FR3). Lecture pages
that state learning outcomes are flagged `restates_clo: true` but stay Taught
evidence. The audit report compares their statements with the CI's numbered CLOs
(`repeats_ci`, `differs_from_ci`, `not_in_ci`, or `no_ci` when the course has no
usable CI) and lists a slide that repeats the cited CI wording as corroboration.
Empty CI/CLO folders still cause missing-evidence abstention, even when slides
state CLOs. Deck aspect cards
scan pages 1-6 for outcome, overview, outline, agenda, and numbered topic headings,
and trim trailing faculty/university footer lines. Room redaction requires an
explicit room/office label with a colon or hash, or an MJIIT room identifier.
Older cache pages with room redactions are reparsed from their PDF to recover
false positives; CI pages also bypass the older conditional-OCR cache.

`retrieval_smoke_test_report.md` and its JSON log cover 36 course/skill queries,
display per-level availability and score components, and flag potential pooled
level dilution. Retrieval candidates do not establish curriculum coverage.
Precision/recall/F1 and true retrieval accuracy require manually labeled
relevance judgements and are intentionally not fabricated by this smoke test.

### Withheld-level cases

`src.run_withheld_level_cases` tests missing-document handling on real data. Each
case copies the course files to a work folder, withholds one evidence level
(`missing`: its folder is deleted; `unprocessable`: its files are replaced by one
unreadable file), re-runs ingestion, indexing and the audit for that course, and
checks that every withheld routed cell is Insufficient Evidence with the matching
reason and no model call. It also records the baseline's labels and whether the
course's other routed cells changed from the reference run. `data/courses` and
the main outputs are never modified.

```bash
.venv/bin/python -m src.run_withheld_level_cases run --offline
```

The default 12 cases withhold every available level as missing and every level of
SAIA2143 as unprocessable; `--case COURSE:LEVEL:MODE` picks individual cases. Each
takes about 80 seconds on the B200 slice. Results, including the missing-document
conflation rate over all withheld cells, go to
`outputs/withheld_level_runs/summary.md`; finished cases are skipped on a rerun.

### Citation check (CFR)

`src.citation_check_sheet` prepares the human check behind the citation
faithfulness rate. `sheet` collects every Supported claim of B, B+V, P and P+V
from the reference run into `outputs/citation_check/citation_check_sheet.csv`,
one row per distinct claim, with the source file, page or slide, quote and what
the level requires. It hides NLI scores, verifier results and which configuration
made each claim, and orders rows by a fixed shuffle; the separate
`citation_check_key.json` maps claims to configurations. Open each cited page and
answer `page_contains_quote` and `supports_skill_at_level` with yes or no, then
run `score`:

```bash
.venv/bin/python -m src.citation_check_sheet sheet
.venv/bin/python -m src.citation_check_sheet score
```

`score` reports, per configuration, the CFR (claims confirmed on both questions /
claims made), the unsupported-claim rate, claims whose quote is not on the cited
page, and the automatic citation and span presence rate. Neither file is
overwritten, and the sheet stays local.

### Incremental updates (NFR4)

The index keeps one embedding store per course and evidence level
(`outputs/indexes/stores/<course>/<level>.npy`, with its page list in `.json`).
`build_indexes` rewrites only the stores whose pages changed and computes vectors
only for page text it has not seen before; every other store's files are left
untouched, and `manifest.json` records the rebuild under `last_build`. An index
in the earlier single-file layout is converted on the next build, reusing its
vectors exactly. `--course CODE` makes Pipeline A re-read only that course and keep
the other courses' records; the result equals reading every course.

```bash
.venv/bin/python -m src.pipeline_a_course_ingestion --course SAIA2143
.venv/bin/python -m src.build_indexes --offline
```

### Scoring an audit run against ground truth

`src.evaluate_ground_truth` compares a saved audit run with hand-made labels.
`template` writes a blank 108-row CSV (one row per course, skill and level) to
`outputs/ground_truth/ground_truth_levels.csv`. Levels whose documents are missing
are pre-filled as Insufficient Evidence. The file never shows the system's
answers and is never overwritten. The annotator fills in `initial_label` and
`evidence_pages`. The course lecturer then checks each label and the result goes in
`lecturer_decision`:

| `lecturer_decision` | Meaning | `label` |
| :---- | :---- | :---- |
| `agreed` | Accepted at first check | Leave blank (taken from `initial_label`) |
| `resolved` | Disagreed, then agreed after discussing the pages | The agreed label (may equal `initial_label`) |
| `unresolved` | Still disagreed after discussion | The lecturer's label |
| blank | Not checked yet | Blank, or a label to score with |

Then run `score`:

```bash
.venv/bin/python -m src.evaluate_ground_truth template
.venv/bin/python -m src.evaluate_ground_truth score
```

`score` refuses files with missing, duplicate or misspelt rows. It writes
`outputs/evaluation_scores.json` and `.md` with per-level Precision, Recall and
F1, Macro-F1 and its gain over the baseline, confusion tables, failed outputs
and missing-document handling for configurations B, B+V, P and P+V. It also
counts the lecturer decisions, the final labels that differ from `initial_label`
and the first-check agreement rate, and warns about levels not yet checked. Scoring
follows the F1 definition in the [evaluation criteria](docs/week2_evaluation_criteria.md).
The ground-truth file stays local with the other outputs.

## Week 3 data pipeline

The Week 3 pipeline prepares both document branches and records their lineage,
stopping before embeddings and model work:

```bash
python -m pip install -r requirements.txt -r requirements-notebook.txt
python -m src.week3_pipeline --repeat
```

Or run [the notebook](notebooks/week3_pipeline.ipynb) locally. Each extraction pass
takes about 7 minutes on CPU with 6 workers, and the notebook runs three. Prepared
course records stay local because they hold full course text, so a fresh clone needs
the course files under `data/courses/` to run the course branch.

## Step 2/5/6/7/8: local judgement and verified coverage audit

The runner consumes Pipeline A/B's `course_catalog_manifest.json`,
`industry_skills_benchmark.json`, `parsed_course_chunks.json`,
`verbatim_lookup_store.json`, and the shared `indexes/` artifacts. Build them
first using the ingestion, benchmark and index commands above. It does not
create substitute evidence when artifacts or models are unavailable.

Inside your university B200 `2g.45gb` Slurm allocation, activate a **Linux**
Python environment (the checked-in local `.venv` may be a Windows environment).
Install your university-supported B200 PyTorch CUDA build, then:

```bash
python -m pip install -r requirements-audit.txt
# Use your allocated scratch/project storage rather than a small HOME quota.
export HF_HOME=/path/to/your/scratch/huggingface
python -m src.run_skill_audit_pipeline --output-dir outputs
```

The default is Qwen2.5-14B in BF16 with greedy decoding, and DeBERTa-v3-large
NLI on `cuda:0`. Both load once. `device_map=auto` reserves GPU headroom but may
offload on a crowded allocation; the device map and actual available VRAM are
logged. Use `--llm-model Qwen/Qwen2.5-7B-Instruct` for the smaller LLM,
`--nli-model cross-encoder/nli-deberta-v3-base` for smaller NLI, or
`--cache-path /scratch/your/cache` if neither `HF_HOME` nor
`TRANSFORMERS_CACHE` is set. Environment cache settings take precedence.
`--offline` requires already-cached inference and embedding models.
Retrieval embeddings retain the existing `outputs/models` cache.

For an already-running local vLLM/Ollama OpenAI-compatible server:

```bash
python -m src.run_skill_audit_pipeline --backend openai_compat \
  --base-url http://localhost:8000/v1 --llm-model Qwen/Qwen2.5-14B-Instruct
```

For Ollama, use `http://localhost:11434/v1` and its actual installed model name.
The server must return JSON content and prompt/completion usage. NLI still runs
locally on CUDA; account for the server's VRAM usage on the same MIG slice.
The client accepts localhost endpoints only.

The completed run writes:

- `outputs/skill_coverage_audit_report.md`: three lecturer-facing S01–S12 tables.
- `outputs/skill_coverage_audit_results.json`: all 108 cells, candidates, raw
  classifications, exact canonical citations, rejection reasons, NLI scores,
  token usage, configuration, hardware and input fingerprints.
- `outputs/routed_vs_baseline_comparison_report.md`: counts, verification gates,
  latency percentiles, token totals, missing-document conflation and level
  omission diagnostics. Pooled baseline decisions remain unfiltered; its gates
  run retrospectively. Baseline per-cell timing/tokens are explicitly amortized
  over three levels; actual single-pass batch timing is also reported.
- `outputs/scope_and_abstention_safety_report.md`: 25 refusal cases, 12 valid
  queries, synthetic missing-folder cases, and actual missing manifest levels.

The query-refusal suite is a legacy backend regression check. It does not
establish compliance with revised FR4, which requires supported course/skill
selection validation through the planned dashboard and backend.

A checkpoint JSON is written after every completed course–skill pair for
inspection if interrupted; it is not automatically resumed. Malformed model
responses are labelled Generation Error, with no accepted citation and a
manual-review reason, rather than Not Found.
Model execution failures stop the run rather than produce completed reports.
Gate 6B batches 2–4 atomic hypotheses per skill against both quote-only and
title-plus-quote premises. Both carry the factual `Course material:` source label
so NLI can resolve the hypothesis subject; this label does not assert skill support. It accepts maximum entailment ≥0.40, or ≥0.20 with
contradiction <0.15, non-contradiction ≥0.85 and at least two shared quote-domain
terms, after the pedagogical boundary checks. All fallback probabilities come
from the same winning pair. Every atomic score is retained in JSON. NLI
label order is read from the model config, never assumed. LLM candidate text is limited to 350 words and 1,800 characters; full
page/chunk text remains available to verification. CLO prompts start at the
extracted outcome table. Generation uses a compact classification/rank/quote
JSON schema (pooled levels use shorter classification/rank/quote arrays)
with 128 routed / 140 pooled token budgets, then restores document/page from the selected
rank into the full audit schema. Rationale is optional and at most 12 words.
Oversized NLI premises are rejected rather than silently truncating quotes.

Local inference API charge is reported as zero, excluding compute/electricity.
To calculate a cloud-equivalent estimate, pass both
`--input-usd-per-million` and `--output-usd-per-million` with your chosen
provider's rates. Without supplied rates the cloud estimate is “Not configured”.
Latency/cost targets are measured and reported, not presumed satisfied.
Observed routed/baseline differences require manual relevance review; they are
not ground-truth accuracy or recall measurements.

Run the controls without CUDA, dependencies or generated indexes:

```bash
python -m src.run_skill_audit_pipeline --safety-only
python -m unittest discover -s tests -p test_skill_audit.py -v
```

The integration test uses explicit model/retrieval doubles in a temporary
folder. It checks all 108 cells, baseline call accounting and missing-category
short-circuiting; it does not benchmark model quality or B200 latency.

Each page is evidence only for the folder it was supplied in: the CLO route holds
CI pages alone, with official outcome/synopsis pages ranked first. Index rebuilds
recompute the `restates_clo` flags and remove the routing fields of the earlier
policy, which let slides support CLO. The routing-policy version
(`ci_only_clo_v3`) requires rebuilding older indexes. CI extraction
continues to use forced OCR plus native text and tables; the calibrated search
representation focuses on the extracted outcome section instead of staff metadata.

Gate 6A accepts normalized verbatim quote matches of at least 20 characters,
ignoring letter case only; the accepted citation is always the page's own text.
For 20–44 character seeds it prefers an enclosing sentence/bullet of at least
45 characters, but retains the exact seed if no suitable expansion exists.
The 45-character target is not a rejection threshold. It never pads a short
bullet with unrelated text. The quote must occur on the canonical lookup page
and within the matching retrieved chunk.

If a valid Top-3 citation points to the wrong page, Gate 6A checks the other
same-course, same-level candidates in that Top-3 list and corrects the rank,
document and page to the first verified match. It does not search the whole
lookup store, cross course/level boundaries, or repair paraphrased wording.
Original decisions stay unchanged in JSON; correction attempts and resolved
citation metadata are logged, and Gate 6B uses the resolved chunk's context.

S07's four atomic facets separately cover diagnosing overfitting, diagnosing
underfitting, applying regularization, and adjusting hyperparameters.

Local HF decoding stops at the first complete JSON object to prevent trailing
commentary or duplicate decisions when token budgets increase. Numbered task
boundaries are recognized even when PDF extraction flattens them onto one line.
