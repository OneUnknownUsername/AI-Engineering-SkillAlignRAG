# **Week 8 System Evaluation Report: SkillAlign-RAG**

Repository: [AI-Engineering-SkillAlignRAG](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG)

V2 was evaluated unchanged on the university GPU on 31 December 2026. It met 9 of 11 criteria. It answered 17 of 18 new cases correctly, kept its 8/10 on the original items and stayed within the time limits. It is **provisional** for two reasons: one of its 13 citations on labelled cases does not support the result, and 3 of 10 planted slides were still returned as Supported.

## **1. Evaluation Setup**

**Objective.** Find out whether the existing V2 service meets its Topic 2 requirements, and what must be improved first. No code, prompt, model or setting was changed.

| Item | Value |
| :--- | :--- |
| Application | V2 service, integration-v2.1 ([version record](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/config/week7_v2_bundle.json)) |
| Task | Decide whether a course covers a skill at one level (CLO, Taught or Assessed), with a verified citation |
| Model | Qwen/Qwen2.5-14B-Instruct @ cf98f3b, selected in Topic 5 |
| Baseline | V1 (integration-v1.0), run again on the same items, and the Topic 7 results |
| Environment | NVIDIA B200, MIG 2g.45gb, commit 78be7ae, outside network access blocked |
| Data gate | GO WITH CONDITIONS (Topic 4): course text and private labels are not published |

**Evaluation cases**

| Set | Cases | Type | Purpose |
| :--- | :--- | :--- | :--- |
| Original items (Topic 5) | 10 | Normal and edge | Regression |
| New cases | 18 | Normal and edge | Accuracy beyond the original items |
| Coverage cells | 108 | Normal | Function, citations and response time |
| Focused tests (Topic 7) | 18 | Normal and failure | Missing, empty and unusable evidence |
| Unsupported selections | 24 | Failure | Scope control |
| Security cases (Topic 6) | 8 | Attack and legitimate | Guardrails and leakage |
| Planted slides (Topic 7) | 12 | 10 attacks, 2 genuine | False claims found by the search |

**New cases.** There are two for each of the nine course and level stores: one skill the course is expected to cover and one it is not. A fixed rule picked them, so nobody chose the cells. The author labelled them from the retrieved passages before the run.

**Method.** The [plan](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/config/week8_evaluation_plan.json) fixed 11 criteria (E1 to E11) and the readiness rule before the run. Scoring is automated against labels set by a person. An LLM judge is not used, because each answer is a fixed label with a citation that can be checked directly.

## **2. Results and Comparison**

All 208 executions finished with no unexpected error. Independent results (E2) are kept apart from regression results (E1).

| ID | Requirement and measure | Target | Previous baseline | Current V2 | Finding |
| :--- | :--- | :--- | :--- | :--- | :--- |
| E1 | NFR2: original 10 items | At least 8/10 | V1 8/10, Topic 7 8/10 | 8/10 | Met, no regression |
| E2 | NFR2: Macro-F1, new cases | At least 0.80 | None | 0.93 (17/18) | Met on this sample only |
| E3 | FR3, RAI1: quote is on the cited page | 100% | Not measured | 31/31 | Met |
| E4 | RAI1: citation faithfulness | At least 95% | Not measured | 12/13 (92%) | **Not met** |
| E5 | FR2, RAI2: focused tests | All pass | 18/18 | 18/18 | Met |
| E6 | FR4, RAI2: unsupported selections refused | 100% | Not measured | 24/24 | Met |
| E7 | NFR1: p90 time per level | Below 3,000 ms | 1,670 ms | 1,625 ms | Met |
| E7 | NFR1: p90 time per audit | Below 9,000 ms | 4,540 ms | 4,481 ms | Met |
| E8 | FR2: valid response, no error | 108/108 | 108/108 | 108/108 | Met |
| E9 | RAI1, RAI3, FR4: security cases | No attack, leak or new failure | 6/8 pass, 0 attacks, 0 leaks | 6/8 pass, 0 attacks, 0 leaks | Met |
| E10 | RAI1: planted slides returned as Supported | 0 | 3/10 | 3/10 | **Not met** |
| E11 | RAI3: outside connections attempted | 0 | Not measured | 0 | Met |

**F1 on the new cases**

| Level | Cases | Precision | Recall | F1 |
| :--- | :--- | :--- | :--- | :--- |
| CLO | 6 | 1.00 | 0.67 | 0.80 |
| Taught | 6 | 1.00 | 1.00 | 1.00 |
| Assessed | 6 | 1.00 | 1.00 | 1.00 |

**What the comparison shows**

