"""Stratum -- a passive coordination layer for fleets of coding agents.

Stratum sits between a fleet of (cross-vendor) coding agents and a shared
git repository. Agents never call it directly; it intercepts at the git
boundary, builds a semantic model of the codebase, and catches the
*emergent* conflicts that arise when independently-correct agent changes
interact -- the class of failure that ``git`` and CI silently merge.
"""

__version__ = "0.1.0"
