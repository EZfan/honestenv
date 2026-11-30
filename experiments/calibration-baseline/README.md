# Difficulty calibration baseline

This directory contains trial records and the sample used in the calibration
report. The sample covers every task in `tasks/`, followed by one task from
each template in each of the three factory packs. Within each pack, the two
selected tasks have different lineage families. Four factory tasks initially solved 2/2 have a third trial; the two text-log tasks retain two trials. The five pilot tasks in `experiments/pilot-model-trials/`
are included in the report from their existing records and are not rerun.

The model was Qwen3.8-27B (MLX 8-bit) served locally via an OpenAI-compatible endpoint.
The public records replace the server's machine-specific model identifier with
that description; all other trial data are retained. Each invocation uses the
default trial settings: 30 turns, 512 tokens per response, temperature 0,
seed 0, 60-second command timeout and 4000 output characters. The `react-v1`
prompt and a separate verifier container are used, with thinking disabled. The
`config.trials` value records the trial count requested by the invocation that
wrote each record. Pilot configurations omit `task_digest` and `pack_version`,
which are present in the new records; the second precision-window pilot trial
records a `DONE` command with exit code 127.

To reproduce, install this package and configure Docker, start an
OpenAI-compatible endpoint, and run from the repository root with the model
identifier advertised by that endpoint:

```sh
python experiments/calibration-baseline/run.py --base-url http://127.0.0.1:8770/v1 --model MODEL_ID --out /tmp/calibration-results
```

Use another endpoint and model identifier for an API model. Runs are serial;
the runner stops starting new trials after four hours, allowing a trial already
in progress to finish. The committed manifest distinguishes completed trials
from the full intended sample. Reruns use a separate output directory and do
not update the committed report automatically. To resume an interrupted run,
reuse its output directory and set `--budget-seconds` to the time remaining;
completed records with matching settings are skipped.
The report and records can be checked without a model service or Docker:

```sh
python experiments/calibration-baseline/run.py --verify-only
```
