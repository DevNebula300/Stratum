"""Run the Stratum coordination pass over the example repo + scenario.

    python demo.py            # print the terminal report
    python demo.py --json     # also write viz/stratum_run.json for the dashboard

No third-party dependencies -- standard library only.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from stratum.engine import StratumEngine
from stratum.report import render
from scenarios import scenario_auth

EXAMPLE_REPO = os.path.join(ROOT, "example_repo")


def load_base_repo(repo_dir: str):
    sources = {}
    for name in os.listdir(repo_dir):
        if name.endswith(".py"):
            with open(os.path.join(repo_dir, name)) as fh:
                sources[name] = fh.read()
    return sources


def load_decisions(repo_dir: str):
    path = os.path.join(repo_dir, ".stratum", "decisions.json")
    if not os.path.exists(path):
        return []
    with open(path) as fh:
        return json.load(fh).get("decisions", [])


def main():
    base = load_base_repo(EXAMPLE_REPO)
    decisions = load_decisions(EXAMPLE_REPO)

    engine = StratumEngine(base, decisions)
    result = engine.run(scenario_auth.proposals())

    print(render(result))

    if "--json" in sys.argv:
        out_dir = os.path.join(ROOT, "viz")
        os.makedirs(out_dir, exist_ok=True)
        data = asdict(result)
        out_path = os.path.join(out_dir, "stratum_run.json")
        with open(out_path, "w") as fh:
            json.dump(data, fh, indent=2)
        js_path = os.path.join(out_dir, "run-data.js")
        with open(js_path, "w") as fh:
            fh.write("window.STRATUM_RUN = ")
            json.dump(data, fh, indent=2)
            fh.write(";\n")
        print(f"\nwrote {out_path}\nwrote {js_path}")


if __name__ == "__main__":
    main()
