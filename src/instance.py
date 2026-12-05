"""
Data classes for the exam timetable repair problem.

An Instance holds the fixed data: the rooms and their sizes, how many
time slots there are, the exams (each with a cohort and a set of
students), and the published timetable (where each exam was placed).

A Closure shuts a block of (room, slot) cells in one room. A repair is
a new timetable that moves the displaced exams (and maybe a few others).

Two words we use a lot:
  M = number of exams that moved
  R = number of students who had 2 or more of their exams moved
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
from typing import Dict, FrozenSet, List, Tuple


# a cell is a (room id, time slot) pair, and a timetable maps exam id -> cell
Cell = Tuple[int, int]
Assignment = Dict[int, Cell]


@dataclass(frozen=True)
class Room:
    id: int
    capacity: int


@dataclass(frozen=True)
class Closure:
    # closes slots start, start+1, ... start+duration-1 in one room
    room: int
    start: int
    duration: int

    @property
    def slots(self) -> FrozenSet[int]:
        return frozenset(range(self.start, self.start + self.duration))

    def closes(self, room: int, slot: int) -> bool:
        # true if this (room, slot) is shut by the closure
        return room == self.room and self.start <= slot < self.start + self.duration

    def __str__(self) -> str:
        if self.duration == 0:
            return "no closure"
        last = self.start + self.duration - 1
        return f"room {self.room}, slots {self.start}-{last}"


# used for the "no closure" case
NO_CLOSURE = Closure(room=-1, start=0, duration=0)


@dataclass(frozen=True)
class Exam:
    id: int
    cohort: int
    students: FrozenSet[int]

    @property
    def enrolment(self) -> int:
        return len(self.students)


@dataclass
class Instance:
    rooms: List[Room]
    num_slots: int
    exams: List[Exam]
    published: Assignment
    student_cohort: Dict[int, int]

    # just some labels so we know how it was made
    size_label: str = ""
    enrolment_pattern: str = ""
    seed: int = -1

    @cached_property
    def num_rooms(self) -> int:
        return len(self.rooms)

    @cached_property
    def num_exams(self) -> int:
        return len(self.exams)

    @cached_property
    def num_students(self) -> int:
        return len(self.student_cohort)

    @cached_property
    def capacity(self) -> Dict[int, int]:
        # room id -> capacity
        return {r.id: r.capacity for r in self.rooms}

    @cached_property
    def student_exams(self) -> Dict[int, List[int]]:
        # student id -> list of their exam ids
        out: Dict[int, List[int]] = {s: [] for s in self.student_cohort}
        for exam in self.exams:
            for s in exam.students:
                out[s].append(exam.id)
        return out

    @cached_property
    def conflict_pairs(self) -> FrozenSet[Tuple[int, int]]:
        # pairs of exams that share a student (they cannot be in the same slot)
        pairs = set()
        for exams_of_s in self.student_exams.values():
            for i in range(len(exams_of_s)):
                for j in range(i + 1, len(exams_of_s)):
                    a, b = exams_of_s[i], exams_of_s[j]
                    pairs.add((a, b) if a < b else (b, a))
        return frozenset(pairs)

    def feasible_cells(self, closure: Closure = NO_CLOSURE) -> Dict[int, List[Cell]]:
        # for each exam, the cells it could legally sit in (room big enough,
        # and the cell is not closed)
        out: Dict[int, List[Cell]] = {}
        for exam in self.exams:
            cells: List[Cell] = []
            for room in self.rooms:
                if room.capacity < exam.enrolment:
                    continue
                for slot in range(self.num_slots):
                    if closure.closes(room.id, slot):
                        continue
                    cells.append((room.id, slot))
            out[exam.id] = cells
        return out

    def displaced(self, closure: Closure) -> List[int]:
        # exams whose published cell got closed, so they must move
        return [e.id for e in self.exams if closure.closes(*self.published[e.id])]
