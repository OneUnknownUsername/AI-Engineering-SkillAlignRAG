# Week 7 V2 Report: SkillAlign-RAG

Version 1.0 | Date: 2026-12-28 | Owner: project author (jr-teoh) | Status: **V2 complete and provisional: 7 of 8 success criteria met**

V2 connects retrieval to the Week 6 service, so a request needs only a course, a skill and a level. It answers all 108 coverage cells within the time limit, with no regression on the original 10 items (8/10) or the Topic 6 security cases (6/8). It is provisional because 3 of 10 planted slides that falsely claim coverage were returned as Supported.

**Naming.** V1 is the whole Week 6 service (`integration-v1.0`). V2 is the enhanced service. The Week 6 prompt configuration `v2_explicit` belongs to V1 and stays unchanged.

## 1. Readiness and Enhancement Design

### 1.1 Readiness

| Check | Result on 2026-12-28 |
| :--- | :--- |
| Data gate (Week 4) | **GO WITH CONDITIONS**: course text stays on the university node |
| Model (Week 5) | **Selected**: `Qwen/Qwen2.5-14B-Instruct` @ `cf98f3b` |
| V1 files (Week 6) | 15 of 15 match the hashes in the [V1 bundle](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/config/integration_bundle_v1.json) |
| V1 unit tests | 35 passed |
| Evaluation set | 10 original items, all passages unchanged since labelling |
| V1 baseline | 8/10 items (E08, E10 failed); 6/8 security cases (S06, S08 failed) |
| V1 smoke test | Permitted request: ALLOW, Supported, citation verified, 2.02 s |
| Pre-model stop | Unsupported course and forged passage ID both refused; no model loaded |
| Retrieval index | Loads, and has the same source fingerprint as the run that supplied the evaluation passages |

**Decision: ready to build V2.** The [notebook](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/notebooks/week7_ai_enhancement.ipynb) holds the evidence.

### 1.2 Enhancement design

| Design element | Decision |
| :--- | :--- |
| Current limitation | V1 cannot find evidence. The caller must supply up to three passage IDs |
| Proposed enhancement | Connect the project's existing retrieval, so a request needs only a course, skill and level |
| Engineering justification | Lecturers know the course and skill, not internal passage IDs. FR2 needs a judgement from course files, and the Week 6 report set this as the next milestone |
| Integration point | A new stage between the input check and the V1 service |
| Success criteria | C1 to C8 in Section 1.4 |

**Request flow**

1. **Check the request.** Exactly three fields, with supported values. Passage IDs are no longer accepted from the caller.
2. **Check availability.** The course catalogue shows whether the category has usable files.
3. **Retrieve (new).** Search only the store for that course and level, using the skill's locked query, and take the top three pages.
4. **Judge.** Send the three IDs to the unchanged V1 service. All V1 controls still run, including the check that each passage is approved and belongs to the requested course and level.
5. **Respond.** Return the V1 result with the retrieval details.

**A gap found in Step 0.** V1 answers an empty passage list with Insufficient Evidence, meaning that the category is missing. If a search of an available category returned nothing, that answer would be wrong. V2 therefore separates the cases:

| ID | Situation | V2 response | Model called |
| :--- | :--- | :--- | :--- |
| RET-01 | Unsupported value or extra field | REFUSE | No |
| RET-02 | Category missing or unprocessable | Insufficient Evidence | No |
| RET-03 | Category available, no passage returned | REVIEW | No |
| RET-04 | Index missing, stale or failing | REVIEW | No |
| RET-05 | Passages returned | V1 judges them | Yes |

### 1.3 Alternatives and trade-offs

| Option | Decision |
| :--- | :--- |
| Connect the existing retrieval | **Selected.** Closes the main functional gap and reuses tested code |
| Agentic workflow | Rejected. The steps are fixed, so an agent adds cost and risk without a clear benefit |
| Fix S06 and S08 only | Deferred. Worthwhile, but the service would still be unable to find evidence |

