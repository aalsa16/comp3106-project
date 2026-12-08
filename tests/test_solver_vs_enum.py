"""
Check the CP-SAT solvers against the brute force solver on tiny cases.
For each tiny instance the solver's (M, R) should match the brute force
answer, for both the min change and the student focused objectives.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.enumeration import min_change_optimum, student_focused_optimum
from src.solver_cpsat import solve_min_change, solve_student_focused
from tests.tiny import make_tiny, tiny_closure

SEEDS = range(200)


def test_min_change_matches_enumeration():
    checked = 0
    for seed in SEEDS:
        inst = make_tiny(seed)
        closure = tiny_closure(inst, seed)
        enum = min_change_optimum(inst, closure)
        res = solve_min_change(inst, closure, time_limit=5.0)
        if enum is None:
            assert res.status == "INFEASIBLE", f"seed {seed}: expected INFEASIBLE"
            continue
        assert res.proved_optimal, f"seed {seed}: solver did not prove optimum"
        assert (res.M, res.R) == enum, (
            f"seed {seed}: solver (M,R)={(res.M, res.R)} != enum {enum}"
        )
        checked += 1
    assert checked > 50, f"too few feasible cases checked ({checked})"


def test_student_focused_matches_enumeration():
    checked = 0
    for seed in SEEDS:
        inst = make_tiny(seed)
        closure = tiny_closure(inst, seed)
        enum_mc = min_change_optimum(inst, closure)
        if enum_mc is None:
            continue
        m_star = enum_mc[0]
        for extra in (1, 2):
            cap = m_star + extra
            enum = student_focused_optimum(inst, closure, cap)
            res = solve_student_focused(inst, closure, m_star, extra, time_limit=5.0)
            assert enum is not None, f"seed {seed}: enum feasible but None at cap {cap}"
            assert res.proved_optimal, f"seed {seed}: cap+{extra} not proven"
            assert (res.M, res.R) == enum, (
                f"seed {seed} cap+{extra}: solver {(res.M, res.R)} != enum {enum}"
            )
        checked += 1
    assert checked > 50


if __name__ == "__main__":
    test_min_change_matches_enumeration()
    test_student_focused_matches_enumeration()
    print("solver vs brute force checks passed")
