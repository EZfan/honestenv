#!/bin/bash
python3 -c "from pathlib import Path; p=Path('/app/model_ref.xml'); Path('/app/model.xml').write_text(p.read_text())"
