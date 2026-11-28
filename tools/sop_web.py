#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sop_web.py — 告警故障处理系统 Web UI (标准库 http.server, 零依赖, OTN+POTN+FonsWeaver)。

启动: python3 tools/sop_web.py -start [--port 8600] [--host 127.0.0.1] [--no-open]   (无动作参数时默认启动)
停止: python3 tools/sop_web.py -stop [--port 8600] [--host 127.0.0.1]                 (向 /api/shutdown 发请求)
浏览器访问 http://127.0.0.1:8600

端点 (全部薄包 tools/sop_api.py, 本文件不含引擎逻辑):
  GET  /                     → 页面 (tools/sop_web.html, --token 时注入 AUTH_TOKEN)
  GET  /healthz              → {status, version, sops, alarms} 轻量存活探针
  GET  /api/meta             → {version, sops, alarms, fingerprints, llm{configured,source,model}}
  POST /api/analyze  {text}  → 纯告警代码 → diagnose; 含中文 → assistant(自然语言)
  POST /api/assistant {text} → assistant (强制自然语言路径)
  POST /api/diagnose {alarms:"A,B"} → diagnose
  POST /api/wizard/new    {alarm, choice?}  → wizard_new (choice 省略且多命中时返回 choices)
  POST /api/wizard/answer {session_id, choice} → wizard_answer
  POST /api/wizard/peek   {session_id} → wizard_peek (只读当前视图)
                                 choice: "1"|"b"|"q"|{"action_clear": true/false}
  GET  /api/shutdown         → 停止服务 (-stop 专用; 仅允许本机回环地址调用, 不校验 token)

生产加固:
  --token <t>  启用 Bearer 认证 (请求头 Authorization: Bearer <t> 或 URL ?token=<t>)
  POST 请求体上限 1MB (413), 每 IP 60s 120 次 POST (429), 会话 30 分钟 TTL (sop_api)
  /healthz 探针; 日志不记录查询串 (防 token 泄漏)

