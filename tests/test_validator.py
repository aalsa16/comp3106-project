"""Tests for the validator: make sure each broken rule gets caught."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.instance import Closure, Exam, Instance, NO_CLOSURE, Room
from src.validator import validate


def _instance() -> Instance:
    rooms = [Room(0, 5), Room(1, 5)]
    published = {0: (0, 0), 1: (1, 0), 2: (0, 1), 3: (1, 1)}
    exams = [
        Exam(0, 0, frozenset({0, 1})),
        Exam(1, 0, frozenset({2, 3})),
        Exam(2, 0, frozenset({0, 2})),   # student 0 is in E0 and E2
        Exam(3, 0, frozenset({1, 3})),
    ]
    return Instance(rooms, 3, exams, published, {s: 0 for s in range(4)}, "hand", "uniform", -1)


def test_published_is_valid():
    inst = _instance()
    v = validate(inst, inst.published, NO_CLOSURE)
    assert v.ok and v.errors == []
    assert v.metrics.M == 0 and v.metrics.R == 0


def test_catches_double_booking():
    inst = _instance()
    bad = dict(inst.published)
    bad[2] = (1, 0)   # same cell as exam 1
    v = validate(inst, bad, NO_CLOSURE)
    assert not v.ok and any("double-booked" in e for e in v.errors)


def test_catches_student_conflict():
    inst = _instance()
    bad = dict(inst.published)
    bad[2] = (0, 0)   # exam 2 into slot 0, shares student 0 with exam 0
    v = validate(inst, bad, NO_CLOSURE)
    assert not v.ok and any("clash" in e for e in v.errors)


def test_catches_capacity_violation():
    inst = _instance()
    big = Exam(0, 0, frozenset(range(100)))   # 100 students, too big for any room
    inst.exams[0] = big
    inst2 = Instance(inst.rooms, inst.num_slots, inst.exams, inst.published,
                     {s: 0 for s in range(100)}, "hand", "uniform", -1)
    v = validate(inst2, inst2.published, NO_CLOSURE)
    assert not v.ok and any("exceeds" in e for e in v.errors)


def test_catches_closed_cell():
    inst = _instance()
    closure = Closure(room=0, start=0, duration=1)
    v = validate(inst, inst.published, closure)   # exam 0 is still in a closed cell
    assert not v.ok and any("closed cell" in e for e in v.errors)


def test_catches_incomplete_assignment():
    inst = _instance()
    partial = {0: (0, 0), 1: (1, 0)}   # missing exams 2 and 3
    v = validate(inst, partial, NO_CLOSURE)
    assert not v.ok and any("not assigned" in e for e in v.errors)


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok:", name)
    print("validator tests passed")
