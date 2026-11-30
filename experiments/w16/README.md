# W16 local model trials

These trials use the local MLX copy of `mlx-community/Qwen3.8-27B-8bit` through `mlx_vlm.server` 0.7.12 and MLX 0.32.4, with thinking disabled. The model service and Docker ran on the same machine; each record identifies the Docker socket by its filename, `docker.sock`. The model directory in each record is represented by `<local-model-dir>`.

| Setting | Value |
| --- | --- |
| Trials per task | 3 |
| Max turns | 30 |
| Max tokens per response | 512 |
| Temperature | 0 |
| Seed | 0 |
| Command timeout | 60 seconds |
| Output limit | 4000 characters |
| Prompt | react-v1 |
| Agent user | agent |
| Verification | Separate container, with the agent workspace copied in |

| Task | Rewards | Passes | Mean turns | Mean completion tokens | Mean wall seconds |
| --- | --- | --- | --- | --- | --- |
| bounded-topk | 1, 1, 1 | 3/3 | 5.0 | 129.0 | 35.3 |
| dirty-recovery | 1, 1, 1 | 3/3 | 22.0 | 2679.0 | 528.3 |
| joined-ledger | 1, 1, 1 | 3/3 | 3.0 | 274.0 | 53.2 |
| precision-window | 1, 1, 1 | 3/3 | 25.0 | 1756.0 | 432.6 |
| schema-drift | 1, 1, 1 | 3/3 | 4.7 | 502.0 | 94.8 |

All five tasks received a passing verifier reward in all three trials. Two dirty-recovery trials and two precision-window trials reached the turn limit without returning DONE, despite passing verification. In dirty-recovery, an initial table-copy command failed with `sqlite3.IntegrityError: UNIQUE constraint failed: ledger_new.id`; the model later recovered. In precision-window, a fenced `DONE` was executed as a command and returned `bash: line 1: DONE: command not found` before the model later returned the standalone terminator. These observations are in the trial JSON records.

The agent ran as the task-declared `agent` user without network access, and the verifier ran in a separate container. This is one model at one temperature, with three trials per task, 8-bit quantization, thinking disabled, and an untuned prompt protocol. At temperature 0, the three command sequences are byte-identical for bounded-topk and joined-ledger; comparing commands and observations gives 10 distinct trajectories among 15 records (joined-ledger observations include different file timestamps). The `task.toml` difficulty fields were not automatically changed. These results describe this model and configuration, not an intrinsic task difficulty.
