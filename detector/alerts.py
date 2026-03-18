"""
Alert Manager
Sends notifications when drift is found.
Channels: console (always), file (always), slack (if webhook set).
"""

import json
import os
import datetime
from typing import Dict

SEVERITY_COLOR = {
    "NONE":     "\033[92m",   # green
    "LOW":      "\033[93m",   # yellow
    "MEDIUM":   "\033[33m",   # orange-ish
    "HIGH":     "\033[91m",   # red
    "CRITICAL": "\033[95m",   # magenta
}
RESET = "\033[0m"

SEVERITY_RANK = ["NONE", "LOW", "MEDIUM", "HIGH", "CRITICAL"]


def _meets_threshold(severity: str, minimum: str) -> bool:
    return SEVERITY_RANK.index(severity) >= SEVERITY_RANK.index(minimum)


def send_alerts(report: Dict, config: Dict) -> None:
    """Dispatch alerts for a drift report. config comes from app config dict."""
    if not report.get("has_drift"):
        return

    severity = report.get("severity", "LOW")
    minimum  = config.get("min_alert_severity", "LOW")
    if not _meets_threshold(severity, minimum):
        return

    _log_to_file(report, config.get("log_dir", "logs"))
    _console(report)

    webhook = config.get("slack_webhook_url", "")
    if webhook:
        _slack(report, webhook)


def _console(report: Dict) -> None:
    sev   = report["severity"]
    color = SEVERITY_COLOR.get(sev, "")
    print(f"\n{'='*60}")
    print(f"{color}  ⚠  JENKINS DRIFT DETECTED  —  {sev}{RESET}")
    print(f"{'='*60}")
    print(f"  Summary  : {report['summary']}")
    print(f"  Changes  : {report['count']}")
    print(f"  At       : {report['checked_at']}")
    if report["changes"]:
        print("  Fields   :")
        for c in report["changes"][:8]:
            print(f"    [{c['type']:<8}] {c['path']}")
            if c["type"] == "MODIFIED":
                print(f"              {c['old']}  →  {c['new']}")
    print(f"{'='*60}\n")


def _log_to_file(report: Dict, log_dir: str) -> None:
    os.makedirs(log_dir, exist_ok=True)
    # append one-line JSON to rolling log
    with open(os.path.join(log_dir, "alerts.jsonl"), "a") as f:
        f.write(json.dumps({
            "timestamp":   report["checked_at"],
            "severity":    report["severity"],
            "count":       report["count"],
            "summary":     report["summary"],
        }) + "\n")
    # also write full report as individual file
    ts   = datetime.datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(log_dir, f"drift_{ts}.json")
    with open(path, "w") as f:
        json.dump(report, f, indent=2)


def _slack(report: Dict, webhook_url: str) -> None:
    try:
        import urllib.request
        color_map = {"NONE": "#36a64f", "LOW": "#ffcc00",
                     "MEDIUM": "#ff9900", "HIGH": "#ff0000", "CRITICAL": "#8b0000"}
        sev     = report["severity"]
        changes = "\n".join(f"• [{c['type']}] `{c['path']}`"
                            for c in report["changes"][:10])
        payload = json.dumps({"attachments": [{
            "color":  color_map.get(sev, "#ff9900"),
            "title":  f"Jenkins Drift Detected — {sev}",
            "text":   report["summary"],
            "fields": [{"title": "Changed Fields", "value": changes or "—", "short": False}],
            "footer": report["checked_at"],
        }]}).encode()
        req = urllib.request.Request(
            webhook_url, data=payload,
            headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=5)
    except Exception as e:
        print(f"[alert] Slack failed: {e}")
