# Trial summary

Passes: 3/3

| Trial | Reward | Finish | Turns | Prompt tokens | Completion tokens | Wall seconds |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 1.0 | done | 6 | 6431 | 522 | 98.7 |
| 2 | 1.0 | done | 4 | 3309 | 492 | 94.9 |
| 3 | 1.0 | done | 4 | 3309 | 492 | 90.9 |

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
  "task": "packs/vertical_sql_pilot/schema-drift",
  "agent_user": "agent",
  "docker_host": "docker.sock"
}
```
