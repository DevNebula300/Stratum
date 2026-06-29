"""The agent-activity event model.

Stratum observes a fleet of agents as a stream of *change proposals*. Each
proposal is what a single agent wants to commit: the full new content of one
or more files, plus metadata about the agent and its task. Modelling the
*intent* (task + vendor) alongside the diff is what lets Stratum reason about
coordination, not just text.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Optional


@dataclass(frozen=True)
class Agent:
    """A coding agent in the fleet. ``vendor`` matters: cross-vendor pairs are
    the highest-risk combination because their reasoning styles and code
    assumptions differ the most."""

    id: str
    vendor: str
    engineer: str


@dataclass
class ChangeProposal:
    """One agent's proposed change to the repo, as a set of full file contents.

    ``files`` maps repo-relative path -> new file content. ``manifest`` maps
    path -> new content for dependency manifests (requirements.txt). Keeping
    them separate lets the dependency detector run without re-parsing code.
    """

    agent: Agent
    task: str
    intent: str
    timestamp: float
    files: Dict[str, str] = field(default_factory=dict)
    manifest: Optional[Dict[str, str]] = None

    @property
    def touched_paths(self):
        paths = set(self.files)
        if self.manifest:
            paths |= set(self.manifest)
        return paths
