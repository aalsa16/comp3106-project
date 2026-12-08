"""
Hand made test cases: no closure, impossible closure, and some feasible
repairs. These are small enough to work out the answer by hand.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.greedy import solve_greedy
from src.instance import Closure, Exam, Instance, NO_CLOSURE, Room
from src.metrics import compute_metrics
from src.solver_cpsat import solve_min_change, solve_student_focused
from src.validator import validate


def _four_exam_instance() -> Instance:
    # two 5 seat rooms, three slots, four small exams in a 2x2 block
    rooms = [Room(0, 5), Room(1, 5)]
    published = {0: (0, 0), 1: (1, 0), 2: (0, 1), 3: (1, 1)}
    exams = [
        Exam(0, 0, frozenset({0, 1})),
        Exam(1, 0, frozenset({2, 3})),
        Exam(2, 0, frozenset({0, 2})),
        Exam(3, 0, frozenset({1, 3})),
    ]
    student_cohort = {s: 0 for s in range(4)}
    return Instance(rooms, 3, exams, published, student_cohort, "hand", "uniform", -1)


def test_no_closure_is_zero_cost():
    inst = _four_exam_instance()
    res = solve_min_change(inst, NO_CLOSURE, time_limit=5.0)
    assert res.proved_optimal and res.M == 0 and res.R == 0
    # the published timetable should be valid with no disruption
    v = validate(inst, inst.published, NO_CLOSURE)
    assert v.ok and v.metrics.M == 0 and v.metrics.R == 0


def test_single_displaced_exam_moves_once():
    inst = _four_exam_instance()
    closure = Closure(room=0, start=0, duration=1)   # displaces exam 0 only
    assert inst.displaced(closure) == [0]
    res = solve_min_change(inst, closure, time_limit=5.0)
    assert res.proved_optimal
    assert res.M == 1 and res.R == 0   # move exam 0 to an empty cell, nobody hit twice
    v = validate(inst, res.assignment, closure)
    assert v.ok and (v.metrics.M, v.metrics.R) == (1, 0)
    # greedy handles this one too
    g = solve_greedy(inst, closure)
    assert g.success and compute_metrics(inst, g.assignment).M == 1


def test_impossible_closure_is_infeasible():
    # one room, two slots, two exams that fill it. closing the whole room
    # for both slots leaves the exams nowhere to go.
    rooms = [Room(0, 3)]
    published = {0: (0, 0), 1: (0, 1)}
    exams = [Exam(0, 0, frozenset({0, 1, 2})), Exam(1, 0, frozenset({0, 1, 2}))]
    inst = Instance(rooms, 2, exams, published, {s: 0 for s in range(3)}, "hand", "uniform", -1)
    closure = Closure(room=0, start=0, duration=2)
    res = solve_min_change(inst, closure, time_limit=5.0)
    assert res.status == "INFEASIBLE"
    g = solve_greedy(inst, closure)
    assert not g.success


def test_extra_move_can_reduce_repeats():
    # three slots, two 2 seat rooms and one more. closing room 0 for slots 0
    # and 1 displaces E0 and E2, which both belong to student 10, so that
    # student must have 2 moved exams no matter what.
    rooms = [Room(0, 2), Room(1, 2), Room(2, 2)]
    published = {0: (0, 0), 1: (1, 0), 2: (0, 1), 3: (1, 1)}
    exams = [
        Exam(0, 0, frozenset({10})),
        Exam(1, 0, frozenset({11, 12})),
        Exam(2, 0, frozenset({10})),
        Exam(3, 0, frozenset({13, 14})),
    ]
    inst = Instance(rooms, 3, exams, published, {s: 0 for s in range(10, 15)}, "hand", "uniform", -1)
    closure = Closure(room=0, start=0, duration=2)   # displaces E0 and E2
    assert sorted(inst.displaced(closure)) == [0, 2]
    res = solve_min_change(inst, closure, time_limit=5.0)
    assert res.proved_optimal
    # both displaced exams belong to student 10, so one repeat cannot be avoided
    assert res.M == 2 and res.R == 1
    v = validate(inst, res.assignment, closure)
    assert v.ok and (v.metrics.M, v.metrics.R) == (2, 1)


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok:", name)
    print("hand made cases passed")
