"""End-to-end checks on the Stratum engine + scenario.

Runs with pytest *or* directly: ``python3 tests/test_engine.py``.
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from stratum.engine import StratumEngine
from stratum.graph import CodeGraph
from scenarios import scenario_auth
import demo


def _run():
    base = demo.load_base_repo(demo.EXAMPLE_REPO)
    decisions = demo.load_decisions(demo.EXAMPLE_REPO)
    return StratumEngine(base, decisions).run(scenario_auth.proposals())


def test_base_repo_has_no_contract_violations():
    base = demo.load_base_repo(demo.EXAMPLE_REPO)
    graph = CodeGraph.build(base)
    assert graph.contract_violations() == [], "base repo should be internally consistent"


def test_single_cluster_for_auth():
    base = demo.load_base_repo(demo.EXAMPLE_REPO)
    graph = CodeGraph.build(base)
    cluster = graph.cluster_of("auth.py")
    assert {"auth", "roles", "tokens", "cache"} <= cluster


def test_emergent_semantic_conflict_is_detected():
    result = _run()
    sem = [c for c in result.conflicts if c["kind"] == "semantic"]
    assert len(sem) == 1
    c = sem[0]
    assert "role" in c["evidence"]["missing_keys"]
    assert c["git_visible"] is False
    assert set(c["agents"]) == {"claude-code/eng-3", "cursor/eng-7"}


def test_dependency_collision_is_detected():
    result = _run()
    dep = [c for c in result.conflicts if c["kind"] == "dependency"]
    assert len(dep) == 1
    assert dep[0]["evidence"]["package"] == "firebase-admin"
    assert set(dep[0]["agents"]) == {"copilot/eng-2", "devin/eng-5"}


def test_syntactic_conflict_is_detected_and_git_visible():
    result = _run()
    syn = [c for c in result.conflicts if c["kind"] == "syntactic"]
    assert len(syn) == 1
    assert syn[0]["git_visible"] is True
    assert syn[0]["files"] == ["roles.py"]


def test_architectural_drift_is_detected():
    result = _run()
    drift = [c for c in result.conflicts if c["kind"] == "drift"]
    assert len(drift) == 1
    assert drift[0]["evidence"]["decision"] == "STR-001"


def test_roles_is_flagged_as_high_coupling_watch():
    result = _run()
    roles = next(f for f in result.risk if f["path"] == "roles.py")
    assert roles["watch"] is True
    assert roles["vendors"] == ["claude-code", "copilot", "cursor"]


def test_verdict_is_block():
    result = _run()
    assert result.summary["verdict"] == "BLOCK"
    assert result.summary["blocking_invisible_to_git"] == 2


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    passed = 0
    for fn in fns:
        try:
            fn()
            print(f"  PASS  {fn.__name__}")
            passed += 1
        except AssertionError as e:
            print(f"  FAIL  {fn.__name__}: {e}")
    print(f"\n{passed}/{len(fns)} tests passed")
    sys.exit(0 if passed == len(fns) else 1)
