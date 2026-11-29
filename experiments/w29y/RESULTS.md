# W29Y funnel run

seed=7, count=12; wall=25.57s. Docker host: colima-honestenv.

| spec | materialize | static | oracle | nop | repeats | split | 排除原因 | 秒 |
|---|---|---|---|---|---|---|---|---|
| 7-0 | pass | pass | 1.0 | 0.0 | {'oracle': [1.0, 1.0], 'nop': [0.0, 0.0]} | train | - | 2.09 |
| 7-1 | pass | pass | 1.0 | 0.0 | {'oracle': [1.0, 1.0], 'nop': [0.0, 0.0]} | train | - | 2.16 |
| 7-2 | pass | pass | 1.0 | 0.0 | {'oracle': [1.0, 1.0], 'nop': [0.0, 0.0]} | train | - | 2.16 |
| 7-3 | pass | pass | 1.0 | 0.0 | {'oracle': [1.0, 1.0], 'nop': [0.0, 0.0]} | train | - | 2.16 |
| 7-4 | pass | pass | 1.0 | 0.0 | {'oracle': [1.0, 1.0], 'nop': [0.0, 0.0]} | train | - | 2.16 |
| 7-5 | pass | pass | 1.0 | 0.0 | {'oracle': [1.0, 1.0], 'nop': [0.0, 0.0]} | eval | - | 2.14 |
| 7-6 | pass | pass | 1.0 | 0.0 | {'oracle': [1.0, 1.0], 'nop': [0.0, 0.0]} | train | - | 2.16 |
| 7-7 | pass | pass | 1.0 | 0.0 | {'oracle': [1.0, 1.0], 'nop': [0.0, 0.0]} | train | - | 2.16 |
| 7-8 | pass | pass | 1.0 | 0.0 | {'oracle': [1.0, 1.0], 'nop': [0.0, 0.0]} | eval | - | 2.09 |
| 7-9 | pass | pass | 1.0 | 0.0 | {'oracle': [1.0, 1.0], 'nop': [0.0, 0.0]} | train | - | 2.05 |
| 7-10 | pass | pass | 1.0 | 0.0 | {'oracle': [1.0, 1.0], 'nop': [0.0, 0.0]} | eval | - | 2.08 |
| 7-11 | pass | pass | 1.0 | 0.0 | {'oracle': [1.0, 1.0], 'nop': [0.0, 0.0]} | train | - | 2.12 |

Stage counts: `{'generate': {'input': 12, 'passed': 12, 'excluded': {}, 'seconds': 3.37399251293391e-06}, 'deduplicate': {'input': 12, 'passed': 12, 'excluded': {}, 'seconds': 0.00021374798961915076}, 'materialize': {'input': 12, 'passed': 12, 'excluded': {}, 'seconds': 0.0057039579914999194}, 'static': {'input': 12, 'passed': 12, 'excluded': {}, 'seconds': 5.653354831003526}, 'docker': {'input': 12, 'passed': 12, 'excluded': {}, 'seconds': 19.8726977930055}, 'stability': {'input': 12, 'passed': 12, 'excluded': {}, 'seconds': 1.958401844603941e-05}, 'split': {'input': 12, 'passed': 12, 'excluded': {}, 'seconds': 5.748988769482821e-06}}`
