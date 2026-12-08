"""
Runs every method on every scenario and saves the numbers.

A scenario is one (size, pattern, seed, closure_duration). For each one
we run the min change solver, both caps (when M was proven), and the
greedy baseline, check each timetable with the validator, and write one
row per method.
"""
from __future__ import annotations

import csv
from dataclasses import asdict, dataclass
from typing import Dict, Iterable, List, Optional

from .generator import PATTERNS, SIZES, build_closures, generate_instance
from .greedy import solve_greedy
from .instance import Closure, Instance
from .metrics import compute_metrics
from .solver_cpsat import solve_min_change, solve_student_focused
from .validator import validate

FIELDS = [
    "size", "pattern", "seed", "closure_duration", "closure_start", "n_displaced",
    "method", "status", "proved_optimal", "feasible",
    "M", "R", "repeat_fraction", "students_affected",
    "time_changes", "room_only_changes", "wall_time", "cap", "m_star", "valid",
]


@dataclass
class Row:
    size: str
    pattern: str
    seed: int
    closure_duration: int
    closure_start: int
    n_displaced: int
    method: str
    status: str
    proved_optimal: Optional[bool]
    feasible: bool
    M: Optional[int]
    R: Optional[int]
    repeat_fraction: Optional[float]
    students_affected: Optional[int]
    time_changes: Optional[int]
    room_only_changes: Optional[int]
    wall_time: float
    cap: Optional[int]
    m_star: Optional[int]
    valid: Optional[bool]


def _metrics_fields(inst: Instance, assignment) -> Dict:
    m = compute_metrics(inst, assignment)
    return dict(
        M=m.M, R=m.R, repeat_fraction=m.repeat_fraction,
        students_affected=m.students_affected,
        time_changes=m.time_changes, room_only_changes=m.room_only_changes,
    )


def run_scenario(inst: Instance, closure: Closure, time_limit: float) -> List[Row]:
    # run all the methods on one instance and closure
    rows: List[Row] = []
    n_disp = len(inst.displaced(closure))
    common = dict(
        size=inst.size_label, pattern=inst.enrolment_pattern, seed=inst.seed,
        closure_duration=closure.duration, closure_start=closure.start,
        n_displaced=n_disp,
    )

    # min change solver (the reference)
    base = solve_min_change(inst, closure, time_limit)
    m_star = base.M if base.proved_optimal else None
    if base.feasible:
        v = validate(inst, base.assignment, closure)
        mf = _metrics_fields(inst, base.assignment)
        rows.append(Row(
            **common, method="min_change", status=base.status,
            proved_optimal=base.proved_optimal, feasible=True,
            wall_time=base.wall_time, cap=None, m_star=m_star, valid=v.ok, **mf,
        ))
    else:
        rows.append(Row(
            **common, method="min_change", status=base.status,
            proved_optimal=base.proved_optimal, feasible=False,
            M=None, R=None, repeat_fraction=None, students_affected=None,
            time_changes=None, room_only_changes=None,
            wall_time=base.wall_time, cap=None, m_star=m_star, valid=None,
        ))

    # student focused caps, only when M was proven
    if m_star is not None:
        for extra in (1, 2):
            res = solve_student_focused(inst, closure, m_star, extra, time_limit)
            if res.feasible:
                v = validate(inst, res.assignment, closure)
                mf = _metrics_fields(inst, res.assignment)
                rows.append(Row(
                    **common, method=res.method, status=res.status,
                    proved_optimal=res.proved_optimal, feasible=True,
                    wall_time=res.wall_time, cap=res.cap, m_star=m_star, valid=v.ok, **mf,
                ))
            else:
                rows.append(Row(
                    **common, method=res.method, status=res.status,
                    proved_optimal=res.proved_optimal, feasible=False,
                    M=None, R=None, repeat_fraction=None, students_affected=None,
                    time_changes=None, room_only_changes=None,
                    wall_time=res.wall_time, cap=res.cap, m_star=m_star, valid=None,
                ))

    # greedy baseline
    g = solve_greedy(inst, closure)
    if g.success:
        v = validate(inst, g.assignment, closure)
        mf = _metrics_fields(inst, g.assignment)
        rows.append(Row(
            **common, method="greedy", status="OK", proved_optimal=None,
            feasible=True, wall_time=0.0, cap=None, m_star=m_star, valid=v.ok, **mf,
        ))
    else:
        rows.append(Row(
            **common, method="greedy", status="FAIL", proved_optimal=None,
            feasible=False, M=None, R=None, repeat_fraction=None,
            students_affected=None, time_changes=None, room_only_changes=None,
            wall_time=0.0, cap=None, m_star=m_star, valid=None,
        ))
    return rows


def run_experiment(seeds: Iterable[int], sizes: Iterable[str] = tuple(SIZES),
                   patterns: Iterable[str] = PATTERNS, time_limit: float = 5.0,
                   progress: bool = True, csv_path: Optional[str] = None) -> List[Row]:
    # run everything. if csv_path is given, write rows as we go so a long
    # run is not lost if it stops partway.
    rows: List[Row] = []
    seeds = list(seeds)
    sizes = list(sizes)
    patterns = list(patterns)
    total = len(seeds) * len(sizes) * len(patterns) * 2
    done = 0

    fh = writer = None
    if csv_path:
        fh = open(csv_path, "w", newline="")
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        writer.writeheader()
        fh.flush()

    try:
        for size in sizes:
            for pattern in patterns:
                for seed in seeds:
                    inst = generate_instance(size, pattern, seed)
                    c2, c4 = build_closures(inst)
                    for closure in (c2, c4):
                        scenario_rows = run_scenario(inst, closure, time_limit)
                        rows.extend(scenario_rows)
                        if writer:
                            for r in scenario_rows:
                                writer.writerow(asdict(r))
                            fh.flush()
                        done += 1
                        if progress:
                            mc = scenario_rows[0]
                            print(
                                f"  [{done:3d}/{total}] {size:5s} {pattern:8s} "
                                f"seed={seed:2d} dur={closure.duration} "
                                f"-> M*={mc.m_star} {mc.status}",
                                flush=True,
                            )
    finally:
        if fh:
            fh.close()
    return rows


def write_csv(rows: List[Row], path: str) -> None:
    with open(path, "w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        writer.writeheader()
        for r in rows:
            writer.writerow(asdict(r))
