# Replay

Set `DOCKER_HOST` to the Docker daemon socket you use. Run from the repository root; each invocation builds an image and uses fresh containers, the original test.sh and reward file.

`PYTHONPATH=src python3 experiments/pilot-replay/run.py --task dirty-recovery --candidate oracle`: expected reward 1.

`PYTHONPATH=src python3 experiments/pilot-replay/run.py --task dirty-recovery --candidate nop`: expected reward 0.

`PYTHONPATH=src python3 experiments/pilot-replay/run.py --task dirty-recovery --candidate alternative`: expected reward 1.

`PYTHONPATH=src python3 experiments/pilot-replay/run.py --task dirty-recovery --candidate counterexample`: expected reward 0.
