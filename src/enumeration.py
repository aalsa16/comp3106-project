"""
Brute force solver for tiny instances.

This just tries every possible timetable and keeps the best one. It is
only used in the tests to double check that the CP-SAT solver gives the
right answer on small cases. It gets slow fast, so only use it on a few
exams.
"""
from __future__ import annotations

from typing import List, Optional, Tuple

from .instance import Assignment, Closure, Instance
from .metrics import moved_exams, repeated_students


def all_feasible(instance: Instance, closure: Closure) -> List[Assignment]:
    # return every timetable that follows all the hard rules
    feasible = instance.feasible_cells(closure)
    exam_ids = [e.id for e in instance.exams]
    students = {e.id: instance.exams[e.id].students for e in instance.exams}

    results: List[Assignment] = []
    assignment: Assignment = {}
    occupied = set()

    def backtrack(i: int) -> None:
        if i == len(exam_ids):
            results.append(dict(assignment))
            return
        eid = exam_ids[i]
        for cell in feasible[eid]:
            if cell in occupied:
                continue
            _, t = cell
            # check this does not clash with an already placed exam in slot t
            clash = any(
                c2[1] == t and (students[eid] & students[e2])
                for e2, c2 in assignment.items()
            )
            if clash:
                continue
            assignment[eid] = cell
            occupied.add(cell)
            backtrack(i + 1)
            del assignment[eid]
            occupied.discard(cell)

    backtrack(0)
    return results


def _mr(instance: Instance, a: Assignment) -> Tuple[int, int]:
    # (M, R) for one timetable
    return len(moved_exams(instance, a)), len(repeated_students(instance, a))


def min_change_optimum(instance: Instance,
                       closure: Closure) -> Optional[Tuple[int, int]]:
    # best (M, R) when we minimise M first then R, or None if nothing works
    best: Optional[Tuple[int, int]] = None
    for a in all_feasible(instance, closure):
        key = _mr(instance, a)   # (M, R)
        if best is None or key < best:
            best = key
    return best


def student_focused_optimum(instance: Instance, closure: Closure,
                            cap: int) -> Optional[Tuple[int, int]]:
    # best (M, R) when we minimise R first then M, with M <= cap
    best_key: Optional[Tuple[int, int]] = None
    best_mr: Optional[Tuple[int, int]] = None
    for a in all_feasible(instance, closure):
        M, R = _mr(instance, a)
        if M > cap:
            continue
        key = (R, M)   # minimise R then M
        if best_key is None or key < best_key:
            best_key = key
            best_mr = (M, R)
    return best_mr
