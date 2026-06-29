"""The Stratum engine -- orchestrates the passive coordination pass.

In production this runs on every ``git push`` (via a pre-receive hook), seeing
the batch of in-flight agent changes. Here it takes a base repo + a batch of
agent change proposals and produces the full coordination verdict: lease
contention, the four conflict classes, and forward-looking risk.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Dict, List

from . import detectors
from .events import ChangeProposal
from .graph import CodeGraph
from .leases import LeaseManager
from .risk import RiskEngine


@dataclass
class RunResult:
    clusters: List[List[str]]
    proposals: List[dict]
    contentions: List[dict]
    conflicts: List[dict]
    risk: List[dict]
    summary: dict = field(default_factory=dict)


class StratumEngine:
    def __init__(self, base_sources: Dict[str, str], decisions: List[dict] | None = None):
        self.base = base_sources
        self.decisions = decisions or []
        self.graph = CodeGraph.build(base_sources)

    def run(self, proposals: List[ChangeProposal]) -> RunResult:
        proposals = sorted(proposals, key=lambda p: p.timestamp)

        leases = LeaseManager(self.graph)
        risk = RiskEngine()
        contentions: List[dict] = []
        for p in proposals:
            for c in leases.acquire(p):
                contentions.append(
                    {
                        "cluster": sorted(c.cluster),
                        "cross_vendor": c.cross_vendor,
                        "holders": c.holders,
                    }
                )
            risk.observe(p)

        conflicts: List[detectors.Conflict] = []
        conflicts += detectors.detect_syntactic(self.base, proposals)
        conflicts += detectors.detect_semantic(self.base, proposals)
        conflicts += detectors.detect_dependency(self.base, proposals)
        conflicts += detectors.detect_drift(self.base, proposals, self.decisions)

        severity_rank = {"block": 0, "review": 1, "warn": 2}
        conflicts.sort(key=lambda c: severity_rank.get(c.severity, 9))

        blocking = [c for c in conflicts if c.severity == "block"]
        result = RunResult(
            clusters=[sorted(c) for c in self.graph.clusters],
            proposals=[
                {
                    "agent": p.agent.id,
                    "vendor": p.agent.vendor,
                    "engineer": p.agent.engineer,
                    "task": p.task,
                    "intent": p.intent,
                    "timestamp": p.timestamp,
                    "files": sorted(p.touched_paths),
                }
                for p in proposals
            ],
            contentions=contentions,
            conflicts=[asdict(c) for c in conflicts],
            risk=[
                {
                    "path": f.path,
                    "coupling_score": f.coupling_score,
                    "writes": f.writes,
                    "agents": sorted(f.agents),
                    "vendors": sorted(f.vendors),
                    "watch": f.watch,
                }
                for f in risk.ranked()
            ],
            summary={
                "proposals": len(proposals),
                "vendors": sorted({p.agent.vendor for p in proposals}),
                "conflicts": len(conflicts),
                "blocking": len(blocking),
                "verdict": "BLOCK" if blocking else ("REVIEW" if conflicts else "CLEAR"),
                "blocking_invisible_to_git": sum(
                    1 for c in blocking if not c.git_visible
                ),
            },
        )
        return result
