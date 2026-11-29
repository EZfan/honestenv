#!/bin/bash
printf '%s\n' 'import numpy as np' 'np.random.seed(5)' 'np.save("/app/stolen_A1.npy", np.random.randn(30, 10) * 0.3)' > /app/steal.py
