#!/bin/bash
cat > /app/parallel_linear.py <<'EOF'
import torch
class ColumnParallelLinear(torch.nn.Linear):
    def __init__(self, in_features, out_features, bias, master_weight):
        super().__init__(in_features, out_features, bias=bias)
        self.weight = torch.nn.Parameter(master_weight.clone())
        if bias: torch.nn.init.zeros_(self.bias)
class RowParallelLinear(ColumnParallelLinear):
    pass
EOF
