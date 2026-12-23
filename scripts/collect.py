#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
采集：抓取所有 enabled 源，解析、分类、去重。
候选源（candidate_sources）一并抓取但标记 in_candidate，
由 update_sources.py 依据实测质量决定是否转正。

输出：output/channels.json
  { collected_at, source_stats: {name: {total, failed, is_candidate}}, channels: [...] }
"""

import json
import os
import sys
import time

import requests

from common import classify, get_category, load_config, logger, parse_m3u, parse_txt

OUTPUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "output")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"


def fetch(url, timeout, retries=2):
    last = None
    for i in range(retries + 1):
        try:
            r = requests.get(url, headers={"User-Agent": UA}, timeout=timeout)
            if r.status_code == 200:
                return r.text
            last = f"http_{r.status_code}"
        except requests.RequestException as e:
            last = type(e).__name__
        time.sleep(1)
    return last


def main():
    cfg = load_config()
    timeout = cfg.get("test_settings", {}).get("fetch_timeout", 15)
    out = {
        "collected_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()),
        "source_stats": {},
        "channels": [],
    }

    jobs = [(s, False) for s in cfg.get("sources", []) if s.get("enabled", True)]
    jobs += [(c, True) for c in cfg.get("candidate_sources", []) if c.get("enabled", True)]

    for src, is_candidate in jobs:
        name = src.get("name")
        url = src.get("url")
        stype = src.get("type", "m3u")
        content = fetch(url, timeout, retries=src.get("retries", 2))
        if content is None or content.startswith(("http_", "Timeout", "Connection", "Request", "InvalidSchema", "SSLError", "ProxyError", "MissingSchema")):
            logger.info(f"  ✗ 抓取失败: {name} -> {content}")
            out["source_stats"][name] = {"total": 0, "failed": 1, "is_candidate": is_candidate}
            continue
        try:
            channels = parse_m3u(content) if stype == "m3u" else parse_txt(content)
        except Exception as e:  # noqa: BLE001
            logger.info(f"  ✗ 解析失败: {name} -> {e}")
            out["source_stats"][name] = {"total": 0, "failed": 1, "is_candidate": is_candidate}
            continue
        logger.info(f"  ✓ {name}: {len(channels)} 条")
        out["source_stats"][name] = {"total": len(channels), "failed": 0, "is_candidate": is_candidate}
        for ch in channels:
            ch["source_name"] = name
            ch["is_candidate"] = is_candidate
            ch["region"] = classify(ch.get("name", ""), ch.get("group", ""), src.get("region", ""))
            ch["category"] = get_category(ch.get("name", ""))
            ch["source_priority"] = src.get("priority", 3)
        out["channels"].extend(channels)

    # 按 URL 去重（保留高优先级源）
    seen = {}
    for ch in out["channels"]:
        url = ch.get("url", "")
        if not url:
            continue
        if url in seen:
            if ch.get("source_priority", 9) < seen[url].get("source_priority", 9):
                seen[url] = ch
        else:
            seen[url] = ch
    out["channels"] = list(seen.values())

    # 排除关键词过滤
    ex = cfg.get("channels_filter", {}).get("exclude_keywords", [])
    out["channels"] = [
        ch for ch in out["channels"]
        if not any(k in ch.get("name", "").upper() for k in ex)
    ]

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    with open(os.path.join(OUTPUT_DIR, "channels.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    logger.info(f"✅ 采集完成: {len(out['channels'])} 条（去重后）")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        logger.error(f"❌ 采集失败: {e}", exc_info=True)
        sys.exit(1)
