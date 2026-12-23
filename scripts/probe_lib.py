#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
真实拉流测速核心库（零第三方依赖，仅需 ffmpeg/ffprobe）。

设计要点：
1. 不测"播放列表文本的下载速度"——那毫无意义。真实做法：用 ffmpeg
   `-c copy` 拉取 DURATION 秒的真实音视频流写入临时 TS 文件，成功且
   能解析出音视频流才算"活"。
2. 速度指标 = 实际吞吐 speed_kbps（字节数/真实耗时），质量指标 =
   ffprobe 解析出的码率 bitrate_kbps、分辨率、编码。
3. 所有失败都有原因归类（timeout / dns / tls / http_403 / 无音视频流 /
   数据过小...），不再把 302、错误页、零字节判成成功。

本模块同时被 scripts/probe.py（本地/远程客户端）与
deploy/cn-probe/server.py（国内节点探针服务）复用。
"""

import hashlib
import json
import os
import re
import subprocess
import tempfile
import threading
import time

DEFAULT_CFG = {
    "timeout": 8,          # 单连接超时（秒）
    "test_duration": 4,    # 拉流时长（秒）
    "max_threads": 24,     # 并发数
    "min_bytes": 8192,     # 最低有效字节数（防零字节/错误页假阳性）
}

ERROR_HINTS = [
    (re.compile(r"\b40[13]\b|Server returned 403|Forbidden", re.I), "http_403"),
    (re.compile(r"\b404\b|Server returned 404|Not Found", re.I), "http_404"),
    (re.compile(r"\b4\d\d\b|Server returned 4XX", re.I), "http_4xx"),
    (re.compile(r"\b50[0-9]\b|Server returned 5XX|Internal Server", re.I), "http_5xx"),
    (re.compile(r"getaddrinfo|Name or service not known|Temporary failure", re.I), "dns"),
    (re.compile(r"Connection refused", re.I), "connection_refused"),
    (re.compile(r"Error number|Could not connect|Cannot assign requested address|No route to host|failed: Error", re.I), "connection_failed"),
    (re.compile(r"Connection timed out|timed out|Operation timed out|Timeout was reached", re.I), "timeout"),
    (re.compile(r"Certificate verify|self.signed certificate|unable to get local issuer|TLS|certificate", re.I), "tls"),
    (re.compile(r"Invalid data|Invalid argument|malformed|no frame|broken", re.I), "invalid_stream"),
    (re.compile(r"Output file does not exist|Impossible to open", re.I), "no_output"),
    (re.compile(r"could not find codec|Unknown decoder|Decoder \(codec", re.I), "codec_error"),
    (re.compile(r"Connection reset by peer|Broken pipe|Network is unreachable", re.I), "network"),
    (re.compile(r"403 Forbidden|401 Unauthorized", re.I), "http_auth"),
]


def classify_error(stderr: str, url: str) -> str:
    """从 ffmpeg 报错归类失败原因；无匹配时给 url 特征推断。"""
    for rx, reason in ERROR_HINTS:
        if rx.search(stderr):
            return reason
    low = url.lower()
    if low.startswith("rtmp") and "rtmp" in stderr.lower():
        return "rtmp_error"
    return "unknown_error"


def _run(cmd, timeout):
    return subprocess.run(cmd, capture_output=True, timeout=timeout)


def probe_one(url: str, cfg: dict, tmpdir: str):
    """探测单个 URL。返回统一结构的 dict，绝不抛异常。"""
    t0 = time.time()
    timeout = int(cfg.get("timeout", DEFAULT_CFG["timeout"]))
    duration = int(cfg.get("test_duration", DEFAULT_CFG["test_duration"]))
    min_bytes = int(cfg.get("min_bytes", DEFAULT_CFG["min_bytes"]))
    key = hashlib.md5(url.encode("utf-8")).hexdigest()[:16]
    out_ts = os.path.join(tmpdir, f"{key}.ts")
    rw_timeout = str(int(timeout * 1_000_000))
    try:
        if os.path.exists(out_ts):
            os.remove(out_ts)
        proc = subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                "-rw_timeout", rw_timeout,
                "-timeout", rw_timeout,
                "-i", url,
                "-t", str(duration),
                "-c", "copy",
                "-f", "mpegts",
                out_ts,
            ],
            capture_output=True,
            timeout=timeout + duration + 10,
        )
    except subprocess.TimeoutExpired:
        return _mk(url, "timeout", t0, note="ffmpeg 拉流超时")
    except FileNotFoundError:
        return _mk(url, "no_ffmpeg", t0, note="环境缺少 ffmpeg/ffprobe")

    wall = time.time() - t0
    stderr = proc.stderr.decode("utf-8", "replace")
    if proc.returncode != 0:
        reason = classify_error(stderr, url)
        return _mk(url, reason, t0, wall=wall, note=stderr.strip()[-300:])
    if not os.path.exists(out_ts):
        return _mk(url, "no_output", t0, wall=wall, note="ffmpeg 成功但未产出数据")

    size = os.path.getsize(out_ts)
    if size < min_bytes:
        return _mk(url, "too_small", t0, wall=wall,
                   note=f"仅 {size} 字节（<{min_bytes}），疑似空流/错误页")

    # 用 ffprobe 解析真实流信息：时长、码率、分辨率、编码
    try:
        p = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration,bit_rate:stream=codec_name,codec_type,width,height,avg_frame_rate",
                "-of", "json", out_ts,
            ],
            capture_output=True, timeout=20,
        )
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return _mk(url, "no_ffprobe", t0, wall=wall, note="无法运行 ffprobe")

    info = {}
    try:
        info = json.loads(p.stdout.decode("utf-8", "replace") or "{}")
    except ValueError:
        pass
    fmt = info.get("format") or {}
    streams = info.get("streams") or []
    if not streams:
        return _mk(url, "no_media", t0, wall=wall, size=size, note="没有可解析的音视频流")

    vstream = next((s for s in streams if s.get("codec_type") == "video"), streams[0])
    try:
        dur_s = float(fmt.get("duration") or 0) or max(wall - 0.5, 0.1)
    except (TypeError, ValueError):
        dur_s = max(wall - 0.5, 0.1)
    bitrate = int(float(fmt.get("bit_rate") or 0))
    speed_kbps = (size * 8 / 1000.0) / max(wall, 0.3) if wall > 0 else 0.0

    return {
        "url": url,
        "status": "success",
        "bytes": size,
        "wall_s": round(wall, 2),
        "duration_s": round(dur_s, 2),
        "bitrate_kbps": round(bitrate / 1000.0, 1),
        "speed_kbps": round(speed_kbps, 1),
        "codec": vstream.get("codec_name") or "",
        "codec_type": vstream.get("codec_type") or "",
        "width": vstream.get("width"),
        "height": vstream.get("height"),
        "fps": vstream.get("avg_frame_rate") or "",
        "note": "",
    }


def _mk(url, status, t0, wall=None, size=0, note=""):
    return {
        "url": url,
        "status": status,
        "bytes": size,
        "wall_s": round(wall if wall is not None else time.time() - t0, 2),
        "duration_s": 0.0,
        "bitrate_kbps": 0.0,
        "speed_kbps": 0.0,
        "codec": "",
        "codec_type": "",
        "width": None,
        "height": None,
        "fps": "",
        "note": note,
    }


def probe_many(urls, cfg=None, threads=None, remote=None, token=None, shards=4, timeout_s=600):
    """对一批 URL 测速。
    remote 为 None → 本地跑 ffmpeg；
    remote 非空 → 发给国内探针服务（分 shards 片并发 POST）。
    返回 {url: result}。
    """
    cfg = {**DEFAULT_CFG, **(cfg or {})}
    threads = threads or int(cfg.get("max_threads", 24))
    urls = [u for u in urls if u]
    if remote:
        return _probe_remote(urls, cfg, remote, token, shards, timeout_s)
    return _probe_local(urls, cfg, threads)


def _probe_local(urls, cfg, threads):
    results = {}
    tmpdir = tempfile.mkdtemp(prefix="iptv_probe_")
    lock = threading.Lock()
    idx = [0]

    def worker(url):
        r = probe_one(url, cfg, tmpdir)
        with lock:
            results[url] = r
            idx[0] += 1
            if idx[0] % 500 == 0:
                print(f"  已测 {idx[0]}/{len(urls)}", flush=True)

    try:
        from concurrent.futures import ThreadPoolExecutor, as_completed
        with ThreadPoolExecutor(max_workers=threads) as ex:
            futs = [ex.submit(worker, u) for u in urls]
            for _ in as_completed(futs):
                pass
    finally:
        import shutil
        shutil.rmtree(tmpdir, ignore_errors=True)
    return results


def _probe_remote(urls, cfg, remote, token, shards, timeout_s):
    import concurrent.futures
    import requests

    chunk_size = max(1, (len(urls) + shards - 1) // shards)
    chunks = [urls[i:i + chunk_size] for i in range(0, len(urls), chunk_size)]
    payload_cfg = {k: cfg.get(k, DEFAULT_CFG[k]) for k in ("timeout", "test_duration", "min_bytes")}

    def post(chunk):
        r = requests.post(
            remote.rstrip("/") + "/probe",
            json={"token": token, "urls": chunk, "cfg": payload_cfg},
            timeout=timeout_s,
        )
        r.raise_for_status()
        return r.json().get("results", {})

    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(shards, len(chunks) or 1)) as ex:
        futs = {ex.submit(post, c): i for i, c in enumerate(chunks)}
        ok = 0
        for fut in concurrent.futures.as_completed(futs):
            try:
                part = fut.result()
                results.update(part)
                ok += 1
            except Exception as e:  # noqa: BLE001
                print(f"  ⚠️ 探针分片 {futs[fut]} 失败: {e}", flush=True)
    if not results:
        raise RuntimeError("国内探针服务无任何分片返回，测速全部失败")
    print(f"  探针返回 {len(results)}/{len(urls)} 条结果（{ok}/{len(chunks)} 分片成功）", flush=True)
    return results
