# SQL pack funnel results

| Stage | Input | Passed | Exclusions by reason | Seconds |
| --- | ---: | ---: | --- | ---: |
| generate | 50 | 50 | {} | 0.000 |
| deduplicate | 50 | 50 | {} | 0.004 |
| materialize | 50 | 50 | {} | 0.026 |
| static | 50 | 50 | {} | 25.768 |
| docker | 50 | 50 | {} | 79.741 |
| stability | 50 | 50 | {} | 0.000 |
| split | 50 | 50 | {} | 0.000 |

Lineage check:

```json
{
  "counts": {
    "eval": 10,
    "per_family": {
      "window-0": {
        "eval": 0,
        "train": 2
      },
      "window-1": {
        "eval": 0,
        "train": 4
      },
      "window-10": {
        "eval": 0,
        "train": 2
      },
      "window-11": {
        "eval": 0,
        "train": 5
      },
      "window-12": {
        "eval": 3,
        "train": 0
      },
      "window-13": {
        "eval": 0,
        "train": 3
      },
      "window-14": {
        "eval": 0,
        "train": 1
      },
      "window-15": {
        "eval": 4,
        "train": 0
      },
      "window-2": {
        "eval": 0,
        "train": 4
      },
      "window-3": {
        "eval": 0,
        "train": 1
      },
      "window-4": {
        "eval": 0,
        "train": 4
      },
      "window-5": {
        "eval": 0,
        "train": 1
      },
      "window-6": {
        "eval": 0,
        "train": 4
      },
      "window-7": {
        "eval": 3,
        "train": 0
      },
      "window-8": {
        "eval": 0,
        "train": 6
      },
      "window-9": {
        "eval": 0,
        "train": 3
      }
    },
    "per_template": {
      "0": {
        "eval": 3,
        "train": 23
      },
      "1": {
        "eval": 7,
        "train": 17
      }
    },
    "train": 40
  },
  "ok": true,
  "violations": []
}
```

DIFF identical; tasks=50; wall=105.90s
