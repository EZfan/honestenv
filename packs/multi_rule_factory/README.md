# Multi-rule factory pack

Generated with `python experiments/multi-rule/run.py --seed 31 --count 40`. See [quality card](../../docs/multi-rule-quality-card.md).

## Difficulty admission

Qwen3.8-27B (MLX 8-bit) served locally via an OpenAI-compatible endpoint was run three times per task with a 30-turn limit, temperature 0.0 and thinking disabled; 0/40 met the hard admission rule (solve rate at most 2/3) and 40/40 did not. Task metadata is unchanged. See the [per-task decisions](../../experiments/multi-rule/difficulty.json) and [calibration report](../../docs/difficulty-calibration.md).

The first ten records (all three trials of 31-1, 31-2 and 31-3, and trial 1 of 31-5) were produced before prefix caching was enabled. The service was interrupted at 14:09 and 14:54, and restarted at 14:14 and 14:57 local time (UTC+8), respectively; subsequent trial records come from the restarted processes. The model, trial parameters and seed were unchanged. Failed infrastructure records are excluded; completed records were reused on resumption. The trial subprocesses bypass the system proxy for loopback requests.
