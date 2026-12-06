"""
Works out the numbers we care about for a repaired timetable:
M, R, and a few extra ones. It does not check if the timetable is
valid, so run the validator first if you are not sure.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List

from .instance import Assignment, Instance


def moved_exams(instance: Instance, assignment: Assignment) -> List[int]:
    # exams that ended up in a different cell than the published one
    return [e.id for e in instance.exams
            if assignment[e.id] != instance.published[e.id]]


def repeated_students(instance: Instance, assignment: Assignment) -> List[int]:
    # students with 2 or more moved exams
    moved = set(moved_exams(instance, assignment))
    out: List[int] = []
    for student, exams in instance.student_exams.items():
        if sum(1 for e in exams if e in moved) >= 2:
            out.append(student)
    return out


@dataclass
class Metrics:
    M: int                   # how many exams moved
    R: int                   # how many students were hit twice or more
    students_affected: int   # students with at least one moved exam
    time_changes: int        # moved exams that changed time slot
    room_only_changes: int   # moved exams that only changed room
    repeat_fraction: float   # R divided by number of students


def compute_metrics(instance: Instance, assignment: Assignment) -> Metrics:
    moved = moved_exams(instance, assignment)
    moved_set = set(moved)

    # split the moves into time changes vs room only changes
    time_changes = 0
    room_only_changes = 0
    for e in moved:
        old_room, old_slot = instance.published[e]
        new_room, new_slot = assignment[e]
        if new_slot != old_slot:
            time_changes += 1
        elif new_room != old_room:
            room_only_changes += 1

    # count affected and repeated students
    affected = 0
    repeated = 0
    for exams in instance.student_exams.values():
        n_moved = sum(1 for e in exams if e in moved_set)
        if n_moved >= 1:
            affected += 1
        if n_moved >= 2:
            repeated += 1

    n_students = instance.num_students
    return Metrics(
        M=len(moved),
        R=repeated,
        students_affected=affected,
        time_changes=time_changes,
        room_only_changes=room_only_changes,
        repeat_fraction=(repeated / n_students) if n_students else 0.0,
    )
