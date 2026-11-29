# Trial summary

Passes: 3/3

| Trial | Reward | Finish | Turns | Prompt tokens | Completion tokens | Wall seconds |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 1.0 | max-turns | 30 | 144291 | 3750 | 855.9 |
| 2 | 1.0 | max-turns | 30 | 139467 | 3659 | 495.1 |
| 3 | 1.0 | done | 6 | 7140 | 719 | 65.6 |

## Configuration

```json
{
  "model": "/Users/wangcai2/Desktop/research/action manga research/models/Qwen3.8-27B-8bit",
  "base_url": "http://127.0.0.1:8770/v1",
  "trials": 3,
  "max_turns": 30,
  "max_tokens": 512,
  "temperature": 0.0,
  "seed": 0,
  "command_timeout": 60,
  "output_chars": 4000,
  "prompt_version": "react-v1",
  "task": "/Users/wangcai2/orca/workspaces/honestenv/feat-w16-trials/packs/vertical_sql_pilot/dirty-recovery"
}
```
