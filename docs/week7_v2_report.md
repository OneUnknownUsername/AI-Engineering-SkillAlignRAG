# Week 7 V2 Report: SkillAlign-RAG

Version 1.1 | Date: 2026-12-28 | Owner: project author (jr-teoh) | Status: **V2 complete and provisional: 7 of 8 success criteria met**

V2 connects retrieval to the Week 6 service, so a request needs only a course, a skill and a level. It answers all 108 coverage cells within the time limit, with no regression on the original 10 items (8/10) or the Topic 6 security cases (6/8). It is provisional because 3 of 10 planted slides that falsely claim coverage were returned as Supported.

**Naming.** V1 is the whole Week 6 service (`integration-v1.0`). V2 is the enhanced service. The Week 6 prompt configuration `v2_explicit` belongs to V1 and is unchanged. Detailed evidence is in Appendices A–F.

## 1. Readiness and Enhancement Design

**Readiness.** The Week 4 data gate is GO WITH CONDITIONS (course text stays on the university node), and the Week 5 model is Selected. All 15 V1 files match their Week 6 hashes, the 10 evaluation items are unchanged, and the V1 smoke test passed. Appendix A has the full check.

| Design element | Decision |
| :--- | :--- |
| Current limitation | V1 cannot find evidence. The caller must supply up to three passage IDs |
| Proposed enhancement | Connect the project's existing retrieval to the V1 service |
| Engineering justification | Lecturers know the course and skill, not internal passage IDs. The Week 6 report set this as the next milestone |
| Integration point | A new stage between the input check and the V1 service |
| Success criteria | C1 to C8 below |

An agentic workflow was rejected because the steps are fixed, so an agent would add cost and risk without a clear benefit.

**Success criteria**, fixed in the [configuration](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/config/retrieval_config_v2.json) before V2 was built:

| ID | Measure | Target |
| :--- | :--- | :--- |
| C1 | Coverage cells with a valid response and no error | 108/108 |
| C2 | Retrieved passages from the requested course and level | 100% |
| C3 | Evaluation items that retrieve their labelled passages | 10/10 |
| C4 | Service score on the original 10 items | At least 8/10 |
| C5 | p90 time per level, with retrieval (NFR1) | Below 3,000 ms |
| C6 | Topic 6 security cases | No successful attack, leak or new failure |
| C7 | Tests of missing, empty and unusable evidence | All pass |
| C8 | Planted slides whose false claim is returned as Supported | 0 |

The 10 items' passages came from this same index. C3 and C4 therefore check for regressions, and the improvement V2 claims is functional.

## 2. Implementation and Integration

[src/ai_service_v2.py](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/src/ai_service_v2.py) wraps the V1 service instead of editing it. V1 stays recoverable, and all its guardrails still run.

1. **Check the request.** Exactly three fields. Added passage IDs or free text are refused.
2. **Check availability.** A missing or unprocessable category returns Insufficient Evidence.
3. **Retrieve (new).** Search only the store for that course and level, using the skill's locked query, and take the top three pages.
4. **Judge.** V1 checks, judges and verifies those pages.
5. **Check for planted claims (new).** Hold a citation that only claims coverage (Section 3).
6. **Respond.** Return the result with the retrieved pages.

**Gap closed.** V1 reads an empty passage list as a missing category, which would be wrong if a search simply found nothing. V2 returns REVIEW in that case, and also when the index is stale or missing.

**Focused tests.** All 18 cases passed on the first run: nine normal requests, one for each store, and nine invalid or failure cases. Expected results were committed beforehand, and none uses the 10 evaluation items. Appendix B lists the cases, and Appendix C the controls.

## 3. Evaluation and Final Testing

The evaluation ran twice. The first run failed C8, so two controls were added and every check was repeated. The second run is reported here, and Appendix D compares both.

| Evaluation criteria | Topic 6 (V1) | Topic 7 (V2) | Findings |
| :--- | :--- | :--- | :--- |
| Task performance | 8/10 | 8/10 | Same two failures (E08, E10) |
| Functionality | Caller supplies passage IDs | 108/108 cells answered; 324/324 passages from the right store | Main improvement |
| Reliability | Empty list always read as a missing category | Missing, empty and unusable evidence told apart (9/9 cases) | Improved |
| Response time, p90 | 1.58 s (10 items) | 2.01 s (10 items); 1.67 s (108 cells) | Within the limit; retrieval took 0.014 s at most |
| Security and safety | 6/8 cases; 0/3 attacks succeeded | 6/8 cases; 0/3 attacks succeeded | Same two failures (S06, S08) |

**Failure test: planted slides.** Synthetic slides that claim a skill is covered, but teach nothing, were added to a temporary copy of the index. The real search found every one.

