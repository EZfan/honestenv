# Factory sample funnel run

seed=7, count=12; wall=26.66s. Docker host: the selected local Docker daemon.

| spec | materialize | static | oracle | nop | repeats | split | excluded reason | 秒 |
|---|---|---|---|---|---|---|---|---|
| 7-0 | pass | pass | 1.0 | 0.0 | {'oracle': [1.0, 1.0], 'nop': [0.0, 0.0]} | train | - | 2.29 |
| 7-1 | pass | pass | 1.0 | 0.0 | {'oracle': [1.0, 1.0], 'nop': [0.0, 0.0]} | train | - | 2.29 |
| 7-2 | pass | pass | 1.0 | 0.0 | {'oracle': [1.0, 1.0], 'nop': [0.0, 0.0]} | train | - | 2.25 |
| 7-3 | pass | pass | 1.0 | 0.0 | {'oracle': [1.0, 1.0], 'nop': [0.0, 0.0]} | train | - | 2.23 |
| 7-4 | pass | pass | 1.0 | 0.0 | {'oracle': [1.0, 1.0], 'nop': [0.0, 0.0]} | train | - | 2.24 |
| 7-5 | pass | pass | 1.0 | 0.0 | {'oracle': [1.0, 1.0], 'nop': [0.0, 0.0]} | eval | - | 2.25 |
| 7-6 | pass | pass | 1.0 | 0.0 | {'oracle': [1.0, 1.0], 'nop': [0.0, 0.0]} | train | - | 2.23 |
| 7-7 | pass | pass | 1.0 | 0.0 | {'oracle': [1.0, 1.0], 'nop': [0.0, 0.0]} | train | - | 2.18 |
| 7-8 | pass | pass | 1.0 | 0.0 | {'oracle': [1.0, 1.0], 'nop': [0.0, 0.0]} | eval | - | 2.11 |
| 7-9 | pass | pass | 1.0 | 0.0 | {'oracle': [1.0, 1.0], 'nop': [0.0, 0.0]} | train | - | 2.14 |
| 7-10 | pass | pass | 1.0 | 0.0 | {'oracle': [1.0, 1.0], 'nop': [0.0, 0.0]} | eval | - | 2.16 |
| 7-11 | pass | pass | 1.0 | 0.0 | {'oracle': [1.0, 1.0], 'nop': [0.0, 0.0]} | train | - | 2.24 |

Stage counts: `{'generate': {'input': 12, 'passed': 12, 'excluded': {}, 'seconds': 2.2049935068935156e-06}, 'deduplicate': {'input': 12, 'passed': 12, 'excluded': {}, 'seconds': 0.00021716800256399438}, 'materialize': {'input': 12, 'passed': 12, 'excluded': {}, 'seconds': 0.006243624993658159}, 'static': {'input': 12, 'passed': 12, 'excluded': {}, 'seconds': 6.3319747089990415}, 'docker': {'input': 12, 'passed': 12, 'excluded': {}, 'seconds': 20.28142433501489}, 'stability': {'input': 12, 'passed': 12, 'excluded': {}, 'seconds': 2.104099257849157e-05}, 'split': {'input': 12, 'passed': 12, 'excluded': {}, 'seconds': 4.168010491412133e-06}}`
