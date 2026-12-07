"""
The CP-SAT repair solvers (using Google OR-Tools).

There are two solvers:

solve_min_change: minimise the number of moved exams M, and among all
the repairs with the fewest moves, pick the one with the fewest repeated
students R. If it says OPTIMAL then the M it reports is the real minimum.

solve_student_focused: given that minimum M, minimise R while allowing
M to go up to M + extra (extra is 1 or 2). Ties are broken on M.

Both build the same base model. The variable x[e, (r, t)] is 1 when exam
e sits in room r at slot t. We only make a variable for a cell that is
big enough and not closed, so bad cells are left out from the start.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

from ortools.sat.python import cp_model

from .instance import Assignment, Cell, Closure, Instance, NO_CLOSURE


@dataclass
class RepairResult:
    method: str
    status: str                     # OPTIMAL, FEASIBLE, INFEASIBLE or UNKNOWN
    proved_optimal: bool
    assignment: Optional[Assignment]
    M: Optional[int]
    R: Optional[int]
    wall_time: float
    cap: Optional[int] = None       # the M cap, for the student focused solver

    @property
    def feasible(self) -> bool:
        return self.assignment is not None


class _Model:
    # holds the model plus the bits we need to set objectives and read results

    def __init__(self, instance: Instance, closure: Closure):
        self.instance = instance
        self.closure = closure
        self.model = cp_model.CpModel()
        self.x: Dict[int, Dict[Cell, cp_model.IntVar]] = {}
        self.moved: Dict[int, cp_model.IntVar] = {}
        self.repeat: Dict[int, cp_model.IntVar] = {}
        self.M: Optional[cp_model.IntVar] = None
        self.R: Optional[cp_model.IntVar] = None
        self._build()

    def _build(self) -> None:
        inst, model = self.instance, self.model
        feasible = inst.feasible_cells(self.closure)

        # make the x variables, and say each exam goes in exactly one cell
        cell_vars: Dict[Cell, List[cp_model.IntVar]] = {}
        # also group an exam's variables by slot (used for the clash rule)
        exam_slot_vars: Dict[int, Dict[int, List[cp_model.IntVar]]] = {}
        for e in inst.exams:
            self.x[e.id] = {}
            exam_slot_vars[e.id] = {}
            for cell in feasible[e.id]:
                var = model.NewBoolVar(f"x_e{e.id}_r{cell[0]}_t{cell[1]}")
                self.x[e.id][cell] = var
                cell_vars.setdefault(cell, []).append(var)
                exam_slot_vars[e.id].setdefault(cell[1], []).append(var)
            # exactly one cell. if an exam has no cell (impossible closure)
            # this becomes 0 == 1 so the model is infeasible.
            model.AddExactlyOne(self.x[e.id].values())

        # at most one exam per cell
        for vars_in_cell in cell_vars.values():
            if len(vars_in_cell) > 1:
                model.AddAtMostOne(vars_in_cell)

        # at most one exam per student per slot
        for exam_ids in inst.student_exams.values():
            if len(exam_ids) < 2:
                continue
            for slot in range(inst.num_slots):
                slot_vars: List[cp_model.IntVar] = []
                for e in exam_ids:
                    slot_vars.extend(exam_slot_vars[e].get(slot, ()))
                if len(slot_vars) > 1:
                    model.AddAtMostOne(slot_vars)

        # moved flags
        for e in inst.exams:
            moved = model.NewBoolVar(f"moved_e{e.id}")
            self.moved[e.id] = moved
            stay_var = self.x[e.id].get(inst.published[e.id])
            if stay_var is None:
                # the old cell is gone, so this exam has to move
                model.Add(moved == 1)
            else:
                # moved is 1 when it did not stay
                model.Add(moved + stay_var == 1)

        self.M = model.NewIntVar(0, inst.num_exams, "M")
        model.Add(self.M == sum(self.moved.values()))

        # repeat flags: repeat[s] is 1 exactly when 2 or more of s's exams moved
        for student, exam_ids in inst.student_exams.items():
            if len(exam_ids) < 2:
                continue
            moved_count = sum(self.moved[e] for e in exam_ids)
            rep = model.NewBoolVar(f"repeat_s{student}")
            self.repeat[student] = rep
            model.Add(moved_count >= 2).OnlyEnforceIf(rep)
            model.Add(moved_count <= 1).OnlyEnforceIf(rep.Not())

        self.R = model.NewIntVar(0, inst.num_students, "R")
        model.Add(self.R == sum(self.repeat.values()) if self.repeat else self.R == 0)

    def extract(self, solver: cp_model.CpSolver) -> Assignment:
        # read back which cell each exam ended up in
        assignment: Assignment = {}
        for e in self.instance.exams:
            for cell, var in self.x[e.id].items():
                if solver.Value(var) == 1:
                    assignment[e.id] = cell
                    break
        return assignment


def build_model(instance: Instance, closure: Closure = NO_CLOSURE) -> _Model:
    return _Model(instance, closure)


def _new_solver(time_limit: float) -> cp_model.CpSolver:
    solver = cp_model.CpSolver()
    # one worker and a fixed time limit, like the proposal said
    solver.parameters.num_search_workers = 1
    solver.parameters.max_time_in_seconds = time_limit
    return solver


_STATUS = {
    cp_model.OPTIMAL: "OPTIMAL",
    cp_model.FEASIBLE: "FEASIBLE",
    cp_model.INFEASIBLE: "INFEASIBLE",
    cp_model.MODEL_INVALID: "MODEL_INVALID",
    cp_model.UNKNOWN: "UNKNOWN",
}


def solve_min_change(instance: Instance, closure: Closure = NO_CLOSURE,
                     time_limit: float = 5.0) -> RepairResult:
    # minimise M first, then R. we do this in one solve by minimising
    # M * (num_students + 1) + R. since R can never reach num_students + 1,
    # any drop in M always beats any change in R, so M comes first.
    m = _Model(instance, closure)
    weight = instance.num_students + 1
    m.model.Minimize(m.M * weight + m.R)

    solver = _new_solver(time_limit)
    status = solver.Solve(m.model)
    status_name = _STATUS.get(status, str(status))

    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        assignment = m.extract(solver)
        return RepairResult(
            method="min_change",
            status=status_name,
            proved_optimal=(status == cp_model.OPTIMAL),
            assignment=assignment,
            M=int(solver.Value(m.M)),
            R=int(solver.Value(m.R)),
            wall_time=solver.WallTime(),
        )
    return RepairResult(
        method="min_change",
        status=status_name,
        proved_optimal=(status == cp_model.INFEASIBLE),
        assignment=None,
        M=None,
        R=None,
        wall_time=solver.WallTime(),
    )


def solve_student_focused(instance: Instance, closure: Closure, m_star: int,
                          extra: int, time_limit: float = 5.0) -> RepairResult:
    # minimise R with M <= m_star + extra, breaking ties on M. we minimise
    # R * (num_exams + 1) + M so R dominates M.
    cap = m_star + extra
    m = _Model(instance, closure)
    m.model.Add(m.M <= cap)
    weight = instance.num_exams + 1
    m.model.Minimize(m.R * weight + m.M)

    solver = _new_solver(time_limit)
    status = solver.Solve(m.model)
    status_name = _STATUS.get(status, str(status))
    method = f"cap+{extra}"

    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        assignment = m.extract(solver)
        return RepairResult(
            method=method,
            status=status_name,
            proved_optimal=(status == cp_model.OPTIMAL),
            assignment=assignment,
            M=int(solver.Value(m.M)),
            R=int(solver.Value(m.R)),
            wall_time=solver.WallTime(),
            cap=cap,
        )
    return RepairResult(
        method=method,
        status=status_name,
        proved_optimal=(status == cp_model.INFEASIBLE),
        assignment=None,
        M=None,
        R=None,
        wall_time=solver.WallTime(),
        cap=cap,
    )


def solve_all(instance: Instance, closure: Closure,
              time_limit: float = 5.0) -> Dict[str, RepairResult]:
    # run min_change, and if M was proven, run both caps too
    results: Dict[str, RepairResult] = {}
    base = solve_min_change(instance, closure, time_limit)
    results["min_change"] = base
    if base.proved_optimal and base.M is not None:
        for extra in (1, 2):
            results[f"cap+{extra}"] = solve_student_focused(
                instance, closure, base.M, extra, time_limit
            )
    return results
