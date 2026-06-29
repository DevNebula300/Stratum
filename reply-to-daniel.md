Subject: Stratum prototype — emergent conflict detection across an agent fleet

Hi Daniel,

Thanks for the context, and for evaluating through real work rather than an
interview — I agree that's the higher-signal approach, so I went ahead and built
something.

Rather than ask you to scope it for me, I made the scoping itself a design
decision and stated my assumptions explicitly (they're in DESIGN.md). The bet I
made: the most useful thing I can show you is not a broad demo, but the *hard
core* of the problem done for real — detecting the emergent conflicts that git
and CI merge silently, using actual static analysis rather than an LLM narrating
over a diff.

What it is — a passive coordination layer that sits at the git boundary
(pre-receive hook; agents never call it directly) and analyzes an in-flight batch
of cross-vendor agent changes. It's runnable, stdlib-only:

    cd stratum && python3 demo.py        # then open viz/dashboard.html

The demo replays 7 concurrent proposals from 4 vendors (Claude Code, Cursor,
Copilot, Devin) on a small auth codebase. Every change is individually correct.
Stratum returns BLOCK and surfaces four conflict classes — most importantly the
emergent one:

  • Agent A migrates auth to scoped RBAC, so decode_token() emits `scopes`
    instead of `role`.
  • Agent B independently adds an admin audit trail that reads `payload["role"]`.
  • Different files → git merges cleanly → admin attribution silently breaks.

Stratum reconstructs the producer→consumer key contract across the dependency
cluster from the AST and catches it. It also catches a dependency-version
collision, an architectural-drift violation against a recorded decision, and the
ordinary syntactic conflict — plus a forward-looking coupling score that flags a
hot file before any incident.

The reasoning behind every trade-off (why cluster-scoped leases, why detection is
deterministic and the LLM is reserved for resolution, and an honest list of
what's real vs. simplified and how it generalizes) is in DESIGN.md.

Happy to walk through it live, or to push it further in whatever direction is
most relevant to what you've already built at Stratum. Where would deeper
investment be most useful to your team — the semantic analysis, the coordination
protocol, or the resolution layer?

Best,
Fiza
