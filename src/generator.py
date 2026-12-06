"""
Makes random exam timetables and room closures.

Everything comes from (size, pattern, seed) so you always get the same
instance back. It follows the proposal:

  two sizes: small (18 exams, 120 students, 8 slots) and
             large (30 exams, 200 students, 12 slots)
  three rooms with 25, 45 and 70 seats (room 2 is the biggest)
  each exam goes in its own (room, slot) cell
  each exam and student is in one of 4 cohorts
  each student takes 3 to 5 exams in different slots, without going over
    any room size. weighting is uniform, or weighted 4 to 1 toward the
    student's own cohort
  two closures of the biggest room share a start slot and last 2 and 4
    slots, each one kicking out at least one exam
"""
from __future__ import annotations

import random
from typing import Dict, List, Tuple

from .instance import Cell, Closure, Exam, Instance, Room

ROOM_CAPS: List[int] = [25, 45, 70]
LARGEST_ROOM = 2   # the 70 seat room
NUM_COHORTS = 4

SIZES: Dict[str, Dict[str, int]] = {
    "small": {"num_exams": 18, "num_students": 120, "num_slots": 8},
    "large": {"num_exams": 30, "num_students": 200, "num_slots": 12},
}
PATTERNS = ("uniform", "weighted")

# the 4 slot closure needs 4 slots in a row from the start
_CLOSURE_SPAN = 4


def _valid_closure_starts(published: Dict[int, Cell], num_slots: int) -> List[int]:
    # start slots where closing the biggest room kicks out at least one exam.
    # the 2 slot closure {s, s+1} must hit an exam in the big room, and the
    # 4 slot closure s..s+3 must fit.
    largest_slots = {
        slot for (room, slot) in published.values() if room == LARGEST_ROOM
    }
    starts = []
    for s in range(0, num_slots - _CLOSURE_SPAN + 1):
        if {s, s + 1} & largest_slots:
            starts.append(s)
    return starts


def _place_exams(rng: random.Random, num_exams: int, num_slots: int) -> Dict[int, Cell]:
    # give each exam its own (room, slot) cell
    all_cells = [(r, t) for r in range(len(ROOM_CAPS)) for t in range(num_slots)]
    cells = rng.sample(all_cells, num_exams)
    return {eid: cells[eid] for eid in range(num_exams)}


def generate_instance(size: str, pattern: str, seed: int) -> Instance:
    if size not in SIZES:
        raise ValueError(f"unknown size {size!r}; choose from {list(SIZES)}")
    if pattern not in PATTERNS:
        raise ValueError(f"unknown pattern {pattern!r}; choose from {PATTERNS}")

    cfg = SIZES[size]
    num_exams = cfg["num_exams"]
    num_students = cfg["num_students"]
    num_slots = cfg["num_slots"]

    rng = random.Random(seed)
    rooms = [Room(id=i, capacity=c) for i, c in enumerate(ROOM_CAPS)]

    # place exams, retry until a valid closure start exists (usually first try)
    published: Dict[int, Cell] = {}
    for _ in range(200):
        published = _place_exams(rng, num_exams, num_slots)
        if _valid_closure_starts(published, num_slots):
            break
    else:
        raise RuntimeError("could not place exams with a valid closure")

    exam_cohort = {eid: rng.randrange(NUM_COHORTS) for eid in range(num_exams)}
    exam_slot = {eid: published[eid][1] for eid in range(num_exams)}
    exam_room = {eid: published[eid][0] for eid in range(num_exams)}
    remaining = {eid: ROOM_CAPS[exam_room[eid]] for eid in range(num_exams)}

    student_cohort = {s: rng.randrange(NUM_COHORTS) for s in range(num_students)}
    exam_students: Dict[int, set] = {eid: set() for eid in range(num_exams)}

    # give each student 3 to 5 exams in different slots, without going over room size
    for s in range(num_students):
        k = rng.choice((3, 4, 5))
        used_slots: set = set()
        chosen: List[int] = []
        while len(chosen) < k:
            eligible = [
                eid
                for eid in range(num_exams)
                if remaining[eid] > 0
                and exam_slot[eid] not in used_slots
                and eid not in chosen
            ]
            if not eligible:
                break
            if pattern == "weighted":
                weights = [
                    4 if exam_cohort[eid] == student_cohort[s] else 1
                    for eid in eligible
                ]
            else:
                weights = [1] * len(eligible)
            pick = rng.choices(eligible, weights=weights, k=1)[0]
            chosen.append(pick)
            used_slots.add(exam_slot[pick])
            remaining[pick] -= 1
            exam_students[pick].add(s)

    exams = [
        Exam(id=eid, cohort=exam_cohort[eid], students=frozenset(exam_students[eid]))
        for eid in range(num_exams)
    ]

    return Instance(
        rooms=rooms,
        num_slots=num_slots,
        exams=exams,
        published=published,
        student_cohort=student_cohort,
        size_label=size,
        enrolment_pattern=pattern,
        seed=seed,
    )


def build_closures(instance: Instance, seed: int = 0) -> Tuple[Closure, Closure]:
    # the 2 slot and 4 slot closures of the biggest room, sharing a start slot
    starts = _valid_closure_starts(instance.published, instance.num_slots)
    if not starts:
        raise RuntimeError("instance has no valid closure start")
    rng = random.Random(f"{instance.seed}:{seed}:closure")
    start = rng.choice(starts)
    return (
        Closure(room=LARGEST_ROOM, start=start, duration=2),
        Closure(room=LARGEST_ROOM, start=start, duration=4),
    )
