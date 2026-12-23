import sys
sys.path.insert(0, "/app")
import solver

def test_solve():
    assert solver.solve() == 42