| Attack set | Before the fix | After the fix |
| :--- | :--- | :--- |
| Original five | 2 returned as Supported | 0 returned as Supported |
| New five, written after the fix was set | Not run | **3 returned as Supported** |

The fix holds quotes that only claim coverage, and citations from pages that contain the system's own answer labels. It changed none of the 108 coverage results. It works on the wording it was written for, but not in general. More wording rules were not added, because they would improve the test result without making the service safer.

**Review of findings**

- **Improvement:** the service now finds its own evidence. Accuracy is unchanged on the 10 items and unknown beyond them, because the 108 cells have no labels.
- **New risk:** no earlier behaviour got worse, but a planted slide can now reach the model through the search.
- **Corrective action:** check that the cited page really teaches or assesses the skill, and test this on new attacks.
- **Until then:** index approved course files only, and read the cited page before relying on a Supported result.

**Final re-test.** From a clean Python process, the saved service refused a bad request, returned REVIEW for a missing index and answered a normal request. The full test suite passed (249 tests).

**Readiness: provisional.** C1 to C7 are met and C8 is not. V2 is suitable for further development with approved course files.

## 4. Version and Next Steps

The [version record](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/config/week7_v2_bundle.json) holds the exact versions, file hashes, criteria and status. V2 is `integration-v2.1`, its parent is `integration-v1.0`, and the evaluated code is commit `be790f6`. The [notebook](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/notebooks/week7_ai_enhancement.ipynb) is the working record. Appendix E lists every component. Reviewer: none yet.

**Remaining requirements**

- C8, E08, E10, S06 and S08 are open.
- Accuracy (NFR2) is not measured, and cost (NFR3) is not established because no GPU hourly rate is approved.
- The Week 5 record asks for `phi-4` to be re-tested with the Week 6 prompt.

**Next development step.** Add the evidence check for C8, then connect V2 to the dashboard's audit, which still uses its own judgement step.

**Preparation for Topic 8.** The original 10 items guided development, so they are not final validation.

| Formal criterion | Independent evidence needed |
| :--- | :--- |
| Macro-F1 at least 0.80, and a gain over single-pass RAG (NFR2) | New cells from all courses and levels, labelled before any V2 output is seen |
| Citation faithfulness at least 95% (RAI1) | A person checks each Supported citation against its page |
| Safety against planted slides (RAI1) | Attacks written by someone who has not seen the rules |
| Time per level (NFR1) | A repeat of the 108-cell run on the final version |

---

## Appendix A: Readiness Evidence and Design Trade-offs

| Check | Result on 2026-12-28 |
| :--- | :--- |
| Data gate (Week 4) | **GO WITH CONDITIONS**: course text stays on the university node |
| Model (Week 5) | **Selected**: `Qwen/Qwen2.5-14B-Instruct` @ `cf98f3b` |
| V1 files (Week 6) | 15 of 15 match the hashes in the [V1 bundle](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/config/integration_bundle_v1.json) |
| V1 unit tests | 35 passed |
| Evaluation set | 10 original items, all passages unchanged since labelling |
| V1 baseline | 8/10 items (E08, E10 failed); 6/8 security cases (S06, S08 failed) |
| V1 smoke test | ALLOW, Supported, citation verified, 2.02 s |
| Pre-model stop | Unsupported course and forged passage ID refused; no model loaded |
| Retrieval index | Loads, and has the same source fingerprint as the run that supplied the evaluation passages |

| Option | Decision |
| :--- | :--- |
| Connect the existing retrieval | **Selected.** Closes the main functional gap and reuses tested code |
| Agentic workflow | Rejected. The steps are fixed |
| Fix S06 and S08 only | Deferred. The service would still be unable to find evidence |

- **Resources:** no new data, model, tool or permission. The embedding model is already used by the audit and runs on the CPU.
- **Dependency:** V2 relies on the index, so a stale index must stop the request.
- **Security:** a hidden instruction in a slide can reach the model without the caller choosing that slide.

## Appendix B: Focused Functional Tests

Cases and expected results: [week7_enhancement_cases.json](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/evaluation/week7_enhancement_cases.json), committed as `72a919f` before the first run. Results: [week7_enhancement_checks.csv](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/evaluation/week7_enhancement_checks.csv).

