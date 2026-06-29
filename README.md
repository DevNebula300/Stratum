# Stratum (prototype)

A passive **coordination layer** for fleets of cross-vendor coding agents. It
sits at the git boundary, builds a semantic model of the codebase, and catches
the **emergent conflicts** that `git` and CI merge silently — the ones that
appear when several agents each make a locally-correct change that is
collectively broken.


## Run it

No third-party dependencies — Python 3.9+ standard library only.

```bash
cd stratum
python3 demo.py            # prints the coordination report
python3 demo.py --json     # also writes viz/run-data.js for the dashboard
python3 tests/test_engine.py   # 8/8 tests
```

Then open `viz/dashboard.html` in a browser (works directly via `file://`).

## What the demo shows

It replays a realistic batch of **7 concurrent change-proposals from 4 vendors**
(Claude Code, Cursor, Copilot, Devin) against the example repo in
`example_repo/` (a small auth subsystem). Every change is individually
reasonable. Stratum returns a **BLOCK** verdict and surfaces all four conflict
classes:

| # | Class | Visible to git? | What happened |
|---|---|---|---|
| 1 | **Semantic (emergent)** | ❌ no | `decode_token` drops `role`; a new audit reader still reads `role`. Different files → git merges clean → auth silently breaks. |
| 2 | **Dependency** | ❌ no | Two agents pin `firebase-admin` to incompatible versions. |
| 3 | **Syntactic** | ✅ yes | Three agents edit overlapping lines of `roles.py`. |
| 4 | **Drift** | ❌ no | A second cache violates decision `STR-001`. |

Plus a forward-looking **coupling/risk** score that flags `roles.py` as a
**WATCH** file before any incident.

## Layout

```
stratum/
├── DESIGN.md              research + product write-up (start here)
├── demo.py               entrypoint: runs the coordination pass
├── example_repo/         the "enterprise" codebase being edited
│   ├── tokens.py roles.py auth.py cache.py
│   ├── requirements.txt
│   └── .stratum/decisions.json   architectural decision records
├── scenarios/
│   └── scenario_auth.py  the concurrent cross-vendor batch
├── stratum/              the engine
│   ├── graph.py          AST dependency + producer→consumer contract graph
│   ├── leases.py         cluster-scoped write leases
│   ├── detectors.py      syntactic / semantic / dependency / drift
│   ├── risk.py           coupling-based risk scoring
│   ├── engine.py         orchestrator + verdict
│   └── report.py         terminal rendering
├── tests/test_engine.py
└── viz/dashboard.html    no-build-step dashboard
```

## Design choices worth calling out

- **Detection is deterministic, not LLM-based.** Whether a conflict exists should
  be precise and explainable. The LLM's place is the *resolution* step.
- **Leases are cluster-scoped, not per-file** — because changing one file
  invalidates the reasoning context of everything in its dependency cluster.
- **Stratum is infra, not a tool** — it intercepts at `git push` (pre-receive
  hook); agents and engineers never call it directly.

See DESIGN.md for the honest list of what's real vs. simplified and how each
piece generalizes.
