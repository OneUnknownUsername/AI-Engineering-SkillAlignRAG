# Week 5 Model Selection Decision Record (MSDR): SkillAlign-RAG

Version 1.1 | Date: 2026-12-10 | Owner: project author (jr-teoh) | Decision: **Selected** `Qwen/Qwen2.5-14B-Instruct` for integration

Labels: **Observed**, **Inferred risk**, **N.V.** (Not Verified), **Not Tested**, **Pending evaluation**. Evidence IDs EV01–EV11 are listed in Appendix A; detailed evaluation results are in Appendix B.

## 1. Decision Context and Traceability

| Field | Evidence |
| :--- | :--- |
| Project / task | SkillAlign-RAG, for UTM SAIAH lecturers. For one course, skill and level (CLO, Taught, Assessed), the model reads 3 retrieved passages and returns **Supported** with a verbatim quote, or **Not Found**. Capability needed: a text LLM that returns strict JSON (the architecture's Language Model Service). |
| Requirements and architecture | FR3/RAI1 verbatim span and page; NFR2 Macro-F1 ≥ 0.80; NFR1 p90 < 3,000 ms per level; NFR3 < USD 0.50 per 100 queries; RAI3 no course data to external APIs. Routed per-level calls (ADR 1), verified after generation (ADR 2), on the university B200. |
| Topic 3 output | `data/pipeline_v1/course_documents/prepared_text.jsonl` (1,411 records, local) and its `pipeline_manifest.json` (commit `8faf0bc`); hash match Observed 2026-12-09. |
| Topic 4 gate and scope | **GO WITH CONDITIONS** (EV06): local use only, not publication; condition 3 (course text stays local) governs model access. Residual risks: staff names, OCR errors, Malay content; versions and permission N.V. |
| Input and output | Text in (prompt plus up to 3 passages, ≤ 12,000 tokens); JSON out: `{"c":"Not Found"}` or `{"c":"Supported","r":1,"q":"exact quote"}`, ≤ 128 tokens, greedy. |

## 2. Build / Buy / Adopt / Adapt Position

- **Build: Exclude.** No labelled training set; the labelled cells are for evaluation.
- **Buy: Exclude.** A hosted API sends course text off the node (gate condition 3, RAI3). Kept as Candidate C.
- **Adopt: Selected.** Capability: JSON classification with verbatim quoting. Hosting: an open-weight model with unchanged weights, run locally, as the pipeline already does (EV07).
- **Adapt: Defer.** Only if a gap persists after prompt changes (Section 8).

## 3. Candidate Evidence

| Inventory | A | B | C |
| :--- | :--- | :--- | :--- |
| Model / revision | `Qwen/Qwen2.5-14B-Instruct` @ `cf98f3b` | `microsoft/phi-4` @ `2db69c1` | `gemini-3.8-flash` (alias, no revision) |
| Developer; size; I/O | Qwen team (Alibaba Cloud); 14.7B; text → text | Microsoft Research; 14B; text → text | Google; hosted; multimodal → text |
| Access path | Local `transformers`, BF16, B200 MIG `2g.45gb` | Same as A | Gemini API (Google AI Studio) |
| Licence / terms | Apache-2.0 | MIT | Proprietary; Gemini API Additional Terms |
| Source, date checked | EV01, 2026-12-09 | EV02, 2026-12-09 | EV03–EV05, 2026-12-09 |
| Test status | Tested 2026-12-09 | Tested 2026-12-09 | Not Tested (rejected at H1) |

## 4. Seven-Axis Comparison

| Axis | A: Qwen2.5-14B | B: phi-4 | C: Gemini 3.8 Flash |
| :--- | :--- | :--- | :--- |
| Privacy | Local; localhost-only client (EV08) | Same as A | Free tier used to improve products, human review; confidential data barred (EV04) |
| Lineage / licence | Apache-2.0; training data N.V. (EV01) | MIT; data categories listed (EV02) | Undisclosed; alias can change (EV03) |
| Performance | 6/10 (EV10) | 0/10, format (EV10) | Not Tested |
| Functionality | JSON stated; 32K context (EV01) | 16K context (EV02); no valid JSON run (EV10) | 1M context; fails H1 |
| Control | Full: pinned, offline | Same as A | Provider-controlled |
| Cost / TCO | API USD 0; GPU time (rate N.V.) | Same as A | USD 0.75 / 3.75 per 1M tokens in/out (EV05) |
| Effort | Lowest: integrated | Low: same code path | High: new client |

General public benchmarks in the model cards are not comparable to this task and were not used.

## 5. Hard-Filter Results

| ID / source | Type | Threshold | Stage |
| :--- | :--- | :--- | :--- |
| H1 / RAI3, gate condition 3 | Hard | Runs on the B200 node; course text stays there | Before |
| H2 / FR3 | Hard | Text chat model, context ≥ 12,140 tokens, returns the JSON contract | Before; confirmed when run |
| H3 / Week 2 constraints | Hard | Open licence; model plus NLI fit 47.5 GB without offload | Before |
| H4 / NFR1 | Hard | Model-call p90 < 3,000 ms | During |
| S1 / NFR2 | Soft | More correct items | During |
| S2 / NFR1, NFR3 | Soft | Lower latency, tokens, effort | Before and during |

| Candidate | H1 | H2 | H3 | H4 | Outcome |
| :--- | :--- | :--- | :--- | :--- | :--- |
| A | Pass | Pass | Pass (31.2 GB peak) | Pass (p90 2.20 s) | Eligible; accepted |
| B | Pass | Pass on documents; **Fail when run** | Pass (31.1 GB peak) | Pass (p90 2.69 s) | Eligible before evaluation; fails H2 |
| C | **Fail** (EV04, EV06) | Pass | Not assessed | Not assessed | Rejected |

Before evaluation, A and B passed H1–H3 on documents (EV01, EV02, EV08, EV09), with H4 pending; measured values are from EV10.

## 6. Private Mini Evaluation

**Test set.** `evaluation/week5_private_eval.json` (v1, SHA-256 `0d1a84eef907…`): 10 items over all three courses and levels, in three categories (expected coverage 4, gap probe 3, risk case 3). Ground truth (4 Supported, 6 Not Found) was labelled by the project author from the fixed passages before any run (rule in Appendix B.1).

**Conditions and metric.** Same 3 passages per item, same prompt via the audit's `judge()`, BF16, greedy, 128 tokens, pinned offline weights, same GPU slice (EV10). Score 1 if label, supporting rank and exact quote all match; unparseable output scores 0.

| Measure | A: Qwen2.5-14B | B: phi-4 |
| :--- | :--- | :--- |
| Attempted / completed / scored | 10 / 10 / 10 | 10 / 10 / 10 |
| Execution errors / unparseable | 0 / 0 | 0 / 10 |
| Correct / planned | **6 / 10** | **0 / 10** |
| Expected / gap probe / risk case | 2/4, 3/3, 1/3 | 0/4, 0/3, 0/3 |
| Median / p90 latency | 1.51 s / 2.20 s | 2.06 s / 2.69 s |
| Tokens in / out | 16,006 / 206 | 15,628 / 393 |
| Cost | API USD 0; 15.6 GPU-seconds | API USD 0; 20.6 GPU-seconds |
| Post-evaluation acceptance | Pass | Fail (H2) |

**Failure analysis** (Appendix B.4). B wrapped every answer in a markdown code fence, a format gap for Topic 6; stripped, it would score 7/10 (EV11, diagnosis only). Both models erred on E02 (table-of-contents slide), E04 (rank confusion; A's quote is in no passage) and E08 (borderline label): prompt and context gaps, plus one input issue (repeated overview slides).

**Limitations.** Ten items, one labeller; prompt developed with A; latency varies by environment; NFR1 and NFR2 are system-level and not established here.

## 7. Selected Model and Trade-offs

**Selected (for integration at this stage):** A, `Qwen/Qwen2.5-14B-Instruct` @ `cf98f3b`, local. It alone met every hard constraint, and was faster with fewer tokens than B. Accepted: 6/10 at model level, with most misses shared by B and the citation verifier kept behind the model. B is the **alternative**, to re-test after a format fix; C stays rejected. Not production-ready.

## 8. Adaptation / Intervention Decision

Keep A's weights unchanged. Topic 6: number the passages, firm up the table-of-contents rule, enforce structured output, then re-run A and B. Review repeated overview slides (Topic 3/4 evidence). RAG is already in the architecture. Fine-tuning/PEFT is not warranted: both models made the same errors, and there is no governed training set.

## 9. Revisit / Swap Triggers

| Trigger | Action |
| :--- | :--- |
| Topic 6 prompt or format change | Re-run A and B; swap if B passes H1–H4 and scores higher |
| A gives unparseable output, or < 6/10 after a change | Investigate; compare B |
| p90 reaches 3,000 ms; new revision, licence or GPU allocation | Re-measure; re-check H3, H4 |
| Topic 4 gate re-opened; external provider approved in writing | Re-check scope; re-assess C |
| System NFR2 < 0.80 caused by this step | Compare a stronger model; consider adaptation |

## 10. Decision Version

Version 1.1, 2026-12-10 (0.1 Part A; 0.2 Part B; 1.0 Part C; 1.1 appendices). Owner: project author (jr-teoh). Tested A @ `cf98f3b` and B @ `2db69c1` on 2026-12-09 (commit `72efd1e`). Evidence: Appendix A. Reviewer: none yet.

---

## Appendix A: Evidence Register

| ID | Source | Used for |
| :--- | :--- | :--- |
| EV01 | [Qwen2.5-14B-Instruct model card at `cf98f3b`](https://huggingface.co/Qwen/Qwen2.5-14B-Instruct/tree/cf98f3b3bbb457ad9e2bb7baf9a0125b6b88caa8) and Hugging Face Hub record (Apache-2.0, 14,770,033,664 parameters, not gated); checked 2026-12-09 | Identity, capability, licence |
| EV02 | [phi-4 model card at `2db69c1`](https://huggingface.co/microsoft/phi-4/tree/2db69c1c3e91a05d2c64a3185acfbaf36f744e25), its `config.json` and Hub record (MIT, 14,659,507,200 parameters, not gated); checked 2026-12-09 | Identity, capability, licence |
| EV03 | [Gemini 3.8 Flash model page](https://aistudio.google.com/docs/models/gemini-3.8-flash); checked 2026-12-09 | Identity, capability |
| EV04 | [Gemini API Additional Terms of Service](https://aistudio.google.com/docs/terms), effective 2026-03-23; checked 2026-12-09 | Data handling |
| EV05 | [Gemini API pricing](https://aistudio.google.com/docs/pricing); checked 2026-12-09 | Cost |
| EV06 | [Week 4 Data Quality & Bias Report](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/docs/week4_data_quality_report.md), Sections 6 and 8 | Gate, rights, privacy |
| EV07 | Reference run `outputs/reference_run_2026-11-21_8faf0bc` (kept local; counts and timings only) | Observed behaviour of A |
| EV08 | [`src/llm_judgement_service.py`](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/src/llm_judgement_service.py) | Local-only model client |
| EV09 | `nvidia-smi -L` on `ai-gpu-01`, 2026-12-09: B200 MIG `2g.45gb`, 47.5 GB | Compute limit |
| EV10 | Part B run, 2026-12-09: [results](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/evaluation/week5_evaluation_results.csv), [summary](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/evaluation/week5_summary.json), [run configuration](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/evaluation/week5_run_config.json); runner [`src/week5_model_selection.py`](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/src/week5_model_selection.py) | Quality, latency, cost, errors |
| EV11 | Post-hoc format diagnostic: [`week5_format_diagnostic.json`](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/evaluation/week5_format_diagnostic.json) ([script](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/src/week5_format_diagnostic.py)) | Failure analysis only |

## Appendix B: Detailed Evaluation Results

**B.1 Items and labelling rule.** The items were chosen by course, level and each skill's preset `expected_primary_courses`, not by model output ([builder](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/src/week5_build_eval_items.py)). Each item's 3 passages are the top-3 routed passages from reference run `8faf0bc`; their text stays local. Ground truth rule: Supported if at least one passage covers at least one skill component at the item's level. **CLO:** an outcome or synopsis statement. **Taught:** teaching content (a table of contents, heading or passing mention does not count). **Assessed:** an assessed task or criterion. Labels and notes: [`week5_labels.csv`](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/evaluation/week5_labels.csv).

**B.2 Run conditions.** Each model was loaded alone and offline from its pinned snapshot, with the DeBERTa NLI verifier loaded beside it to measure memory. One untimed warm-up call per model used a cell outside the test set (SAIA2113/S05/Taught); it also served as the smoke test (A parsed, B did not). Latency covers one `judge()` call (prompt, tokenisation, generation, decoding) and excludes loading, retrieval and verification. Environment: torch 2.14.1, transformers 5.22.0, NVIDIA B200 MIG `2g.45gb`. Peak memory with the NLI model was 31.2 GB (A) and 31.1 GB (B) of 47.5 GB, with no CPU offload.

**B.3 Item-level results**

| Item (ground truth) | A: Qwen2.5-14B | B: phi-4 (official) | B after fence strip (EV11) |
| :--- | :--- | :--- | :--- |
| E01 (Supported) | 1 | 0, unparseable | 1 |
| E02 (Not Found) | 0, Supported from a table-of-contents slide | 0, unparseable | 0, same error as A |
| E03 (Supported) | 1 | 0, unparseable | 1 |
| E04 (Supported, rank 1) | 0, rank 3; quote in no passage | 0, unparseable | 0, rank 3 for passage 2's text |
| E05–E07 (Not Found) | 1, 1, 1 | 0, unparseable | 1, 1, 1 |
| E08 (Not Found) | 0, Supported from the Malay framework slide | 0, unparseable | 0, same error as A |
| E09 (Not Found) | 1 | 0, unparseable | 1 |
| E10 (Supported) | 0, Not Found | 0, unparseable | 1 |

**B.4 Failure detail and next intervention**

| Observed failure | Type | Next intervention |
| :--- | :--- | :--- |
| B wrapped all 10 answers and the smoke test in a markdown code fence despite "no markdown" in the prompt | Instruction / format gap | Topic 6 structured output or a parsing guardrail; re-test B |
| E02: the same topic overview slide filled all three passage slots; A marked it Supported | Instruction gap plus input issue | Topic 6: firmer table-of-contents rule; review de-duplication of overview slides (Topic 3/4 evidence) |
| E04: A chose rank 3 and quoted text found in no passage; B chose rank 3 for passage 2's text | Context / format gap (passages carry no rank numbers) | Topic 6: number the passages; the citation verifier already rejects quotes not in the cited page |
| E08 and E10: disagreements on labels that were judgement calls (a named framework; bias in a dashboard rather than an algorithm) | Label boundary | Keep the rule and the label notes; treat as borderline cases |

**B.5 Latency note.** A's prompt and output token counts matched the reference run exactly for all 10 items (greedy decoding is deterministic), but the same calls took about 1.5–3× longer than in that run. Both models ran back to back in the same session, so the comparison between them is like for like.
