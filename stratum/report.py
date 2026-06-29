"""Human-readable rendering of a RunResult for the terminal."""

from __future__ import annotations

from .engine import RunResult

_SEV = {"block": "BLOCK ", "review": "REVIEW", "warn": "WARN  "}
_KIND = {
    "syntactic": "SYNTACTIC ",
    "semantic": "SEMANTIC  ",
    "dependency": "DEPENDENCY",
    "drift": "DRIFT     ",
}


def _rule(char="-", n=74):
    return char * n


def render(result: RunResult) -> str:
    s = result.summary
    out = []
    out.append(_rule("="))
    out.append("  STRATUM coordination pass")
    out.append(_rule("="))
    out.append(
        f"  {s['proposals']} agent change-proposals across vendors: "
        f"{', '.join(s['vendors'])}"
    )
    out.append(f"  clusters: {', '.join('{' + ', '.join(c) + '}' for c in result.clusters)}")
    out.append("")

    out.append(f"  VERDICT: {s['verdict']}    "
               f"({s['blocking']} blocking / {s['conflicts']} total)")
    inv = s.get("blocking_invisible_to_git", 0)
    if inv:
        out.append(
            f"  {inv} of {s['blocking']} blocking conflict(s) are INVISIBLE to git "
            f"-- it would merge them cleanly."
        )
    out.append("")

    if result.contentions:
        out.append(_rule())
        out.append("  COORDINATION WINDOWS (overlapping cluster leases)")
        out.append(_rule())
        for c in result.contentions:
            tag = "cross-vendor" if c["cross_vendor"] else "same-vendor"
            who = ", ".join(f"{h['agent']}({h['vendor']})" for h in c["holders"])
            out.append(f"  cluster {{{', '.join(c['cluster'])}}}  [{tag}]")
            out.append(f"    holders: {who}")
        out.append("")

    out.append(_rule())
    out.append("  CONFLICTS")
    out.append(_rule())
    if not result.conflicts:
        out.append("  none")
    for i, c in enumerate(result.conflicts, 1):
        gv = "git-visible" if c["git_visible"] else "INVISIBLE to git"
        out.append(
            f"  [{i}] {_SEV[c['severity']]} {_KIND[c['kind']]}  ({gv})"
        )
        out.append(f"      {c['title']}")
        out.append(f"      agents: {', '.join(c['agents'])}")
        out.append(f"      files : {', '.join(c['files'])}")
        for line in _wrap(c["detail"], 64):
            out.append(f"      {line}")
        out.append(f"      -> fix: " + _wrap(c["resolution"], 60)[0])
        for line in _wrap(c["resolution"], 60)[1:]:
            out.append(f"              {line}")
        out.append("")

    out.append(_rule())
    out.append("  RISK / COUPLING (forward-looking)")
    out.append(_rule())
    for f in result.risk:
        flag = "  <-- WATCH" if f["watch"] else ""
        out.append(
            f"  {f['path']:<28} score={f['coupling_score']:<6} "
            f"writes={f['writes']} vendors={len(f['vendors'])}{flag}"
        )
    out.append(_rule("="))
    return "\n".join(out)


def _wrap(text: str, width: int):
    words = text.split()
    lines, cur = [], ""
    for w in words:
        if len(cur) + len(w) + 1 > width:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        lines.append(cur)
    return lines or [""]
