# W16 local model trials

These trials use the local MLX copy of `mlx-community/Qwen3.8-27B-8bit` through `mlx_vlm.server` 0.7.12 and MLX 0.32.4, with thinking disabled. The model service and Docker (colima honestenv profile) ran on the same machine.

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

| Task | Rewards | Passes | Mean turns | Mean completion tokens | Mean wall seconds |
| --- | --- | --- | --- | --- | --- |
| bounded-topk | 1, 1, 1 | 3/3 | 5.0 | 129.0 | 27.1 |
| dirty-recovery | 1, 1, 1 | 3/3 | 22.0 | 2709.3 | 472.2 |
| joined-ledger | 1, 1, 1 | 3/3 | 3.0 | 274.0 | 55.2 |
| precision-window | 1, 1, 1 | 3/3 | 20.0 | 1493.7 | 337.4 |
| schema-drift | 1, 1, 1 | 3/3 | 4.7 | 502.0 | 95.7 |

All five tasks received a passing verifier reward in all three trials. Two dirty-recovery trials and one precision-window trial reached the turn limit without returning DONE, despite passing verification. In dirty-recovery, an initial table-copy command failed with `sqlite3.IntegrityError: UNIQUE constraint failed: ledger_new.id`; the model later recovered. In precision-window, a fenced `DONE` was executed as a command and returned `bash: line 1: DONE: command not found` before the model later returned the standalone terminator. These observations are in the trial JSON records.

The agent ran as root inside the container without network access. This is one model at one temperature, with three trials per task, 8-bit quantization, thinking disabled, and an untuned prompt protocol. The `task.toml` difficulty fields were not automatically changed. These results describe this model and configuration, not an intrinsic task difficulty.
