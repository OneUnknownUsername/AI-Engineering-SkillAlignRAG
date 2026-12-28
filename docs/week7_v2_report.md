# Week 7 V2 Report: SkillAlign-RAG

Version 0.1 | Date: 2026-12-28 | Owner: project author (jr-teoh) | Status: **Step 0 and A1 complete; V2 not yet built**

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
