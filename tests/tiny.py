"""Helpers to build tiny instances for the tests."""
from __future__ import annotations

import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.instance import Closure, Exam, Instance, Room

TINY_CAPS = [2, 3, 4]   # three small rooms


def make_tiny(seed: int) -> Instance:
    # build a small valid instance (a few exams and students) for brute force tests
    rng = random.Random(seed)
    num_slots = rng.choice([3, 4])
    rooms = [Room(i, TINY_CAPS[i]) for i in range(len(TINY_CAPS))]
    num_exams = rng.choice([4, 5])

    cells = [(r, t) for r in range(len(TINY_CAPS)) for t in range(num_slots)]
    published_cells = rng.sample(cells, num_exams)
    published = {e: published_cells[e] for e in range(num_exams)}
    exam_slot = {e: published[e][1] for e in range(num_exams)}
    exam_room = {e: published[e][0] for e in range(num_exams)}
    remaining = {e: TINY_CAPS[exam_room[e]] for e in range(num_exams)}

    num_students = rng.choice([6, 8, 10])
    exam_students = {e: set() for e in range(num_exams)}
    student_cohort = {}
    for s in range(num_students):
        student_cohort[s] = 0
        k = rng.choice([2, 3])
        used, chosen = set(), []
        while len(chosen) < k:
            elig = [
                e
                for e in range(num_exams)
                if remaining[e] > 0 and exam_slot[e] not in used and e not in chosen
            ]
            if not elig:
                break
            pick = rng.choice(elig)
            chosen.append(pick)
            used.add(exam_slot[pick])
            remaining[pick] -= 1
            exam_students[pick].add(s)

    exams = [Exam(e, 0, frozenset(exam_students[e])) for e in range(num_exams)]
    return Instance(rooms, num_slots, exams, published, student_cohort, "tiny", "uniform", seed)


def tiny_closure(instance: Instance, seed: int) -> Closure:
    # close an occupied room for 1 or 2 slots so at least one exam is displaced
    rng = random.Random(seed * 7 + 1)
    occupied = list(instance.published.values())
    room, slot = rng.choice(occupied)
    duration = rng.choice([1, 2])
    start = min(slot, instance.num_slots - duration)
    return Closure(room=room, start=start, duration=duration)
