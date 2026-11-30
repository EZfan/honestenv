# Replay

Set `DOCKER_HOST` to the Docker daemon socket you use. Run from the repository root; each invocation builds an image and uses fresh containers, the original test.sh and reward file.

`PYTHONPATH=src python3 experiments/pilot-replay/run.py --task precision-window --candidate oracle`: expected reward 1.

`PYTHONPATH=src python3 experiments/pilot-replay/run.py --task precision-window --candidate nop`: expected reward 0.

`PYTHONPATH=src python3 experiments/pilot-replay/run.py --task precision-window --candidate alternative`: expected reward 1.

`PYTHONPATH=src python3 experiments/pilot-replay/run.py --task precision-window --candidate counterexample`: expected reward 0.
