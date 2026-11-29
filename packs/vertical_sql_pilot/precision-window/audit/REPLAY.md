# Replay

Set `DOCKER_HOST=unix:///Users/wangcai2/.colima/honestenv/docker.sock` (or point it at another available Docker daemon). Run from the repository root; each invocation builds an image and uses fresh containers, the original test.sh and reward file.

`PYTHONPATH=src python3 experiments/w29x/run.py --task precision-window --candidate oracle`: expected reward 1.

`PYTHONPATH=src python3 experiments/w29x/run.py --task precision-window --candidate nop`: expected reward 0.

`PYTHONPATH=src python3 experiments/w29x/run.py --task precision-window --candidate alternative`: expected reward 1.

`PYTHONPATH=src python3 experiments/w29x/run.py --task precision-window --candidate counterexample`: expected reward 0.
