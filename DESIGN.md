# Stratum — Design Notes

A passive coordination layer that sits between a fleet of (cross-vendor) coding
agents and a shared git repository, and eliminates the *emergent* class of
failure that arises when independently-correct agent changes interact.

This document is in two halves, matching the role: **(1) Research** — how fleets
of agents damage a codebase over time, and **(2) Product** — how Stratum's
infrastructure layer prevents it. The prototype in this repo implements the core
of (2) and is runnable: `python3 demo.py`.

---

## Part 1 — Research: why agent fleets create emergent damage

### The root cause: shared mutable state, no shared context

Every coding agent — Claude Code, Cursor, Copilot, Devin — operates on a
**local, snapshot-based mental model** of the repo. It reads the code at a point
in time, reasons, and writes back. Crucially, it has **no awareness of the other
agents editing the same repo concurrently**, and no memory of *why* the codebase
is shaped the way it is.

A solo senior engineer holds three things in their head that a fleet of stateless
agents collectively does not:

1. **Who else is touching what right now** (concurrency awareness).
2. **The implicit contracts between modules** that the type system doesn't encode.
3. **The architectural decisions** that explain the current shape of the system.

Stratum's thesis: *the damage is not in any single agent's output — it's in the
gaps between agents.* No agent is doing anything wrong. The failures live in the
interaction.

### Three failure classes, ordered by how invisible they are

| Class | Caught by git? | Caught by CI? | Example |
|---|---|---|---|
| **Syntactic** | ✅ yes (merge conflict) | n/a | Two agents edit the same lines |
| **Semantic (emergent)** | ❌ **no** — merges cleanly | ❌ usually no | One agent changes a payload's shape; another adds a reader of the old field |
| **Architectural drift** | ❌ no | ❌ no | A second cache appears; eventual consistency creeps in over weeks |

**Syntactic** is the least dangerous because it's *loud*. Git stops the merge, a
human resolves it.

**Semantic / emergent** is the dangerous middle. Two agents edit *different*
lines — often *different files* — both changes are individually valid, git merges
cleanly, and the *combined meaning* is broken. Nothing fails until runtime, and
only then if a test happens to exercise the exact interaction.

> The canonical example (and the one this prototype demonstrates end-to-end):
> Agent A migrates the auth system from a flat `role` to scoped RBAC, so
> `decode_token()` now emits `scopes` instead of `role`. Agent B, independently,
> adds an admin-action audit trail that reads `payload["role"]`. **Each change is
> internally consistent. Together, the audit reads a key that no longer exists,
> and admin attribution silently breaks.** Git merges it without a murmur — the
> two agents touched different files.

**Architectural drift** is the slowest and most expensive. No single commit
breaks anything. But over weeks, agents independently make locally-reasonable
micro-decisions — a second cache here, a bypassed abstraction there — and the
system's *shape* degrades into incoherence. There is no diff to point at. This is
the institutional-memory failure: a fleet of stateless agents cannot remember a
decision none of them was present for.

### Why *cross-vendor* makes it worse

Different vendors' agents have different reasoning styles, context strategies, and
baked-in code assumptions. A Claude Code agent reasons in long chains about
intent; a Copilot completion is comparatively stateless and local. They don't
just *write* differently — they *assume* the codebase differently. The prototype
weights cross-vendor churn higher in its risk score for exactly this reason.

---

## Part 2 — Product: how Stratum prevents it

### Positioning: infrastructure, not a tool

The hard product constraint from the brief is that Stratum is **passive
infrastructure** — it works without anyone interacting with it. So it must
intercept where agents already act: **the git boundary.** In production Stratum
installs as a `pre-receive` hook on the remote (and a `post-checkout` hook
locally). Agents keep doing `git push` / `git pull`; those operations
transparently route through Stratum's coordination pass. Nothing changes about
how engineers or agents work — which is what makes it infra rather than a linter
or a CI rule someone has to adopt.

The engine in this repo (`StratumEngine.run`) is exactly what that hook would
call: given the base repo + the batch of in-flight change proposals, produce a
coordination verdict.

### The four mechanisms (all implemented here)

```
                ┌─────────────────────────────────────────────┐
   agent push → │  1. Lease manager   → coordination windows   │
                │  2. Semantic graph  → emergent contract break │ → verdict
                │  3. Dependency scan → version collisions      │   BLOCK /
                │  4. Drift check     → architectural decisions │   REVIEW /
                │  +  Risk engine     → forward-looking watch   │   CLEAR
                └─────────────────────────────────────────────┘
```

