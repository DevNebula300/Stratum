"""The conflict detectors, ordered by how invisible each class is to git.

  1. SYNTACTIC      -- two agents edit overlapping lines. git already catches
                       this; Stratum just adds which-agent-wrote-which context.
  2. SEMANTIC       -- the emergent case. git merges cleanly (often disjoint
                       files!) but the combined meaning is broken. This is the
                       failure class Stratum exists for.
  3. DEPENDENCY     -- two branches pin the same package to incompatible
                       versions; clean per-file, broken at install/runtime.
  4. DRIFT          -- a change contradicts a recorded architectural decision.
                       No single commit "breaks" anything; the system erodes.
"""

from __future__ import annotations

import ast
import difflib
from dataclasses import dataclass, field
from typing import Dict, List, Set

from .events import ChangeProposal
from .graph import CodeGraph, module_name


@dataclass
class Conflict:
    kind: str
    severity: str
    title: str
    detail: str
    agents: List[str]
    files: List[str]
    git_visible: bool
    resolution: str
    evidence: dict = field(default_factory=dict)


def apply_proposals(base: Dict[str, str], proposals: List[ChangeProposal]) -> Dict[str, str]:
    """Last-write-wins merge of proposal file contents onto the base repo."""
    merged = dict(base)
    for proposal in proposals:
        for path, content in proposal.files.items():
            merged[path] = content
    return merged


def _changed_ranges(base_src: str, new_src: str):
    base_lines = base_src.splitlines()
    new_lines = new_src.splitlines()
    sm = difflib.SequenceMatcher(None, base_lines, new_lines)
    ranges = []
    for tag, i1, i2, _, _ in sm.get_opcodes():
        if tag != "equal":
            ranges.append((i1, max(i2, i1 + 1)))
    return ranges


def _overlap(a, b) -> bool:
    return a[0] < b[1] and b[0] < a[1]


def detect_syntactic(base: Dict[str, str], proposals: List[ChangeProposal]) -> List[Conflict]:
    conflicts: List[Conflict] = []
    by_path: Dict[str, List[ChangeProposal]] = {}
    for p in proposals:
        for path in p.files:
            if path in base and path.endswith(".py"):
                by_path.setdefault(path, []).append(p)

    for path, props in by_path.items():
        if len(props) < 2:
            continue
        ranges = {p.agent.id: _changed_ranges(base[path], p.files[path]) for p in props}
        clashing: Set[str] = set()
        ids = [p.agent.id for p in props]
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                if any(_overlap(a, b) for a in ranges[ids[i]] for b in ranges[ids[j]]):
                    clashing.add(ids[i])
                    clashing.add(ids[j])
        if clashing:
            involved = [p for p in props if p.agent.id in clashing]
            conflicts.append(
                Conflict(
                    kind="syntactic",
                    severity="review",
                    title=f"Overlapping edits to {path}",
                    detail=(
                        f"{len(involved)} agents edited overlapping line ranges of "
                        f"{path}. git will raise a 3-way merge conflict."
                    ),
                    agents=[p.agent.id for p in involved],
                    files=[path],
                    git_visible=True,
                    resolution=(
                        "Standard 3-way merge. Stratum annotates each side with "
                        "the agent + task that authored it so the human resolver "
                        "has intent, not just text."
                    ),
                    evidence={"ranges": {k: ranges[k] for k in clashing}},
                )
            )
    return conflicts


def _violation_key(v: dict):
    return (v["producer"], v["consumer"], v["param"], tuple(v["missing_keys"]))


