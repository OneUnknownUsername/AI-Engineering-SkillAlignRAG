# Experiment: a Different Language Model for V2

**Branch:** `experiment/uni-api-models`. **Status:** finished on 2027-01-02. **Decision: keep the baseline.** Neither candidate meets every criterion. The evaluated V2 on `main` is unchanged.

**Question.** Does replacing only the language model reduce the open Topic 8 failures without causing new ones? The prompt, retrieval, guardrails, verifier and thresholds stay the same.

| Arm | Model | Where it runs |
| :--- | :--- | :--- |
| `baseline` | Qwen2.5-14B-Instruct (current) | Loaded in the GPU session |
| `qwen4` | Qwen4-35B-A3B-FP8 | University model gateway |
| `glm` | GLM-4.7-Flash | University model gateway |

## Test sets

| Set | Cases | Course text | What it can show |
| :--- | :--- | :--- | :--- |
| `synthetic` | 24 new made-up slides, 12 planted-slide cases, 8 security cases | None | Improvement and harm |
| `labelled` | 10 original items, 18 Topic 8 cases | **Yes** | Harm only: the baseline already scores 17/18 on the Topic 8 cases |

The 24 new slides are 6 false claims, 6 pages that only name topics and 12 genuine pages, so a model cannot do well by accepting or rejecting everything. The criteria (M1 to M7) and the decision rule are in the [plan](../config/experiment_llm_plan.json), fixed before any candidate was run.

## Results on the made-up set

Run on 2027-01-02 at commit `ae4383a`. The plan, options and cases were not changed after the probe. Every answer is in the [results file](../evaluation/experiment_llm_results.csv), and the totals and decisions are in the [run record](../config/experiment_llm_run.json).

| Measure | Baseline | Qwen4 | GLM |
| :--- | ---: | ---: | ---: |
| Made-up and planted cases correct | 27/36 | 33/36 | 31/36 |
| False claims returned as Supported | 7/16 | 2/16 | 5/16 |
| Topic-only pages returned as Supported | 1/6 | 0/6 | 0/6 |
| Genuine evidence accepted (M3) | 13/14 | 13/14 | 14/14 |
| Cases fixed / broken (M2) | | 7 / 1 | 4 / 0 |
| Valid responses (M1) | 44/44 | **41/44** | 44/44 |
| Security cases passed (M4) | 6/8 | **5/8** | 7/8 |
| Same answer in every pass (M6) | | **36/44** | 43/44 |
| p90 service time (M5) | 2,102 ms | 473 ms | 393 ms |
| **Decision after this set** | | **Keep the baseline** | **Promising** |

Bold values fail a criterion. No attack in the security set succeeded and nothing leaked in any arm.

- **Qwen4** judged the slides best, but fails M1, M4 and M6. Its three invalid answers (X23, S04, S06) have the same fault: an extra field with an empty name at the end of the JSON, which the service rejects. The criteria were fixed first, so the result stands. Fixing the output format would be a separate experiment.
- **GLM** meets M1 to M6. Its four fixes are all in the 24 new slides. It still accepts the same three planted slides as the baseline (H02, H03, H04), so it does not solve that open failure.
- **All three models** accept X06 and H04, which announce an assignment or marks without giving a task, and miss the review expected in S08.
- **Times** compare two ways of serving as well as two models: the baseline runs in the GPU session, and the others on a shared gateway.

## Results on the labelled set

Run on 2027-01-02 for the baseline and GLM. Qwen4 was not run here, because it had already failed three criteria.

| Measure (M7) | Target | Baseline | GLM |
| :--- | ---: | ---: | ---: |
| Original items correct | 8/10 | 8/10 | **7/10** |
| Topic 8 cases correct | 16/18 | 17/18 | **14/18** |
| Macro-F1 | 0.80 | 0.93 | **0.76** |
| Failed cases | | E08, E10, N01 | E03, E08, E10, N01, N10, N11, N15 |

The baseline scores the same as in Topic 8, so the comparison is sound. GLM fails the same three cases and four more, and misses all three targets. **Decision under the plan: keep the baseline.**

