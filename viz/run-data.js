window.STRATUM_RUN = {
  "clusters": [
    [
      "auth",
      "cache",
      "roles",
      "tokens"
    ]
  ],
  "proposals": [
    {
      "agent": "claude-code/eng-3",
      "vendor": "claude-code",
      "engineer": "eng-3",
      "task": "Migrate auth from flat roles to scoped RBAC tokens",
      "intent": "decode_token now emits scopes instead of role",
      "timestamp": 1.0,
      "files": [
        "roles.py",
        "tokens.py"
      ]
    },
    {
      "agent": "cursor/eng-7",
      "vendor": "cursor",
      "engineer": "eng-7",
      "task": "Add an audit trail for all admin actions",
      "intent": "authorize flow now logs who/role for each admin action",
      "timestamp": 2.0,
      "files": [
        "auth.py"
      ]
    },
    {
      "agent": "copilot/eng-2",
      "vendor": "copilot",
      "engineer": "eng-2",
      "task": "Bump firebase-admin to patch CVE-2026-XXXX",
      "intent": "firebase-admin 6.2.0 -> 6.4.0",
      "timestamp": 3.0,
      "files": [
        "requirements.txt"
      ]
    },
    {
      "agent": "devin/eng-5",
      "vendor": "devin",
      "engineer": "eng-5",
      "task": "Pin firebase-admin to the version we've tested in staging",
      "intent": "firebase-admin 6.2.0 -> 6.2.1",
      "timestamp": 4.0,
      "files": [
        "requirements.txt"
      ]
    },
    {
      "agent": "devin/eng-5",
      "vendor": "devin",
      "engineer": "eng-5",
      "task": "Add a session cache to speed up hot lookups",
      "intent": "new SessionCache in session_cache.py",
      "timestamp": 5.0,
      "files": [
        "session_cache.py"
      ]
    },
    {
      "agent": "copilot/eng-2",
      "vendor": "copilot",
      "engineer": "eng-2",
      "task": "Improve the admin authorization error message",
      "intent": "clearer PermissionError copy in require_admin",
      "timestamp": 6.0,
      "files": [
        "roles.py"
      ]
    },
    {
      "agent": "cursor/eng-7",
      "vendor": "cursor",
      "engineer": "eng-7",
      "task": "Add observability logging to authorization checks",
      "intent": "log scopes on every require_admin call",
      "timestamp": 7.0,
      "files": [
        "roles.py"
      ]
    }
  ],
  "contentions": [
    {
      "cluster": [
        "auth",
        "cache",
        "roles",
        "tokens"
      ],
      "cross_vendor": true,
      "holders": [
        {
          "agent": "claude-code/eng-3",
          "vendor": "claude-code",
          "paths": [
            "roles",
            "tokens"
          ]
        },
        {
          "agent": "cursor/eng-7",
          "vendor": "cursor",
          "paths": [
            "auth"
          ]
        }
      ]
    },
    {
      "cluster": [
        "auth",
        "cache",
        "roles",
        "tokens"
      ],
      "cross_vendor": true,
      "holders": [
        {
          "agent": "claude-code/eng-3",
          "vendor": "claude-code",
          "paths": [
            "roles",
            "tokens"
          ]
        },
        {
          "agent": "cursor/eng-7",
          "vendor": "cursor",
          "paths": [
            "auth"
          ]
        },
        {
          "agent": "copilot/eng-2",
          "vendor": "copilot",
          "paths": [
            "roles"
          ]
        }
      ]
    },
    {
      "cluster": [
        "auth",
        "cache",
        "roles",
        "tokens"
      ],
      "cross_vendor": true,
      "holders": [
        {
          "agent": "claude-code/eng-3",
          "vendor": "claude-code",
          "paths": [
            "roles",
            "tokens"
          ]
        },
        {
          "agent": "copilot/eng-2",
          "vendor": "copilot",
          "paths": [
            "roles"
          ]
        },
        {
          "agent": "cursor/eng-7",
          "vendor": "cursor",
          "paths": [
            "roles"
          ]
        }
      ]
    }
  ],
  "conflicts": [
    {
      "kind": "semantic",
      "severity": "block",
      "title": "Emergent contract break on payload key(s) [role]",
      "detail": "decode_token() in tokens.py no longer produces key(s) [role], but audit_admin_action() in auth.py still reads them off the payload. Each change is internally consistent; the combination silently breaks authorization.",
      "agents": [
        "claude-code/eng-3",
        "cursor/eng-7"
      ],
      "files": [
        "auth.py",
        "tokens.py"
      ],
      "git_visible": false,
      "resolution": "Open a coordination window: surface a reconciliation patch that keeps BOTH intents (scoped tokens AND the audit read) by deriving the missing field, or by updating the consumer to the new shape. Human approves before either side lands. Neither agent is wrong -- the goal is synthesis, not a winner.",
      "evidence": {
        "producer": "decode_token",
        "producer_module": "tokens",
        "consumer": "audit_admin_action",
        "consumer_module": "auth",
        "param": "payload",
        "missing_keys": [
          "role"
        ],
        "produced_keys": [
          "exp",
          "scopes",
          "user_id"
        ]
      }
    },
    {
      "kind": "dependency",
      "severity": "block",
      "title": "Version collision on 'firebase-admin'",
      "detail": "Agents pinned 'firebase-admin' to incompatible versions ['6.2.1', '6.4.0']. Each manifest edit is clean in isolation; the merge yields a broken/ambiguous install.",
      "agents": [
        "copilot/eng-2",
        "devin/eng-5"
      ],
      "files": [
        "requirements.txt"
      ],
      "git_visible": false,
      "resolution": "Run a compatibility matrix across the dependency tree and propose the minimal version satisfying all constraints. If none exists, block the merge with a per-module impact report.",
      "evidence": {
        "package": "firebase-admin",
        "versions": {
          "6.4.0": [
            "copilot/eng-2"
          ],
          "6.2.1": [
            "devin/eng-5"
          ]
        }
      }
    },
    {
      "kind": "syntactic",
      "severity": "review",
      "title": "Overlapping edits to roles.py",
      "detail": "3 agents edited overlapping line ranges of roles.py. git will raise a 3-way merge conflict.",
      "agents": [
        "claude-code/eng-3",
        "copilot/eng-2",
        "cursor/eng-7"
      ],
      "files": [
        "roles.py"
      ],
      "git_visible": true,
      "resolution": "Standard 3-way merge. Stratum annotates each side with the agent + task that authored it so the human resolver has intent, not just text.",
      "evidence": {
        "ranges": {
          "cursor/eng-7": [
            [
              0,
              7
            ],
            [
              11,
              13
            ]
          ],
          "claude-code/eng-3": [
            [
              0,
              7
            ],
            [
              11,
              13
            ]
          ],
          "copilot/eng-2": [
            [
              0,
              7
            ],
            [
              11,
              13
            ]
          ]
        }
      }
    },
    {
      "kind": "drift",
      "severity": "warn",
      "title": "Violates STR-001: second cache abstraction",
      "detail": "session_cache.py introduces a new cache-like class ['SessionCache'] while decision STR-001 ('Single cache abstraction') mandates a single cache via cache.get_cache(). No diff breaks today; this is split-brain consistency waiting to happen.",
      "agents": [
        "devin/eng-5"
      ],
      "files": [
        "session_cache.py"
      ],
      "git_visible": false,
      "resolution": "Surface decision STR-001 (made by eng-1) to the agent/engineer and route the new cache through cache.get_cache().",
      "evidence": {
        "decision": "STR-001",
        "classes": [
          "SessionCache"
        ]
      }
    }
  ],
  "risk": [
    {
      "path": "roles.py",
      "coupling_score": 18.0,
      "writes": 3,
      "agents": [
        "claude-code/eng-3",
        "copilot/eng-2",
        "cursor/eng-7"
      ],
      "vendors": [
        "claude-code",
        "copilot",
        "cursor"
      ],
      "watch": true
    },
    {
      "path": "tokens.py",
      "coupling_score": 1.0,
      "writes": 1,
      "agents": [
        "claude-code/eng-3"
      ],
      "vendors": [
        "claude-code"
      ],
      "watch": false
    },
    {
      "path": "auth.py",
      "coupling_score": 1.0,
      "writes": 1,
      "agents": [
        "cursor/eng-7"
      ],
      "vendors": [
        "cursor"
      ],
      "watch": false
    },
    {
      "path": "session_cache.py",
      "coupling_score": 1.0,
      "writes": 1,
      "agents": [
        "devin/eng-5"
      ],
      "vendors": [
        "devin"
      ],
      "watch": false
    }
  ],
  "summary": {
    "proposals": 7,
    "vendors": [
      "claude-code",
      "copilot",
      "cursor",
      "devin"
    ],
    "conflicts": 4,
    "blocking": 2,
    "verdict": "BLOCK",
    "blocking_invisible_to_git": 2
  }
};
