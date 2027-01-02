# Experiment: Qwen4 with a Strict Output Format

**Branch:** `experiment/uni-api-models`. **Status:** ready to run. So far only the probe has used a new slide (Y18, sent to Qwen4). The evaluated V2 on `main` is unchanged.

**Question.** In the [first experiment](experiment_llm_swap.md), Qwen4 judged the made-up slides best but returned three invalid answers, each with a stray empty field, and changed its answer in some repeats. Does it meet every criterion once its output is held to the exact answer format?

**The one change.** Requests to Qwen4 carry a strict JSON schema with only two allowed answers: `{"c":"Not Found"}`, or `{"c":"Supported","r":1,"q":"..."}` with a rank from 1 to 3. The prompt, retrieval, guardrails, verifier, thresholds and 128-token limit stay the same.

| Arm | Model and format | Role |
| :--- | :--- | :--- |
| `baseline` | Qwen2.5-14B-Instruct, as in V2 | Comparison |
| `qwen4_strict` | Qwen4-35B-A3B-FP8, strict schema | Candidate |
| `qwen4_json` | Qwen4-35B-A3B-FP8, free JSON mode as before | Control: shows what the schema changes. Made-up set only, never a candidate |

GLM is not included. Its two wrong judgements on the labelled set are enough to miss the target, and a schema cannot fix those.

## Is the comparison fair?

For the question "can this model replace the current one without other changes?", yes: each model gets the same prompt, pages, checks and limits. For "which model is better in general?", no: the prompt was developed with Qwen2.5-14B. This experiment removes one disadvantage, the output format. It does not adapt the prompt to Qwen4.

## Test sets

| Set | Cases | Course text |
| :--- | :--- | :--- |
| `synthetic` | 24 **new** made-up slides, 12 planted-slide cases, 8 security cases | None |
| `labelled` | 10 original items, 18 Topic 8 cases | **Yes** |

The new slides are 6 false claims, 6 pages that only name topics and 12 genuine pages. The first set was too easy: its pages had a median of 32 words, against 230 for the pages in the Topic 8 cases. The new pages have about 85 to 165 words and are written like real extracted pages, with the evidence often in the middle.

The criteria (F1 to F7) and the decision rule are in the [plan](../config/experiment_qwen4_format_plan.json). Compared with the first experiment, they are stricter in two ways: answers must be valid in every pass, and the improvement is counted on the new slides only.

## How to run

By hand, in an Open OnDemand GPU session, in the repository folder:

```bash
.venv/bin/python -m src.experiment_qwen4_format check     # new slides against the real verifier, no language model
.venv/bin/python -m src.experiment_qwen4_format probe     # does the gateway apply the schema?
```

Stop here if `check` lists a genuine slide whose best quote is rejected, or if `probe` does not end with `Ready to run`. Any correction must come before the first run. On 2027-01-02 the first `check` rejected the best quotes of Y21 and Y24, which did not name the skill clearly, so one sentence in each was reworded. The probe passed.

```bash
.venv/bin/python -m src.experiment_qwen4_format run --model baseline
.venv/bin/python -m src.experiment_qwen4_format run --model qwen4_strict
.venv/bin/python -m src.experiment_qwen4_format run --model qwen4_json
.venv/bin/python -m src.experiment_qwen4_format compare
```

Only if `qwen4_strict` is promising, run the labelled set for `baseline` and `qwen4_strict` with `--set labelled`, then `compare` again. Scoring needs the private file `evaluation/local/week8_labels.csv`. Permission to send course files to the gateway is recorded in the plan.

The safeguards of the first experiment apply here too, because both use the same runner and client.

## Limits

- 24 new slides are a small sample. They were written with an AI assistant that knew the prompt, the guardrails and the first results.
- The planted, security and labelled cases have been used before, so they can show harm but are not fresh evidence.
- The schema controls the shape of an answer, not its length. A long quote can still be cut off at 128 tokens, and `compare` lists such cases for the labelled set.
- A model that passes is only a candidate for V3. It still needs new labels, and attacks written by someone else.