红线: 路由全在 sop_api/WizardEngine (服务端确定性引擎), 页面只渲染 JSON 不做决策;
LLM 仅 assistant 路径使用 (输入理解) 与 /api/report/cause (原因总结), 无 key 自动正则回退。
"""

import argparse
import json
import re
import secrets
import sys
import threading
import time
import traceback
import uuid
import webbrowser
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "tools"))

import sop_api as api  # noqa: E402
from sop_assistant import llm_config  # noqa: E402
from sop_diagnose import parse_alarms  # noqa: E402

_PAGE = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
_CJK = re.compile(r"[\u4e00-\u9fff]")
_WIZ_LOCK = threading.Lock()  # WizardEngine 有状态, 向导调用串行化

SERVER_VERSION = "3.0.0"

# ---- 生产加固 ----
_MAX_BODY = 1_000_000                 # POST 请求体上限 1MB
_RATE_LIMIT = (120, 60)               # 每 IP 60 秒最多 120 次 POST (token bucket 简化实现)
_rate_hits = {}                       # ip -> deque[timestamp]
_rate_lock = threading.Lock()


def _rate_ok(ip):
    """简易速率限制: 每 IP 滑动窗口计数; 表过大时惰性收缩防内存增长。"""
    now = time.time()
    with _rate_lock:
        if len(_rate_hits) > 10000:
            stale = [k for k, q in _rate_hits.items() if not q or now - q[-1] > _RATE_LIMIT[1]]
            for k in stale:
                _rate_hits.pop(k, None)
        q = _rate_hits.setdefault(ip, deque())
        while q and now - q[0] > _RATE_LIMIT[1]:
            q.popleft()
        if len(q) >= _RATE_LIMIT[0]:
            return False
        q.append(now)
        return True


class ApiError(Exception):
    pass


def _need(body, key):
    v = str(body.get(key) or "").strip()
    if not v:
        raise ApiError(f"缺少参数 {key}")
    return v


_PROBE = {"at": 0.0}   # 主动探测节流 (至少间隔 15s)


def _probe_llm():
    """轻量连通探测: GET {base}/models, 2s 超时。返回 (ok, err)。"""
    import time
    import urllib.error
    from sop_assistant import _norm_base
    key, base, _, _ = llm_config()
    if not key:
        return False, "未配置密钥"
    now = time.time()
    if now - _PROBE["at"] < 15:      # 节流: 15s 内不重复探测
        return None, ""
    _PROBE["at"] = now
    try:
        from sop_assistant import _norm_base, ssl_context
        req = urllib.request.Request(_norm_base(base) + "/models",
                                     headers={"Authorization": f"Bearer {key}"})
        with urllib.request.urlopen(req, timeout=2, context=ssl_context()) as r:
            return (r.status == 200), ""
    except Exception as e:
        return False, str(e)[:60]


def _healthz():
    """轻量存活探针: 数据加载状态 + 规模, 不做 LLM 探测。"""
    index = api._index()
    return {"status": "ok", "version": SERVER_VERSION,
            "sops": len(index.get("sops", {})), "alarms": len(index.get("alarms", {}))}


def _meta():
    index = api._index()
    key, _, model, source = llm_config()
    from sop_assistant import llm_state
    st = llm_state()
    # 状态语义:
    #   none      未配置密钥
    #   ok        最近真实调用成功
    #   fail      最近真实调用失败
    #   reachable 无近期调用记录(>2min 或从未)但主动探测可达 (服务在, 未验证 chat)
    #   untested  无近期调用且探测不可达/探测失败
    if not key:
        status, err = "none", ""
    elif st["ok"] is True:
        status, err = "ok", ""
    elif st["ok"] is False:
        status, err = "fail", st.get("err", "")
    else:
        # 无近期真实调用: 被动探测 (距上次调用 >2min 或从未)
        stale = (st.get("age") is None) or (st.get("age", 0) > 60)
        probed, perr = _probe_llm() if stale else (None, "")
        if probed is True:
            status, err = "reachable", ""
        elif probed is False:
            status, err = "fail", perr
        else:
            status, err = "untested", ""
    stats = {}
    sp = _ROOT / "tools/sop_graph/stats.json"
    if sp.is_file():
        try:
            stats = json.loads(sp.read_text(encoding="utf-8"))
        except Exception:
            stats = {}
    return {
        "version": SERVER_VERSION,
        "sops": len(index.get("sops", {})),
        "alarms": len(index.get("alarms", {})),
        "severity": {
            "covered": len(index.get("severity", {})),
            "total": len(index.get("alarms", {})),
        },
        "stats": stats,
        "fingerprints": len(api._load_fingerprints().get("entries", [])),
        "llm": {"configured": bool(key), "source": source, "model": model,
                "status": status, "err": err,
                "age": st.get("age")},
    }


def _sop_info(sop_id):
    """SOP 全文 + 流程图定位信息 (供页面关联查看)。三库注册表化 (2026-08-27)。"""
    from sop_wizard import load_sop
    import kb_registry
    try:
        g = load_sop(sop_id)
    except FileNotFoundError:
        return {"error": f"未找到 SOP: {sop_id}", "code": "SOP_NOT_FOUND"}
    code = g["meta"]["alarms"][0] if g["meta"]["alarms"] else sop_id
    # 三库语义 (2026-08-27): 图所在库(lib_of_graph)优先取正文; 先精确同名,
    # 再放宽同码前缀 —— 防止 'SOP-X' 的 CT 图误挂 'SOP-X-中文' 的 OTN 正文
    lib0 = kb_registry.lib_of_graph(sop_id)
    ordered = ([lib0] if lib0 else []) + [l for l in kb_registry.LIBS if l is not lib0]
    for lib in ordered:
        d = kb_registry.md_dir_path(lib)
        hits = sorted(d.glob(f"{sop_id}.md"))
        if not hits:
            hits = sorted(d.glob(f"SOP-{code}*.md"))
        if hits:
            md = hits[0].read_text(encoding="utf-8")
            tag = lib["tag"]
            pages = g["meta"].get("flow_pages")
            if tag == "OTN" and not pages:
                # OTN 库 flow_pages 缺省即主文件 (无 page_prefix 默认页名机制)
                flow = {"file": lib["drawio_file"],
                        "dir": f"{lib['vault']}/{lib['flow_subdir']}",
                        "pages": []}
            else:
                flow = {"file": lib["drawio_file"],
                        "dir": f"{lib['vault']}/{lib['flow_subdir']}",
                        "pages": pages or [kb_registry.default_flow_page(lib, code)]}
            return {
                "sop_id": sop_id, "title": g["meta"]["title"],
                "alarms": g["meta"]["alarms"], "library": tag,
                "markdown": md,
                "flow": flow,
                "source": g["meta"].get("source", ""),
            }
    return {"error": f"未找到 SOP 文件: {sop_id}", "code": "SOP_NOT_FOUND"}


def _analyze(body):
    """输入分流: 含中文 → 自然语言 assistant; 否则按告警代码 diagnose。"""
    text = _need(body, "text")
    if _CJK.search(text):
        return api.assistant(text)
    return api.diagnose(parse_alarms(text))


def _wizard_new(body):
    alarm = _need(body, "alarm")
    choice = body.get("choice")
    return api.wizard_new(alarm, int(choice) if choice is not None else None)


def _wizard_answer(body):
    sid = _need(body, "session_id")
    with _WIZ_LOCK:
        return api.wizard_answer(sid, body.get("choice", "1"))


def _wizard_peek(body):
    sid = _need(body, "session_id")
    with _WIZ_LOCK:
        return api.wizard_peek(sid)


_TERM_HUMAN = {
    "END_OK": "告警已消除，处理完成",
    "VERIFY": "告警已消除，进入第 6 节验证阶段",
    "END_ESCALATE": "告警仍未消除，已升级售后（根因尚未定位）",
    "SECTION5": "转入第 5 节旁路排查",
    "END_NOP": "该告警为正常提示，无需处理",
    "ABORTED": "处理中止",
}


def _report_cause(body):
    """基于处理轨迹的原因总结 (LLM, 只基于给定轨迹不编造; 无 key/失败 → cause=None)。"""
    from sop_assistant import llm_chat, llm_config
    if not llm_config()[0]:
        return {"cause": None}
    title = str(body.get("title") or "")
    alarms = [str(a) for a in (body.get("alarms") or [])]
    trace = body.get("trace") or []
    terminal = str(body.get("terminal") or "")
    lines = []
    for t in trace:
        line = f"{t.get('step','')}: {t.get('cond','')}"
        if t.get("actions"):
            line += " | 操作: " + str(t["actions"]).replace("\n", "；")
        if t.get("to"):
            line += f" → {t.get('to')}"
        lines.append(line)
    result = _TERM_HUMAN.get(terminal, terminal)
    prompt = (f"告警: {', '.join(alarms)} ({title})。\n处理结果（由步骤图引擎判定）: {result}。\n"
              "处理轨迹:\n" + "\n".join(lines))
    out = llm_chat([
        {"role": "system",
         "content": "你是烽火 OTN 维护专家。基于给定的处理轨迹，用两到三句话总结原因分析："
                    "从现象到排查过程，说明最终在哪一步告警消除（或升级），根因指向什么。"
                    "只基于轨迹内容，不得臆造轨迹之外的步骤、操作或结论。"
                    "处理结果以「处理结果」一行为准——若结果未消除/升级，必须说明告警仍存在、"
                    "根因尚未定位，严禁声称告警已消除。输出纯文本。"},
        {"role": "user", "content": prompt}])
    return {"cause": out.strip() if out else None}


_POST_ROUTES = {
    "/api/analyze": _analyze,
    "/api/assistant": lambda b: api.assistant(_need(b, "text")),
    "/api/diagnose": lambda b: api.diagnose(parse_alarms(_need(b, "alarms"))),
    "/api/wizard/new": _wizard_new,
    "/api/wizard/answer": _wizard_answer,
    "/api/wizard/peek": _wizard_peek,
    "/api/report/cause": _report_cause,
}


class Handler(BaseHTTPRequestHandler):
    server_version = f"AlarmFaultSys/{SERVER_VERSION}"

    def _authed(self):
        """--token 模式: 校验 Authorization: Bearer <token> 或查询串 ?token= (常量时间比较)。"""
        token = getattr(self.server, "token", "")
        if not token:
            return True
        auth = self.headers.get("Authorization", "")
        if secrets.compare_digest(auth, f"Bearer {token}") or secrets.compare_digest(auth, token):
            return True
        from urllib.parse import urlparse, parse_qs
        q = parse_qs(urlparse(self.path).query).get("token", [""])[0]
        return secrets.compare_digest(q, token)

    def __init__(self, *a, **kw):
        self._req_id = uuid.uuid4().hex[:8]
        self._t0 = time.time()
        super().__init__(*a, **kw)

    def _send(self, code, ctype, payload):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("X-Content-Type-Options", "nosniff")
        # 2026-09-03: text/html 一并 no-store —— 页面改版重启服务后浏览器仍可能用缓存旧页
        # (走查复现实测踩坑), 本机工具无缓存收益
        if ctype.startswith("application/json") or ctype.startswith("text/html"):
            self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def _json(self, code, obj):
        self._send(code, "application/json; charset=utf-8",
                   json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def _shutdown(self):
        """-stop 专用关闭入口: 仅本机回环地址可调用 (回环即本机管理员, 不再校验 token)。
        shutdown() 在独立线程里执行, 先应答再退出, 客户端能收到 200。"""
        ip = self.client_address[0]
        if ip not in ("127.0.0.1", "::1") and not ip.startswith("127."):
            self._json(403, {"error": "关闭请求仅允许本机回环地址发起", "code": "FORBIDDEN"})
            return
        print("收到本机关闭请求 (/api/shutdown), 服务即将退出…")
        threading.Thread(target=self.server.shutdown, daemon=True).start()
        self._json(200, {"status": "shutting_down"})

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/api/shutdown":
            self._shutdown()
            return
        if not self._authed():
            self._send(401, "application/json; charset=utf-8",
                       json.dumps({"error": "未授权: 缺少或错误的 Bearer token",
                                   "code": "UNAUTHORIZED"},
                                  ensure_ascii=False).encode("utf-8"))
            return
        if path in ("/", "/index.html"):
            token = getattr(self.server, "token", "")
            page = _PAGE if not token else _PAGE.replace(
                "const AUTH_TOKEN=null;/*__AUTH_TOKEN__*/",
                "const AUTH_TOKEN=" + json.dumps(token) + ";")
            self._send(200, "text/html; charset=utf-8", page.encode("utf-8"))
        elif path == "/healthz":
            self._json(200, _healthz())
        elif path == "/api/docs":
            vp = _ROOT / "docs/api/viewer.html"
            self._send(200, "text/html; charset=utf-8",
                       vp.read_text(encoding="utf-8").encode("utf-8") if vp.is_file()
                       else b"<!DOCTYPE html><meta charset=utf-8><title>docs</title>viewer.html missing")
        elif path == "/docs/api/openapi.json":
            sp = _ROOT / "docs/api/openapi.json"
            if sp.is_file():
                self._json(200, json.loads(sp.read_text(encoding="utf-8")))
            else:
                self._json(404, {"error": "openapi.json 不存在", "code": "NOT_FOUND"})
        elif path == "/api/meta":
            self._json(200, _meta())
        elif path.startswith("/api/sop/"):
            from urllib.parse import unquote
            self._json(200, _sop_info(unquote(path[len("/api/sop/"):])))
        elif path.startswith("/api/flow/"):
            from urllib.parse import unquote, parse_qs, urlparse
            q = parse_qs(urlparse(self.path).query)
            from flow_mermaid import flow_graph
            alarm = unquote(path[len("/api/flow/"):])
            self._json(200, flow_graph(
                alarm, page=q.get("page", [None])[0],
                main_only=q.get("main") == ["1"],
                all_pages=q.get("all") == ["1"],
                theme=q.get("theme", ["light"])[0],
                sop=q.get("sop", [None])[0],
                direction=(q.get("dir", ["TD"])[0] or "TD").upper(),
                step=q.get("step", [None])[0]))   # 2026-08-21: 向导当前步骤 → 定位子流程页
        elif path.startswith("/static/"):
            import mimetypes
            sp = (_ROOT / "tools/static" / path[len("/static/"):]).resolve()
            if (str(sp).startswith(str((_ROOT / "tools/static").resolve()))
                    and sp.is_file()):
                ctype = mimetypes.guess_type(str(sp))[0] or "application/octet-stream"
                self._send(200, ctype, sp.read_bytes())
            else:
                self._json(404, {"error": f"静态资源不存在 {path}", "code": "NOT_FOUND"})
        else:
            self._json(404, {"error": f"未知路径 {self.path}", "code": "NOT_FOUND"})

    def do_POST(self):
        if not self._authed():
            self._send(401, "application/json; charset=utf-8",
                       json.dumps({"error": "未授权: 缺少或错误的 Bearer token",
                                   "code": "UNAUTHORIZED"},
                                  ensure_ascii=False).encode("utf-8"))
            return
        n = int(self.headers.get("Content-Length") or 0)
        if n > _MAX_BODY:
            self.rfile.read(n)  # 排空超限请求体, 避免客户端 BrokenPipe
            self._json(413, {"error": f"请求体超过上限 {_MAX_BODY} 字节",
                             "code": "PAYLOAD_TOO_LARGE"})
            return
        # 本机回环豁免限流 (sop_audit HTTP 模式/页面自测为本机高频调用); LAN 客户端仍受限
        ip = self.client_address[0]
        if ip not in ("127.0.0.1", "::1") and not _rate_ok(ip):
            self._json(429, {"error": "请求过于频繁, 请稍后再试", "code": "RATE_LIMITED"})
            return
        route = _POST_ROUTES.get(self.path)
        if not route:
            self._json(404, {"error": f"未知路径 {self.path}", "code": "NOT_FOUND"})
            return
        try:
            self._json(200, route(self._json_body(n)))
        except ApiError as e:
            self._json(400, {"error": str(e), "code": "BAD_REQUEST"})
        except Exception:
            traceback.print_exc()
            self._json(500, {"error": "服务器内部错误（详见服务端日志）",
                             "code": "INTERNAL_ERROR"})

    def _json_body(self, n=None):
        n = n if n is not None else int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b"{}"
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception:
            raise ApiError("请求体不是合法 JSON")

    def log_request(self, code="-", size="-"):
        """C1 结构化访问日志: 每请求一行 JSON (ts/req_id/ip/方法/路径/状态/字节/耗时)。"""
        rec = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "req_id": getattr(self, "_req_id", "-"),
            "ip": self.client_address[0],
            "method": self.command,
            # 查询串可能携带 ?token= 密钥, 日志只记路径
            "path": self.path.split("?", 1)[0],
            "status": code,
            "bytes": size,
            "duration_ms": round((time.time() - getattr(self, "_t0", time.time())) * 1000, 1),
        }
        sys.stderr.write(json.dumps(rec, ensure_ascii=False) + "\n")


def _stop_service(host, port):
    """-stop: 向运行中的服务发 /api/shutdown 请求, 让 serve_forever 优雅退出。"""
    import urllib.error
    import urllib.request
    url = f"http://{host}:{port}/api/shutdown"
    try:
        with urllib.request.urlopen(url, timeout=5) as resp:
            print(f"已发送停止请求 {url} → HTTP {resp.status}, 服务正在退出。")
    except urllib.error.HTTPError as e:
        sys.exit(f"停止失败: HTTP {e.code} {e.reason} (服务在运行但拒绝关闭请求, 仅本机回环可关)")
    except Exception as e:
        sys.exit(f"停止失败: {e} (服务未在运行, 或 --host/--port 与启动时不一致)")


def main():
    ap = argparse.ArgumentParser(description="告警故障处理系统 Web UI")
    ap.add_argument("-start", "--start", action="store_true", help="启动服务 (默认动作)")
    ap.add_argument("-stop", "--stop", action="store_true", help="关闭已在运行的服务 (向 /api/shutdown 发请求)")
    ap.add_argument("--host", default="127.0.0.1", help="绑定地址 (默认 127.0.0.1; 局域网用 0.0.0.0)")
    ap.add_argument("--port", type=int, default=8600, help="端口 (默认 8600)")
    ap.add_argument("--no-open", action="store_true", help="不自动打开浏览器")
    ap.add_argument("--token", default="", help="启用 Bearer token 认证 (局域网共享时推荐)")
    args = ap.parse_args()

    if args.stop:
        _stop_service(args.host, args.port)
        return

    api._index()  # 预热, 避免首个请求慢
    try:
        srv = ThreadingHTTPServer((args.host, args.port), Handler)
    except OSError as e:
        sys.exit(f"启动失败: {e}（端口被占用可换 --port）")
    srv.token = args.token or ""
    host = "127.0.0.1" if args.host in ("0.0.0.0", "") else args.host
    url = f"http://{host}:{args.port}/"
    print(f"告警故障处理系统已启动: {url}  (版本 {SERVER_VERSION})")
    if srv.token:
        print(f"已启用 token 认证: 浏览器地址栏携带 ?token={srv.token} 或请求头 Authorization: Bearer <token>")
    print("停止方式: Ctrl+C, 或另开终端运行 python3 tools/sop_web.py -stop。页面纯本地渲染, 路由由确定性步骤图引擎驱动。")
    if not args.no_open:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。")
    finally:
        srv.server_close()  # 释放监听端口 (shutdown 路径由 -stop 端收到 200 后进程自然退出)


if __name__ == "__main__":
    main()
