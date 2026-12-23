#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
国内节点探针服务（零第三方依赖：stdlib + ffmpeg/ffprobe）。

部署在任意国内节点（阿里云函数计算 FC / 腾讯云 SCF / 国内 VPS），
让 IPTV 测速视角 = 国内用户视角，而不是 GitHub 美国 runner 视角。

接口：
  GET  /health                 → {"ok": true}
  POST /probe                  → 批量测速
      body: {"token": "...", "urls": ["..."], "cfg": {"timeout":8,"test_duration":4,"min_bytes":8192}}
      header 鉴权: X-Probe-Token 或 body.token（二选一）
      返回: {"results": {"<url>": {...}}}
  POST /probe/one              → 单条测速（调试用）

安全：
  - 必须设置环境变量 CN_PROBE_TOKEN，未设置时拒绝服务；
  - 单次请求 URL 数上限 5000，避免把服务打爆；
  - 全局限流：并发探测上限 64。

运行（本地/容器）：
  CN_PROBE_TOKEN=xxx python3 deploy/cn-probe/server.py --port 8080 --threads 24
"""

import argparse
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

_here = os.path.dirname(os.path.abspath(__file__))
for cand in (os.path.join(_here, "..", "..", "scripts"),   # 仓库内直接运行
             os.path.join(_here, "scripts")):               # 容器内 /app 布局
    if os.path.isdir(cand):
        sys.path.insert(0, cand)
from probe_lib import DEFAULT_CFG, probe_one  # noqa: E402

TOKEN = os.environ.get("CN_PROBE_TOKEN", "")
MAX_URLS = 5000
SEM = None  # 全局限流信号量


class Handler(BaseHTTPRequestHandler):
    server_version = "CNProbe/1.0"

    def _send(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _authed(self, body=None):
        if not TOKEN:
            return False
        hdr = self.headers.get("X-Probe-Token", "")
        btoken = (body or {}).get("token", "") if body else ""
        return hdr == TOKEN or btoken == TOKEN

    def do_GET(self):
        if urlparse(self.path).path == "/health":
            self._send(200, {"ok": True, "ffmpeg": self.server.ffmpeg_ok})
            return
        self._send(404, {"error": "not found"})

    def do_POST(self):
        path = urlparse(self.path).path
        if path not in ("/probe", "/probe/one"):
            self._send(404, {"error": "not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
        except (ValueError, UnicodeDecodeError):
            self._send(400, {"error": "bad json"})
            return
        if not self._authed(body):
            self._send(401, {"error": "unauthorized"})
            return
        urls = body.get("urls", [])
        if not isinstance(urls, list) or not urls or len(urls) > MAX_URLS:
            self._send(400, {"error": f"urls must be a list of 1..{MAX_URLS}"})
            return
        cfg = {**DEFAULT_CFG, **body.get("cfg", {})}
        if path == "/probe/one":
            res = probe_one(urls[0], cfg, self.server.tmpdir)
            self._send(200, {"results": {res["url"]: res}})
            return
        # 批量：并发探测
        results = {}
        lock = threading.Lock()

        def worker(u):
            if SEM:
                with SEM:
                    r = probe_one(u, cfg, self.server.tmpdir)
            else:
                r = probe_one(u, cfg, self.server.tmpdir)
            with lock:
                results[u] = r

        threads = []
        for u in urls:
            t = threading.Thread(target=worker, args=(u,), daemon=True)
            threads.append(t)
            t.start()
        for t in threads:
            t.join()
        self._send(200, {"results": results, "tested": len(urls)})


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, addr, tmpdir, threads):
        super().__init__(addr, Handler)
        self.tmpdir = tmpdir
        self.ffmpeg_ok = _check_ffmpeg()


def _check_ffmpeg():
    import shutil
    return shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8080)))
    ap.add_argument("--host", default=os.environ.get("HOST", "0.0.0.0"))
    ap.add_argument("--threads", type=int, default=24, help="并发探测上限")
    args = ap.parse_args()

    if not TOKEN:
        print("❌ 必须设置环境变量 CN_PROBE_TOKEN", file=sys.stderr)
        sys.exit(1)
    global SEM
    SEM = threading.BoundedSemaphore(args.threads)
    tmpdir = tempfile.mkdtemp(prefix="cn_probe_")
    if not _check_ffmpeg():
        print("❌ 需要 ffmpeg + ffprobe（Docker 镜像已内置；裸机请 apt-get install -y ffmpeg）",
              file=sys.stderr)
        sys.exit(1)
    srv = Server((args.host, args.port), tmpdir, args.threads)
    print(f"✅ CN-Probe 服务已启动: http://{args.host}:{args.port}（并发上限 {args.threads}）")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