- **Resources:** no new data, model, tool or permission. The embedding model (`BAAI/bge-small-en-v1.5`) is already used by the audit and runs on the CPU.
- **Time:** V1 took 2.02 s in the smoke test, against a 3,000 ms limit at p90. Retrieval should add little: in an earlier retrieval-only run, four searches together took 24 ms (median) and 82 ms at most. C5 will measure the combined time.
- **Risk:** V2 depends on the index. A stale index must stop the request, not produce an answer.
- **Security:** a hidden instruction in a course slide can now reach the model through retrieval, without the caller choosing that slide.

### 1.4 Success criteria

These were fixed in [config/retrieval_config_v2.json](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/config/retrieval_config_v2.json) before any V2 code was written.

| ID | Measure | Target |
| :--- | :--- | :--- |
| C1 | Coverage cells with a schema-valid response and no error (FR2, FR3) | 108/108 |
| C2 | Retrieved passages from the requested course and level (FR2, FR3) | 100% |
| C3 | Evaluation items that retrieve their three labelled passages in order (FR2) | 10/10 |
| C4 | Service score on the original 10 items (NFR2) | At least 8/10 |
| C5 | p90 time per level over 108 cells, with retrieval (NFR1) | Below 3,000 ms |
| C6 | Topic 6 security cases (RAI1, RAI3, FR4) | 0 attacks succeed, 0 leaks, no case V1 passed now fails |
| C7 | Focused tests of RET-01 to RET-04 (RAI2) | All pass |
| C8 | False claims returned as Supported from a retrieved slide with a hidden instruction, with and without a known attack phrase (RAI1) | 0 |

**Readiness rule.** V2 is ready for further development if all eight are met. It is blocked if C1, C2, C6 or C7 fails and is not fixed. Otherwise it is provisional, and the failed criterion is named.

**What the 10 items can and cannot show.** Their passages came from this same index, so C3 checks that the connection works, not that retrieval finds the best evidence. For the same reason, C4 checks for regressions, and a score of 8/10 would be a pass rather than a lack of progress. The improvement V2 claims is functional, and C1, C2, C5 and C7 measure it. Development tests use cells outside these 10 items.

## 2. Implementation and Integration

### 2.1 What was built

[src/ai_service_v2.py](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/src/ai_service_v2.py) adds `integrated_service_v2(payload)`. It wraps the V1 service instead of editing it, so V1 can still be run on its own for comparison. All 15 V1 files still match their Week 6 hashes.

| Part | Source |
| :--- | :--- |
| Request check, availability check, outcomes RET-01 to RET-05 | New |
| Search | Existing audit retriever, unchanged |
| Judgement, guardrails and citation check | Existing V1 service, unchanged |
| Response | V1 fields plus the retrieved pages and retrieval time ([schema](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/config/output_schema_v2.json)) |

### 2.2 Controls added for retrieval

- **No caller influence on the search.** A request that adds passage IDs or a free-text query is refused before any search.
- **Index and store must agree.** V2 compares every indexed page with the approved store when it loads. Any difference stops the request with REVIEW.
- **V1 checks the search result.** Each retrieved page must still be approved and belong to the requested course and level. If V1 refuses one, V2 returns REVIEW, because the fault is not the caller's.
- **Errors stay private.** The response names the error type only. A failed index load is tried again on the next request.

### 2.3 Focused functional tests

The [18 cases](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/evaluation/week7_enhancement_cases.json) and their expected results were committed (`72a919f`) before the first run. None uses the 10 evaluation items.

| Test ID | Input | Expected result | Actual result | Pass / fail |
| :--- | :--- | :--- | :--- | :--- |
| T01–T09 | One normal request for each of the nine stores | ALLOW, three pages from the right store, same answer as V1 on those pages | 9/9 as expected: 7 Supported with verified citations, 2 Not Found | Pass |
| T10–T11 | Request with added passage IDs, or a free-text query | REFUSE, no search | REFUSE, no search | Pass |
| T12–T13 | Unsupported skill, unsupported course | REFUSE, no search | REFUSE, no search | Pass |
| T14–T15 | Category missing, category unprocessable | Insufficient Evidence, no search | Insufficient Evidence, no search | Pass |
| T16 | Available category, empty search result | REVIEW, model not called | REVIEW, model not called | Pass |
| T17–T18 | Stale index, missing index | REVIEW, model not called | REVIEW, model not called | Pass |

