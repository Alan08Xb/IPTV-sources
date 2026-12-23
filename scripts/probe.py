#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测速 CLI：
  本地模式（默认）：本机跑 ffmpeg 真实拉流。
  远程模式（--remote）：把 URL 分片发给国内探针服务（deploy/cn-probe），
  测速视角 = 国内节点视角，且本机不需要 ffmpeg。

用法：
  python scripts/probe.py --input output/channels.json --output output/probe.json
                          [--threads 24] [--duration 4] [--timeout 8] [--min-bytes 8192]
                          [--remote https://probe.example.com] [--token xxx] [--shards 4]
                          [--force] [--urls urls.txt]
"""

import argparse
import json
import os
import sys

from probe_lib import probe_many

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_urls(args, cfg):
    urls = []
    if args.urls:
        with open(args.urls, encoding="utf-8") as f:
            urls = [l.strip() for l in f if l.strip() and not l.startswith("#")]
    else:
        with open(args.input, encoding="utf-8") as f:
            data = json.load(f)
        urls = [c.get("url") for c in data.get("channels", data if isinstance(data, list) else [])]
    urls = [u for u in urls if u]
    return urls


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=os.path.join(ROOT, "output", "channels.json"))
    ap.add_argument("--output", default=os.path.join(ROOT, "output", "probe.json"))
    ap.add_argument("--urls", default="", help="URL 列表文件（替代 --input）")
    ap.add_argument("--threads", type=int, default=24)
    ap.add_argument("--duration", type=int, default=4)
    ap.add_argument("--timeout", type=int, default=8)
    ap.add_argument("--min-bytes", type=int, default=8192)
    ap.add_argument("--remote", default=os.environ.get("CN_PROBE_URL", ""))
    ap.add_argument("--token", default=os.environ.get("CN_PROBE_TOKEN", ""))
    ap.add_argument("--shards", type=int, default=int(os.environ.get("CN_PROBE_SHARDS", "4")))
    ap.add_argument("--force", action="store_true", help="忽略 fail_count 缓存，全量测速")
    ap.add_argument("--test-timeout", type=int, default=600)
    args = ap.parse_args()

    urls = load_urls(args, None)
    if not urls:
        print("❌ 没有可测速的 URL（--input 为空或 --urls 为空）")
        sys.exit(1)
    print(f"待测 URL: {len(urls)} 条")

    # fail_count 缓存（不重复测近期连续失败的死链）
    if not args.force:
        state_path = os.path.join(ROOT, "output", "state.json")
        if os.path.exists(state_path):
            with open(state_path, encoding="utf-8") as f:
                state = json.load(f)
            ch_state = state.get("channels", {})
            import datetime
            now = datetime.datetime.now(datetime.timezone.utc)
            keep = []
            for u in urls:
                st = ch_state.get(u, {})
                fails = st.get("fail_count", 0)
                last = st.get("last_seen", "")
                stale = False
                if last:
                    try:
                        d = datetime.datetime.fromisoformat(last.replace("Z", "+00:00"))
                        stale = (now - d).days > 7
                    except ValueError:
                        stale = True
                if fails >= 4 and not stale:
                    continue  # 跳过，7 天后才重试
                keep.append(u)
            if len(keep) < len(urls):
                print(f"  跳过近期连续失败 URL: {len(urls) - len(keep)} 条")
            urls = keep

    cfg = {
        "timeout": args.timeout,
        "test_duration": args.duration,
        "max_threads": args.threads,
        "min_bytes": args.min_bytes,
    }
    results = probe_many(urls, cfg, threads=args.threads,
                         remote=args.remote, token=args.token,
                         shards=args.shards, timeout_s=args.test_timeout)

    ok = sum(1 for r in results.values() if r.get("status") == "success")
    print(f"✅ 测速完成: 成功 {ok}/{len(results)}")
    os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False)
    print(f"已写入: {args.output}")


if __name__ == "__main__":
    main()
