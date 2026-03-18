"""
Drift Detection Engine
Compares a saved baseline config snapshot against a current config.
Returns a structured report with every change classified and severity scored.
"""

import hashlib
import json
import os
import datetime
from typing import Dict, List, Optional


# Fields whose change immediately triggers CRITICAL severity
CRITICAL_FIELDS = {
    "numExecutors", "securityRealm", "authorizationStrategy",
    "slaveAgentPort", "globalNodeProperties"
}

# Keywords in a field path that trigger HIGH severity
HIGH_KEYWORDS = {"password", "secret", "token", "credential", "auth"}


def checksum(config: Dict) -> str:
    """SHA-256 fingerprint of a config dict."""
    raw = json.dumps(config, sort_keys=True).encode()
    return hashlib.sha256(raw).hexdigest()


def _diff(baseline: Dict, current: Dict, path: str = "") -> List[Dict]:
    """Recursively diff two dicts. Returns a flat list of change records."""
    changes = []
    all_keys = set(baseline) | set(current)
    for key in sorted(all_keys):
        full = f"{path}.{key}" if path else key
        if key not in baseline:
            changes.append({"path": full, "type": "ADDED",    "old": None,            "new": current[key]})
        elif key not in current:
            changes.append({"path": full, "type": "REMOVED",  "old": baseline[key],   "new": None})
        elif isinstance(baseline[key], dict) and isinstance(current[key], dict):
            changes.extend(_diff(baseline[key], current[key], full))
        elif baseline[key] != current[key]:
            changes.append({"path": full, "type": "MODIFIED", "old": baseline[key],   "new": current[key]})
    return changes


def _severity(changes: List[Dict]) -> str:
    if not changes:
        return "NONE"
    for c in changes:
        if any(f in c["path"] for f in CRITICAL_FIELDS):
            return "CRITICAL"
    for c in changes:
        if any(kw in c["path"].lower() for kw in HIGH_KEYWORDS):
            return "HIGH"
    n = len(changes)
    if n >= 10: return "HIGH"
    if n >= 5:  return "MEDIUM"
    return "LOW"


def save_baseline(config: Dict, label: str, base_dir: str = "baselines") -> str:
    os.makedirs(base_dir, exist_ok=True)
    snap = {
        "label":     label,
        "saved_at":  datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None).isoformat(),
        "checksum":  checksum(config),
        "config":    config,
    }
    path = os.path.join(base_dir, f"{label}.json")
    with open(path, "w") as f:
        json.dump(snap, f, indent=2)
    return path


def load_baseline(label: str, base_dir: str = "baselines") -> Optional[Dict]:
    path = os.path.join(base_dir, f"{label}.json")
    if not os.path.exists(path):
        return None
    with open(path) as f:
        return json.load(f)


def list_baselines(base_dir: str = "baselines") -> List[str]:
    os.makedirs(base_dir, exist_ok=True)
    return [f[:-5] for f in os.listdir(base_dir) if f.endswith(".json")]


def delete_baseline(label: str, base_dir: str = "baselines") -> bool:
    path = os.path.join(base_dir, f"{label}.json")
    if os.path.exists(path):
        os.remove(path)
        return True
    return False


def detect(current: Dict, label: str, base_dir: str = "baselines") -> Dict:
    """
    Compare current config against saved baseline.
    Returns a complete drift report dict.
    """
    snap = load_baseline(label, base_dir)
    now  = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None).isoformat()

    if snap is None:
        return {
            "has_drift":  False,
            "severity":   "NONE",
            "changes":    [],
            "count":      0,
            "label":      label,
            "saved_at":   None,
            "checked_at": now,
            "baseline_checksum": None,
            "current_checksum":  checksum(current),
            "summary": f"No baseline '{label}' found. Save one first via POST /baseline.",
        }

    changes  = _diff(snap["config"], current)
    sev      = _severity(changes)
    old_csum = snap["checksum"]
    new_csum = checksum(current)

    added    = sum(1 for c in changes if c["type"] == "ADDED")
    removed  = sum(1 for c in changes if c["type"] == "REMOVED")
    modified = sum(1 for c in changes if c["type"] == "MODIFIED")

    if not changes:
        summary = "✅ No drift — Jenkins matches baseline exactly."
    else:
        parts = []
        if modified: parts.append(f"{modified} modified")
        if added:    parts.append(f"{added} added")
        if removed:  parts.append(f"{removed} removed")
        summary = f"[{sev}] Drift detected: {', '.join(parts)} across {len(changes)} field(s)."

    return {
        "has_drift":  len(changes) > 0,
        "severity":   sev,
        "changes":    changes,
        "count":      len(changes),
        "label":      label,
        "saved_at":   snap["saved_at"],
        "checked_at": now,
        "baseline_checksum": old_csum,
        "current_checksum":  new_csum,
        "summary":    summary,
    }