**1. Cluster-scoped write leases** (`stratum/leases.py`)
A per-file lock is insufficient: editing `tokens.py` invalidates the reasoning
context for `roles.py` even though they're different files. So a lease covers the
whole **dependency cluster** a file belongs to (connected component of the import
graph). When agents — especially cross-vendor — hold overlapping cluster leases
concurrently, Stratum opens a **coordination window**: writes are buffered and
run through the detectors before either lands.

**2. Emergent semantic detection** (`stratum/graph.py`, `detect_semantic`)
This is the centerpiece and the part that is a *real static analysis*, not an LLM
guess. Stratum reconstructs the implicit **producer→consumer key contract** from
the AST:
- a *producer* is a function returning a dict literal with string keys
  (`decode_token` → `{user_id, scopes, exp}`);
- a *consumer* reads keys off a parameter that was bound to a producer's output
  (`audit_admin_action(payload)` reads `payload["role"]`);
- bindings are recovered from single-hop call chains (`payload = decode_token(t)`
  … `audit_admin_action(payload)`).

It computes the contract on the *base* repo (consistent), then on the *merged*
repo, and flags any consumer reading a key the producer no longer emits — that
the merge introduced. This catches the auth example with **zero false positives
on the base** (asserted in tests).

**3. Dependency collision** (`detect_dependency`)
Parses manifests across all in-flight proposals; flags any package pinned to
multiple versions. Each manifest edit is clean in isolation; the merge is broken.

**4. Architectural drift** (`detect_drift`)
Reads decision records from `.stratum/decisions.json` (the codebase's
institutional memory). Decision `STR-001` mandates a single cache; when an agent
adds a second `get`/`set` cache class, Stratum surfaces the *original decision and
who made it* — the memory the fleet lacks.

**Risk / coupling engine** (`stratum/risk.py`)
Forward-looking. `coupling = writes × distinct_agents × (1 + 0.5·(vendors−1))`.
A file many vendors keep rewriting is primed for an incident even if today's merge
is clean — it gets a **WATCH** flag before the first failure.

### Resolution strategy, by class (least-invasive first)

- **Syntactic** → standard 3-way merge, but annotated with which agent + task
  authored each side, so the human resolves *intent*, not just text.
- **Semantic** → a **reconciliation patch** that preserves *both* intents (keep
  scoped tokens *and* satisfy the audit read by deriving the field), human-approved.
  Neither agent is wrong; the goal is synthesis, not picking a winner.
- **Dependency** → compatibility-matrix solve for the minimal satisfying version;
  if none exists, block with a per-module impact report.
- **Drift** → surface the contradicted decision + author; route the change through
  the canonical abstraction.

---

## What's real vs. simplified (honest scoping)

I optimized for a *real mechanism* over breadth. What's genuinely implemented:

- Real AST parsing, import-graph clustering, and interprocedural producer→consumer
  contract recovery (Python `ast`, stdlib only).
- Four working detectors + lease coordination + risk scoring, with a full test
  suite (`8/8 passing`) and a clean dashboard.

Deliberate simplifications (and how they'd generalize):

- **Single-hop bindings & simple-name resolution.** Real impl: full scope-aware,
  fully-qualified resolution and multi-hop dataflow (the structure in `graph.py`
  extends to it directly).
- **Python-only AST.** Production targets polyglot repos via tree-sitter grammars
  + an LSP/semantic-index per language; the contract model is language-agnostic.
- **Dict-literal producers.** Real impl covers dataclasses, TypedDicts, ORM
  models, protobufs — anywhere a cross-module shape contract lives.
- **The LLM's place.** I intentionally kept the *detection* deterministic. An LLM
  is the right tool for the *resolution* step (generating the reconciliation
  patch) and for summarizing architectural intent — not for deciding whether a
  conflict exists, which should be precise and explainable.

---

## The one-line thesis

Stratum is a coordination layer, not a linter, because **the problem isn't
individual agent behavior — it's the emergent interaction between agents editing
a shared mutable surface without shared context.** Stratum holds that shared
context (live leases, the dependency/contract graph, architectural memory) and
makes it enforceable at the git boundary, so conflicts are caught before they
become bugs and before bugs become drift.
