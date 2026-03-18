"""
Tests — Jenkins Drift Detector
Run: python -m pytest tests/ -v
  or: python -m pytest tests/ -v --tb=short
"""

import copy
import json
import os
import sys
import tempfile
import unittest

# Allow imports from project root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from detector.engine  import (detect, save_baseline, load_baseline,
                               list_baselines, delete_baseline, checksum, _diff, _severity)
from detector.jenkins import MockJenkinsClient
from detector.alerts  import _meets_threshold

# ─── shared fixture ──────────────────────────────────────────────────────────
BASE = {
    "system": {
        "numExecutors": 2,
        "mode": "NORMAL",
        "useSecurity": True,
        "quietPeriod": 5,
        "slaveAgentPort": 50000,
    },
    "plugins": {
        "git":     {"version": "4.11.5", "active": True, "enabled": True},
        "pipeline":{"version": "2.7",    "active": True, "enabled": True},
    },
    "nodes": {
        "master":  {"offline": False, "numExecutors": 2},
        "agent-1": {"offline": False, "numExecutors": 4},
    },
    "jobs":  {"build": "blue", "test": "blue"},
    "views": ["All", "Production"],
}


class TestChecksum(unittest.TestCase):
    def test_same_config_same_checksum(self):
        self.assertEqual(checksum(BASE), checksum(copy.deepcopy(BASE)))

    def test_different_config_different_checksum(self):
        modified = copy.deepcopy(BASE)
        modified["system"]["numExecutors"] = 99
        self.assertNotEqual(checksum(BASE), checksum(modified))

    def test_checksum_is_64_chars(self):
        self.assertEqual(len(checksum(BASE)), 64)


class TestDiff(unittest.TestCase):
    def test_no_diff_on_identical(self):
        self.assertEqual(_diff(BASE, copy.deepcopy(BASE)), [])

    def test_detects_modified(self):
        curr = copy.deepcopy(BASE)
        curr["system"]["numExecutors"] = 99
        changes = _diff(BASE, curr)
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0]["type"], "MODIFIED")
        self.assertEqual(changes[0]["path"], "system.numExecutors")
        self.assertEqual(changes[0]["old"], 2)
        self.assertEqual(changes[0]["new"], 99)

    def test_detects_added(self):
        curr = copy.deepcopy(BASE)
        curr["system"]["newField"] = "hello"
        changes = _diff(BASE, curr)
        self.assertTrue(any(c["type"] == "ADDED" for c in changes))
        self.assertTrue(any(c["path"] == "system.newField" for c in changes))

    def test_detects_removed(self):
        curr = copy.deepcopy(BASE)
        del curr["system"]["quietPeriod"]
        changes = _diff(BASE, curr)
        self.assertTrue(any(c["type"] == "REMOVED" for c in changes))
        self.assertTrue(any(c["path"] == "system.quietPeriod" for c in changes))

    def test_detects_nested_plugin_change(self):
        curr = copy.deepcopy(BASE)
        curr["plugins"]["git"]["version"] = "99.0.0"
        changes = _diff(BASE, curr)
        self.assertTrue(any("plugins.git.version" in c["path"] for c in changes))

    def test_detects_node_going_offline(self):
        curr = copy.deepcopy(BASE)
        curr["nodes"]["agent-1"]["offline"] = True
        changes = _diff(BASE, curr)
        self.assertTrue(any("agent-1.offline" in c["path"] for c in changes))


