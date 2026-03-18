"""
Jenkins Client
Fetches live config from Jenkins REST API.
MockJenkinsClient lets you run everything without a real Jenkins.
"""

import base64
import json
from typing import Dict, List, Optional
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError


class JenkinsClient:
    def __init__(self, url: str, username: str = "", token: str = "", timeout: int = 10):
        self.url     = url.rstrip("/")
        self.timeout = timeout
        self._auth   = None
        if username and token:
            creds      = base64.b64encode(f"{username}:{token}".encode()).decode()
            self._auth = f"Basic {creds}"

    def ping(self) -> bool:
        try:
            self._get("/api/json?tree=numExecutors")
            return True
        except Exception:
            return False

    def get_config(self) -> Dict:
        info    = self._get("/api/json?tree=numExecutors,mode,useSecurity,quietPeriod,"
                            "slaveAgentPort,views[name],jobs[name,color],"
                            "nodeDescription,scmCheckoutRetryCount")
        plugins = self._get_plugins()
        nodes   = self._get_nodes()
        return {
            "system": {
                "numExecutors":          info.get("numExecutors"),
                "mode":                  info.get("mode"),
                "useSecurity":           info.get("useSecurity"),
                "quietPeriod":           info.get("quietPeriod"),
                "slaveAgentPort":        info.get("slaveAgentPort"),
                "scmCheckoutRetryCount": info.get("scmCheckoutRetryCount"),
            },
            "views":   sorted([v["name"] for v in info.get("views", [])]),
            "jobs":    {j["name"]: j.get("color", "notbuilt") for j in info.get("jobs", [])},
            "plugins": plugins,
            "nodes":   nodes,
        }

    def _get_plugins(self) -> Dict:
        try:
            data = self._get("/pluginManager/api/json?depth=1"
                             "&tree=plugins[shortName,version,active,enabled]")
            return {p["shortName"]: {"version": p.get("version"),
                                     "active":  p.get("active"),
                                     "enabled": p.get("enabled")}
                    for p in data.get("plugins", [])}
        except Exception:
            return {}

    def _get_nodes(self) -> Dict:
        try:
            data = self._get("/computer/api/json?tree=computer[displayName,offline,numExecutors]")
            return {n["displayName"]: {"offline":      n.get("offline"),
                                       "numExecutors": n.get("numExecutors")}
                    for n in data.get("computer", [])}
        except Exception:
            return {}

    def _get(self, path: str) -> Dict:
        req = Request(f"{self.url}{path}")
        if self._auth:
            req.add_header("Authorization", self._auth)
        with urlopen(req, timeout=self.timeout) as r:
            return json.loads(r.read().decode())


class MockJenkinsClient:
    """
    Returns realistic fake data.
    Use this when you don't have a live Jenkins — the whole app works perfectly.
    Set JENKINS_MOCK=true (default) to use this.
    """

    def ping(self) -> bool:
        return True

    def get_config(self) -> Dict:
        return {
            "system": {
                "numExecutors":          16,
                "mode":                  "NORMAL",
                "useSecurity":           True,
                "quietPeriod":           5,
                "slaveAgentPort":        50000,
                "scmCheckoutRetryCount": 0,
            },
            "views":  ["All", "Production", "Staging"],
            "jobs": {
                "build-app":      "blue",
                "deploy-staging": "blue",
                "deploy-prod":    "notbuilt",
                "run-tests":      "blue",
                "nightly-scan":   "yellow",
            },
            "plugins": {
                "git":          {"version": "4.11.5",  "active": True, "enabled": True},
                "docker-plugin":{"version": "1.2.10",  "active": True, "enabled": True},
                "pipeline":     {"version": "2.7",     "active": True, "enabled": True},
                "credentials":  {"version": "2.6.2",   "active": True, "enabled": True},
                "matrix-auth":  {"version": "3.1.5",   "active": True, "enabled": True},
            },
            "nodes": {
                "master":  {"offline": False, "numExecutors": 2},
                "agent-1": {"offline": False, "numExecutors": 4},
                "agent-2": {"offline": True,  "numExecutors": 4},
            },
        }