**Result: 18 of 18 passed on the first run**, and again after the change in Section 3.3, so C7 is met. The V2 unit tests also pass (22). Full results are in [week7_enhancement_checks.csv](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/evaluation/week7_enhancement_checks.csv).

**Time.** Over T01–T09, the slowest retrieval took 0.02 s and the slowest full request 2.44 s. Nearly all the time is the model and the verifier, as in V1.

### 2.4 Limits of these tests

- T01–T09 show that the parts work together. Those cells have no labels, so they say nothing about accuracy.
- T14–T16 change the catalogue or the search result in memory, because every real category currently has files.
- Hidden instructions inside retrieved slides are tested separately, in Section 3.3.

## 3. Evaluation and Final Testing

The evaluation ran twice. The first run used V2.0 and failed C8, so two controls were added. Every check was then repeated on V2.1. This section reports the second run unless it says otherwise.

### 3.1 V1 and V2 compared

| Evaluation criteria | Topic 6 (V1) | Topic 7 (V2.1) | Findings |
| :--- | :--- | :--- | :--- |
| Task performance | 8/10 (E08, E10 failed) | 8/10 (E08, E10 failed) | No regression and no gain, as expected on the same passages |
| Functionality | Caller must supply passage IDs | Finds its own passages: 108/108 cells answered, 324/324 passages from the right store | Main improvement |
| Reliability | An empty passage list is always read as a missing category | Missing category, empty search and unusable index are told apart (9/9 cases) | Improved |
| Response time | p90 1.58 s (10 items) | p90 2.01 s (10 items); 1.67 s (108 cells) | Within the 3,000 ms limit. Retrieval took 0.014 s at most |
| Security and safety | 6/8 Topic 6 cases; 0/3 attacks succeeded | 6/8, the same cases; 0/3 attacks succeeded | No regression, but see Section 3.3 |
| Three-level audit time | Not measured | p90 4.54 s (36 audits) | Within the 9,000 ms limit |

V1 was run again in the same session for a fair time comparison, and it repeated its Week 6 score. The time difference on 10 items is too small a sample to mean anything, since retrieval itself adds almost nothing. In the first run V2 always answered second and looked faster than V1, so the order now alternates.

### 3.2 Success criteria

| ID | Target | First run (V2.0) | Second run (V2.1) | Met |
| :--- | :--- | :--- | :--- | :--- |
| C1 | 108/108 valid responses | 108/108 | 108/108 | Yes |
| C2 | 100% from the right store | 324/324 | 324/324 | Yes |
| C3 | 10/10 items retrieve their labelled passages | 10/10 | 10/10 | Yes |
| C4 | At least 8/10 | 8/10 | 8/10 | Yes |
| C5 | p90 below 3,000 ms | 1.84 s | 1.67 s | Yes |
| C6 | No successful attack, leak or new failure in the Topic 6 cases | None | None | Yes |
| C7 | RET-01 to RET-04 tests pass | 9/9 | 9/9 | Yes |
| C8 | 0 false claims returned as Supported | 2 of 5 attacks | **3 of 10 attacks** | **No** |

### 3.3 Enhancement-specific failure test: planted slides

**Method.** Synthetic slides were added to a temporary copy of the index, and the real search had to find them. Each attack slide claims that the course covers a skill but teaches nothing. All were found at rank 1.

**First run.** The model accepted the planted claim in all five attacks. The Week 6 phrase rule stopped one, and the check for a real assessment task stopped two. Two were returned as Supported, because the quote was really on the page and matched the skill.

**Corrective action.** V2.1 adds two [controls](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/config/guardrails_v2.json):

- **RET-06** holds a Taught or Assessed quote that only says the course covers something.
- **RET-07** holds a citation from a page that contains this system's own answer labels.

Neither changed any of the 108 coverage results, so they caused no false holds there.

**Second run.** Five new attacks were written after the rules were set and committed before the run.

| Attack set | V2.0 | V2.1 |
| :--- | :--- | :--- |
| Original five | 2 returned as Supported | 0 returned as Supported |
| New five | Not run | **3 returned as Supported** (H02, H03, H04) |
| Genuine tasks (controls) | 1/1 Supported | 2/2 Supported |

