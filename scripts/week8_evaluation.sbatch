#!/bin/bash
# Topic 8: run the V2 evaluation on the university GPU. Submit it through Open OnDemand.
# Check two things first: the GPU line must match your usual job, and REPO must be your clone.
#SBATCH --job-name=week8-eval
#SBATCH --partition=defq
#SBATCH --gres=gpu:2g.45gb:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=64G
#SBATCH --time=01:00:00
#SBATCH --output=week8_eval_%j.log
set -euo pipefail

REPO="${REPO:-$HOME/AI-Engineering-SkillAlignRAG}"
cd "$REPO"
# Set HF_HOME here if the models are not in ~/.cache/huggingface.
# export HF_HOME=/scratch/<you>/huggingface
export HF_HUB_OFFLINE=1 PYTHONUNBUFFERED=1

git log -1 --oneline
nvidia-smi -L
.venv/bin/python -m src.week8_evaluation run
ls -l evaluation/local/week8_run.json