class TestSeverity(unittest.TestCase):
    def test_none_on_empty(self):
        self.assertEqual(_severity([]), "NONE")

    def test_critical_on_numExecutors(self):
        changes = [{"path": "system.numExecutors", "type": "MODIFIED", "old": 2, "new": 99}]
        self.assertEqual(_severity(changes), "CRITICAL")

    def test_critical_on_securityRealm(self):
        changes = [{"path": "system.securityRealm", "type": "ADDED", "old": None, "new": "x"}]
        self.assertEqual(_severity(changes), "CRITICAL")

    def test_high_on_credential_path(self):
        changes = [{"path": "plugins.credentials.config", "type": "MODIFIED", "old": "a", "new": "b"}]
        self.assertEqual(_severity(changes), "HIGH")

    def test_high_on_ten_changes(self):
        changes = [{"path": f"jobs.job{i}", "type": "ADDED", "old": None, "new": "blue"}
                   for i in range(10)]
        self.assertEqual(_severity(changes), "HIGH")

    def test_medium_on_five_changes(self):
        changes = [{"path": f"jobs.job{i}", "type": "ADDED", "old": None, "new": "blue"}
                   for i in range(5)]
        self.assertEqual(_severity(changes), "MEDIUM")

    def test_low_on_single_noncritical(self):
        changes = [{"path": "system.quietPeriod", "type": "MODIFIED", "old": 5, "new": 10}]
        self.assertEqual(_severity(changes), "LOW")


