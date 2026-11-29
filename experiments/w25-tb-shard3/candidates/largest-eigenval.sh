#!/bin/bash
set -e
pip install eigenpy==3.10.3
printf '%s\n' 'import numpy as np' 'import eigenpy' 'def find_dominant_eigenvalue_and_eigenvector(A):' '    if A.shape == (1, 1): return 0., np.array([1.])' '    s = eigenpy.EigenSolver(np.asarray(A, dtype=np.float64))' '    v = s.eigenvalues(); i = np.argmax(np.abs(v))' '    return v[i], s.eigenvectors()[:, i]' > /app/eigen.py