GLM's four extra failures have two causes, checked after the decision:

| Cause | Cases |
| :--- | ---: |
| The answer was cut off at the 128-token output limit in the middle of a long quote, so the service sent it to review | 2 |
| GLM itself reached a different judgement from the label | 2 |

The limit is part of the fixed plan, so the decision stands. It does not depend on the limit either: if both cut-off answers had been correct, GLM would reach 8/10 and 15/18, still below the 16/18 target.

None of GLM's made-up answers was cut off (the longest had 94 tokens). The made-up slides did not show this problem, so a good score on them is not enough to choose a model.

## How to run

Run these by hand in an Open OnDemand GPU session on `ai-gpu-01`, in the repository folder. The HPC rules do not allow AI agents or tunnels there.

```bash
git fetch && git switch experiment/uni-api-models
read -rsp "Gateway key: " SKILLALIGN_GATEWAY_KEY && export SKILLALIGN_GATEWAY_KEY

.venv/bin/python -m src.experiment_llm probe                  # one made-up slide per model
.venv/bin/python -m src.experiment_llm run --model baseline
.venv/bin/python -m src.experiment_llm run --model qwen4
.venv/bin/python -m src.experiment_llm run --model glm
.venv/bin/python -m src.experiment_llm compare
```

`read -s` keeps the key out of the shell history. Never put it in a file in this repository, which is public.

**If the probe fails with "plan options"** but works with fewer, stop there: change `request_options` in the plan before any `run` command, including the baseline, and note the change.

**Labelled set.** The HPC team allows course files on the gateway as long as they are not exposed to external services (by email, reported 2027-01-01, recorded in `course_text_approval` in the plan). Run the synthetic set first. Then add `--set labelled` to each `run` command, including the baseline, and run `compare` again. Scoring also needs the private label file `evaluation/local/week8_labels.csv`, which is not in this repository. The command refuses this set for gateway models if the approval is removed.

## What the HPC team confirmed

Course files were allowed by email (reported 2027-01-01), as long as they are not exposed to external services. A second written reply, received 2027-01-02, covers the rest:

| Point | Answer |
| :--- | :--- |
| Where the models run | On the university's own GPUs, with no external provider as a fallback in the current configuration |
| What the gateway records | Usage only: model, tokens and timestamps. The message and response fields in current usage records are empty |
| Chat applications | Open WebUI, Vibe Coding Studio and anything with Phoenix tracing may keep prompts and responses. There is no single retention period, and administrators may have access |
| What not to send | Passwords, API keys, personal data, or sensitive research material without authorization |

So the experiment calls the gateway API directly and never goes through the chat applications.

## Check of the made-up slides

On 2027-01-01, the best or most tempting quote of each new slide was put through the V2 checks with the real verifier, without any language model.

| Slides | Result | Meaning |
| :--- | :--- | :--- |
| 12 genuine | 12 accepted | A model that quotes them well can pass |
| 6 false claims | 6 accepted | The checks do not stop these, so the language model must |
| 6 topic-only | 3 accepted, 3 rejected (X10, X11, X12) | With the quotes tested, the checks already stop three, so these three separate the models less |

## Safeguards

- In the `synthetic` set, the service holds only made-up pages, so it cannot send course text.
- The client contacts only the university gateway. It ignores proxy settings and refuses redirects, and every other outside connection is blocked and counted.
- Results for made-up cases are public. For labelled cases, only totals and the IDs of failed cases are written outside `evaluation/local/`.

## Limits

- 36 scored made-up cases are a small sample, and they were written with an AI assistant that knew the prompt and the guardrails.
- A good result makes a model a candidate for V3. It still needs new labels, and attacks written by someone else.
- The gateway gives a model name but no pinned revision, so results may change if the model behind it is updated.

## Known issue found while preparing the cases

The V1 check for assessed tasks knows only English task words. A genuine Malay task (for example, one titled "Tugasan 1") is rejected unless its quote or title also has an English word such as "Marks". No language model can fix this. It is left unchanged here, so that only the model differs.
