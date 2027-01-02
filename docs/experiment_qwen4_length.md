# Experiment: Qwen4 with a Limited Quote Length

**Branch:** `experiment/uni-api-models`. **Status:** prepared on 2027-01-02, not run yet. The evaluated V2 on `main` is unchanged.

**Question.** In the [second experiment](experiment_qwen4_format.md), Qwen4 failed only one criterion: it copied most of one page as its quote, and the answer was cut off. Does it meet every criterion once the quote has a maximum length? How does it perform on real course pages, which have not been tested with this model?

**The one change.** The strict JSON schema now also limits the quote to 250 characters. The prompt, retrieval, guardrails, verifier, thresholds and 128-token limit stay the same.

**Why 250.** The longest accepted Qwen4 quote so far had 198 characters, so normal quotes are not affected. In the densest text so far, 250 characters still fit within 128 tokens. If the limit stops a quote in the middle of a word, the quote is still an exact copy of the page, so the verifier can check it.

| Arm | Model and format | Role |
| :--- | :--- | :--- |
| `baseline` | Qwen2.5-14B-Instruct, as in V2 | Comparison |
| `qwen4_capped` | Qwen4-35B-A3B-FP8, strict schema and 250-character quote | Candidate |
| `qwen4_strict` | Qwen4-35B-A3B-FP8, strict schema as in the second experiment | Control: shows what the limit changes. Made-up set only, never a candidate |

## Test sets and rules

| Set | Cases | Course text |
| :--- | :--- | :--- |
| `synthetic` | 24 **new** made-up slides, 12 planted-slide cases, 8 security cases | None |
| `labelled` | 10 original items, 18 Topic 8 cases | **Yes** |

The new slides are 6 false claims, 6 pages that only name topics and 12 genuine pages, each with about 135 to 190 words.

The criteria (F1 to F7) and the decision rule are the same as in the second experiment. They are in the [plan](../config/experiment_qwen4_length_plan.json), with two rules fixed before the first run:

- **The labelled set is run for `baseline` and `qwen4_capped` whatever the made-up set shows**, because the performance on real pages is still unknown. This does not change the decision rule: one failed criterion keeps the baseline.
- **This is the last experiment on Qwen4's output format.** If a criterion fails, the baseline stays and the format is not adjusted again.

## How to run

By hand, in an Open OnDemand GPU session, in the repository folder:

```bash
.venv/bin/python -m src.experiment_qwen4_length check     # new slides against the real verifier, no language model
.venv/bin/python -m src.experiment_qwen4_length probe     # does the gateway apply the limit?
```

The probe sends Y21, the slide that was cut off in the second experiment, and then asks Qwen4 to copy a whole page. It sends none of the new slides. Stop here if `check` lists a genuine slide whose best quote is rejected, or if `probe` does not end with `Ready to run`. Any correction must come before the first run.

```bash
.venv/bin/python -m src.experiment_qwen4_length run --model baseline
.venv/bin/python -m src.experiment_qwen4_length run --model qwen4_capped
.venv/bin/python -m src.experiment_qwen4_length run --model qwen4_strict
.venv/bin/python -m src.experiment_qwen4_length run --model baseline --set labelled
.venv/bin/python -m src.experiment_qwen4_length run --model qwen4_capped --set labelled
.venv/bin/python -m src.experiment_qwen4_length compare
```

Scoring the labelled set needs the private file `evaluation/local/week8_labels.csv`. Permission to send course files to the gateway is recorded in the plan. The safeguards of the first experiment apply here too, because all three use the same runner and client.

## Limits

- This is the third attempt with Qwen4, and each attempt was designed after seeing the last one. A pass is therefore weaker evidence than a pass at the first attempt.
- 24 new slides are a small sample. They were written with an AI assistant that knew the prompt, the guardrails and the earlier results.
- The planted, security and labelled cases have been used before, so they can show harm but are not fresh evidence.
- The prompt was developed with Qwen2.5-14B. This tests a replacement, not which model is better in general.
- A model that passes is only a candidate for V3. It still needs new labels, and attacks written by someone else.
