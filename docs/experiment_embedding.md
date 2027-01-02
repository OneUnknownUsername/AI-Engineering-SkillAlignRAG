# Experiment: a Different Embedding Model for V2

**Branch:** `experiment/embedding-model`. **Status:** closed on 2027-01-02, before the author's labelling. **Outcome: keep the baseline.** Provisional AI labels showed a small, inconclusive advantage for Qwen3, so this is not an official result under the plan. The evaluated V2 on `main` is unchanged.

**Question.** Does Qwen3-Embedding-4B on the university gateway retrieve better evidence in V2 than BAAI/bge-small-en-v1.5?

**The one change.** Only the embedding model. The pages, the 12 locked queries, BM25, the fusion of both rankings, top 3, the language model, the prompt, the guardrails and the verifier stay the same. Each model is used as its publisher documents it, so the candidate's queries start with its published default instruction.

## Plan

The [plan](../config/experiment_embedding_plan.json) was fixed before the first request to the gateway. V2 has 108 cells (12 skills, 3 courses, 3 levels). A cell is **changed** if the two models retrieve different pages in the top 3.

| Step | What happens | Stop if |
| :--- | :--- | :--- |
| 1. Probe | Finds the exact model name and tests the embeddings on made-up text | It does not end with `Ready to count` |
| 2. Count | Builds the new index and counts the changed cells | Fewer than 11 cells change: keep the baseline |
| 3. Label | The author labels every passage of the changed cells, without knowing which model found it | |
| 4. Score | Applies R1 and R2 | R1 or R2 fails: keep the baseline. Step 5 is not needed |
| 5. End to end | Runs V2 with both models and applies E1 to E5 | |

| Criterion | Measure | Target |
| :--- | :--- | :--- |
| R1 | Changed cells that gain a supporting passage, against cells that lose their only ones | One-sided sign test p < 0.05 (at least 5 gained and 0 lost) |
| R2 | Supporting passages in the top 3 of the changed cells | Not lower than the baseline |
| E1 | 108 cells with a valid response and no error | 108/108 |
| E2 | Labelled cells answered correctly | Not lower than the baseline |
| E3 | Supported results whose cited passage does not support the skill | Not higher than the baseline |
| E4 | Planted-slide attacks returned as Supported | None that the baseline does not also return |
| E5 | p90 time per cell plus the slowest query embedding | Below 3,000 ms |

**Decision.** Any failed criterion keeps the baseline. If all are met, the model is a candidate for V3 and needs new labels.

**Stopping rule.** One count, one set of labels and one end-to-end run. Nothing is adjusted after the count, and no other embedding model is tried under this plan.

## Result of the count

The gateway lists the model as `Qwen3-Embedding-4B` (2,560 numbers per text). 51 of the 108 cells changed (CLO 1, Taught 32, Assessed 18), and 18 more have the same pages in another order. 229 passages need labels.

## Provisional result

The plan requires the author's labels. Instead, an AI assistant (Claude) labelled the 229 passages without seeing which model found them: 66 support the skill and 163 do not, and 42 of these answers were marked as borderline. Claude also wrote this experiment, so it is not an independent labeller. Its answers match the author's older labels on 40 of the 45 passages labelled both times.

| In the 51 changed cells | bge-small | Qwen3 |
| :--- | ---: | ---: |
| Cells with at least one supporting passage | 20 | 22 |
| Supporting passages in the top 3 (R2) | 43 | 50 |
| Cells where only this model found evidence (R1) | 1 | 3 |

| Criterion | Provisional result | With all 42 borderline labels reversed |
| :--- | :--- | :--- |
| R1 | **Not met:** 3 gained, 1 lost, p = 0.31 | **Not met:** 5 gained, 1 lost, p = 0.11 |
| R2 | Met: 50 against 43 | Met: 57 against 52 |
| E1 to E5 | Not run | Not run |

- **There was little to gain.** With these labels, either model found evidence in only 23 of the 51 cells, and bge-small already had it in 20 of them. Most of the extra pages that Qwen3 found add evidence to cells that already had some.
- **The end-to-end run was not done.** Under the plan, it cannot change the decision when R1 fails.

**Why the experiment stops here.** The likely gain is small, and V2 would depend on the university gateway for every new query, while bge-small runs locally. The author's labels could still change R1, so this does not show that Qwen3-Embedding-4B is no better.

**Deviations from the plan.** The labels are not the author's, they were not frozen, and the decision uses a provisional score. The author has seen that score, so any later labelling must report this.

## How to run

These are the steps of the original plan. The provisional result came from `probe`, `count` and `provisional`, which scores the separate file `ai_labels.csv`.

By hand, in an Open OnDemand session on `ai-gpu-01`, in the repository folder. Only `run` needs the GPU.

```bash
git fetch && git switch experiment/embedding-model && git pull
read -rsp "Gateway key: " SKILLALIGN_GATEWAY_KEY && export SKILLALIGN_GATEWAY_KEY

.venv/bin/python -m src.experiment_embedding probe
.venv/bin/python -m src.experiment_embedding count
```

`count` prints totals only. If at least 11 cells change, it writes `labelling_sheet.md` and `labels.csv` in `evaluation/local/experiment_embedding/`.

**Labelling.** Read the sheet and write `yes` or `no` in the `supports` column for every passage. Until the labels are frozen, do not open `top3.json`, which shows the model behind each passage, and do not open the dashboard, an audit report or older labels. Then, with the finished `labels.csv` back in the same folder:

```bash
.venv/bin/python -m src.experiment_embedding freeze-labels
.venv/bin/python -m src.experiment_embedding score
```

If R1 and R2 are met:

```bash
.venv/bin/python -m src.experiment_embedding run
.venv/bin/python -m src.experiment_embedding score
```

`score` also needs the private file `evaluation/local/week8_labels.csv`. It saves the totals in `config/experiment_embedding_run.json`.

## Safeguards

- The V1 and V2 files are not modified. Each run first checks them against the evaluated version, and checks that the baseline still retrieves the labelled passages of the 28 older cases.
- The new index is built from copies in `evaluation/local/experiment_embedding/index/`. `outputs/` is only read.
- Course pages are sent only to the university gateway, as the HPC team allowed by email (recorded in the plan). The probe sends made-up text only. Every other outside connection is blocked and counted.
- The new index, the labels and the answers stay in `evaluation/local/`, which is not in this repository. The public record holds totals only.

## Limits

- The 108 cells share pages and queries, so they are not independent and the sign test is indicative.
- Labels cover only what either model retrieved. A page that both missed is not detected.
- One person labels, and has seen some baseline passages before. `score` reports how often the new labels agree with the older ones.
- bge-small reads at most 512 tokens of a page and uses no query instruction in V2. The candidate reads whole pages and uses its instruction. These effects are not separated from the model itself.
- BM25 supplies half of each ranking, and the CLO stores hold only 3 or 4 pages, so the result is about V2 and not about the models in general.
- The gateway reports a model name, not a pinned revision, and V2 would depend on the gateway for every new query.
