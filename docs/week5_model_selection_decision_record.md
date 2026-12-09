# Week 5 Model Selection Decision Record (MSDR): SkillAlign-RAG

Version 1.0 | Date: 2026-12-10 | Owner: project author (jr-teoh) | Decision: **Selected** Qwen/Qwen2.5-14B-Instruct for integration

Labels: **Observed**, **Inferred risk**, **N.V.** (Not Verified), **Not Tested**, **Pending evaluation**. Evidence IDs (EV01–EV11) are listed in [Section 3](#3-candidate-evidence).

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
| Test status | Tested 2026-12-09 (EV10) | Tested 2026-12-09 (EV10) | Not Tested: rejected at H1 |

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
| EV10 | Part B run, 2026-12-09: [`week5_evaluation_results.csv`](../evaluation/week5_evaluation_results.csv), [`week5_summary.json`](../evaluation/week5_summary.json), [`week5_run_config.json`](../evaluation/week5_run_config.json); runner [`src/week5_model_selection.py`](../src/week5_model_selection.py) | Quality, latency, cost, errors |
| EV11 | Post-hoc format diagnostic: [`week5_format_diagnostic.json`](../evaluation/week5_format_diagnostic.json) ([`src/week5_format_diagnostic.py`](../src/week5_format_diagnostic.py)) | Failure analysis only |

## 4. Seven-Axis Comparison

| Axis | A: Qwen2.5-14B-Instruct | B: phi-4 | C: Gemini 3.8 Flash |
| :--- | :--- | :--- | :--- |
| Data privacy / provider handling | Runs on the node; the client accepts localhost endpoints only (EV08). | Same as A (EV08). | Prompts go to Google. Free tier: content used to improve Google products and may be read by human reviewers; the terms say not to submit confidential information. Paid tier: prompts logged for a limited period (EV04). |
| Lineage / transparency / licence | Apache-2.0; revision pinned; training data described only generally (N.V.) (EV01). | MIT; revision pinned; card lists training-data categories (EV02). | Proprietary; weights and training data not disclosed; version alias set by the provider (EV03). |
| Performance evidence | **Observed (EV07):** 108 cells, 0 generation errors, p90 1,016 ms per cell including retrieval and verification. **Observed (EV10):** 6/10 on the private evaluation (Section 6). No comparable public benchmark exists for this task. | General benchmarks in the card only, not comparable to this task. **Observed (EV10):** 0/10, every output unparseable (Section 6). | Not Tested (rejected). |
| Functionality required by architecture | Chat template with system role; structured JSON output stated in card (EV01) and Observed in EV07 and EV10; 32,768-token context. | Chat format with system role; 16,384-token context (EV02). **Observed (EV10):** wraps every answer in a markdown code fence, so the JSON output contract is not met. | Meets the capability on paper (1M-token context, EV03), but H1 fails. |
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
| A | H1 PASS (EV08); H2 PASS (EV01, EV07; valid JSON on 10/10 in EV10); H3 PASS (Apache-2.0; Observed peak 31.2 GB with the NLI model, no CPU offload; EV09, EV10); H4 PASS (Observed p90 2.20 s; EV10) | **Eligible → accepted** | Selected (Section 7). |
| B | H1 PASS (EV08); H2 PASS on documents (EV02) but **FAIL when run**: smoke test and 10/10 items not in the JSON contract (EV10); H3 PASS (MIT; Observed peak 31.1 GB, no CPU offload; EV09, EV10); H4 PASS (Observed p90 2.69 s; EV10) | **Eligible → fails H2** | Not selected; re-test after an output-format fix (Section 8). |
| C | H1 FAIL (EV04, EV06); H2 PASS (EV03); H3 and H4 not assessed | **Reject** | Course text cannot be sent to an external API; fine-tuning cannot fix this. |

Pre-evaluation eligibility: A and B passed every documentary constraint (H1–H3), with H4 Pending evaluation. After Part B, A passes H1–H4; B fails H2 (output contract).

## 6. Private Mini Evaluation

**Test set.** [`evaluation/week5_private_eval.json`](../evaluation/week5_private_eval.json) (10 items, SHA-256 `0d1a84eef907…`): all three courses and levels, in three categories: expected coverage (4), curriculum-gap probe (3) and risk case (3; a Malay-module page, or a skill whose primary course is another one). Items were chosen by course, level and each skill's preset `expected_primary_courses`, not by model output. Ground truth (4 Supported, 6 Not Found, with supporting passage ranks) was labelled by the project author from the fixed passages before any model run, using a per-level rule: CLO needs an outcome or synopsis statement, Taught needs teaching content (a table of contents, heading or passing mention does not count), and Assessed needs an assessed task or criterion. The passage text stays local.

**Conditions (EV10).** Both models received the same 3 fixed passages per item (reference run `8faf0bc`), through the audit's own `judge()` call with the same system prompt, BF16 weights, greedy decoding and a 128-token budget. Each was loaded offline from its pinned snapshot, alone, on the B200 MIG `2g.45gb` slice, with the NLI verifier loaded beside it. One untimed warm-up call per model used a cell outside the test set. Latency covers one `judge()` call (prompt, tokenisation, generation, decoding); it excludes loading, retrieval and verification.

**Rubric (fixed before the run).** 1 if the classification matches the ground truth and, for Supported, the chosen rank is a supporting rank and the quote is an exact substring of that passage; otherwise 0. Unparseable output scores 0.

| Evaluation measure | A: Qwen2.5-14B-Instruct | B: phi-4 |
| :--- | :--- | :--- |
| Planned / attempted / completed / scored | 10 / 10 / 10 / 10 | 10 / 10 / 10 / 10 |
| Execution errors / unparseable outputs | 0 / 0 | 0 / 10 |
| Correct (successes / planned) | **6 / 10** | **0 / 10** |
| By category: expected / gap probe / risk | 2/4, 3/3, 1/3 | 0/4, 0/3, 0/3 |
| Median / p90 latency per item | 1.51 s / 2.20 s | 2.06 s / 2.69 s |
| Tokens in / out (10 items) | 16,006 / 206 | 15,628 / 393 |
| GPU generation time (10 items) | 15.6 s | 20.6 s |
| Peak VRAM with NLI; offload | 31.2 GB of 47.5 GB; none | 31.1 GB of 47.5 GB; none |
| Cost | API US\$0.00; B200 allocation time only (hourly rate N.V.) | API US\$0.00; B200 allocation time only (hourly rate N.V.) |
| H4 (p90 < 3,000 ms) | Pass | Pass |
| Post-evaluation acceptance | **Pass** (H1–H4) | **Fail** (H2 output contract) |

| Item (ground truth) | A | B |
| :--- | :--- | :--- |
| E01 (Supported) | 1 | 0, unparseable |
| E02 (Not Found) | 0, Supported from a table-of-contents slide | 0, unparseable |
| E03 (Supported) | 1 | 0, unparseable |
| E04 (Supported, rank 1) | 0, chose rank 3; quote in none of the passages | 0, unparseable |
| E05–E07 (Not Found) | 1, 1, 1 | 0, unparseable |
| E08 (Not Found) | 0, Supported from the Malay framework slide | 0, unparseable |
| E09 (Not Found) | 1 | 0, unparseable |
| E10 (Supported) | 0, Not Found | 0, unparseable |

**Failure analysis**

| Observed failure | Type | Smallest next intervention |
| :--- | :--- | :--- |
| B wrapped all 10 answers (and the smoke test) in a markdown code fence despite "no markdown" in the prompt. Post-hoc, with the fence stripped, its decisions would score 7/10 (EV11; diagnosis only, not the result). | Instruction / format gap | Topic 6 structured output or a parsing guardrail, then re-test B on the same items |
| E02: A marked Supported from a topic overview slide; the same slide filled all three retrieved slots. | Instruction gap, plus an input issue | Topic 6: state the table-of-contents rule more firmly. Review the Topic 3/4 evidence: repeated overview slides are not de-duplicated |
| E04: A chose rank 3 and quoted text found in no passage; B (post-hoc) also chose rank 3 for passage 2's text. | Context / format gap (passages carry no rank numbers) | Topic 6: number the passages in the prompt. The citation verifier already rejects a quote that is not in the cited page |
| E08 and E10: A disagreed with labels that were judgement calls (a named framework; bias in a dashboard rather than in an algorithm). | Label boundary | Keep the rule and the notes; record these as borderline cases, not model capability gaps |

**Limitations.** Ten items are selection evidence, not proof of generalisation; one person labelled them. The prompt was developed with A, so its format conventions may favour A. Latency depends on the environment: A's token counts matched the reference run exactly for all 10 items, but the same calls took about 1.5–3× longer than in that run. Both models ran back to back in the same session. NFR1 and NFR2 are system-level and are not established by this evaluation.

## 7. Selected Model and Trade-offs

**Selected (for integration at this stage):** Candidate A, `Qwen/Qwen2.5-14B-Instruct` @ `cf98f3b`, run locally through `hf_local` on the university B200 node. It is the only candidate that met every hard constraint after evaluation: valid output on 10/10 items, p90 2.20 s, and it fits the slice beside the NLI model. It was also faster and used fewer output tokens than B.

Trade-offs accepted: 6/10 correct at model level. The misses are mostly prompt, context or label issues that B shared (E02, E04, E08), and the citation verifier stays in place behind the model. B is kept as the **alternative**: it fails the output contract as configured, but the post-hoc diagnostic suggests that a format fix could make it competitive (7/10), so it should be re-tested after Topic 6. C stays rejected (H1). "Selected" does not mean production-ready; NFR1 and NFR2 are evaluated at system level later.

## 8. Adaptation / Intervention Decision

Keep A's weights unchanged. The next interventions are prompt and context changes (Topic 6): number the passages explicitly, state the table-of-contents rule more firmly, and enforce structured output; then re-run this test set for A and B. Repeated overview slides in the retrieved passages are an input issue to review against the Topic 3/4 evidence. Retrieval (RAG) is already part of the architecture, so no change is needed there now. Fine-tuning/PEFT is not warranted: both models made the same mistakes, which points to the prompt, context and labels rather than to a persistent capability gap, and there is no separate governed training set.

## 9. Revisit / Swap Triggers

| Trigger | Action |
| :--- | :--- |
| Topic 6 changes the prompt or output format (numbered passages, structured output) | Re-run this test set for A and B under the same conditions; swap to B if it meets H1–H4 and scores higher |
| Any unparseable output from A, or fewer than 6/10 correct on this test set after a change | Investigate before integration; compare the alternative |
| Model-call p90 reaches 3,000 ms on the slice, or the system-level NFR1 test fails | Re-measure; evaluate a smaller eligible model |
| A new model revision, or a licence or terms change for A or B | Re-check H3, pin the new revision and re-run |
| The GPU allocation changes size | Re-check H3 (weights plus NLI must fit without offload) |
| The Topic 4 gate is re-opened (source hash change, new or replaced CI, redaction change) | Confirm the permitted scope, rebuild the passages and re-run |
| UTM authorises an external provider in writing for this data | Re-assess Candidate C against H1 |
| Later system evaluation shows NFR2 below 0.80 because of the judgement step | Compare a stronger eligible candidate; consider adaptation only with a separate governed training set |

## 10. Decision Version

| Field | Value |
| :--- | :--- |
| MSDR version | 1.0 (0.1 Part A, 2026-12-09; 0.2 Part B, 2026-12-09; 1.0 Part C, 2026-12-10) |
| Owner | Project author (jr-teoh) |
| Models tested | A `Qwen/Qwen2.5-14B-Instruct` @ `cf98f3b`; B `microsoft/phi-4` @ `2db69c1` (run 2026-12-09, code commit `72efd1e`) |
| Test set | `evaluation/week5_private_eval.json`, 10 items, SHA-256 `0d1a84eef907…` |
| Evidence | EV01–EV11 (Section 3) |
| Reviewer | None yet |
