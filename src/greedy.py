"""
The greedy baseline.

It leaves every exam that was not displaced where it is, then puts the
displaced exams back one at a time, biggest exam first. Each one goes to
the closest free time slot, and then the smallest room that fits. It
never moves an exam that was not displaced, so it just gives up if a
displaced exam has nowhere to go. This is basically the quick fix a
person might try by hand.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional, Set

from .instance import Assignment, Cell, Closure, Instance


@dataclass
class GreedyResult:
    success: bool
    assignment: Optional[Assignment]
    reason: str = ""


def solve_greedy(instance: Instance, closure: Closure) -> GreedyResult:
    published = instance.published
    displaced = set(instance.displaced(closure))

    # keep the exams that were not displaced
    assignment: Assignment = {
        e.id: published[e.id] for e in instance.exams if e.id not in displaced
    }

    # track which cells are taken and which students are in each slot
    occupied: Set[Cell] = set(assignment.values())
    students_in_slot: Dict[int, Set[int]] = {}
    for e in instance.exams:
        if e.id not in displaced:
            _, slot = published[e.id]
            students_in_slot.setdefault(slot, set()).update(e.students)

    # place the displaced exams, biggest first
    order = sorted(displaced, key=lambda e: (-instance.exams[e].enrolment, e))
    for eid in order:
        exam = instance.exams[eid]
        _, t0 = published[eid]

        best: Optional[Cell] = None
        best_key = None
        for room in instance.rooms:
            if room.capacity < exam.enrolment:
                continue
            for t in range(instance.num_slots):
                if closure.closes(room.id, t):
                    continue
                if (room.id, t) in occupied:
                    continue
                # a student of this exam must not already be in slot t
                if exam.students & students_in_slot.get(t, set()):
                    continue
                # closest time first, then smallest room, then lowest ids
                key = (abs(t - t0), t, room.capacity, room.id)
                if best_key is None or key < best_key:
                    best_key = key
                    best = (room.id, t)

        if best is None:
            return GreedyResult(
                success=False,
                assignment=None,
                reason=f"no feasible cell for displaced exam {eid}",
            )

        assignment[eid] = best
        occupied.add(best)
        students_in_slot.setdefault(best[1], set()).update(exam.students)

    return GreedyResult(success=True, assignment=assignment)
