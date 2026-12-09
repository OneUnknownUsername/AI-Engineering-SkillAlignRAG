# Week 5 Model Selection Decision Record (MSDR): SkillAlign-RAG

Version 0.1 (draft: Part A complete; Parts B and C pending) | Date: 2026-12-09 | Owner: project author (jr-teoh)

Labels: **Observed** (seen in this project's runs or files), **Inferred risk**, **N.V.** (Not Verified), **Not Tested**, **Pending evaluation** (a threshold that can only be measured in Part B). Evidence IDs (EV01–EV10) are listed in [Section 3](#3-candidate-evidence). No course text is quoted, because the repository is public.

## 1. Decision Context and Traceability

**What is being selected.** The **Language Model Service** of the V1 architecture ([architecture decisions](week2_architecture_decisions.md)): the LLM that reads the retrieved passages for one course × skill × evidence level and drafts the judgement. The [Week 2 review checklist](week2_architecture_decisions.md#4-final-v1-architecture-review-checklist) deliberately did not lock in LLM weights; this record makes that choice. The other models stay fixed and are outside this decision. The DeBERTa-v3-large NLI verifier and the `bge-small-en-v1.5` retrieval encoder are both calibrated parts of the verification and retrieval controls (RAI1, NFR2), so changing either would be a separate decision.

| Field | Response / evidence |
| :--- | :--- |
| Project / task | SkillAlign-RAG, for UTM SAIAH lecturers and programme coordinators. **AI task (Pathway A, text classification with grounding):** given a course, one of the 12 IndSF-derived skills, one evidence level (CLO, Taught or Assessed) and the top 3 retrieved page passages, decide **Supported** or **Not Found**. For Supported, the model picks the winning passage and copies a verbatim quote from it. **Insufficient Evidence** is decided *before* the model (scope and document-availability control), and every Supported draft is checked *after* the model by substring matching and NLI (ADR 2). **Required capability:** an instruction-following text LLM that returns strict JSON and copies text exactly. |
| Topic 2 traceability | **FR3 / RAI1:** every Supported result needs a verbatim span with `doc_id` and page; ≥ 95% citation faithfulness, ≤ 5% unsupported claims. **NFR2:** Macro-F1 ≥ 0.80 over the three levels, above the single-pass baseline (EC1). **NFR1:** p90 < 3,000 ms per evidence-level query (EC7). **NFR3:** < US\$0.50 per 100 skill-audit queries (EC7). **RAI3:** no course files, exam keys or personal data sent to unauthorised external model APIs (EC6). **Architecture:** ADR 1 (routed per-level calls, 3 per full audit), ADR 2 (post-generation verification), ADR 3 (scope, abstention and privacy control); Week 2 constraint: inference on the university B200 allocation. |
| Topic 3 output | `data/pipeline_v1/course_documents/prepared_text.jsonl` (Topic 3 Part C output, 1,411 page records; kept local, not published), traced by its [`pipeline_manifest.json`](../data/pipeline_v1/course_documents/pipeline_manifest.json) (generated 2026-11-21, commit `8faf0bc`) and the lineage manifest [`data/week3_manifest.json`](../data/week3_manifest.json). **Observed 2026-12-09:** the local file's SHA-256 `f5ea2a6520aa…` matches the manifest. The model's inputs come from the indexes built from this output in the reference run `outputs/reference_run_2026-11-21_8faf0bc` (local). |
| Topic 4 gate | **GO WITH CONDITIONS** ([Week 4 report, Section 8](week4_data_quality_report.md#8-quality-gate-decision)): the regenerated course-document output may be used locally for V1 retrieval and evaluation, not for publication. Conditions: (1) SAIA2113 CLO shown as Insufficient Evidence until a CI is supplied: *met 2026-11-21*. (2) `outputs/` rebuilt before results are reported: *met 2026-11-21*. (3) Prepared course text stays local: **applies to this decision**, so model inference must run on the university node (hard constraint H1). |
| Permitted evaluation input | The audited course-document output above, used only on the B200 node. In Part B, every candidate receives the same fixed passages for each item; nothing is retrieved live during the comparison. The committed evaluation specification and results hold only references (`course_code`, `skill_id`, level, `doc_id`, page, chunk ID) and labels, never course text; quotes in committed model outputs are replaced by references. **Residual risks (from Week 4):** unredacted staff names, OCR errors, possible under-retrieval of Malay content (SRC07), unverified document versions and written permission (N.V.). |
| Required input and output | **Input:** a system prompt plus one JSON user message `{course_code, skill_id, skill_name, retrieval_query, levels, candidates[≤3]}`, where each candidate holds its level, section title and a contiguous original span (≤ 350 words, ≤ 1,800 characters). The prompt budget is ≤ 12,000 tokens; longer prompts are refused rather than truncated ([`src/llm_judgement_service.py`](../src/llm_judgement_service.py)). **Output contract:** `{"c":"Not Found"}` or `{"c":"Supported","r":1–3,"q":"<exact 40–100 character substring of candidate r>"}`, within 128 new tokens (140 for the pooled baseline's three-level arrays), using greedy decoding. Malformed output becomes a **Generation Error** that needs manual review and never yields a citation. |

## 2. Build / Buy / Adopt / Adapt Position

The decision is split into three parts. **Capability:** JSON classification plus verbatim quoting over supplied passages. **Access/hosting:** local inference on the B200 node. **Adaptation:** none at this stage.

| Decision path | Current judgement | Evidence / reason |
| :--- | :--- | :--- |
| Build | **Exclude** | Training a task-specific or foundation model would need labelled examples far beyond the 108 cells. Those cells are the evaluation ground truth, so training on them would contaminate NFR2 evaluation. The semester timeline and the B200 slice do not allow it, and pretrained instruction models already have the capability needed (Section 4). |
| Buy / consume | **Exclude for course text** | Any provider-hosted API sends prepared course text off the university node. That breaks Topic 4 condition 3, the Week 4 rights finding (use permitted, redistribution not) and RAI3 (EV06). Cost is *not* the reason: even the paid Gemini rate would be about US\$0.13 per 100 cells (Section 4). Kept as documentary Candidate C to show the comparison. |
| Adopt | **Selected path** | Use a pretrained open-weight instruction model with unchanged weights, run locally through the existing `hf_local` path (BF16, greedy). **Observed:** the pipeline already runs end to end this way (EV07). This is the least complex path that can meet FR3/RAI1, because quoting and classification are checked by the deterministic and NLI verifiers rather than trusted. |
| Adapt (fine-tune / PEFT) | **Defer** | No persistent capability gap has been shown yet: the reference run produced 0 generation errors and 0 truncated outputs (EV07). Ground-truth accuracy is not measured yet, and there is no separate governed training set. PEFT/LoRA is reconsidered only if Part B or the Topic 8 evaluation shows a gap that persists after prompt/context fixes (Topic 6), and only with training examples kept apart from the 108 evaluation cells. |

## 3. Candidate Evidence

Three real candidates for the same task. A and B are open-weight models of the same size class (about 14.7B parameters) from different developers; C is the provider-hosted alternative. Identity, revision, licence and gating were read from the official model cards and the Hugging Face Hub API on 2026-12-09.

| Candidate inventory | A | B | C |
| :--- | :--- | :--- | :--- |
| Exact model ID / revision | `Qwen/Qwen2.5-14B-Instruct` @ `cf98f3b3bbb457ad9e2bb7baf9a0125b6b88caa8` (Hub last modified 2024-09-25; **Observed:** the cached local snapshot is this revision) | `microsoft/phi-4` @ `2db69c1c3e91a05d2c64a3185acfbaf36f744e25` (Hub last modified 2026-07-14; card release date 2024-12-12) | `gemini-3.8-flash` (provider "Stable" alias; model page "Latest update: September 2026"; no pinnable revision) |
| Developer; task; input/output | Qwen team (Alibaba Cloud); instruction-tuned causal LM, 14.7B; text in, text out; card states improved instruction following and "generating structured outputs especially JSON" | Microsoft Research; dense decoder-only Transformer, 14B; text in ("best suited for prompts in the chat format"), text out | Google; hosted multimodal model; text, image, video, audio and PDF in; text out; 1,048,576 input tokens |
| Access path / runtime / provider | Local: `transformers` `AutoModelForCausalLM` (`Qwen2ForCausalLM`), BF16, greedy, on the university B200 MIG `2g.45gb` slice (`hf_local` backend) | Local: same `hf_local` path (`Phi3ForCausalLM`, native class, no remote code), BF16, greedy, same slice | Hosted: Gemini API through Google AI Studio (free tier = "Unpaid Services"; paid tier needs a Cloud billing account) |
| Licence and service terms | Apache-2.0; not gated | MIT; not gated | Proprietary; Gemini API Additional Terms (effective 2026-03-23) |
| Official source / evidence ID / date checked | EV01, 2026-12-09 | EV02, 2026-12-09 | EV03–EV05, 2026-12-09 |
| Test status | Planned for Part B (eligible) | Planned for Part B (eligible) | **Not Tested:** rejected at H1 (Section 5) |

**Evidence register**

| ID | Source | Used for |
| :--- | :--- | :--- |
| EV01 | [Qwen2.5-14B-Instruct model card at `cf98f3b`](https://huggingface.co/Qwen/Qwen2.5-14B-Instruct/tree/cf98f3b3bbb457ad9e2bb7baf9a0125b6b88caa8) and Hub API record (licence `apache-2.0`, 14,770,033,664 BF16 parameters, `gated: false`) | Identity, capability, licence, size |
| EV02 | [phi-4 model card at `2db69c1`](https://huggingface.co/microsoft/phi-4/tree/2db69c1c3e91a05d2c64a3185acfbaf36f744e25), its `config.json` (`Phi3ForCausalLM`, 16,384 positions) and Hub API record (licence `mit`, 14,659,507,200 BF16 parameters, `gated: false`) | Identity, capability, licence, size, language scope |
| EV03 | [Gemini 3.8 Flash model page](https://aistudio.google.com/docs/models/gemini-3.8-flash) (`ai.google.dev/gemini-api/docs/models` now redirects to `aistudio.google.com/docs/models`) | Identity, modalities, context |
| EV04 | [Gemini API Additional Terms of Service](https://aistudio.google.com/docs/terms), effective 2026-03-23 | Data handling (H1) |
| EV05 | [Gemini API pricing](https://aistudio.google.com/docs/pricing), no page date | Cost |
| EV06 | [Week 4 report](week4_data_quality_report.md), Sections 6 and 8 | Gate, rights, privacy (H1) |
| EV07 | Reference run `outputs/reference_run_2026-11-21_8faf0bc` (local; commit `8faf0bc`; only counts and timings are reported here) | Observed behaviour of Candidate A |
| EV08 | [`src/config.py`](../src/config.py) and [`src/llm_judgement_service.py`](../src/llm_judgement_service.py) | Local-only model client, token budgets, VRAM reserve |
| EV09 | `nvidia-smi -L` on `ai-gpu-01` (2026-12-09): NVIDIA B200, MIG `2g.45gb`; total slice memory 47,513,075,712 bytes (EV07 hardware record) | Compute constraint (H4) |
| EV10 | Hugging Face Hub API records for the screened-out models (Section 5), checked 2026-12-09 | Screening |

## 4. Seven-Axis Comparison

| Axis | A: Qwen2.5-14B-Instruct (local) | B: phi-4 (local) | C: Gemini 3.8 Flash (hosted) |
| :--- | :--- | :--- | :--- |
| Data privacy / provider handling | Course text never leaves the node. The client refuses any non-localhost endpoint (EV08); weights are loaded offline from the local cache (EV07 config `offline: true`). | Same local path and controls as A (EV08). | Prompts go to Google. Unpaid tier: content is used "to provide, improve, and develop Google products", "human reviewers may read, annotate, and process your API input and output", and the terms say "Do not submit sensitive, confidential, or personal information to the Unpaid Services" (EV04). Paid tier: not used to improve products but "logs prompts and responses for a limited period" (EV04). Either way the course text leaves the university (EV06). |
| Lineage / transparency / licence | Apache-2.0; revision pinned (EV01). Training data described only in general terms in the card; dataset list N.V. | MIT; revision pinned. The card lists data categories (synthetic, filtered public web, academic books, Q&A) and says multilingual data is about 8% (EV02). | Proprietary; weights and training data not disclosed. The "Stable" alias is provider-controlled, so the version behind it can change (EV03). |
| Performance evidence | **Observed (EV07), project workload:** 108 routed cells, 0 generation errors, 0 truncated outputs; p50 400 ms and p90 1,016 ms per cell *including retrieval and verification*; model start-up 14.1 s. Accuracy against ground truth is **not yet measured** (the labelled benchmark is in progress). | Card reports general benchmarks only (e.g. MMLU, GPQA); none is comparable to curriculum-evidence classification with verbatim quoting. **Not Tested** on this task yet; Part B gives the first evidence. | **Not Tested** (rejected at H1). Public general benchmarks are not comparable to this task. |
| Functionality required by architecture | Chat template with a system role. JSON output is a stated strength (EV01), and **Observed** in EV07 (all 108 decisions parsed). Context: 32,768 positions in `config.json`, well above the 12,140 tokens needed (12,000 in + 140 out). Card lists 29+ languages; Malay is not named (N.V.). | Chat format with a system role (EV02). Context: 16,384 positions, above 12,140 with about 4.2K to spare. JSON compliance is not stated in the card (Pending smoke test). The card says it is "trained primarily on English" and "not intended to support multilingual use" (EV02). **Inferred risk:** weaker on the Malay module SRC07 (50 records, Week 4 Section 5). | Text and PDF input, 1,048,576-token context (EV03): more than enough capability, but unusable here because of H1. |
| Control / deployment flexibility | Full control: pinned revision, local weights, offline mode, fixed greedy decoding and token budgets; runs inside the Slurm job next to the dashboard backend. | Same as A. | Provider-controlled model version, rate limits and availability; needs internet access from the GPU node; no offline mode. |
| Cost / TCO evidence | API charge US\$0.00. **Observed (EV07):** 181,093 prompt and 1,410 completion tokens for 108 routed cells. Real cost is B200 allocation time (university-provided; hourly rate N.V.) plus about 29.5 GB of weights (BF16) in storage. | API charge US\$0.00; about 29.3 GB of weights (BF16) to download and store; token use and GPU time measured in Part B. | Free tier: "Free of charge" (EV05), but bought with the data-use terms above. Paid: US\$0.75 input / US\$3.75 output per 1M tokens until 2026-12-31, doubling from 2027-01-01 (EV05). **Inferred estimate** using A's token counts: about US\$0.13 per 100 cells, about US\$0.39 per 100 full three-level audits (Gemini's tokenizer differs, so this is approximate). |
| Engineering / operational effort | Lowest: already integrated, cached and run end to end. **Inferred risk:** the prompts and verifier thresholds were developed with this model, so a comparison may favour it (recorded as a Part B limitation). | Low: same code path (`--llm-model microsoft/phi-4`), no code change expected; one download. The prompt has not been tuned for it. | High, and it would weaken a control: needs a new external HTTP client and removal of the localhost-only check that implements RAI3 (EV08). |

## 5. Selection Criteria and Hard-Filter Results

### 5.1 Hard constraints and soft priorities

| ID / requirement or risk | Hard / soft | Evidence needed | Threshold / priority | Verification stage |
| :--- | :--- | :--- | :--- | :--- |
| H1 / RAI3; Topic 4 condition 3; Week 4 rights finding | HARD | Hosting and data-handling terms of the access path | Inference runs on the university B200 node; no course text, exam content or personal data leaves it | Before evaluation |
| H2 / FR3, FR2; output contract in Section 1 | HARD | Model card, `config.json`, chat template | Text chat model with a system role; context ≥ 12,140 tokens; supports greedy decoding; able to return the compact JSON contract (format checked by a one-item smoke test) | Before evaluation (documents); smoke test before Part B |
| H3 / Week 2 constraints (no purchase, academic project) | HARD | Licence, gating and access route | Open-weight licence that permits this academic use; weights downloadable now without an unresolved approval or payment | Before evaluation |
| H4 / Week 2 compute constraint (B200 allocation) | HARD | Parameter count, architecture, measured VRAM | BF16 weights + NLI verifier + the code's 5 GiB reserve fit on the 47.5 GB `2g.45gb` slice without CPU offload; loads with a native `transformers` class (no `trust_remote_code`) | Before evaluation; load confirmed in smoke test |
| H5 / NFR1 (EC7) | HARD (stated acceptance threshold) | Measured latency per item in Part B | Model-call p90 < 3,000 ms per evidence-level item. This is necessary but not sufficient for NFR1, which also counts retrieval and verification | **During evaluation** |
| S1 / NFR2 (EC1) | SOFT | Task score on the 10 Part B items | Prefer more correct Supported / Not Found decisions | During evaluation |
| S2 / RAI1, FR3 (EC2) | SOFT | Quote validity on Supported outputs | Prefer more quotes that pass the substring and NLI checks, and fewer Generation Errors | During evaluation |
| S3 / NFR1, NFR3 (EC7) | SOFT | Median latency, tokens, GPU time | Prefer lower; NFR3's US\$ threshold is met by any local model (API charge US\$0.00), so GPU time is recorded as the real cost | During evaluation |
| S4 / Week 4 bias finding (Malay pages) | SOFT | Documented language coverage; behaviour on a Malay item | Prefer documented multilingual support and correct handling of the Malay item | Before and during evaluation |

### 5.2 Screening before the shortlist (EV10)

Other open-weight models were screened against H3 and H4 before choosing B. **Qwen/Qwen2.5-32B-Instruct** fails H4: 32,763,876,352 parameters is about 65.5 GB in BF16, above the 47.5 GB slice. **meta-llama/Llama-3.1-8B-Instruct** (Llama 3.1 licence) and **google/gemma-3-12b-it** (Gemma terms) are gated behind manual approval, so H3 is unresolved for both; they were not pursued because two ungated eligible models exist. **Qwen/Qwen3-14B** (Apache-2.0, ungated, 14.77B) and **mistralai/Mistral-Nemo-Instruct-2407** (Apache-2.0, ungated, 12.25B) pass the documentary checks and are the **reserves** if B cannot be run. B was preferred because it comes from a different developer than A, which makes the comparison more informative. **Qwen/Qwen2.5-7B-Instruct** (already supported by the code) is the latency fallback.

### 5.3 Hard-filter results

| Candidate | Hard checks (IDs + evidence) | Outcome | Reason / next action |
| :--- | :--- | :--- | :--- |
| A: Qwen2.5-14B-Instruct | H1 **PASS** (local, localhost-only client; EV08). H2 **PASS** (32,768 context, chat template, JSON stated; contract Observed in EV07). H3 **PASS** (Apache-2.0, not gated, cached; EV01). H4 **PASS** (Observed: ran beside the NLI model on `2g.45gb` in EV07; about 29.5 GB BF16). H5 **Pending evaluation** (EV07 p90 1,016 ms is end-to-end on a different workload; re-measure in Part B). | **Eligible** | Run in Part B. |
| B: phi-4 | H1 **PASS** (same local path; EV08). H2 **PASS** on documents (16,384 context, chat format with system role; EV02); JSON compliance to be confirmed by smoke test. H3 **PASS** (MIT, not gated; EV02). H4 **PASS** on documents (about 29.3 GB BF16 + NLI + 5 GiB reserve ≈ 36–37 GB < 47.5 GB; native `Phi3ForCausalLM`); load confirmed in smoke test. H5 **Pending evaluation**. | **Eligible** | Download revision `2db69c1` to scratch storage and run a one-item smoke test (not one of the 10 items), then Part B. If the smoke test fails, record it and switch to the Qwen3-14B reserve. |
| C: Gemini 3.8 Flash | H1 **FAIL**: the course text would leave the university; free-tier content is used for product improvement and human review, and the terms bar confidential information on that tier (EV04, EV06). H2 PASS on documents (EV03). H3, H4: not assessed further (H1 already excludes it; hosted, so H4 does not apply). H5 Not Tested. | **Reject** | Excluded. Fine-tuning or prompting cannot fix a hosting violation. Revisit only if UTM authorises an external provider in writing for this data. |

Pre-evaluation eligibility: A and B pass every documentary constraint (H1–H4). H5 is not counted as a pass; it stays **Pending evaluation** until Part B measures it.

## 6. Private Mini Evaluation

*To be completed in Part B:* `evaluation/week5_private_eval.json` (10 items covering at least 3 categories, with ground truth and rubric fixed before any run), and `evaluation/week5_evaluation_results.csv` for A and B under identical settings.

## 7. Selected Model and Trade-offs

*To be completed after Part B.*

## 8. Adaptation / Intervention Decision

*To be completed after Part B* (current position: adopt unchanged weights; fine-tuning/PEFT deferred, Section 2).

## 9. Revisit / Swap Triggers

*To be completed in Part C.*

## 10. Decision Version

*To be completed in Part C.* Draft 0.1 records Part A only; no model has been run for this record yet.