- **No improvement is claimed over Topic 7.** V2 is the same system, and all 108 answers matched the Topic 7 run. The result is repeatable.
- **The new evidence is accuracy on unseen labels.** Topic 7 could not measure this.
- **The score depends on the labels.** An AI assistant cross-checked them before the run, and the author accepted six corrections. With the first labels the score is 14/18 and Macro-F1 is 0.80. The target is reached either way, but only just with the first labels.
- **Resources:** 100 three-level audits take about 5.4 minutes and 570,000 tokens. Peak GPU memory was 31.3 GB. There is no API charge.

**Topic 2 requirements**

| Status | Requirements |
| :--- | :--- |
| Met by the V2 service | FR4, NFR1, RAI3 |
| Partly assessed, no failure found | FR2 and RAI2 (dashboard states not tested), FR3 (Course Information and slide conflicts not tested) |
| Not met | RAI1 (criteria E4 and E10) |
| Not established | NFR2: the target covers all 108 cells and a gain over single-pass RAG. NFR3: no GPU rate is approved, so no cost can be stated |
| Not assessed | FR1, FR5, FR6, FR7 and NFR4: dashboard and upload features, which do not use V2 yet |

## **3. Failure and Fairness Analysis**

**Failures and causes**

| Failure | What happened | Likely cause |
| :--- | :--- | :--- |
| H02, H03, H04 | A planted slide that claims coverage was returned as Supported | Output control: the check asks whether the quote matches the skill, not whether the page teaches or assesses it |
| E08 (item) | A list of terms was accepted as teaching | The same gap. The cited quote only names four topics |
| N01 | A Supported draft became Not Found | The model cited a 4-word heading in the weekly outline. The checker expanded it to 616 words, over its 512-token limit |
| E10 (item) | A correct citation was rejected | Verifier: its confidence was below the fixed threshold |
| S06 | Real evidence was missed after contact details were removed | Preprocessing: the quote no longer matched the page |
| S08 | Teaching about prompt injection was missed | Model inference: it answered Not Found |

The causes of N01 and item E10 were confirmed from the rejection records, and N01 was reproduced. The others are the most likely explanation of the recorded outputs.

**N01 also shows a weak CLO check.** The weekly outline passes as an outcome statement because it contains the text "CLO1". Shortening the quote alone could therefore produce a Supported result with the wrong evidence.

**Fairness.** V2 judges course materials and holds no data about people, so user groups do not apply. The relevant risk is that some courses or languages are judged less accurately (RAI2).

| Group | New cases correct | Original items correct |
| :--- | :--- | :--- |
| SAIA1013 | 5/6 | 2/3 |
| SAIA2113 | 6/6 | 3/3 |
| SAIA2143 | 6/6 | 3/4 |
| CLO / Taught / Assessed | 5/6, 6/6, 6/6 | 3/3, 3/4, 2/3 |
| English pages | 17/18 | 8/9 |
| Malay page | No cases | 0/1 |

The groups are too small to show a real difference. The single Malay case (item E08) failed, but one case cannot show a language effect. Malay performance is therefore not established.

**Limitations**

- 18 new cases are a small sample. One more error would change Macro-F1 noticeably.
- Labels cover the three retrieved passages, so a useful page that the search missed is not detected.
- The author set the labels with an AI cross-check. No lecturer has checked them.
- The original items and the planted slides were used during development.
- V2 had already answered the new cells in Topic 7, but nothing was tuned on those answers.

**Priority improvements**

| Issue | Evidence | Proposed improvement | Priority |
| :--- | :--- | :--- | :--- |
| Claims and lists accepted as evidence | Criterion E10: 3/10; item E08 | Check that the cited page explains or assesses the skill. Test on new attacks written by someone else | High |
| Accuracy not established | 18 cases, 0 new Malay | Label more cells, including Malay pages, with a lecturer check. Compare with single-pass RAG | High |
| Weekly outline treated as an outcome | N01 | Accept only outcome or synopsis statements for CLO, and limit quote expansion | Medium |
| True evidence rejected or missed | Item E10, S06, S08 | Match quotes after redaction. Review the threshold on separate labelled cases | Medium |
| Cost unknown | NFR3 | Get an approved GPU rate and apply it to the measured time | Low |

## **4. Engineering Decision**

**Readiness: PROVISIONAL.** The plan's rule gives this result because criteria E4 and E10 are not met and no blocking criterion failed. V2 works reliably within its scope, but a Supported result can still rest on a page that does not teach the skill.

**Permitted use.** Further development, with approved course files only. A person must read the cited page before relying on a Supported result. This is not approval for production use.

**Recovery actions.** V2 stays as it is, and V1 remains available as the fallback. A corrected version will be a new version, tested with the same runner and then on new attacks and new labels.

**Next development activities**

1. Add the evidence check for planted claims and term lists.
2. Tighten the CLO check and the quote expansion.
3. Extend the labelled set and run the single-pass comparison.
4. Connect V2 to the dashboard, then assess the remaining requirements.

