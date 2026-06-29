"""Coupling-based risk scoring.

Not every emergent failure has happened yet -- some files are simply *primed*
for one. A file that many agents from many vendors keep rewriting in a short
window is a tinderbox even if today's merge happens to be clean. Stratum scores
this so the team gets a "watch" signal ahead of the first real incident.

    coupling = write_count * distinct_agents * (1 + 0.5 * (distinct_vendors - 1))

The vendor term is weighted because cross-vendor churn is empirically the
riskiest: differing agents make differing assumptions about the same code.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Set

from .events import ChangeProposal

WATCH_THRESHOLD = 6.0


@dataclass
class FileRisk:
    path: str
    writes: int = 0
    agents: Set[str] = field(default_factory=set)
    vendors: Set[str] = field(default_factory=set)

    @property
    def coupling_score(self) -> float:
        diversity = 1 + 0.5 * (len(self.vendors) - 1)
        return round(self.writes * len(self.agents) * diversity, 2)

    @property
    def watch(self) -> bool:
        return self.coupling_score >= WATCH_THRESHOLD


class RiskEngine:
    def __init__(self):
        self._files: Dict[str, FileRisk] = defaultdict(lambda: FileRisk(path=""))

    def observe(self, proposal: ChangeProposal):
        for path in proposal.files:
            fr = self._files[path]
            fr.path = path
            fr.writes += 1
            fr.agents.add(proposal.agent.id)
            fr.vendors.add(proposal.agent.vendor)

    def ranked(self) -> List[FileRisk]:
        return sorted(
            self._files.values(), key=lambda f: f.coupling_score, reverse=True
        )

    def watch_list(self) -> List[FileRisk]:
        return [f for f in self.ranked() if f.watch]