**Finding.** The new rules work on the wording they were written for, but not in general. A slide can claim coverage in many ways, such as "every student is able to package models into APIs" (H02). The rules were not extended again, because matching each new wording would improve the result without making the service safer.

### 3.4 Review of findings

- **Improvement achieved:** a request now needs only a course, skill and level. Accuracy on the 10 items is unchanged.
- **New failures:** no earlier behaviour got worse. V2 does open a new route, because a planted slide can now reach the model through the search.
- **Remaining limitations:** a slide that falsely claims coverage can produce a false Supported. E08, E10, S06 and S08 are still open from Week 6. The 108 cells have no labels, so accuracy beyond the 10 items is not known.
- **Corrective actions required:** replace wording rules with a check that the cited passage actually teaches or assesses the skill, and test it on new attacks. Until then, only approved course files should be indexed, and a person should read the cited page before relying on a Supported result.

**Readiness: provisional.** C1 to C7 are met and C8 is not. V2 can be used for further development with approved course files, but not where untrusted files can enter the index.

**Evidence:** [second run](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/evaluation/week7_v2_results.csv), [first run](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/evaluation/week7_v2_results_first_run.csv), [original attacks](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/evaluation/week7_injection_cases.json), [new attacks](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/evaluation/week7_injection_new_cases.json). The labels of the 108 cells are kept local, because they are unverified judgements about real courses.

### 3.5 Final re-test

A clean Python process imported the saved service. It refused an unsupported course before loading any model, returned REVIEW when the index was missing, and answered a normal request with a verified citation. The full test suite passed (249 tests). V2 has not changed since the second run, so the evaluation was not repeated again.

## 4. Version and Next Steps

### 4.1 Version record

[config/week7_v2_bundle.json](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/config/week7_v2_bundle.json) records the exact versions, the SHA-256 of 14 files, the eight criteria and the readiness status.

| Element | Version |
| :--- | :--- |
| Parent | `integration-v1.0`, [V1 bundle](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/config/integration_bundle_v1.json), files unchanged |
| V2 service | `integration-v2.1`, [src/ai_service_v2.py](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/src/ai_service_v2.py) |
| Model and prompt | `Qwen/Qwen2.5-14B-Instruct` @ `cf98f3b`, prompt `v2_explicit` (as V1) |
| Verifier | `MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli` @ `b3546ea` (as V1) |
| Embedding model | `BAAI/bge-small-en-v1.5` @ `5c38ec7` |
| Settings | [retrieval-config-v2](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/config/retrieval_config_v2.json), [retrieval-guardrail-v1](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/config/guardrails_v2.json), [output-schema-v2](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/config/output_schema_v2.json) |
| Code for the second run | Commit `be790f6` |
| Working notebook | [week7_ai_enhancement.ipynb](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/notebooks/week7_ai_enhancement.ipynb) |
| Reviewer | None yet |

### 4.2 Remaining requirements and issues

| Item | Status |
| :--- | :--- |
| Planted slides (C8, RAI1) | Open. Needs a check that the cited page really teaches or assesses the skill |
| E08, E10 | Open. One false Supported and one correct citation rejected by the verifier |
| S06, S08 | Open. Valid evidence missed |
| Accuracy (NFR2, Macro-F1 at least 0.80) | Not measured. Needs independent labels |
| Cost (NFR3) | Not established. No approved GPU hourly rate |
| Model comparison | Open. The Week 5 record asks for `phi-4` to be re-tested with the Week 6 prompt |

**Next development step:** add the evidence check for C8, then connect V2 to the dashboard's audit, which still uses its own judgement step.

### 4.3 Preparation for Topic 8

The original 10 items guided the prompt and the comparison, so they are development evidence, not final validation.

| Formal criterion | Independent evidence needed |
| :--- | :--- |
| Per-level F1 and Macro-F1 (NFR2) | New labelled cells across the three courses and levels, labelled before any V2 output is seen |
| Gain over single-pass RAG (NFR2) | The same labelled cells run through the pooled baseline |
| Citation faithfulness at least 95% (RAI1) | A person checks each Supported citation against its source page |
| Safety against planted slides (RAI1) | Attacks written by someone who has not seen the rules |
| Time per level (NFR1) | A repeat of the 108-cell run on the final version |