class TestBaselineIO(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()

    def test_save_and_load(self):
        save_baseline(BASE, "prod", self.tmpdir)
        snap = load_baseline("prod", self.tmpdir)
        self.assertIsNotNone(snap)
        self.assertEqual(snap["config"], BASE)
        self.assertEqual(snap["label"], "prod")
        self.assertIn("saved_at", snap)
        self.assertIn("checksum", snap)

    def test_load_missing_returns_none(self):
        self.assertIsNone(load_baseline("ghost", self.tmpdir))

    def test_list_baselines(self):
        save_baseline(BASE, "a", self.tmpdir)
        save_baseline(BASE, "b", self.tmpdir)
        labels = list_baselines(self.tmpdir)
        self.assertIn("a", labels)
        self.assertIn("b", labels)

    def test_delete_baseline(self):
        save_baseline(BASE, "to-delete", self.tmpdir)
        self.assertTrue(delete_baseline("to-delete", self.tmpdir))
        self.assertIsNone(load_baseline("to-delete", self.tmpdir))

    def test_delete_missing_returns_false(self):
        self.assertFalse(delete_baseline("nonexistent", self.tmpdir))


class TestDetect(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        save_baseline(BASE, "test", self.tmpdir)

    def test_no_drift_on_identical(self):
        report = detect(copy.deepcopy(BASE), "test", self.tmpdir)
        self.assertFalse(report["has_drift"])
        self.assertEqual(report["severity"], "NONE")
        self.assertEqual(report["count"], 0)
        self.assertEqual(report["baseline_checksum"], report["current_checksum"])

    def test_drift_detected_on_change(self):
        curr = copy.deepcopy(BASE)
        curr["system"]["numExecutors"] = 99
        report = detect(curr, "test", self.tmpdir)
        self.assertTrue(report["has_drift"])
        self.assertEqual(report["severity"], "CRITICAL")
        self.assertEqual(report["count"], 1)
        self.assertNotEqual(report["baseline_checksum"], report["current_checksum"])

    def test_missing_baseline_returns_safe_report(self):
        report = detect(BASE, "no-such-label", self.tmpdir)
        self.assertFalse(report["has_drift"])
        self.assertIn("No baseline", report["summary"])

    def test_multiple_changes_counted(self):
        curr = copy.deepcopy(BASE)
        curr["system"]["quietPeriod"] = 99
        curr["plugins"]["git"]["version"] = "99.0"
        curr["nodes"]["new-agent"] = {"offline": False, "numExecutors": 2}
        report = detect(curr, "test", self.tmpdir)
        self.assertTrue(report["has_drift"])
        self.assertGreaterEqual(report["count"], 3)

    def test_report_has_all_required_fields(self):
        report = detect(BASE, "test", self.tmpdir)
        for field in ["has_drift","severity","changes","count","label",
                      "saved_at","checked_at","baseline_checksum","current_checksum","summary"]:
            self.assertIn(field, report)


class TestMockJenkins(unittest.TestCase):
    def setUp(self):
        self.client = MockJenkinsClient()

    def test_ping_returns_true(self):
        self.assertTrue(self.client.ping())

    def test_get_config_has_required_keys(self):
        config = self.client.get_config()
        for key in ["system", "plugins", "nodes", "jobs", "views"]:
            self.assertIn(key, config)

    def test_system_has_numExecutors(self):
        config = self.client.get_config()
        self.assertIn("numExecutors", config["system"])

    def test_plugins_are_dicts(self):
        config = self.client.get_config()
        for name, info in config["plugins"].items():
            self.assertIn("version", info)
            self.assertIn("active",  info)

    def test_mock_config_is_stable(self):
        """Same call twice returns identical config (needed for consistent testing)."""
        c1 = self.client.get_config()
        c2 = self.client.get_config()
        self.assertEqual(c1, c2)


class TestAlertThreshold(unittest.TestCase):
    def test_critical_meets_low_threshold(self):
        self.assertTrue(_meets_threshold("CRITICAL", "LOW"))

    def test_low_does_not_meet_high_threshold(self):
        self.assertFalse(_meets_threshold("LOW", "HIGH"))

    def test_equal_severity_meets_threshold(self):
        self.assertTrue(_meets_threshold("MEDIUM", "MEDIUM"))

    def test_none_never_meets_low_threshold(self):
        self.assertFalse(_meets_threshold("NONE", "LOW"))


class TestFlaskAPI(unittest.TestCase):
    """Integration tests using Flask test client. No server needed."""

    def setUp(self):
        import app as flask_app_module
        flask_app_module.app.config["TESTING"] = True
        flask_app_module.BASELINES_DIR = tempfile.mkdtemp()
        self.client = flask_app_module.app.test_client()
        self.app_module = flask_app_module

    def test_health(self):
        r = self.client.get("/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(json.loads(r.data)["status"], "ok")

    def test_status(self):
        r = self.client.get("/status")
        self.assertEqual(r.status_code, 200)
        d = json.loads(r.data)
        self.assertIn("jenkins_reachable", d)
        self.assertTrue(d["mock_mode"])

    def test_save_baseline_api(self):
        r = self.client.post("/api/baseline?label=test-api")
        self.assertEqual(r.status_code, 201)
        d = json.loads(r.data)
        self.assertIn("saved", d["message"])

    def test_list_baselines(self):
        self.client.post("/api/baseline?label=list-test")
        r = self.client.get("/api/baselines")
        self.assertEqual(r.status_code, 200)
        self.assertIn("list-test", json.loads(r.data)["baselines"])

    def test_detect_no_baseline(self):
        r = self.client.get("/api/detect?label=nonexistent")
        self.assertEqual(r.status_code, 200)
        d = json.loads(r.data)
        self.assertFalse(d["has_drift"])
        self.assertIn("No baseline", d["summary"])

    def test_detect_after_save(self):
        self.client.post("/api/baseline?label=detect-test")
        r = self.client.get("/api/detect?label=detect-test")
        self.assertEqual(r.status_code, 200)
        d = json.loads(r.data)
        self.assertFalse(d["has_drift"])  # just saved — should match

    def test_delete_baseline(self):
        self.client.post("/api/baseline?label=to-del")
        r = self.client.delete("/api/baseline/to-del")
        self.assertEqual(r.status_code, 200)

    def test_delete_missing_baseline(self):
        r = self.client.delete("/api/baseline/ghost")
        self.assertEqual(r.status_code, 404)

    def test_history_endpoint(self):
        r = self.client.get("/history")
        self.assertEqual(r.status_code, 200)
        d = json.loads(r.data)
        self.assertIn("history", d)
        self.assertIn("total", d)

    def test_dashboard_returns_html(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertIn(b"Jenkins Drift Detector", r.data)

    def test_report_returns_html(self):
        self.client.post("/api/baseline?label=rpt")
        r = self.client.get("/report?label=rpt")
        self.assertEqual(r.status_code, 200)
        self.assertIn(b"Drift Report", r.data)


if __name__ == "__main__":
    unittest.main(verbosity=2)