def detect_semantic(base: Dict[str, str], proposals: List[ChangeProposal]) -> List[Conflict]:
    base_graph = CodeGraph.build(base)
    base_keys = {_violation_key(v) for v in base_graph.contract_violations()}

    merged = apply_proposals(base, proposals)
    merged_graph = CodeGraph.build(merged)

    editor_of: Dict[str, ChangeProposal] = {}
    for p in proposals:
        for path in p.files:
            editor_of[module_name(path)] = p

    conflicts: List[Conflict] = []
    for v in merged_graph.contract_violations():
        if _violation_key(v) in base_keys:
            continue
        producer_edit = editor_of.get(v["producer_module"])
        consumer_edit = editor_of.get(v["consumer_module"])
        agents = sorted(
            {e.agent.id for e in (producer_edit, consumer_edit) if e is not None}
        )
        files = sorted(
            {f"{v['producer_module']}.py", f"{v['consumer_module']}.py"}
        )
        git_clean = v["producer_module"] != v["consumer_module"]
        keys = ", ".join(v["missing_keys"])
        detail = (
            f"{v['producer']}() in {v['producer_module']}.py no longer produces "
            f"key(s) [{keys}], but {v['consumer']}() in {v['consumer_module']}.py "
            f"still reads them off the payload. Each change is internally "
            f"consistent; the combination silently breaks authorization."
        )
        conflicts.append(
            Conflict(
                kind="semantic",
                severity="block",
                title=f"Emergent contract break on payload key(s) [{keys}]",
                detail=detail,
                agents=agents,
                files=files,
                git_visible=False,
                resolution=(
                    "Open a coordination window: surface a reconciliation patch "
                    "that keeps BOTH intents (scoped tokens AND the audit read) by "
                    "deriving the missing field, or by updating the consumer to the "
                    "new shape. Human approves before either side lands. Neither "
                    "agent is wrong -- the goal is synthesis, not a winner."
                ),
                evidence=v,
            )
        )
    return conflicts


def _parse_requirements(text: str) -> Dict[str, str]:
    pins = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "==" not in line:
            continue
        pkg, ver = line.split("==", 1)
        pins[pkg.strip()] = ver.strip()
    return pins


def detect_dependency(base: Dict[str, str], proposals: List[ChangeProposal]) -> List[Conflict]:
    proposed: Dict[str, Dict[str, Set[str]]] = {}
    files_for: Dict[str, Set[str]] = {}
    for p in proposals:
        if not p.manifest:
            continue
        for path, text in p.manifest.items():
            for pkg, ver in _parse_requirements(text).items():
                proposed.setdefault(pkg, {}).setdefault(ver, set()).add(p.agent.id)
                files_for.setdefault(pkg, set()).add(path)

    conflicts: List[Conflict] = []
    for pkg, versions in proposed.items():
        if len(versions) > 1:
            spread = {ver: sorted(agents) for ver, agents in versions.items()}
            all_agents = sorted({a for agents in versions.values() for a in agents})
            conflicts.append(
                Conflict(
                    kind="dependency",
                    severity="block",
                    title=f"Version collision on '{pkg}'",
                    detail=(
                        f"Agents pinned '{pkg}' to incompatible versions "
                        f"{sorted(versions)}. Each manifest edit is clean in "
                        f"isolation; the merge yields a broken/ambiguous install."
                    ),
                    agents=all_agents,
                    files=sorted(files_for[pkg]),
                    git_visible=False,
                    resolution=(
                        "Run a compatibility matrix across the dependency tree and "
                        "propose the minimal version satisfying all constraints. If "
                        "none exists, block the merge with a per-module impact report."
                    ),
                    evidence={"package": pkg, "versions": spread},
                )
            )
    return conflicts


def _classes_with_get_set(src: str) -> List[str]:
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return []
    found = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            methods = {n.name for n in node.body if isinstance(n, ast.FunctionDef)}
            if {"get", "set"} <= methods:
                found.append(node.name)
    return found


def detect_drift(
    base: Dict[str, str], proposals: List[ChangeProposal], decisions: List[dict]
) -> List[Conflict]:
    conflicts: List[Conflict] = []
    single_cache = next((d for d in decisions if d.get("rule") == "single_cache"), None)
    if not single_cache:
        return conflicts
    canonical = single_cache.get("applies_to_module", "cache")

    for p in proposals:
        for path, content in p.files.items():
            mod = module_name(path)
            if mod == canonical or path in base:
                continue
            classes = _classes_with_get_set(content)
            if classes:
                conflicts.append(
                    Conflict(
                        kind="drift",
                        severity="warn",
                        title=f"Violates {single_cache['id']}: second cache abstraction",
                        detail=(
                            f"{path} introduces a new cache-like class "
                            f"{classes} while decision {single_cache['id']} "
                            f"('{single_cache['title']}') mandates a single cache "
                            f"via {canonical}.get_cache(). No diff breaks today; "
                            f"this is split-brain consistency waiting to happen."
                        ),
                        agents=[p.agent.id],
                        files=[path],
                        git_visible=False,
                        resolution=(
                            f"Surface decision {single_cache['id']} (made by "
                            f"{single_cache.get('decided_by')}) to the agent/engineer "
                            f"and route the new cache through {canonical}.get_cache()."
                        ),
                        evidence={
                            "decision": single_cache["id"],
                            "classes": classes,
                        },
                    )
                )
    return conflicts
