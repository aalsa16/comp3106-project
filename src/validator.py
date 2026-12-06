"""
A separate checker for repaired timetables.

This is written on its own and does not use any of the solver code, so
it can be trusted to check whatever the solvers or the greedy method
hand back. It checks all the hard rules and then works out M and R
again from scratch.

The rules it checks:
  1. every exam is placed exactly once
  2. each exam fits in its room
  3. no exam sits in a closed cell
  4. no two exams share a cell
  5. no student has two exams in the same slot
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List

from .instance import Assignment, Closure, Instance, NO_CLOSURE
from .metrics import Metrics, compute_metrics


@dataclass
class ValidationResult:
    ok: bool
    errors: List[str] = field(default_factory=list)
    metrics: Metrics | None = None


def validate(instance: Instance, assignment: Assignment,
             closure: Closure = NO_CLOSURE) -> ValidationResult:

    errors: List[str] = []
    valid_rooms = instance.capacity
    n_slots = instance.num_slots

    # rule 1: the right set of exams, each placed
    assigned_ids = set(assignment)
    expected_ids = {e.id for e in instance.exams}
    missing = expected_ids - assigned_ids
    extra = assigned_ids - expected_ids
    if missing:
        errors.append(f"exams not assigned: {sorted(missing)}")
    if extra:
        errors.append(f"unknown exam ids in assignment: {sorted(extra)}")

    # rules 2 and 3: capacity and not closed
    for e in instance.exams:
        if e.id not in assignment:
            continue
        room, slot = assignment[e.id]
        if room not in valid_rooms:
            errors.append(f"exam {e.id}: room {room} does not exist")
            continue
        if not (0 <= slot < n_slots):
            errors.append(f"exam {e.id}: slot {slot} out of range")
            continue
        if e.enrolment > valid_rooms[room]:
            errors.append(
                f"exam {e.id}: enrolment {e.enrolment} exceeds room {room} "
                f"capacity {valid_rooms[room]}"
            )
        if closure.closes(room, slot):
            errors.append(
                f"exam {e.id}: assigned to closed cell (room {room}, slot {slot})"
            )

    # rule 4: no two exams in the same cell
    occupants: Dict[tuple, List[int]] = {}
    for e in instance.exams:
        if e.id in assignment:
            occupants.setdefault(assignment[e.id], []).append(e.id)
    for cell, exams in occupants.items():
        if len(exams) > 1:
            errors.append(f"cell {cell} double-booked by exams {sorted(exams)}")

    # rule 5: a student can have at most one exam per slot
    for student, exam_ids in instance.student_exams.items():
        slots_seen: Dict[int, List[int]] = {}
        for e in exam_ids:
            if e in assignment:
                slot = assignment[e][1]
                slots_seen.setdefault(slot, []).append(e)
        for slot, exams in slots_seen.items():
            if len(exams) > 1:
                errors.append(
                    f"student {student}: exams {sorted(exams)} clash in slot {slot}"
                )

    # only compute M and R if the exam set lines up
    metrics = compute_metrics(instance, assignment) if not missing and not extra else None
    return ValidationResult(ok=not errors, errors=errors, metrics=metrics)
