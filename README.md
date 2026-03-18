# Jenkins Configuration Drift Detector

**Student Name:** [Your Name]
**Registration No:** [Your Reg No]
**Course:** CSE3253 DevOps [PE6] — Semester VI (2025-2026)
**Project Type:** Jenkins & CI/CD — Configuration Management
**Difficulty:** Intermediate

---

## What It Does

Jenkins configurations change silently — a manual UI tweak here, a plugin auto-update there, a node going offline. Nobody notices until a pipeline breaks or a security incident surfaces.

This tool **snapshots** your Jenkins configuration, then continuously **compares** the live state against that snapshot. When it finds differences, it:
- Classifies the severity (NONE → LOW → MEDIUM → HIGH → CRITICAL)
- Shows exactly what changed, what the old value was, and what the new one is
- Fires alerts (console, log files, Slack)
- Serves a live dashboard and HTML/JSON reports

---

## Running It — 3 Ways

### Option 1 — Python directly (fastest)
```bash
pip install flask
python3 app.py
```
Open **http://localhost:5000** — that's it.

### Option 2 — Docker
```bash
docker build -t drift-detector .
docker run -p 5000:5000 drift-detector
```

### Option 3 — Docker Compose
```bash
docker-compose up --build
```

> **No Jenkins needed.** By default the app runs in mock mode with realistic fake Jenkins data so you can develop, demo, and test everything locally.

---

## Quick Walkthrough

1. Open http://localhost:5000
2. Type a baseline name (e.g. `production`) and click **Save Baseline**
3. Click **Detect Drift** — you'll see "No drift detected" since you just saved
4. To simulate drift, go to the API and modify what Jenkins returns:
   ```bash
   # Drift is shown immediately on the dashboard
   curl http://localhost:5000/api/detect?label=production
   ```
5. Open the **Full Report** link for a detailed HTML breakdown

---

## Project Structure

```
drift-detector/
│
├── app.py                   ← Flask app + all routes (single entry point)
│
├── detector/
│   ├── engine.py            ← Core diff engine, severity scoring, baseline I/O
│   ├── jenkins.py           ← Jenkins REST client + MockJenkinsClient
│   └── alerts.py            ← Console, file, and Slack alert dispatch
│
├── tests/
│   └── test_all.py          ← 46 tests covering every module + API
│
├── Dockerfile
├── docker-compose.yml
├── Jenkinsfile
├── .github/workflows/ci.yml
├── requirements.txt
└── .env.example
```

---

## Running Tests

```bash
python3 -m unittest tests/test_all.py -v
```

**46 tests** — covers:
- Checksum integrity
- Diff engine (ADDED / REMOVED / MODIFIED at any nesting depth)
- Severity scoring (NONE through CRITICAL)
- Baseline save / load / list / delete
- Full detection pipeline
- Mock Jenkins client
- All Flask API endpoints (no server needed — uses test client)

---

## API Endpoints

| Method | URL | Description |
|--------|-----|-------------|
| GET | `/` | Live dashboard (browser UI) |
| GET | `/health` | Health check |
| GET | `/status` | Jenkins connectivity + saved baselines |
| POST | `/api/baseline?label=X` | Save current config as baseline |
| GET | `/api/baselines` | List all saved baselines |
| DELETE | `/api/baseline/<label>` | Delete a baseline |
| GET | `/api/detect?label=X` | Run detection, get JSON report |
| GET | `/report?label=X` | Full HTML drift report |
| GET | `/history` | Alert history log |

---

## Severity Levels

| Level | When | Example |
|-------|------|---------|
| 🟢 NONE | Config matches baseline | — |
| 🟡 LOW | 1–4 minor field changes | `quietPeriod` changed |
| 🟠 MEDIUM | 5–9 changes | Several plugin updates |
| 🔴 HIGH | Auth/credential path changed OR 10+ changes | `credentials.config` modified |
| 🚨 CRITICAL | Core security field changed | `numExecutors`, `securityRealm`, `slaveAgentPort` |

---

## Connecting to a Real Jenkins

```bash
# Get an API token: Jenkins → Your User → Configure → API Token → Add
export JENKINS_MOCK=false
export JENKINS_URL=http://your-jenkins:8080
export JENKINS_USER=admin
export JENKINS_TOKEN=your-api-token
python3 app.py
```

---

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `JENKINS_MOCK` | `true` | Use mock data (no real Jenkins needed) |
| `JENKINS_URL` | `http://localhost:8080` | Jenkins base URL |
| `JENKINS_USER` | — | Jenkins username |
| `JENKINS_TOKEN` | — | Jenkins API token |
| `MIN_ALERT_SEVERITY` | `LOW` | Minimum severity to trigger alerts |
| `SLACK_WEBHOOK_URL` | — | Slack incoming webhook URL |
| `PORT` | `5000` | API port |

---

## CI/CD Pipeline

**Jenkinsfile** — 6 stages: Checkout → Install → Test → Build Image → Security Scan → Deploy

**GitHub Actions** (`.github/workflows/ci.yml`) — 3 jobs: Test → Docker Build → Smoke Test

The smoke test actually starts the container and hits the health + detect endpoints to verify the whole stack works end-to-end.

---

## Technology Stack

| Layer | Technology |
|-------|-----------|
| Language | Python 3.11 |
| Web Framework | Flask 3.x |
| Testing | unittest (stdlib — zero extra deps) |
| Containerization | Docker |
| CI/CD | Jenkins + GitHub Actions |

Only one external dependency: **Flask**. Everything else (HTTP client, JSON, SHA-256, datetime) is Python stdlib.
