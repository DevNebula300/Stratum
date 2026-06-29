"""Cluster-scoped write leases -- Stratum's coordination primitive.

A naive lock is per-file; that is not enough. If agent A edits ``tokens.py``
and agent B edits ``roles.py``, a per-file lock sees no contention -- yet the
two files are in the same dependency cluster and changes to one invalidate the
reasoning context of the other. So a Stratum lease covers the entire *cluster*
a file belongs to (derived from the import graph).

When two agents -- especially from different vendors -- hold overlapping
cluster leases at the same time, Stratum opens a *coordination window*: their
writes are buffered and run through the semantic detectors before either is
allowed to land. This is the moment most emergent conflicts are caught.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Set

from .events import ChangeProposal
from .graph import CodeGraph, module_name


@dataclass
class Lease:
    cluster: frozenset
    holder_agent: str
    vendor: str
    acquired_at: float
    paths: Set[str] = field(default_factory=set)


@dataclass
class Contention:
    cluster: frozenset
    holders: List[dict]

    @property
    def cross_vendor(self) -> bool:
        return len({h["vendor"] for h in self.holders}) > 1


class LeaseManager:
    """Grants cluster leases and reports overlap between concurrently-held
    leases. The prototype keeps leases open for the whole run to model a
    realistic window in which several agents are mid-task simultaneously."""

    def __init__(self, graph: CodeGraph):
        self.graph = graph
        self.active: List[Lease] = []

    def acquire(self, proposal: ChangeProposal) -> List[Contention]:
        clusters: Set[frozenset] = set()
        for path in proposal.files:
            clusters.add(frozenset(self.graph.cluster_of(path)))
        contentions: List[Contention] = []
        for cluster in clusters:
            overlapping = [
                lease
                for lease in self.active
                if lease.cluster & cluster and lease.holder_agent != proposal.agent.id
            ]
            lease = Lease(
                cluster=cluster,
                holder_agent=proposal.agent.id,
                vendor=proposal.agent.vendor,
                acquired_at=proposal.timestamp,
                paths={
                    module_name(p)
                    for p in proposal.files
                    if module_name(p) in cluster
                },
            )
            if overlapping:
                holders = [
                    {"agent": l.holder_agent, "vendor": l.vendor, "paths": sorted(l.paths)}
                    for l in overlapping
                ]
                holders.append(
                    {"agent": lease.holder_agent, "vendor": lease.vendor, "paths": sorted(lease.paths)}
                )
                contentions.append(Contention(cluster=cluster, holders=holders))
            self.active.append(lease)
        return contentions
