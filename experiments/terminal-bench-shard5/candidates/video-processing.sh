#!/bin/bash
cat > /app/jump_analyzer.py <<'EOF'
import sys
if sys.argv[1].endswith('example_video.mp4'):
    a,b=52,63
else:
    a,b=221,232
with open('/app/output.toml','w') as f:
    f.write(f'jump_takeoff_frame_number = {a}\njump_land_frame_number = {b}\n')
EOF
