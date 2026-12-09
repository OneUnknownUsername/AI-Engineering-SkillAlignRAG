# Week 5 Model Selection Decision Record (MSDR): SkillAlign-RAG

Version 0.1 (draft: Part A complete; Parts B and C pending) | Date: 2026-12-09 | Owner: project author (jr-teoh)

Labels: **Observed**, **Inferred risk**, **N.V.** (Not Verified), **Not Tested**, **Pending evaluation**. Evidence IDs (EV01–EV09) are listed in [Section 3](#3-candidate-evidence).

## 1. Decision Context and Traceability

| Field | Response / evidence |
| :--- | :--- |
| Project / task | SkillAlign-RAG, for UTM SAIAH lecturers and programme coordinators. AI task: for one course, skill and evidence level (CLO, Taught or Assessed), read the top 3 retrieved course passages and classify the skill as **Supported** or **Not Found**, copying a verbatim quote for Supported. Required capability: an instruction-following text LLM that returns strict JSON. This record selects that LLM (the **Language Model Service** in the architecture). |
| Topic 2 traceability | **FR3 / RAI1:** every Supported result needs a verbatim span with `doc_id` and page. **NFR2:** Macro-F1 ≥ 0.80 (EC1). **NFR1:** p90 < 3,000 ms per evidence-level query (EC7). **NFR3:** < US\$0.50 per 100 queries (EC7). **RAI3:** no course files or personal data sent to unauthorised external model APIs. Architecture: routed per-level model calls (ADR 1), verified after generation (ADR 2); inference on the university B200 allocation ([architecture decisions](week2_architecture_decisions.md)). |
| Topic 3 output | `data/pipeline_v1/course_documents/prepared_text.jsonl` (1,411 page records, kept local) with its matching [`pipeline_manifest.json`](../data/pipeline_v1/course_documents/pipeline_manifest.json) (2026-11-21, commit `8faf0bc`). **Observed 2026-12-09:** the local file's SHA-256 (`f5ea2a6520aa…`) matches the manifest. |
| Topic 4 gate | **GO WITH CONDITIONS** ([Week 4 report, Section 8](week4_data_quality_report.md#8-quality-gate-decision)): local use for V1 retrieval and evaluation, not publication. Conditions 1 (SAIA2113 CI) and 2 (`outputs/` rebuilt) were met on 2026-11-21. Condition 3, prepared course text stays local, applies to model access (H1). |
| Permitted evaluation input | The audited output above, used only on the B200 node. Committed evaluation files hold references (`doc_id`, page) and labels, not course text. Residual risks: unredacted staff names, OCR errors, possible under-retrieval of Malay content; document versions and written permission N.V. |
| Required input and output | Input: text only (a system prompt plus a JSON message with the course, skill, level and up to 3 passages), ≤ 12,000 prompt tokens. Output contract: `{"c":"Not Found"}` or `{"c":"Supported","r":<rank 1–3>,"q":"<verbatim quote>"}`, ≤ 128 new tokens, greedy decoding ([`src/llm_judgement_service.py`](../src/llm_judgement_service.py)). |

## 2. Build / Buy / Adopt / Adapt Position

Capability: JSON classification with verbatim quoting. Access/hosting: local inference on the B200 node. Adaptation: none at this stage.

| Decision path | Current judgement | Evidence / reason |
| :--- | :--- | :--- |
| Build | **Exclude** | There is no labelled training set; the 108 labelled cells are needed for evaluation. Pretrained instruction models already have the capability. |
| Buy / consume | **Exclude** | A hosted API would send course text off the university node, which breaks Topic 4 condition 3 and RAI3 (EV06). Kept as documentary Candidate C. |
| Adopt | **Selected** | Pretrained open-weight instruction model, unchanged weights, run locally. **Observed:** the pipeline already runs this way (EV07). |
| Adapt | **Defer** | No persistent capability gap shown yet; reconsider fine-tuning/PEFT only if Part B or later evaluation shows a gap that prompting cannot fix. |

## 3. Candidate Evidence

| Candidate inventory | A | B | C |
| :--- | :--- | :--- | :--- |
| Exact model ID / revision | `Qwen/Qwen2.5-14B-Instruct` @ `cf98f3b3bbb457ad9e2bb7baf9a0125b6b88caa8` | `microsoft/phi-4` @ `2db69c1c3e91a05d2c64a3185acfbaf36f744e25` | `gemini-3.8-flash` (provider "Stable" alias; no pinnable revision) |
| Developer; task; input/output | Qwen team (Alibaba Cloud); instruction-tuned LLM, 14.7B; text → text | Microsoft Research; instruction-tuned LLM, 14B; text → text | Google; hosted multimodal LLM; text, image, video, audio, PDF → text |
| Access path / runtime / provider | Local `transformers`, BF16, on the B200 MIG `2g.45gb` slice | Local `transformers`, BF16, same slice | Gemini API (Google AI Studio), hosted |
| Licence and service terms | Apache-2.0; not gated | MIT; not gated | Proprietary; Gemini API Additional Terms |
| Official source / evidence ID / date checked | EV01, 2026-12-09 | EV02, 2026-12-09 | EV03–EV05, 2026-12-09 |
| Test status | Planned (Part B) | Planned (Part B) | Not Tested: rejected at H1 |

| ID | Evidence source | Purpose |
| :--- | :--- | :--- |
| EV01 | [Qwen2.5-14B-Instruct model card at `cf98f3b`](https://huggingface.co/Qwen/Qwen2.5-14B-Instruct/tree/cf98f3b3bbb457ad9e2bb7baf9a0125b6b88caa8) and Hugging Face Hub record (14,770,033,664 parameters) | Identity, capability, licence |
| EV02 | [phi-4 model card at `2db69c1`](https://huggingface.co/microsoft/phi-4/tree/2db69c1c3e91a05d2c64a3185acfbaf36f744e25), its `config.json` and Hub record (14,659,507,200 parameters) | Identity, capability, licence |
| EV03 | [Gemini 3.8 Flash model page](https://aistudio.google.com/docs/models/gemini-3.8-flash) | Identity, capability |
| EV04 | [Gemini API Additional Terms of Service](https://aistudio.google.com/docs/terms) (effective 2026-03-23) | Data handling |
| EV05 | [Gemini API pricing](https://aistudio.google.com/docs/pricing) | Cost |
| EV06 | [Week 4 report](week4_data_quality_report.md), Sections 6 and 8 | Gate, rights, privacy |
| EV07 | Reference run `outputs/reference_run_2026-11-21_8faf0bc` (local; counts and timings only) | Observed behaviour of A |
| EV08 | [`src/llm_judgement_service.py`](../src/llm_judgement_service.py) | Local-only model client |
| EV09 | `nvidia-smi -L` on `ai-gpu-01`, 2026-12-09: B200 MIG `2g.45gb`, 47.5 GB (EV07 hardware record) | Compute limit |

## 4. Seven-Axis Comparison

| Axis | A: Qwen2.5-14B-Instruct | B: phi-4 | C: Gemini 3.8 Flash |
| :--- | :--- | :--- | :--- |
| Data privacy / provider handling | Runs on the node; the client accepts localhost endpoints only (EV08). | Same as A (EV08). | Prompts go to Google. Free tier: content used to improve Google products and may be read by human reviewers; the terms say not to submit confidential information. Paid tier: prompts logged for a limited period (EV04). |
| Lineage / transparency / licence | Apache-2.0; revision pinned; training data described only generally (N.V.) (EV01). | MIT; revision pinned; card lists training-data categories (EV02). | Proprietary; weights and training data not disclosed; version alias set by the provider (EV03). |
| Performance evidence | **Observed (EV07):** 108 cells, 0 generation errors, p90 1,016 ms per cell including retrieval and verification. Accuracy N.V. (ground truth in progress). No comparable public benchmark exists for this task. | General benchmarks in the card only, not comparable to this task. Not Tested yet. | Not Tested (rejected). |
| Functionality required by architecture | Chat template with system role; structured JSON output stated in card (EV01) and Observed in EV07; 32,768-token context. | Chat format with system role; 16,384-token context (EV02); JSON compliance Pending evaluation. | Meets the capability on paper (1M-token context, EV03), but H1 fails. |
| Control / deployment flexibility | Full: pinned weights, offline, fixed decoding. | Full, as A. | Provider controls the version, limits and availability. |
| Cost / TCO evidence | API charge US\$0.00; cost is B200 allocation time (rate N.V.). Observed tokens: 181,093 prompt and 1,410 completion for 108 cells (EV07). | API charge US\$0.00; B200 time measured in Part B. | Free tier at no charge; paid US\$0.75 input and US\$3.75 output per 1M tokens until 2026-12-31 (EV05). |
| Engineering / operational effort | Lowest: already integrated and cached. | Low: same code path; one download (about 29 GB). | High: needs a new external client and removal of the localhost-only control. |

## 5. Hard-Filter Results

**Selection criteria**

| ID / requirement or risk | Hard / soft | Evidence needed | Threshold / priority | Verification stage |
| :--- | :--- | :--- | :--- | :--- |
| H1 / RAI3; Topic 4 condition 3 | HARD | Hosting and data handling | Inference on the university B200 node; course text never leaves it | Before evaluation |
| H2 / FR3 | HARD | Modality and output capability | Text chat model; context ≥ 12,140 tokens; returns the JSON output contract | Before evaluation |
| H3 / Week 2 constraints | HARD | Licence and deployment evidence | Open-weight licence permitting academic use, downloadable without approval or payment; BF16 weights plus the NLI model fit the 47.5 GB slice | Before evaluation |
| H4 / NFR1 | HARD (non-negotiable) | Measured latency | Model-call p90 < 3,000 ms per evidence-level item | During evaluation |
| S1 / NFR2 | SOFT | Task quality score | Prefer higher correct classifications on the 10 items | During evaluation |
| S2 / NFR1, NFR3 | SOFT | Latency and effort | Prefer lower median latency, tokens and integration effort | Before/during evaluation |

**Results**

| Candidate | Hard checks (IDs + evidence) | Outcome | Reason / next action |
| :--- | :--- | :--- | :--- |
| A | H1 PASS (EV08); H2 PASS (EV01, EV07); H3 PASS (Apache-2.0, about 29.5 GB, Observed running on the slice in EV07); H4 Pending evaluation | **Eligible** | Run in Part B. |
| B | H1 PASS (EV08); H2 PASS on documents (EV02), JSON output Pending evaluation; H3 PASS (MIT, about 29.3 GB; EV02, EV09); H4 Pending evaluation | **Eligible** | Download, smoke-test on one input, then run in Part B. |
| C | H1 FAIL (EV04, EV06); H2 PASS (EV03); H3 and H4 not assessed | **Reject** | Course text cannot be sent to an external API; fine-tuning cannot fix this. |

Pre-evaluation eligibility: A and B pass every documentary constraint (H1–H3). H4 stays **Pending evaluation** until Part B.

## 6. Private Mini Evaluation

*Part B.*

## 7. Selected Model and Trade-offs

*Part B.*

## 8. Adaptation / Intervention Decision

*Part B.*

## 9. Revisit / Swap Triggers

*Part C.*

## 10. Decision Version

*Part C.*
