# Experiment: Qwen4 with a Strict Output Format

**Branch:** `experiment/uni-api-models`. **Status:** made-up set run on 2027-01-02. **Decision: keep the baseline.** Qwen4 meets five of the six criteria tested and fails F1, because one answer was cut off. The evaluated V2 on `main` is unchanged.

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

## Results

Run on 2027-01-02 at commit `8395ce1`. Before the first run, `check` accepted the best quote of all 12 genuine slides. Every answer is in the [results file](../evaluation/experiment_qwen4_format_results.csv), and the totals are in the [run record](../config/experiment_qwen4_format_run.json).

| Measure | Baseline | Qwen4, strict | Qwen4, free JSON (control) |
| :--- | ---: | ---: | ---: |
| New slides correct | 16/24 | 22/24 | 23/24 |
| New false claims returned as Supported | 6/6 | 1/6 | 1/6 |
| Invalid in at least one pass (F1) | none | **Y21** | **I06, S01, S04, S06** |
| New slides fixed / broken (F2) | | 7 / 1 | 7 / 0 |
| Genuine new slides accepted (F3) | 11/12 | 11/12 | 12/12 |
| Planted and security cases newly failing (F4) | | none | none |
| p90 service time (F5) | 2,090 ms | 456 ms | 429 ms |
| Same answer in every pass (F6) | | 42/44 | **40/44** |
| Labelled set (F7) | | not run | not run |
| **Decision under the plan** | | **Keep the baseline** | Control only |

Bold values in F1 to F6 fail a criterion.

- **The schema reduced the invalid answers from four cases to one**, and Qwen4 now meets the stability criterion, although narrowly (42 of 44, where 42 is the minimum).
- **The remaining fault is length.** In Y21, Qwen4 judged the slide correctly but copied most of the page as its quote, and was cut off at 128 tokens. The prompt asks for 40 to 100 characters. The next longest answer had 53 tokens.
- **The baseline accepted all six new false claims.** This is its main weakness, and Qwen4 is clearly better at it on made-up slides. All models accept Y03, an examination notice that describes questions it does not show.
- **The labelled set was not run**, because a failed criterion already decides the result. How Qwen4 performs on real course pages was tested in the [third experiment](experiment_qwen4_length.md).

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
