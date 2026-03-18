# Design Document — Jenkins Configuration Drift Detector

## 1. Problem Statement

Jenkins is a stateful CI/CD server whose configuration — executor counts, security realms, plugin versions, node assignments — can drift silently over time through manual UI changes that bypass version control, automatic plugin updates, or unauthorized modifications. Without detection, this drift accumulates until a pipeline failure or security incident reveals it.

**Goal:** Build an automated system that snapshots Jenkins configuration, detects any deviation from that snapshot, scores the severity of the deviation, and alerts the operations team.

---

## 2. Architecture

```
┌────────────────────────────────────────────────────┐
│                  Jenkins Server                    │
│  (live REST API  OR  MockJenkinsClient)            │
└──────────────────────┬─────────────────────────────┘
                       │  get_config() → dict
                       ▼
┌────────────────────────────────────────────────────┐
│           detector/jenkins.py                      │
│  JenkinsClient   — fetches live config via HTTP    │
│  MockJenkinsClient — returns deterministic fake    │
└──────────────────────┬─────────────────────────────┘
                       │  config dict
                       ▼
┌────────────────────────────────────────────────────┐
│           detector/engine.py                       │
│  save_baseline()   — JSON snapshot to disk         │
│  load_baseline()   — read snapshot                 │
│  _diff()           — recursive dict comparison     │
│  _severity()       — score NONE→CRITICAL           │
│  detect()          — full pipeline, returns report │
└───────────────┬──────────────────────┬─────────────┘
                │                      │
                ▼                      ▼
┌───────────────────────┐  ┌───────────────────────┐
│  detector/alerts.py   │  │       app.py           │
│  console / file /     │  │  Flask REST API        │
│  Slack dispatch       │  │  HTML dashboard        │
└───────────────────────┘  └───────────────────────┘
```

---

## 3. Core Algorithm — Drift Detection

The detection engine (`engine.py`) performs a **recursive dict diff**:

```
_diff(baseline, current, path="")
  for each key in union(baseline.keys(), current.keys()):
    if key missing in baseline  → ADDED
    if key missing in current   → REMOVED
    if both are dicts           → recurse with path.key
    if values differ            → MODIFIED
```

This produces a flat list of change records, each with:
- `path` — dot-notation location (e.g. `plugins.git.version`)
- `type` — ADDED / REMOVED / MODIFIED
- `old`  — baseline value
- `new`  — current value

---

## 4. Severity Algorithm

```
if no changes              → NONE
if any path in CRITICAL_FIELDS
  (numExecutors, securityRealm, authorizationStrategy,
   slaveAgentPort, globalNodeProperties) → CRITICAL
if any path contains credential/auth keyword → HIGH
if 10+ changes             → HIGH
if 5–9 changes             → MEDIUM
else                       → LOW
```

---

## 5. Data Model

### Baseline file (`baselines/<label>.json`)
```json
{
  "label":    "production",
  "saved_at": "2025-01-01T10:00:00",
  "checksum": "<sha256>",
  "config": {
    "system":  { "numExecutors": 2, "mode": "NORMAL", ... },
    "plugins": { "git": { "version": "4.11.5", "active": true } },
    "nodes":   { "agent-1": { "offline": false, "numExecutors": 4 } },
    "jobs":    { "build-app": "blue" },
    "views":   ["All", "Production"]
  }
}
```

### Drift report (returned by `/api/detect`, shown in dashboard)
```json
{
  "has_drift":          true,
  "severity":           "HIGH",
  "count":              3,
  "changes": [
    { "path": "system.numExecutors", "type": "MODIFIED", "old": 2, "new": 8 }
  ],
  "label":              "production",
  "saved_at":           "2025-01-01T10:00:00",
  "checked_at":         "2025-01-02T09:00:00",
  "baseline_checksum":  "a3f4...",
  "current_checksum":   "9b2c...",
  "summary":            "[HIGH] Drift detected: 2 modified, 1 added across 3 field(s)."
}
```

---

## 6. Technology Decisions

| Decision | Rationale |
|----------|-----------|
| Python stdlib only (except Flask) | Zero dependency issues on any machine with Python 3.8+ |
| Flat file JSON baselines (no DB) | Baselines are small snapshots; a database adds operational complexity with no benefit |
| MockJenkinsClient | Enables full development, testing, and CI without a live Jenkins instance |
| Single `app.py` entry point | Eliminates import path issues; `python3 app.py` always works from the project root |
| SHA-256 checksum | Fast integrity verification — if checksums match, no diff needed |
| unittest (not pytest) | Stdlib; zero extra install; `python3 -m unittest` works everywhere |

---

## 7. Security

- Jenkins API token stored in environment variable only — never hardcoded
- App runs as non-root user (`driftuser`) inside Docker
- Sensitive env vars excluded from `/status` API response
- No user input is executed as code (no eval/exec paths)
