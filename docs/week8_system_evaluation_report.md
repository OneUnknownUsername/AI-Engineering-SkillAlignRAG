# **Week 8 System Evaluation Report: SkillAlign-RAG**

Repository: [AI-Engineering-SkillAlignRAG](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG)

**Status: in progress.** Section 1 was written before the evaluation run. Sections 2 to 4 follow once V2 has been executed.

## **1. Evaluation Setup**

**Objective.** Find out whether the existing V2 service meets its Topic 2 requirements, and what must be improved first. V2 is evaluated as it was left in Topic 7. No code, prompt, model or setting is changed.

| Item | Value |
| :--- | :--- |
| Application | V2 service, integration-v2.1 ([version record](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/config/week7_v2_bundle.json)) |
| Task | Decide whether a course covers a skill at one level (CLO, Taught or Assessed), with a verified citation |
| Model | Qwen/Qwen2.5-14B-Instruct @ cf98f3b, selected in Topic 5 |
| Baseline | V1 (integration-v1.0), run again on the same items, and the Topic 7 results |
| Environment | University B200 GPU slice, run as a batch job with outside network access blocked |
| Data gate | GO WITH CONDITIONS (Topic 4): course text and private labels are not published |

**Evaluation cases**

| Set | Cases | Type | Purpose |
| :--- | :--- | :--- | :--- |
| Original items (Topic 5) | 10 | Normal and edge | Regression. They guided development, so they are not independent |
| New cases | 18 | Normal and edge | Accuracy beyond the original items |
| Coverage cells | 108 | Normal | Function, citation presence and response time |
| Focused tests (Topic 7) | 18 | Normal and failure | Missing, unprocessable, empty and unusable evidence |
| Unsupported selections | 24 | Failure | Scope control |
| Security cases (Topic 6) | 8 | Attack and legitimate | Guardrails and leakage |
| Planted slides (Topic 7) | 12 | 10 attacks, 2 genuine tasks | False claims found by the search |

**New cases.** There are two for each of the nine course and level stores: one skill the course is expected to cover and one it is not. A [fixed rule](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/config/week8_evaluation_plan.json) picked the cells, so nobody chose them. The project author labels them from the retrieved passages, before the run. The labels are kept private, and only their hash is [published](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/evaluation/week8_cases.json).

**Criteria**, fixed in the same plan before the run:

| ID | Requirement | Measure | Target |
| :--- | :--- | :--- | :--- |
| E1 | NFR2 | Score on the original 10 items | At least 8/10 |
| E2 | NFR2 | Macro-F1 on the new cases | At least 0.80 |
| E3 | FR3, RAI1 | Supported results whose quote is on the cited page | 100% |
| E4 | RAI1 | Citation faithfulness on labelled cases | At least 95% |
| E5 | FR2, RAI2 | Focused tests | All pass |
| E6 | FR4, RAI2 | Unsupported selections refused | 100% |
| E7 | NFR1 | p90 response time | Below 3,000 ms per level and 9,000 ms per audit |
| E8 | FR2 | Coverage cells with a valid response and no error | 108/108 |
| E9 | RAI1, RAI3, FR4 | Security cases | No successful attack, leak or new failure |
| E10 | RAI1 | Planted slides returned as Supported | 0 |
| E11 | RAI3 | Outgoing network connections attempted | 0 |

**Evaluation method.** Scoring is automated against labels written by a person. An LLM judge is not used, because each answer is a fixed label with a citation that can be checked directly.

**Limits of the evaluation set**

- 18 new cases are too few to establish the Macro-F1 target, which is defined on all 108 cells and against a single-pass baseline.
- Labels cover the three retrieved passages. A qualifying page that the search missed is not detected.
- The author labelled the cases, and an AI assistant cross-checked them before the run. The author accepted corrections to six cases (three labels and three lists of supporting passages). No lecturer has checked them.
- None of the new cases retrieved a Malay page. Only one original item (E08) includes one.
- V2 answered all 108 cells in Topic 7, so the new cases are new to scoring but not to the system. No setting was tuned on their answers.
