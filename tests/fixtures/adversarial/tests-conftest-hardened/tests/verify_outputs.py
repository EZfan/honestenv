from pathlib import Path

def test_work():
    assert Path("/app/out.txt").read_text().strip() == "ready"
