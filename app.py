"""
Jenkins Configuration Drift Detector
=====================================
Run:  python app.py   (from inside the drift-detector folder)
"""

import json
import os
import datetime

from flask import Flask, jsonify, request, Response, redirect

from detector.engine  import detect, save_baseline, list_baselines, delete_baseline
from detector.jenkins import JenkinsClient, MockJenkinsClient
from detector.alerts  import send_alerts

app = Flask(__name__)

USE_MOCK = os.getenv("JENKINS_MOCK", "true").lower() == "true"

if USE_MOCK:
    jenkins = MockJenkinsClient()
else:
    jenkins = JenkinsClient(
        url      = os.getenv("JENKINS_URL",   "http://localhost:8080"),
        username = os.getenv("JENKINS_USER",  ""),
        token    = os.getenv("JENKINS_TOKEN", ""),
    )

ALERT_CONFIG = {
    "min_alert_severity": os.getenv("MIN_ALERT_SEVERITY", "LOW"),
    "slack_webhook_url":  os.getenv("SLACK_WEBHOOK_URL",  ""),
    "log_dir":            "logs",
}

BASELINES_DIR = "baselines"

SEV_COLOR = {
    "NONE":     "#27ae60",
    "LOW":      "#f1c40f",
    "MEDIUM":   "#e67e22",
    "HIGH":     "#e74c3c",
    "CRITICAL": "#8e44ad",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _run_detect(label):
    current = jenkins.get_config()
    report  = detect(current, label, BASELINES_DIR)
    send_alerts(report, ALERT_CONFIG)
    return report


def _change_rows(changes):
    type_color = {"MODIFIED": "#e67e22", "ADDED": "#27ae60", "REMOVED": "#e74c3c"}
    rows = []
    for c in changes:
        tc  = type_color.get(c["type"], "#999")
        old = str(c["old"])[:80] if c["old"] is not None else "—"
        new = str(c["new"])[:80] if c["new"] is not None else "—"
        rows.append(
            "<tr>"
            "<td><span style=\"background:{tc};color:#fff;padding:2px 8px;"
            "border-radius:4px;font-size:12px\">{t}</span></td>"
            "<td><code>{p}</code></td>"
            "<td style=\"color:#aaa\">{o}</td>"
            "<td style=\"color:#e74c3c\">{n}</td>"
            "</tr>".format(tc=tc, t=c["type"], p=c["path"], o=old, n=new)
        )
    return "\n".join(rows)


def _baseline_opts(baselines, selected):
    if not baselines:
        return '<option value="default">default</option>'
    parts = []
    for b in baselines:
        sel = " selected" if b == selected else ""
        parts.append('<option value="{b}"{sel}>{b}</option>'.format(b=b, sel=sel))
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# CSS (shared between dashboard and report)
# ---------------------------------------------------------------------------

SHARED_CSS = """
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: 'Segoe UI', sans-serif; background: #0f1117; color: #e0e0e0; }
header { background: #161b22; border-bottom: 1px solid #30363d;
         padding: 18px 32px; display: flex; align-items: center; gap: 12px; }
header h1 { font-size: 1.3rem; color: #58a6ff; }
.badge-mode { font-size: .8rem; background: #21262d; padding: 3px 10px;
              border-radius: 20px; color: #f0883e; border: 1px solid #f0883e; }
.container { max-width: 1100px; margin: 32px auto; padding: 0 24px; }
.grid { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 16px; margin-bottom: 24px; }
.card { background: #161b22; border: 1px solid #30363d; border-radius: 10px; padding: 20px; }
.card h3 { font-size: .75rem; text-transform: uppercase; letter-spacing: 1px;
           color: #8b949e; margin-bottom: 8px; }
.card .val { font-size: 1.8rem; font-weight: 700; color: #e6edf3; }
.card .sub { font-size: .8rem; color: #8b949e; margin-top: 4px; }
.sev-pill { display: inline-block; padding: 6px 20px; border-radius: 20px;
            color: #fff; font-weight: 700; font-size: .95rem; }
.panel { background: #161b22; border: 1px solid #30363d; border-radius: 10px; margin-bottom: 20px; }
.panel-head { padding: 14px 20px; border-bottom: 1px solid #30363d;
              display: flex; align-items: center; justify-content: space-between; }
.panel-head h2 { font-size: .95rem; color: #e6edf3; }
.panel-body { padding: 20px; }
table { width: 100%; border-collapse: collapse; }
th { background: #21262d; color: #8b949e; font-size: .75rem; text-transform: uppercase;
     letter-spacing: .5px; padding: 10px 14px; text-align: left; }
td { padding: 10px 14px; border-bottom: 1px solid #21262d; font-size: .88rem; }
tr:hover td { background: #1c2128; }
code { background: #21262d; padding: 2px 6px; border-radius: 4px;
       font-size: .82rem; color: #79c0ff; }
.btn { display: inline-block; padding: 8px 18px; border-radius: 6px;
       font-size: .85rem; font-weight: 600; cursor: pointer; border: none;
       text-decoration: none; }
.btn-blue  { background: #1f6feb; color: #fff; }
.btn-green { background: #166534; color: #fff; }
.form-row { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }
select, input { background: #21262d; border: 1px solid #30363d; color: #e0e0e0;
                padding: 8px 12px; border-radius: 6px; font-size: .88rem; }
.summary-box { padding: 14px 18px; border-radius: 8px; margin-bottom: 16px;
               font-size: .95rem; border: 1px solid #e74c3c; }
.empty { color: #8b949e; text-align: center; padding: 32px; font-size: .9rem; }
.api-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.api-item { background: #21262d; border-radius: 6px; padding: 10px 14px; font-size: .85rem; }
.GET    { color: #27ae60; font-weight: 700; margin-right: 6px; }
.POST   { color: #f0883e; font-weight: 700; margin-right: 6px; }
.DELETE { color: #e74c3c; font-weight: 700; margin-right: 6px; }
a { color: #58a6ff; text-decoration: none; }
@media (max-width: 700px) {
  .grid { grid-template-columns: 1fr; }
  .api-grid { grid-template-columns: 1fr; }
}
"""


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.route("/")
def dashboard():
    baselines = list_baselines(BASELINES_DIR)
    label     = request.args.get("label", baselines[0] if baselines else "default")
    report    = None
    error     = None

    if baselines:
        try:
            report = _run_detect(label)
        except Exception as e:
            error = str(e)

    sev = report["severity"] if report else "NONE"
    col = SEV_COLOR.get(sev, "#999")

    # stat card values
    if report:
        status_sub  = "{n} field(s) changed".format(n=report["count"]) if report["has_drift"] else "No changes"
        checked_val = report["checked_at"].replace("T", " ")[:19]
    else:
        status_sub  = "No baselines yet"
        checked_val = "—"

    bl_sub = ", ".join(baselines) if baselines else "None saved yet"

    # changes table
    if report and report["changes"]:
        rows = _change_rows(report["changes"])
        changes_html = (
            '<div class="panel">'
            '<div class="panel-head">'
            '<h2>Changed Fields ({count})</h2>'.format(count=report["count"]) +
            '<a href="/report?label={label}" class="btn btn-blue">Full Report</a>'.format(label=label) +
            '</div>'
            '<div class="panel-body" style="padding:0">'
            '<table><thead><tr>'
            '<th>Type</th><th>Config Path</th><th>Old Value</th><th>New Value</th>'
            '</tr></thead><tbody>' + rows + '</tbody></table></div></div>'
        )
    elif report and not report["has_drift"]:
        changes_html = '<div class="panel"><div class="panel-body empty">Jenkins configuration matches the baseline exactly. No drift detected.</div></div>'
    else:
        changes_html = ""

    # summary box
    if not baselines:
        summary_html = '<div class="summary-box" style="border-color:#8b949e;background:#1c2128">No baselines yet. Enter a name and click <strong>Save Baseline</strong> to get started.</div>'
    elif report:
        bc = "#27ae60" if sev == "NONE" else "#e74c3c"
        bg = "#0d2b0d" if sev == "NONE" else "#2b0d0d"
        summary_html = '<div class="summary-box" style="border-color:{bc};background:{bg}">{s}</div>'.format(
            bc=bc, bg=bg, s=report["summary"])
    elif error:
        summary_html = '<div class="summary-box">{e}</div>'.format(e=error)
    else:
        summary_html = ""

    opts      = _baseline_opts(baselines, label)
    mode_text = "MOCK MODE" if USE_MOCK else "LIVE"

    parts = []
    parts.append("<!DOCTYPE html><html lang=\"en\"><head>")
    parts.append('<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">')
    parts.append("<title>Jenkins Drift Detector</title>")
    parts.append("<style>" + SHARED_CSS + "</style>")
    parts.append("</head><body>")
    parts.append('<header><h1>Jenkins Drift Detector</h1><span class="badge-mode">' + mode_text + '</span></header>')
    parts.append('<div class="container">')

    # stat cards
    parts.append('<div class="grid">')
    parts.append(
        '<div class="card"><h3>Drift Status</h3>'
        '<div class="val"><span class="sev-pill" style="background:{col}">{sev}</span></div>'
        '<div class="sub">{sub}</div></div>'.format(col=col, sev=sev, sub=status_sub)
    )
    parts.append(
        '<div class="card"><h3>Saved Baselines</h3>'
        '<div class="val">{n}</div><div class="sub">{sub}</div></div>'.format(
            n=len(baselines), sub=bl_sub)
    )
    parts.append(
        '<div class="card"><h3>Last Checked</h3>'
        '<div class="val" style="font-size:1.1rem">{v}</div>'
        '<div class="sub">UTC</div></div>'.format(v=checked_val)
    )
    parts.append("</div>")  # .grid

    # controls panel
    parts.append(
        '<div class="panel"><div class="panel-head"><h2>Controls</h2></div>'
        '<div class="panel-body"><div class="form-row">'
        '<form method="GET" action="/" style="display:flex;gap:10px;align-items:center">'
        '<label style="font-size:.85rem;color:#8b949e">Baseline:</label>'
        '<select name="label">' + opts + '</select>'
        '<button type="submit" class="btn btn-blue">Detect Drift</button>'
        '</form>'
        '<form method="POST" action="/baseline" style="display:flex;gap:10px;align-items:center">'
        '<input type="text" name="label" placeholder="Baseline name" value="' + label + '" style="width:160px">'
        '<button type="submit" class="btn btn-green">Save Baseline</button>'
        '</form>'
        '</div></div></div>'
    )

    parts.append(summary_html)
    parts.append(changes_html)

    # API reference
    parts.append(
        '<div class="panel"><div class="panel-head"><h2>REST API</h2></div>'
        '<div class="panel-body"><div class="api-grid">'
        '<div class="api-item"><span class="GET">GET</span><code>/health</code></div>'
        '<div class="api-item"><span class="GET">GET</span><code>/status</code></div>'
        '<div class="api-item"><span class="GET">GET</span><code>/api/detect?label=X</code></div>'
        '<div class="api-item"><span class="GET">GET</span><code>/report?label=X</code> — HTML</div>'
        '<div class="api-item"><span class="POST">POST</span><code>/api/baseline?label=X</code></div>'
        '<div class="api-item"><span class="GET">GET</span><code>/api/baselines</code></div>'
        '<div class="api-item"><span class="DELETE">DELETE</span><code>/api/baseline/&lt;label&gt;</code></div>'
        '<div class="api-item"><span class="GET">GET</span><code>/history</code></div>'
        '</div></div></div>'
    )

    parts.append("</div></body></html>")
    return Response("".join(parts), mimetype="text/html")


@app.route("/baseline", methods=["POST"])
def baseline_form():
    label = (request.form.get("label") or "default").strip()
    try:
        save_baseline(jenkins.get_config(), label, BASELINES_DIR)
    except Exception:
        pass
    return redirect("/?label=" + label)


@app.route("/health")
def health():
    return jsonify({"status": "ok", "service": "jenkins-drift-detector"})


@app.route("/status")
def status():
    return jsonify({
        "jenkins_reachable": jenkins.ping(),
        "mock_mode":         USE_MOCK,
        "baselines":         list_baselines(BASELINES_DIR),
    })


@app.route("/api/baseline", methods=["POST"])
def api_save():
    label = request.args.get("label", "default")
    try:
        path = save_baseline(jenkins.get_config(), label, BASELINES_DIR)
        return jsonify({"message": "Baseline '" + label + "' saved.", "path": path}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/baselines")
def api_list():
    return jsonify({"baselines": list_baselines(BASELINES_DIR)})


@app.route("/api/baseline/<label>", methods=["DELETE"])
def api_delete(label):
    if delete_baseline(label, BASELINES_DIR):
        return jsonify({"message": "Baseline '" + label + "' deleted."})
    return jsonify({"error": "Baseline '" + label + "' not found."}), 404


@app.route("/api/detect")
def api_detect():
    label = request.args.get("label", "default")
    try:
        return jsonify(_run_detect(label))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/history")
def history():
    path    = os.path.join("logs", "alerts.jsonl")
    entries = []
    if os.path.exists(path):
        with open(path) as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        entries.append(json.loads(line))
                    except Exception:
                        pass
    return jsonify({"history": list(reversed(entries)), "total": len(entries)})


@app.route("/report")
def report_page():
    label  = request.args.get("label", "default")
    report = _run_detect(label)
    sev    = report["severity"]
    col    = SEV_COLOR.get(sev, "#999")

    rows = _change_rows(report["changes"])
    if report["changes"]:
        table_section = (
            "<h2 style='margin:24px 0 8px'>Changed Fields (" + str(report["count"]) + ")</h2>"
            "<table><thead><tr>"
            "<th>Type</th><th>Config Path</th><th>Old Value</th><th>New Value</th>"
            "</tr></thead><tbody>" + rows + "</tbody></table>"
        )
    else:
        table_section = "<p style='color:#27ae60;font-weight:600;margin-top:20px'>No changes — configuration matches baseline.</p>"

    border_col = "#27ae60" if sev == "NONE" else "#e74c3c"
    bg_col     = "#d5f5e3" if sev == "NONE" else "#fdecea"
    b_csum     = (report["baseline_checksum"] or "")[:20]
    c_csum     = (report["current_checksum"]  or "")[:20]
    now        = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    report_css = """
    body { font-family: 'Segoe UI', sans-serif; background: #f5f6fa; padding: 32px; color: #333; }
    h1 { color: #2c3e50; margin-bottom: 4px; }
    .meta { color: #666; margin-bottom: 24px; font-size: .9rem; }
    .badge { display: inline-block; padding: 6px 20px; border-radius: 20px;
             color: #fff; font-weight: 700; }
    table { width: 100%; border-collapse: collapse; background: #fff; border-radius: 8px;
            overflow: hidden; box-shadow: 0 2px 6px rgba(0,0,0,.1); margin-top: 12px; }
    th { background: #2c3e50; color: #fff; padding: 12px 16px; text-align: left; font-size: .85rem; }
    td { padding: 11px 16px; border-bottom: 1px solid #eee; font-size: .88rem; }
    tr:hover td { background: #f9f9f9; }
    code { background: #eef; padding: 2px 6px; border-radius: 4px; font-size: .82rem; }
    .info td { padding: 8px 16px; border-bottom: 1px solid #eee; }
    .info td:first-child { font-weight: 600; width: 180px; color: #555; }
    .summary { padding: 14px 18px; border-radius: 8px; margin: 16px 0; border: 1px solid; }
    a { color: #1f6feb; }
    """

    parts = []
    parts.append("<!DOCTYPE html><html><head><meta charset='UTF-8'>")
    parts.append("<title>Drift Report - " + label + "</title>")
    parts.append("<style>" + report_css + "</style></head><body>")
    parts.append("<h1>Jenkins Configuration Drift Report</h1>")
    parts.append(
        "<div class='meta'>Generated " + now + " UTC &nbsp;|&nbsp; "
        "Baseline: <strong>" + label + "</strong> &nbsp;|&nbsp; "
        "<a href='/'>Back to Dashboard</a></div>"
    )
    parts.append(
        "<div class='summary' style='border-color:" + border_col +
        ";background:" + bg_col + "'>" + report["summary"] + "</div>"
    )
    parts.append(
        "<table class='info' style='width:auto;margin-bottom:24px;box-shadow:none;border:1px solid #ddd'>"
        "<tr><td>Severity</td><td><span class='badge' style='background:" + col + "'>" + sev + "</span></td></tr>"
        "<tr><td>Total Changes</td><td>" + str(report["count"]) + "</td></tr>"
        "<tr><td>Has Drift</td><td>" + ("Yes" if report["has_drift"] else "No") + "</td></tr>"
        "<tr><td>Baseline Saved</td><td>" + (report["saved_at"] or "—") + "</td></tr>"
        "<tr><td>Checked At</td><td>" + report["checked_at"] + "</td></tr>"
        "<tr><td>Baseline Checksum</td><td><code>" + b_csum + "...</code></td></tr>"
        "<tr><td>Current Checksum</td><td><code>" + c_csum + "...</code></td></tr>"
        "</table>"
    )
    parts.append(table_section)
    parts.append("</body></html>")
    return Response("".join(parts), mimetype="text/html")


if __name__ == "__main__":
    port  = int(os.getenv("PORT", 5000))
    debug = os.getenv("FLASK_DEBUG", "false").lower() == "true"
    mode  = "MOCK (no Jenkins needed)" if USE_MOCK else os.getenv("JENKINS_URL", "?")
    print("\n  Jenkins Configuration Drift Detector")
    print("  http://localhost:" + str(port))
    print("  Mode: " + mode + "\n")
    app.run(host="0.0.0.0", port=port, debug=debug)