"""Semantic model of the codebase, built from real ASTs.

The job of this module is to recover the *implicit contracts* that bind a
codebase together but live nowhere in the type system:

  - the import/call graph (which files affect which) -> used to derive the
    "clusters" that a write-lease must cover; and
  - the payload contract: which functions *produce* a dict-shaped object with
    certain keys, and which functions *consume* keys off an object that was
    produced upstream.

The second one is the crux. When agent A changes what a producer emits and
agent B (independently, in a different file) adds a consumer of a key that no
longer exists, git merges both cleanly -- the break is emergent. Stratum
reconstructs the producer->consumer key contract across the cluster and flags
the mismatch.

This is a deliberately tractable slice of interprocedural analysis (single-hop
bindings, simple-name resolution within a cluster). DESIGN.md is explicit
about where it stops and how it generalises -- the point is that the mechanism
is a real static analysis, not a heuristic.
"""

from __future__ import annotations

import ast
import os
from dataclasses import dataclass, field
from typing import Dict, List, Set, Tuple


def module_name(path: str) -> str:
    return os.path.splitext(os.path.basename(path))[0]


def _const_str(node) -> str | None:
    """Return the string value if ``node`` is a string-constant slice key."""
    target = node
    if isinstance(node, ast.Index):
        target = node.value
    if isinstance(target, ast.Constant) and isinstance(target.value, str):
        return target.value
    return None


@dataclass
class FunctionInfo:
    name: str
    module: str
    params: List[str] = field(default_factory=list)
    produced_keys: Set[str] = field(default_factory=set)
    param_reads: Dict[str, Set[str]] = field(default_factory=dict)
    node: ast.AST = None


class _FunctionAnalyzer(ast.NodeVisitor):
    """Extract produced keys (returned dict literals) and consumed keys
    (subscript reads on the function's own parameters)."""

    def __init__(self, params: List[str]):
        self.params = set(params)
        self.produced: Set[str] = set()
        self.param_reads: Dict[str, Set[str]] = {p: set() for p in params}

    def visit_Return(self, node: ast.Return):
        if isinstance(node.value, ast.Dict):
            for key in node.value.keys:
                if isinstance(key, ast.Constant) and isinstance(key.value, str):
                    self.produced.add(key.value)
        self.generic_visit(node)

    def visit_Subscript(self, node: ast.Subscript):
        if isinstance(node.value, ast.Name) and node.value.id in self.params:
            key = _const_str(node.slice)
            if key is not None:
                self.param_reads[node.value.id].add(key)
        self.generic_visit(node)


@dataclass
class CodeGraph:
    """A snapshot of the repo's semantic structure."""

    sources: Dict[str, str]
    functions: Dict[str, FunctionInfo] = field(default_factory=dict)
    imports: Dict[str, Set[str]] = field(default_factory=dict)
    bindings: List[Tuple[str, str, str]] = field(default_factory=list)
    clusters: List[Set[str]] = field(default_factory=list)

    @classmethod
    def build(cls, sources: Dict[str, str]) -> "CodeGraph":
        graph = cls(sources=dict(sources))
        trees: Dict[str, ast.AST] = {}
        for path, src in sources.items():
            if not path.endswith(".py"):
                continue
            try:
                trees[path] = ast.parse(src)
            except SyntaxError:
                continue

        internal_modules = {module_name(p) for p in trees}

        for path, tree in trees.items():
            mod = module_name(path)
            graph.imports.setdefault(mod, set())
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module:
                    base = node.module.split(".")[0]
                    if base in internal_modules:
                        graph.imports[mod].add(base)
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        base = alias.name.split(".")[0]
                        if base in internal_modules:
                            graph.imports[mod].add(base)
            for node in tree.body:
                if isinstance(node, ast.FunctionDef):
                    graph._add_function(node, mod)

        for path, tree in trees.items():
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef):
                    graph._collect_bindings(node)

        graph.clusters = graph._compute_clusters()
        return graph

    def _add_function(self, node: ast.FunctionDef, mod: str):
        params = [a.arg for a in node.args.args]
        analyzer = _FunctionAnalyzer(params)
        analyzer.visit(node)
        self.functions[node.name] = FunctionInfo(
            name=node.name,
            module=mod,
            params=params,
            produced_keys=analyzer.produced,
            param_reads=analyzer.param_reads,
            node=node,
        )

    def _collect_bindings(self, func: ast.FunctionDef):
        """Find ``var = producer(...)`` then ``consumer(var, ...)`` chains."""
        bound: Dict[str, str] = {}
        for stmt in ast.walk(func):
            if isinstance(stmt, ast.Assign) and isinstance(stmt.value, ast.Call):
                callee = stmt.value.func
                if (
                    isinstance(callee, ast.Name)
                    and callee.id in self.functions
                    and len(stmt.targets) == 1
                    and isinstance(stmt.targets[0], ast.Name)
                ):
                    bound[stmt.targets[0].id] = callee.id
            if isinstance(stmt, ast.Call) and isinstance(stmt.func, ast.Name):
                consumer = stmt.func.id
                if consumer not in self.functions:
                    continue
                consumer_info = self.functions[consumer]
                for idx, arg in enumerate(stmt.args):
                    if isinstance(arg, ast.Name) and arg.id in bound:
                        producer = bound[arg.id]
                        if idx < len(consumer_info.params):
                            param = consumer_info.params[idx]
                            edge = (producer, consumer, param)
                            if edge not in self.bindings:
                                self.bindings.append(edge)

    def _compute_clusters(self) -> List[Set[str]]:
        """Connected components over the (undirected) import graph."""
        nodes = set(self.imports)
        for deps in self.imports.values():
            nodes |= deps
        adj: Dict[str, Set[str]] = {n: set() for n in nodes}
        for mod, deps in self.imports.items():
            for dep in deps:
                adj[mod].add(dep)
                adj[dep].add(mod)
        seen: Set[str] = set()
        clusters: List[Set[str]] = []
        for node in nodes:
            if node in seen:
                continue
            stack, comp = [node], set()
            while stack:
                cur = stack.pop()
                if cur in seen:
                    continue
                seen.add(cur)
                comp.add(cur)
                stack.extend(adj[cur] - seen)
            clusters.append(comp)
        return clusters

    def cluster_of(self, path: str) -> Set[str]:
        mod = module_name(path)
        for cluster in self.clusters:
            if mod in cluster:
                return cluster
        return {mod}

    def contract_violations(self) -> List[dict]:
        """For each producer->consumer binding, the keys the consumer reads
        that the producer no longer emits."""
        violations = []
        for producer, consumer, param in self.bindings:
            p = self.functions.get(producer)
            c = self.functions.get(consumer)
            if not p or not c:
                continue
            required = c.param_reads.get(param, set())
            missing = required - p.produced_keys
            if missing:
                violations.append(
                    {
                        "producer": producer,
                        "producer_module": p.module,
                        "consumer": consumer,
                        "consumer_module": c.module,
                        "param": param,
                        "missing_keys": sorted(missing),
                        "produced_keys": sorted(p.produced_keys),
                    }
                )
        return violations
