#!/usr/bin/env python3
"""
Demo script for the live demonstration.

It makes one scenario, shows the published timetable, closes a room,
runs all the repair methods with the same 5 second limit, checks each
result with the validator, and prints a comparison plus the repaired
timetable.

Examples:
    python scripts/demo.py
    python scripts/demo.py --size large --seed 7 --duration 4
    python scripts/demo.py --size small --pattern weighted --seed 0 --duration 4
    python scripts/demo.py --save-fig out.png
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.generator import build_closures, generate_instance
from src.greedy import solve_greedy
from src.instance import Assignment, Closure, Instance
from src.metrics import compute_metrics, moved_exams
from src.solver_cpsat import solve_min_change, solve_student_focused
from src.validator import validate


def render(inst: Instance, assignment: Assignment, closure: Closure) -> str:
    # draw the timetable as a rooms by slots grid
    occ = {}
    for eid, cell in assignment.items():
        occ.setdefault(cell, []).append(eid)
    w = 8
    header = "      " + "".join(f"slot{t:<4d}"[:w].ljust(w) for t in range(inst.num_slots))
    lines = [header]
    for r in inst.rooms:
        cells = []
        for t in range(inst.num_slots):
            if closure.closes(r.id, t):
                cells.append("####".ljust(w))
            elif (r.id, t) in occ:
                tag = ",".join(f"E{e}" for e in occ[(r.id, t)])
                cells.append(tag.ljust(w))
            else:
                cells.append(".".ljust(w))
        lines.append(f"R{r.id}={r.capacity:<2d}| " + "".join(cells))
    return "\n".join(lines)


def describe_moves(inst: Instance, assignment: Assignment) -> str:
    # list which exams moved and where
    out = []
    for e in moved_exams(inst, assignment):
        (r0, t0), (r1, t1) = inst.published[e], assignment[e]
        what = []
        if t0 != t1:
            what.append(f"slot {t0}->{t1}")
        if r0 != r1:
            what.append(f"room {r0}->{r1}")
        out.append(f"E{e} ({inst.exams[e].enrolment} students): " + ", ".join(what))
    return "\n".join(f"    {m}" for m in out) if out else "    (none)"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--size", choices=["small", "large"], default="small")
    p.add_argument("--pattern", choices=["uniform", "weighted"], default="weighted")
    p.add_argument("--seed", type=int, default=3)
    p.add_argument("--duration", type=int, choices=[2, 4], default=2)
    p.add_argument("--time-limit", type=float, default=5.0)
    p.add_argument("--save-fig", default=None, help="write a before/after png here")
    args = p.parse_args()

    inst = generate_instance(args.size, args.pattern, args.seed)
    c2, c4 = build_closures(inst)
    closure = c2 if args.duration == 2 else c4

    print("=" * 64)
    print("  EXAM TIMETABLE REPAIR - demonstration")
    print("=" * 64)
    print(f"Instance : {args.size}/{args.pattern}, seed {args.seed}  "
          f"({inst.num_exams} exams, {inst.num_students} students, "
          f"{inst.num_slots} slots)")
    print("Rooms    : " + ", ".join(f"R{r.id}={r.capacity}" for r in inst.rooms))
    print(f"Closure  : {closure}  ->  displaces exams {inst.displaced(closure)}")
    print("\nPublished timetable (#### = about to close):")
    print(render(inst, inst.published, closure))

    # run the methods
    print(f"\nRunning repairs ({args.time_limit:.0f}s limit each)...\n")
    base = solve_min_change(inst, closure, args.time_limit)
    results = [("min-change", base)]
    if base.proved_optimal and base.M is not None:
        for extra in (1, 2):
            results.append(
                (f"cap M*+{extra}",
                 solve_student_focused(inst, closure, base.M, extra, args.time_limit))
            )

    print(f"  {'method':<12}{'status':<11}{'M':>3}{'R':>5}{'rate':>8}{'valid':>7}{'time':>8}")
    print("  " + "-" * 54)
    for name, res in results:
        if res.feasible:
            m = compute_metrics(inst, res.assignment)
            v = validate(inst, res.assignment, closure)
            print(f"  {name:<12}{res.status:<11}{res.M:>3}{res.R:>5}"
                  f"{m.repeat_fraction*100:>7.1f}%{('PASS' if v.ok else 'FAIL'):>7}"
                  f"{res.wall_time:>7.2f}s")
        else:
            print(f"  {name:<12}{res.status:<11}{'-':>3}{'-':>5}{'-':>8}{'-':>7}"
                  f"{res.wall_time:>7.2f}s")

    g = solve_greedy(inst, closure)
    if g.success:
        m = compute_metrics(inst, g.assignment)
        v = validate(inst, g.assignment, closure)
        print(f"  {'greedy':<12}{'OK':<11}{m.M:>3}{m.R:>5}"
              f"{m.repeat_fraction*100:>7.1f}%{('PASS' if v.ok else 'FAIL'):>7}{'-':>8}")
    else:
        print(f"  {'greedy':<12}{'FAIL':<11}{'-':>3}{'-':>5}{'-':>8}{'-':>7}{'-':>8}")

    if base.feasible:
        print("\nRepaired timetable (min-change):")
        print(render(inst, base.assignment, closure))
        print("\nMoves made:")
        print(describe_moves(inst, base.assignment))

    if args.save_fig and base.feasible:
        _save_fig(inst, base.assignment, closure, base, args.save_fig)
        print(f"\nSaved before/after figure -> {args.save_fig}")


def _save_fig(inst, repaired, closure, res, path):
    # draw a before and after picture of the timetable
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    moved = set(moved_exams(inst, repaired))
    fig, axes = plt.subplots(1, 2, figsize=(7.4, 3.4))
    for ax, assign, title in [(axes[0], inst.published, "Published"),
                              (axes[1], repaired, f"Repaired (M={res.M}, R={res.R})")]:
        ax.set_xlim(0, inst.num_slots)
        ax.set_ylim(0, inst.num_rooms)
        for r in range(inst.num_rooms):
            for t in range(inst.num_slots):
                if closure.closes(r, t):
                    ax.add_patch(Rectangle((t, r), 1, 1, facecolor="#d9d9d9",
                                           hatch="//", edgecolor="white"))
        occ = {}
        for eid, (r, t) in assign.items():
            occ.setdefault((r, t), []).append(eid)
        for (r, t), eids in occ.items():
            face = "#f2a600" if any(e in moved for e in eids) else "#9ecae8"
            ax.add_patch(Rectangle((t + .04, r + .04), .92, .92, facecolor=face, edgecolor="white"))
            ax.text(t + .5, r + .5, ",".join(f"E{e}" for e in eids),
                    ha="center", va="center", fontsize=6)
        ax.set_title(title, fontsize=10)
        ax.set_xticks([])
        ax.set_yticks([])
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    main()
