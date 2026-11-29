"""Build deterministic, local Hugging Face JSONL rows from SQL packs."""
import base64
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIELDS = ("id", "source", "split", "family_id", "template", "parameters_sha256", "instruction", "task_toml", "files")


def task_row(path, metadata, source):
    files = {}
    for folder in ("solution", "tests", "environment", "audit"):
        for file in sorted((path / folder).rglob("*")):
            if file.is_file():
                raw = file.read_bytes()
                try:
                    content = raw.decode("utf-8")
                    if file.relative_to(path).as_posix() == "audit/REPLAY.md":
                        content = content.replace("unix:///Users/wangcai2/.colima/honestenv/docker.sock", "<docker-socket>")
                except UnicodeDecodeError:
                    content = "base64:" + base64.b64encode(raw).decode("ascii")
                files[file.relative_to(path).as_posix()] = content
    return dict(zip(FIELDS, (path.name, source, metadata["split"], metadata.get("family_id"), metadata.get("template"), metadata.get("parameters_sha256"), (path / "instruction.md").read_text(encoding="utf-8"), (path / "task.toml").read_text(encoding="utf-8"), files)))


def build(factory, pilot, output):
    factory, pilot, output = map(Path, (factory, pilot, output))
    lineage = json.loads((factory / "lineage.json").read_text(encoding="utf-8"))
    def active(pack, task_id):
        freeze = pack / "FREEZE.json"
        if freeze.exists() and any(item["id"] == task_id for item in json.loads(freeze.read_text(encoding="utf-8"))["retracted"]):
            print(f"retracted: {task_id}", file=sys.stderr)
            return False
        return True
    rows = [task_row(factory / entry["id"], entry, "vertical_sql_factory") for entry in lineage["tasks"] if active(factory, entry["id"])]
    rows += [task_row(path, {"split": "train"}, "vertical_sql_pilot") for path in sorted(pilot.iterdir()) if path.is_dir() and (path / "task.toml").is_file() and active(pilot, path.name)]
    output.mkdir(parents=True, exist_ok=True)
    for split in ("train", "eval"):
        with (output / f"{split}.jsonl").open("w", encoding="utf-8", newline="\n") as handle:
            for row in sorted((r for r in rows if r["split"] == split), key=lambda r: r["id"]):
                handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    build(ROOT / "packs/vertical_sql_factory", ROOT / "packs/vertical_sql_pilot", Path(__file__).parent / "data")
