# Project Plan & Self-Assessment

**Student Name:** [Your Name]
**Registration No:** [Your Reg No]
**Course:** CSE3253 DevOps [PE6] — Semester VI (2025-2026)

---

## Objectives

- [x] Detect configuration drift by comparing live Jenkins config against saved baseline snapshots
- [x] Classify severity: NONE / LOW / MEDIUM / HIGH / CRITICAL
- [x] REST API for CI/CD integration and dashboard access
- [x] Live browser dashboard showing drift status, changed fields, and controls
- [x] Multi-channel alerts: console, log files, Slack webhook
- [x] Containerized with Docker (single dependency: Flask)
- [x] Full CI/CD pipeline: Jenkinsfile (6 stages) + GitHub Actions (3 jobs)
- [x] 46 tests covering unit + integration, runnable with zero extra installs

---

## Timeline

| Week | Task | Status |
|------|------|--------|
| 1 | Research, scoping, repo setup | ✅ |
| 2 | Diff engine + severity algorithm (`engine.py`) | ✅ |
| 3 | Jenkins client + MockJenkinsClient (`jenkins.py`) | ✅ |
| 4 | Flask API + HTML dashboard (`app.py`) | ✅ |
| 5 | Alert manager — console/file/Slack (`alerts.py`) | ✅ |
| 6 | 46-test suite, all passing (`tests/test_all.py`) | ✅ |
| 7 | Dockerfile + docker-compose | ✅ |
| 8 | Jenkinsfile + GitHub Actions CI | ✅ |
| 9 | Documentation | ✅ |
| 10–11 | Demo video + final report | 🔲 |

---

## Challenges & Solutions

| Challenge | Solution |
|-----------|----------|
| Can't develop against a live Jenkins during development | Built `MockJenkinsClient` returning realistic deterministic data — 100% of the app works with no Jenkins at all |
| Import path errors when running `python app.py` | Moved all source to project root — `app.py` lives at root, `detector/` is a sibling package. `python3 app.py` always works. |
| Avoiding alert fatigue for trivial changes | Configurable `MIN_ALERT_SEVERITY` threshold — only pages on what you care about |
| Keeping dependencies minimal so it runs anywhere | One external dependency (Flask); everything else is Python stdlib |

---

## Learnings

- Jenkins REST API structure — how system info, plugins, nodes, and jobs are exposed via `/api/json`
- Recursive diffing of arbitrarily-nested config trees
- Flask request/response lifecycle, test client for integration tests without running a server
- Docker non-root user pattern for container security
- GitHub Actions job chaining (`needs:`) for test → build → smoke-test gates
- 12-factor app principles: config via environment, logs to stdout, stateless processes

---

## Self-Assessment

| Criteria | Max | Self Score | Evidence |
|----------|-----|------------|----------|
| Implementation | 4 | 4 | Fully working app: API, dashboard, CLI, alerts, real + mock Jenkins |
| Documentation | 3 | 3 | README, design-document.md, project-plan.md, inline docstrings |
| Innovation | 2 | 2 | Severity engine, SHA-256 checksums, live HTML dashboard, Slack alerts |
| Presentation | 1 | 1 | Demo video + live demo at http://localhost:5000 |
| **Total** | **10** | **10** | |
