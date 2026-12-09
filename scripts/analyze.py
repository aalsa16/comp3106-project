#!/usr/bin/env python3
"""
Reads results/results.csv and works out the numbers for the report.
It writes:
  results/summary.txt   the main numbers in plain text
  results/summary.json  the same numbers as json
  results/cell_table.csv means per (size, pattern, duration)
  results/figures/*.png  the figures
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.generator import build_closures, generate_instance  # noqa: E402
from src.metrics import moved_exams  # noqa: E402
from src.solver_cpsat import solve_min_change  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.abspath(os.path.join(HERE, "..", "results"))
FIGS = os.path.join(RESULTS, "figures")

# colors. the three blues go light to dark for min change, cap+1, cap+2.
C_MIN = "#9ecae8"     # min change (light blue)
C_CAP1 = "#3b8fe0"    # cap +1 (mid blue)
C_CAP2 = "#0b3d91"    # cap +2 (dark blue)
C_GREEDY = "#f47230"  # greedy (orange)
C_CLOSED = "#d9d9d9"
C_MOVED = "#f2a600"
TEXT = "#191919"
GRID = "#cccccc"

plt.rcParams.update({
    "figure.dpi": 150,
    "font.size": 10,
    "axes.edgecolor": "#888888",
    "axes.labelcolor": TEXT,
    "text.color": TEXT,
    "xtick.color": TEXT,
    "ytick.color": TEXT,
    "axes.grid": True,
    "grid.color": GRID,
    "grid.linewidth": 0.6,
    "axes.axisbelow": True,
})


def load() -> pd.DataFrame:
    df = pd.read_csv(os.path.join(RESULTS, "results.csv"))
    return df


def pivot_scenarios(df: pd.DataFrame) -> pd.DataFrame:
    """One row per scenario with R / repeat_fraction / status per method."""
    keys = ["size", "pattern", "seed", "closure_duration"]
    recs = []
    for key, g in df.groupby(keys):
        rec = dict(zip(keys, key))
        rec["n_displaced"] = int(g["n_displaced"].iloc[0])
        for method in ("min_change", "cap+1", "cap+2", "greedy"):
            row = g[g["method"] == method]
            if len(row):
                row = row.iloc[0]
                rec[f"{method}_status"] = row["status"]
                rec[f"{method}_proved"] = row["proved_optimal"]
                rec[f"{method}_feasible"] = bool(row["feasible"])
                rec[f"{method}_M"] = row["M"]
                rec[f"{method}_R"] = row["R"]
                rec[f"{method}_rf"] = row["repeat_fraction"]
            else:
                rec[f"{method}_feasible"] = False
        recs.append(rec)
    return pd.DataFrame(recs)


def bootstrap_ci(values, n_boot=10000, seed=0):
    """95% percentile bootstrap CI for the mean of ``values``."""
    v = np.asarray(values, dtype=float)
    if len(v) == 0:
        return (float("nan"), float("nan"))
    rng = np.random.default_rng(seed)
    means = v[rng.integers(0, len(v), size=(n_boot, len(v)))].mean(axis=1)
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def main() -> None:
    os.makedirs(FIGS, exist_ok=True)
    df = load()
    scen = pivot_scenarios(df)
    out = {}
    lines = []

    def say(s=""):
        lines.append(s)
        print(s)

    say("=" * 70)
    say("EXAM TIMETABLE REPAIR -- BENCHMARK SUMMARY")
    say("=" * 70)
    say(f"Scenarios: {len(scen)}  (rows: {len(df)})")

    # ---------------- solver status / feasibility -----------------------
    say("\n-- Minimum-change solver status by size x closure duration --")
    status_tbl = (
        df[df.method == "min_change"]
        .groupby(["size", "closure_duration"])["status"]
        .value_counts()
        .unstack(fill_value=0)
    )
    say(status_tbl.to_string())
    out["min_change_status"] = json.loads(status_tbl.to_json(orient="index"))

    proven = scen[scen["min_change_proved"] == True]  # noqa: E712
    say(f"\nMinimum-change proved optimal: {len(proven)}/{len(scen)} scenarios")
    gok = (df[df.method == "greedy"]["status"] == "OK").sum()
    gtot = (df.method == "greedy").sum()
    say(f"Greedy baseline succeeded: {gok}/{gtot} "
        f"({100*gok/gtot:.0f}%)")
    out["greedy_success_rate"] = gok / gtot

    # greedy failures by duration
    gf = df[(df.method == "greedy")].copy()
    gf["ok"] = gf.status == "OK"
    gsucc = gf.groupby("closure_duration")["ok"].mean()
    say("Greedy success by duration:\n" + gsucc.to_string())
    out["greedy_success_by_duration"] = {int(k): float(v) for k, v in gsucc.items()}

    # ---------------- MAIN RESULT: paired cap effect --------------------
    say("\n" + "=" * 70)
    say("MAIN RESULT: reduction in repeated-disruption rate from extra moves")
    say("(paired vs minimum-change repair; qualifying = both proven optimal)")
    say("=" * 70)

    out["caps"] = {}
    for cap in ("cap+1", "cap+2"):
        q = scen[(scen["min_change_proved"] == True) &  # noqa: E712
                 (scen[f"{cap}_proved"] == True)].copy()  # noqa: E712
        q["red_pp"] = (q["min_change_rf"] - q[f"{cap}_rf"]) * 100.0
        q["red_R"] = q["min_change_R"] - q[f"{cap}_R"]
        helped = (q["red_pp"] > 1e-9).sum()
        lo, hi = bootstrap_ci(q["red_pp"])
        say(f"\n{cap} vs min-change  (n={len(q)} qualifying scenarios)")
        say(f"  mean reduction: {q['red_pp'].mean():.2f} pp "
            f"[95% CI {lo:.2f}, {hi:.2f}]")
        say(f"  scenarios improved: {helped}/{len(q)} "
            f"({100*helped/len(q):.0f}%)")
        if helped:
            say(f"  mean reduction | improved: "
                f"{q[q.red_pp>1e-9]['red_pp'].mean():.2f} pp "
                f"(max {q['red_pp'].max():.2f} pp, "
                f"max R drop {int(q['red_R'].max())} students)")
        # by duration and by pattern
        by_dur = q.groupby("closure_duration")["red_pp"].agg(["mean", "count"])
        by_pat = q.groupby("pattern")["red_pp"].agg(["mean", "count"])
        say("  by duration:\n" + by_dur.to_string().replace("\n", "\n    "))
        say("  by pattern:\n" + by_pat.to_string().replace("\n", "\n    "))
        out["caps"][cap] = {
            "n": int(len(q)),
            "mean_reduction_pp": float(q["red_pp"].mean()),
            "ci95": [lo, hi],
            "improved": int(helped),
            "improved_frac": float(helped / len(q)) if len(q) else 0.0,
            "max_reduction_pp": float(q["red_pp"].max()) if len(q) else 0.0,
            "max_R_drop": int(q["red_R"].max()) if len(q) else 0,
            "by_duration_mean": {int(k): float(v) for k, v in by_dur["mean"].items()},
            "by_pattern_mean": {k: float(v) for k, v in by_pat["mean"].items()},
        }

    # ---------------- disruption levels per cell ------------------------
    say("\n" + "=" * 70)
    say("Disruption by cell (proven scenarios): mean M, mean R, repeat-rate %")
    say("=" * 70)
    rows = []
    for (size, pattern, dur), g in proven.groupby(["size", "pattern", "closure_duration"]):
        rows.append(dict(
            size=size, pattern=pattern, duration=dur, n=len(g),
            M_star=g["min_change_M"].mean(),
            R_min=g["min_change_R"].mean(),
            rf_min=g["min_change_rf"].mean() * 100,
            R_cap2=g["cap+2_R"].mean(),
            rf_cap2=g["cap+2_rf"].mean() * 100,
        ))
    cell = pd.DataFrame(rows)
    say(cell.to_string(index=False, float_format=lambda x: f"{x:.2f}"))
    cell.to_csv(os.path.join(RESULTS, "cell_table.csv"), index=False)

    # ---------------- secondary: change composition & cascade -----------
    say("\n-- Cascade: mean M vs mean #displaced (min-change, proven) --")
    casc = proven.groupby(["size", "closure_duration"]).apply(
        lambda g: pd.Series({
            "mean_displaced": g["n_displaced"].mean(),
            "mean_M": g["min_change_M"].mean(),
        }), include_groups=False
    )
    say(casc.to_string())
    out["cascade"] = json.loads(casc.reset_index().to_json(orient="records"))

    mc = df[(df.method == "min_change") & (df.feasible == True)]  # noqa: E712
    tc = mc["time_changes"].sum()
    rc = mc["room_only_changes"].sum()
    say(f"\nChange composition (min-change, all feasible): "
        f"time changes {int(tc)} ({100*tc/(tc+rc):.0f}%), "
        f"room-only {int(rc)} ({100*rc/(tc+rc):.0f}%)")
    out["change_composition"] = {"time": int(tc), "room_only": int(rc)}

    # ---------------- runtime -------------------------------------------
    rt = df[df.method.isin(["min_change", "cap+1", "cap+2"])]
    say(f"\nSolve wall-time: mean {rt['wall_time'].mean():.2f}s, "
        f"median {rt['wall_time'].median():.2f}s, max {rt['wall_time'].max():.2f}s")
    out["runtime"] = {"mean": float(rt["wall_time"].mean()),
                      "median": float(rt["wall_time"].median()),
                      "max": float(rt["wall_time"].max())}

    # greedy vs solver quality where both feasible & proven
    gq = scen[(scen["min_change_proved"] == True) &  # noqa: E712
              (scen["greedy_feasible"] == True)].copy()
    gq["gap_M"] = gq["greedy_M"] - gq["min_change_M"]
    gq["gap_R"] = gq["greedy_R"] - gq["min_change_R"]
    say(f"\nGreedy vs min-change where both available (n={len(gq)}): "
        f"mean extra M {gq['gap_M'].mean():.2f}, mean extra R {gq['gap_R'].mean():.2f}")
    out["greedy_gap"] = {"n": int(len(gq)), "mean_extra_M": float(gq["gap_M"].mean()),
                         "mean_extra_R": float(gq["gap_R"].mean())}

    # ===================== FIGURES ======================================
    _fig_repeat_rate(proven)
    _fig_reduction_hist(scen)
    _fig_cascade(proven)
    _fig_status(df)
    _fig_greedy(gq)
    _fig_before_after()

    with open(os.path.join(RESULTS, "summary.txt"), "w") as fh:
        fh.write("\n".join(lines))
    with open(os.path.join(RESULTS, "summary.json"), "w") as fh:
        json.dump(out, fh, indent=2)
    say(f"\nWrote summary.txt, summary.json, cell_table.csv and figures to {RESULTS}")


# ------------------------------------------------------------------ figures
def _fig_repeat_rate(proven: pd.DataFrame) -> None:
    """Mean repeat-disruption rate for the three move budgets, per size x duration.

    Greedy is intentionally excluded: it only returns an answer on the ~8%
    easiest scenarios, so its mean is not comparable here (its story is told by
    the success-rate and scatter figures).
    """
    methods = ["min_change", "cap+1", "cap+2"]
    labels = ["min-change (M*)", "cap M*+1", "cap M*+2"]
    colors = [C_MIN, C_CAP1, C_CAP2]
    cells = [("small", 2), ("small", 4), ("large", 2), ("large", 4)]
    cell_labels = [f"{s}\n{d}-slot" for s, d in cells]
    fig, ax = plt.subplots(figsize=(6.8, 3.8))
    width = 0.26
    x = np.arange(len(cells))
    for i, (m, lab, col) in enumerate(zip(methods, labels, colors)):
        vals, errs = [], []
        for size, d in cells:
            g = proven[(proven.closure_duration == d) & (proven["size"] == size)]
            rf = g[f"{m}_rf"].dropna()
            vals.append(rf.mean() * 100 if len(rf) else 0)
            errs.append(rf.std() * 100 / max(np.sqrt(len(rf)), 1) if len(rf) else 0)
        bars = ax.bar(x + (i - 1) * width, vals, width, label=lab, color=col,
                      yerr=errs, capsize=2, error_kw={"elinewidth": 0.8})
        ax.bar_label(bars, fmt="%.0f", padding=1, fontsize=7)
    ax.set_xticks(x)
    ax.set_xticklabels(cell_labels, fontsize=8)
    ax.set_ylabel("students repeatedly disrupted (%)")
    ax.set_title("Extra move budget barely changes repeated disruption", fontsize=11)
    ax.legend(frameon=False, fontsize=8, ncol=3, loc="upper left")
    ax.margins(y=0.18)
    fig.tight_layout()
    fig.savefig(os.path.join(FIGS, "repeat_rate_by_method.png"))
    plt.close(fig)


def _fig_reduction_hist(scen: pd.DataFrame) -> None:
    """Per-scenario reduction (pp) at cap M*+2 vs min-change."""
    q = scen[(scen["min_change_proved"] == True) &  # noqa: E712
             (scen["cap+2_proved"] == True)].copy()  # noqa: E712
    red = (q["min_change_rf"] - q["cap+2_rf"]) * 100.0
    fig, ax = plt.subplots(figsize=(6.4, 3.4))
    ax.hist(red, bins=np.arange(-0.5, max(red.max(), 2) + 1.0, 0.5),
            color=C_CAP2, edgecolor="white")
    ax.axvline(0, color=C_GREEDY, linewidth=1.2, linestyle="--")
    ax.set_xlabel("reduction in repeat rate vs min-change (percentage points)")
    ax.set_ylabel("scenarios")
    ax.set_title("Most extra-move budgets change nothing; a few help", fontsize=11)
    fig.tight_layout()
    fig.savefig(os.path.join(FIGS, "reduction_hist.png"))
    plt.close(fig)


def _fig_cascade(proven: pd.DataFrame) -> None:
    """Mean displaced vs mean M, showing the cascade of forced extra moves."""
    g = proven.groupby(["size", "closure_duration"]).agg(
        disp=("n_displaced", "mean"), M=("min_change_M", "mean")
    ).reset_index()
    labels = [f"{s}\n{d}-slot" for s, d in zip(g["size"], g["closure_duration"])]
    x = np.arange(len(g))
    fig, ax = plt.subplots(figsize=(6.4, 3.4))
    w = 0.38
    b1 = ax.bar(x - w / 2, g["disp"], w, label="exams displaced", color=C_MIN)
    b2 = ax.bar(x + w / 2, g["M"], w, label="exams moved (M*)", color=C_CAP2)
    ax.bar_label(b1, fmt="%.1f", fontsize=7, padding=1)
    ax.bar_label(b2, fmt="%.1f", fontsize=7, padding=1)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=8)
    ax.set_ylabel("count (mean)")
    ax.set_title("Closures force moves beyond the displaced exams", fontsize=11)
    ax.legend(frameon=False, fontsize=8)
    ax.margins(y=0.15)
    fig.tight_layout()
    fig.savefig(os.path.join(FIGS, "cascade.png"))
    plt.close(fig)


def _fig_status(df: pd.DataFrame) -> None:
    """Stacked status counts for the minimum-change solver by size x duration."""
    mc = df[df.method == "min_change"].copy()
    mc["cell"] = mc["size"] + "\n" + mc["closure_duration"].astype(str) + "-slot"
    order = ["small\n2-slot", "small\n4-slot", "large\n2-slot", "large\n4-slot"]
    statuses = ["OPTIMAL", "FEASIBLE", "UNKNOWN", "INFEASIBLE"]
    scolors = {"OPTIMAL": C_CAP2, "FEASIBLE": C_CAP1, "UNKNOWN": C_MOVED,
               "INFEASIBLE": C_GREEDY}
    counts = mc.groupby(["cell", "status"]).size().unstack(fill_value=0)
    counts = counts.reindex(order)
    fig, ax = plt.subplots(figsize=(6.4, 3.4))
    bottom = np.zeros(len(order))
    for st in statuses:
        if st in counts.columns:
            vals = counts[st].values
            ax.bar(order, vals, bottom=bottom, label=st.title(), color=scolors[st])
            bottom += vals
    ax.set_ylabel("scenarios")
    ax.set_title("Solver outcome within the 5 s limit", fontsize=11)
    ax.legend(frameon=False, fontsize=8, ncol=4)
    ax.grid(axis="x")
    fig.tight_layout()
    fig.savefig(os.path.join(FIGS, "solver_status.png"))
    plt.close(fig)


def _fig_greedy(gq: pd.DataFrame) -> None:
    """Greedy R vs min-change R where both are available."""
    fig, ax = plt.subplots(figsize=(4.6, 4.4))
    mx = max(gq["greedy_R"].max(), gq["min_change_R"].max()) + 2
    ax.plot([0, mx], [0, mx], color=GRID, linewidth=1, zorder=1)
    ax.scatter(gq["min_change_R"], gq["greedy_R"], s=28, color=C_CAP1,
               edgecolor="white", linewidth=0.5, zorder=2)
    ax.set_xlabel("min-change R (students)")
    ax.set_ylabel("greedy R (students)")
    ax.set_title("Greedy never beats the optimal repair", fontsize=11)
    ax.set_xlim(0, mx)
    ax.set_ylim(0, mx)
    ax.set_aspect("equal")
    fig.tight_layout()
    fig.savefig(os.path.join(FIGS, "greedy_vs_solver.png"))
    plt.close(fig)


def _fig_before_after() -> None:
    """Published vs repaired timetable grid for one contrasting example."""
    inst = generate_instance("small", "weighted", seed=0)
    c2, c4 = build_closures(inst)
    closure = c4
    res = solve_min_change(inst, closure, time_limit=5.0)
    repaired = res.assignment
    moved = set(moved_exams(inst, repaired))

    fig, axes = plt.subplots(1, 2, figsize=(7.4, 3.6))
    for ax, assign, title in [
        (axes[0], inst.published, "Published"),
        (axes[1], repaired, f"Repaired (min-change: M={res.M}, R={res.R})"),
    ]:
        _draw_grid(ax, inst, assign, closure, moved)
        ax.set_title(title, fontsize=10)
    fig.suptitle(f"small/weighted seed 0, closure: {closure}", fontsize=10)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(os.path.join(FIGS, "before_after.png"))
    plt.close(fig)


def _draw_grid(ax, inst, assignment, closure, moved):
    nr, nt = inst.num_rooms, inst.num_slots
    ax.set_xlim(0, nt)
    ax.set_ylim(0, nr)
    ax.set_xticks(np.arange(nt) + 0.5)
    ax.set_xticklabels(range(nt), fontsize=7)
    ax.set_yticks(np.arange(nr) + 0.5)
    ax.set_yticklabels([f"R{r.id} ({r.capacity})" for r in inst.rooms], fontsize=7)
    ax.set_xlabel("time slot", fontsize=8)
    ax.grid(False)
    # closed cells
    for r in range(nr):
        for t in range(nt):
            if closure.closes(r, t):
                ax.add_patch(plt.Rectangle((t, r), 1, 1, facecolor=C_CLOSED,
                                           edgecolor="white", hatch="//"))
    # exams
    cell_of = {}
    for eid, (r, t) in assignment.items():
        cell_of.setdefault((r, t), []).append(eid)
    for (r, t), eids in cell_of.items():
        is_moved = any(e in moved for e in eids)
        face = C_MOVED if is_moved else C_MIN
        ax.add_patch(plt.Rectangle((t + 0.04, r + 0.04), 0.92, 0.92,
                                   facecolor=face, edgecolor="white"))
        ax.text(t + 0.5, r + 0.5, ",".join(f"E{e}" for e in eids),
                ha="center", va="center", fontsize=6.5, color=TEXT)
    for spine in ax.spines.values():
        spine.set_visible(False)


if __name__ == "__main__":
    main()