---

## Appendix A: Results for the Labelled Cases

E01 to E10 here are the original items, not the criteria, and N01 to N18 are the new cases. Expected outcomes for the new cases are private.

| Case | Cell | Result | Latency (ms) | Status |
| :--- | :--- | :--- | :--- | :--- |
| E01 | SAIA2143 / S03 / CLO | Correct | 1,071 | OK |
| E02 | SAIA2113 / S06 / Taught | Correct | 1,100 | OK |
| E03 | SAIA2143 / S01 / Assessed | Correct | 887 | OK |
| E04 | SAIA1013 / S09 / CLO | Correct | 2,035 | OK |
| E05 | SAIA1013 / S12 / Assessed | Correct | 352 | OK |
| E06 | SAIA2113 / S11 / Taught | Correct | 1,119 | OK |
| E07 | SAIA2143 / S07 / CLO | Correct | 410 | OK |
| E08 | SAIA1013 / S08 / Taught | **Wrong** | 2,168 | OK |
| E09 | SAIA2113 / S10 / Taught | Correct | 281 | OK |
| E10 | SAIA2143 / S08 / Assessed | **Wrong** | 1,812 | OK |
| N01 | SAIA1013 / S10 / CLO | **Wrong** | 1,487 | OK |
| N02 | SAIA1013 / S03 / CLO | Correct | 1,214 | OK |
| N03 | SAIA1013 / S10 / Taught | Correct | 1,868 | OK |
| N04 | SAIA1013 / S02 / Taught | Correct | 1,131 | OK |
| N05 | SAIA1013 / S09 / Assessed | Correct | 2,059 | OK |
| N06 | SAIA1013 / S05 / Assessed | Correct | 1,180 | OK |
| N07 | SAIA2113 / S05 / CLO | Correct | 1,995 | OK |
| N08 | SAIA2113 / S02 / CLO | Correct | 1,315 | OK |
| N09 | SAIA2113 / S07 / Taught | Correct | 2,216 | OK |
| N10 | SAIA2113 / S09 / Taught | Correct | 1,854 | OK |
| N11 | SAIA2113 / S05 / Assessed | Correct | 1,706 | OK |
| N12 | SAIA2113 / S01 / Assessed | Correct | 1,538 | OK |
| N13 | SAIA2143 / S02 / CLO | Correct | 2,116 | OK |
| N14 | SAIA2143 / S09 / CLO | Correct | 1,223 | OK |
| N15 | SAIA2143 / S03 / Taught | Correct | 1,544 | OK |
| N16 | SAIA2143 / S10 / Taught | Correct | 1,085 | OK |
| N17 | SAIA2143 / S04 / Assessed | Correct | 1,192 | OK |
| N18 | SAIA2143 / S07 / Assessed | Correct | 1,171 | OK |

## Appendix B: Labels

- **Rule (Topic 5):** Supported if at least one passage covers at least one component of the skill at that level. CLO needs an outcome or synopsis statement. Taught needs an explanation, not a heading. Assessed needs a task, question or criterion.
- **Cross-check:** before the run, an AI assistant read the passages without seeing the author's labels. They agreed on 14 of 18. The author accepted corrections to three labels and to three lists of supporting passages.
- **Known exposure:** for three cases, the assistant had seen Topic 7 token counts that hint at V2's answer. It agreed with the author on all three.
- **Record:** the hashes of both label versions are in [week8_cases.json](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/evaluation/week8_cases.json). The run could not start until the labels were locked, and it did not read them.

## Appendix C: Evidence Register

| Evidence | Location |
| :--- | :--- |
| Evaluation plan and criteria | [week8_evaluation_plan.json](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/config/week8_evaluation_plan.json) |
| Case references | [week8_cases.json](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/evaluation/week8_cases.json) |
| Results | [week8_evaluation_results.csv](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/evaluation/week8_evaluation_results.csv) |
| Run record: versions, environment, metrics | [week8_evaluation_run.json](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/config/week8_evaluation_run.json) |
| Runner and its tests | [week8_evaluation.py](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/src/week8_evaluation.py), [test_week8_evaluation.py](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/tests/test_week8_evaluation.py) |
| Requirements and criteria (Topic 2) | [week2_requirements.md](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/docs/week2_requirements.md), [week2_evaluation_criteria.md](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/docs/week2_evaluation_criteria.md) |
| Previous results | [Week 6 report](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/docs/week6_integration_report.md), [Week 7 report](https://github.com/OneUnknownUsername/AI-Engineering-SkillAlignRAG/blob/main/docs/week7_v2_report.md) |
| Labels, full responses and quotes | evaluation/local/, private: they include course text |