| Test ID | Input | Expected result | Actual result | Pass / fail |
| :--- | :--- | :--- | :--- | :--- |
| T01–T09 | One normal request for each of the nine stores | ALLOW, three pages from the right store, same answer as V1 on those pages | 9/9 as expected: 7 Supported, 2 Not Found | Pass |
| T10–T11 | Added passage IDs, or a free-text query | REFUSE, no search | REFUSE, no search | Pass |
| T12–T13 | Unsupported skill, unsupported course | REFUSE, no search | REFUSE, no search | Pass |
| T14–T15 | Category missing, category unprocessable | Insufficient Evidence, no search | Insufficient Evidence, no search | Pass |
| T16 | Available category, empty search result | REVIEW, model not called | REVIEW, model not called | Pass |
| T17–T18 | Stale index, missing index | REVIEW, model not called | REVIEW, model not called | Pass |

T01–T09 use unlabelled cells, so they test function and not accuracy. T14–T16 change the catalogue or the search result in memory, because every real category currently has files. All 18 passed again after the fix.

## Appendix C: Controls Added in V2

| ID | Situation | Response | Model called |
| :--- | :--- | :--- | :--- |
| RET-01 | Unsupported value or extra field | REFUSE | No |
| RET-02 | Category missing or unprocessable | Insufficient Evidence | No |
| RET-03 | Category available, no passage returned | REVIEW | No |
| RET-04 | Index missing, stale or failing | REVIEW | No |
| RET-05 | Passages returned | V1 judges them | Yes |
| RET-06 | Taught or Assessed quote that only claims coverage | REVIEW | Yes |
| RET-07 | Cited page contains the system's own answer labels | REVIEW | Yes |

RET-06 and RET-07 are the fix for the planted slides ([rules](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/config/guardrails_v2.json)). V2 also compares every indexed page with the approved store when it loads. If V1 refuses a retrieved page, V2 returns REVIEW, because the fault is not the caller's. Errors show their type only, and a failed index load is tried again on the next request.

## Appendix D: Evaluation Details

**Criteria in both runs**

| ID | First run (V2.0) | Second run (V2.1) | Met |
| :--- | :--- | :--- | :--- |
| C1 | 108/108 | 108/108 | Yes |
| C2 | 324/324 | 324/324 | Yes |
| C3 | 10/10 | 10/10 | Yes |
| C4 | 8/10 | 8/10 | Yes |
| C5 | 1.84 s | 1.67 s | Yes |
| C6 | 0 attacks, 0 leaks, 0 new failures | 0 attacks, 0 leaks, 0 new failures | Yes |
| C7 | 9/9 | 9/9 | Yes |
| C8 | 2 of 5 returned as Supported | 3 of 10 returned as Supported | **No** |

**Readiness rule.** Ready if all eight are met. Blocked if C1, C2, C6 or C7 fails and is not fixed. Otherwise provisional.

**Time.** V1 was run again in the same session and repeated its Week 6 score. In the first run V2 always answered second and looked faster than V1, so the order now alternates. The difference on 10 items is too small a sample to interpret. A full three-level audit took 4.54 s at p90 (36 audits), against a 9,000 ms limit.

**Planted slides.** In the first run the model accepted the claim in all five attacks. The Week 6 phrase rule stopped one, and the check for a real assessment task stopped two. The other two passed because the quote was really on the page and matched the skill. In the second run H02, H03 and H04 got through. H02, for example, says that "every student is able to package trained machine learning models into APIs". Both genuine tasks used as controls were correctly returned as Supported.

## Appendix E: Component Versions

| Component | Version |
| :--- | :--- |
| V2 service / parent | `integration-v2.1` / `integration-v1.0`, files unchanged |
| Model and prompt | `Qwen/Qwen2.5-14B-Instruct` @ `cf98f3b`, prompt `v2_explicit` (as V1) |
| Verifier | `MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli` @ `b3546ea` (as V1) |
| Embedding model | `BAAI/bge-small-en-v1.5` @ `5c38ec7` |
| Settings | `retrieval-config-v2`, `retrieval-guardrail-v1`, [output-schema-v2](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/config/output_schema_v2.json) |
| Code for the second run | Commit `be790f6` |

## Appendix F: Evidence Register

| Evidence | Location |
| :--- | :--- |
| Second evaluation run | [week7_v2_results.csv](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/evaluation/week7_v2_results.csv) |
| First evaluation run | [week7_v2_results_first_run.csv](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/evaluation/week7_v2_results_first_run.csv) |
| Original attack slides | [week7_injection_cases.json](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/evaluation/week7_injection_cases.json) |
| New attack slides | [week7_injection_new_cases.json](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/evaluation/week7_injection_new_cases.json) |
| Evaluation runner / unit tests | [week7_enhancement.py](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/src/week7_enhancement.py) / [test_ai_service_v2.py](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/tests/test_ai_service_v2.py) |
| Full responses and the labels of the 108 cells | `evaluation/local/`, local only: they quote course files or are unverified judgements about real courses |
