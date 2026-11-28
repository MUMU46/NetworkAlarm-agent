# -*- coding: utf-8 -*-
"""sop_web HTTP 集成测试 (真实起服, token 认证 / 存活探针 / 请求体上限 / API 冒烟)。"""
import http.client
import json
import os
import socket
import subprocess
import sys
import time
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_TOKEN = "test-token-abc123"


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless((_ROOT / "tools/sop_graph/alarm_index.json").is_file(),
                     "缺少 alarm_index.json (先跑 sop_graph_build)")
class TestWebServer(unittest.TestCase):
    proc = None
    port = None

    @classmethod
    def setUpClass(cls):
        cls.port = _free_port()
        env = dict(os.environ)
        env["SOP_LLM_CONFIG"] = "/nonexistent/llm_config.json"  # 隔离本机配置
        env["LLM_API_KEY"] = ""
        cls.proc = subprocess.Popen(
            [sys.executable, str(_ROOT / "tools/sop_web.py"),
             "--no-open", "--port", str(cls.port), "--token", _TOKEN],
            cwd=str(_ROOT), env=env,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        # 等待就绪
        for _ in range(100):
            try:
                c = http.client.HTTPConnection("127.0.0.1", cls.port, timeout=2)
                c.request("GET", "/healthz", headers={"Authorization": "Bearer " + _TOKEN})
                r = c.getresponse()
                if r.status == 200:
                    r.read()
                    c.close()
                    break
                r.read(); c.close()
            except OSError:
                time.sleep(0.15)
        else:
            raise RuntimeError("sop_web 启动超时")

    @classmethod
    def tearDownClass(cls):
        if cls.proc:
            cls.proc.terminate()
            cls.proc.wait(timeout=10)

    def _get(self, path, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        c.request("GET", path, headers=headers or {})
        r = c.getresponse()
        body = r.read()
        c.close()
        return r.status, body

    def _post(self, path, payload=None, headers=None):
        data = json.dumps(payload or {}).encode()
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("POST", path, body=data,
                  headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + _TOKEN}
                          if "Authorization" not in (headers or {}) else {})})
        r = c.getresponse()
        body = r.read()
        c.close()
        return r.status, body

    def test_auth_required(self):
        status, body = self._get("/healthz")
        self.assertEqual(status, 401)
        self.assertIn("未授权", body.decode())

    def test_auth_query_param(self):
        status, body = self._get("/healthz?token=" + _TOKEN)
        self.assertEqual(status, 200)
        j = json.loads(body)
        self.assertEqual(j["status"], "ok")
        self.assertIn("version", j)
        self.assertGreater(j["sops"], 0)

    def test_healthz_and_meta(self):
        status, body = self._get("/healthz", {"Authorization": "Bearer " + _TOKEN})
        self.assertEqual(status, 200)
        j = json.loads(body)
        self.assertEqual(j["status"], "ok")
        self.assertIn("version", j)
        status, body = self._get("/api/meta", {"Authorization": "Bearer " + _TOKEN})
        self.assertEqual(status, 200)
        j = json.loads(body)
        self.assertGreater(j["alarms"], 0)
        self.assertIn("llm", j)

    def test_diagnose_api(self):
        status, body = self._post("/api/diagnose", {"alarms": "OTU_LOF,ODU_AIS"})
        self.assertEqual(status, 200)
        j = json.loads(body)
        self.assertTrue(j["candidates"])

    def test_wizard_roundtrip(self):
        status, body = self._post("/api/wizard/new", {"alarm": "OTU_LOF"})
        self.assertEqual(status, 200)
        w = json.loads(body)
        self.assertIn("session_id", w)
        status, body = self._post("/api/wizard/answer",
                                  {"session_id": w["session_id"], "choice": "q"})
        self.assertEqual(status, 200)
        a = json.loads(body)
        self.assertEqual(a["terminal"], "ABORTED")

    def test_body_too_large_413(self):
        big = b"x" * 1_100_000
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("POST", "/api/diagnose", body=big,
                  headers={"Content-Type": "application/json",
                           "Authorization": "Bearer " + _TOKEN})
        r = c.getresponse()
        self.assertEqual(r.status, 413)
        r.read()
        c.close()

    def test_api_docs_viewer(self):
        status, body = self._get("/api/docs", {"Authorization": "Bearer " + _TOKEN})
        self.assertEqual(status, 200)
        self.assertIn("API", body.decode())

    def test_openapi_spec(self):
        status, body = self._get("/docs/api/openapi.json", {"Authorization": "Bearer " + _TOKEN})
        self.assertEqual(status, 200)
        j = json.loads(body)
        self.assertEqual(j["openapi"], "3.0.3")
        self.assertIn("/api/wizard/new", j["paths"])

    def test_unknown_path_404(self):
        status, body = self._get("/no/such/path", {"Authorization": "Bearer " + _TOKEN})
        self.assertEqual(status, 404)

    def test_bad_json_400(self):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        c.request("POST", "/api/diagnose", body=b"{not json",
                  headers={"Content-Type": "application/json",
                           "Authorization": "Bearer " + _TOKEN})
        r = c.getresponse()
        self.assertEqual(r.status, 400)
        r.read()
        c.close()

    def test_wizard_peek_roundtrip(self):
        _, body = self._post("/api/wizard/new", {"alarm": "OTU_LOF"})
        sid = json.loads(body)["session_id"]
        status, body = self._post("/api/wizard/peek", {"session_id": sid})
        self.assertEqual(status, 200)
        j = json.loads(body)
        self.assertIn("peek", j)
        self.assertIn("sop_meta", j)
        self.assertEqual(j["sop_meta"]["sop_id"], "SOP-OTU_LOF-OTU帧丢失告警处理")

    def test_peek_unknown_session(self):
        _, body = self._post("/api/wizard/peek", {"session_id": "ghost"})
        j = json.loads(body)
        self.assertEqual(j.get("code"), "SESSION_EXPIRED")


if __name__ == "__main__":
    unittest.main()
