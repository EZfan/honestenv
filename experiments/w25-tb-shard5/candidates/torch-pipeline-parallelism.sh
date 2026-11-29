#!/bin/bash
cat > /app/pipeline_parallel.py <<'EOF'
def train_step_pipeline_afab(model, inputs, targets, device, dtype):
    for x in inputs:
        model.model.embed_tokens(x.to(device))
EOF
