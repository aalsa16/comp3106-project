# Exam Timetable Repair

COMP 3106 A, Introduction to Artificial Intelligence, Fall 2026

Anees Alsabaawi (101299794) and Victor Okenne (101302320)

## What this is

When an exam room gets closed after the timetable is already out, the
exams in that room have to be moved. Even if you only change a few exams,
you can end up hitting the same students more than once if those exams
share students. We wanted to check one thing:

If you let yourself change one or two extra exams beyond the smallest
number needed, does that lower the number of students who get hit twice,
and by how much?

We set this up as a constraint optimization problem and solve it with
Google OR-Tools CP-SAT. We compare a minimum change repair against
"student focused" repairs that are allowed 1 or 2 extra moves, and also
against a simple greedy baseline. A separate validator checks everything.

Two terms we use a lot:

- M = number of exams that moved
- R = number of students who had 2 or more of their exams moved

## Main results (160 scenarios)

- Extra moves almost never help. Out of the 114 scenarios we solved to
  proven optimality, allowing M+1 or M+2 moves lowered the repeat rate in
  only 2 of them (about 2%), and the best it ever did was save one
  student. So the minimum change repair is basically already the best for
  repeated disruption.
- Repairs cascade. A closure directly kicks out about 1.7 to 2.9 exams on
  average, but the minimum repair moves about 5 to 9 exams, because a big
  displaced exam only fits in a few spots and bumps whatever is there.
- The greedy baseline usually fails. It only found a valid repair in 8% of
  scenarios (it refuses to move any exam that was not displaced). When it
  did work, it matched the optimal answer.
- CP-SAT is fast but the 4 slot closure is harder. Median solve time was
  0.36 s (5 s limit). Almost all the timeouts were the 4 slot closures.

See results/summary.txt and results/figures/ for the full numbers.

## Folder layout

```
comp3106-project/
  README.md
  requirements.txt
  src/
    instance.py       data classes (Room, Exam, Closure, Instance)
    generator.py      makes the random instances and closures
    metrics.py        works out M, R and the extra numbers
    validator.py      separate checker, recomputes M and R
    solver_cpsat.py   the two CP-SAT solvers
    greedy.py         the greedy baseline
    enumeration.py    brute force, used by the tests
  tests/
    test_handbuilt.py     no closure, impossible closure, feasible cases
    test_validator.py     checks each rule is caught
    test_solver_vs_enum.py  solver answer == brute force answer (200 cases)
    tiny.py               helper for the tests
  scripts/
    demo.py           the demo we run live
    run_experiment.py runs the full benchmark and writes the CSV
    analyze.py        works out the numbers and makes the figures
  results/
    results.csv       one row per (scenario, method)
    summary.txt/.json the main numbers
    cell_table.csv    means per group
    figures/          the figures
```

## Setup

```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Python 3.10 or newer.

## Run the demo

```
# tight small case: 2 displaced exams turn into 7 moves, and greedy fails
python scripts/demo.py --size small --pattern weighted --seed 3 --duration 2

# easy large case: a clean room only repair, greedy matches the optimum
python scripts/demo.py --size large --pattern uniform --seed 2 --duration 4
```

It prints the published timetable, closes the room, runs every method
with a 5 second limit, checks each repair, and prints the repaired
timetable and the moves it made.

## Run the tests

```
python tests/test_validator.py
python tests/test_handbuilt.py
python tests/test_solver_vs_enum.py
# or, if you have pytest:
pytest -q
```

## Reproduce the experiment and figures

```
python scripts/run_experiment.py --seeds 20     # writes results/results.csv (about 8 min)
python scripts/analyze.py                        # writes the summary and figures
```

Everything is seeded, so running it again gives the same instances and
numbers.

## How the model works

Each exam e gets a boolean variable x[e, (r, t)] for every room r and slot
t it could use. We only make a variable when the room is big enough and
the cell is not closed, so bad cells are left out from the start. The hard
rules are: each exam in exactly one cell, at most one exam per cell, and at
most one exam per student per slot. A "moved" flag per exam and a "repeat"
flag per student (1 when 2 or more of that student's exams moved) give us M
and R.

- The minimum change solver minimises M first, then R. It does this in one
  solve by minimising M * (num_students + 1) + R, so M always wins.
- The student focused solver adds M <= M* + extra and minimises R first,
  then M.
- The greedy baseline keeps every non displaced exam where it is and puts
  the displaced exams back one at a time, closest time then smallest room.

The validator and the brute force enumerator do not share any code with
the solvers, so the tests really do double check the solver (the answers
match brute force on 200 tiny cases, and every timetable passes the
checker).
