#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
源健康管理与自动增删（对应"可补充优质源或删减"需求）：

1. 记录每个源的实测 yield（有效/总数），滚动保留最近 N 次；
2. 自动停用（enabled=false）：连续 3 次运行 yield<5% 或有效数为 0；
3. 自动转正候选源（candidate_sources → sources）：连续 2 次 yield≥50%
   且有效数≥30；
4. 源被停用后 7 天自动复检一次（重新 enabled 观察一轮），避免误杀
   （例如被采集端 404、网络抖动）。

只改 config/sources.json（小文件，进 main 分支）；健康明细存 state.json
（随产物发布到 gh-pages）。手动删源：直接编辑 config/sources.json 把
enabled 改 false 或删除条目即可。
"""

import json
import os
import sys
from collections import defaultdict, deque

from common import REPO_ROOT, load_config, logger, save_config

OUTPUT_DIR = os.path.join(REPO_ROOT, "output")
CONFIG_PATH = os.path.join(REPO_ROOT, "config", "sources.json")

MAX_RUNS = 10          # 每个源滚动保留的运行次数
DISABLE_RUNS = 3       # 连续 N 次低产 -> 停用
DISABLE_YIELD = 0.05   # 低产阈值
PROMOTE_RUNS = 2       # 候选连续 N 次高产 -> 转正
PROMOTE_YIELD = 0.50
PROMOTE_MIN_VALID = 30
RECHECK_DAYS = 7


def main():
    cfg = load_config(CONFIG_PATH)
    state_path = os.path.join(OUTPUT_DIR, "state.json")
    state = {}
    if os.path.exists(state_path):
        with open(state_path, encoding="utf-8") as f:
            state = json.load(f)
    health = state.setdefault("source_health", {})

    channels_path = os.path.join(OUTPUT_DIR, "channels.json")
    if not os.path.exists(channels_path):
        logger.info("无 channels.json（quick 模式跳过源健康更新）")
        return 0
    with open(channels_path, encoding="utf-8") as f:
        collect = json.load(f)
    probe_path = os.path.join(OUTPUT_DIR, "probe.json")
    probe = {}
    if os.path.exists(probe_path):
        with open(probe_path, encoding="utf-8") as f:
            probe = json.load(f)

    # 每源: total / valid
    src_total = defaultdict(int)
    src_valid = defaultdict(int)
    for ch in collect.get("channels", []):
        src = ch.get("source_name", "?")
        src_total[src] += 1
        pr = probe.get(ch.get("url", ""))
        if pr and pr.get("status") == "success":
            src_valid[src] += 1

    changes = []
    for name in src_total:
        total = src_total[name]
        valid = src_valid[name]
        yield_r = valid / max(total, 1)
        h = health.setdefault(name, {"runs": [], "disabled_at": "", "promoted_at": ""})
        h.setdefault("disabled_at", "")
        h.setdefault("promoted_at", "")
        runs = h.setdefault("runs", deque(maxlen=MAX_RUNS))
        runs.append({"yield": round(yield_r, 3), "valid": valid, "total": total})
        h["runs"] = list(deque(runs, maxlen=MAX_RUNS))[-MAX_RUNS:]

        entry = next((s for s in cfg.get("sources", []) if s.get("name") == name), None)
        cand = next((c for c in cfg.get("candidate_sources", []) if c.get("name") == name), None)

        if entry is not None:
            recent = h["runs"][-DISABLE_RUNS:]
            low_yield = len(recent) >= DISABLE_RUNS and \
                all(r["yield"] < DISABLE_YIELD or r["valid"] == 0 for r in recent)
            if low_yield and entry.get("enabled", True):
                entry["enabled"] = False
                entry["disabled_reason"] = f"连续{DISABLE_RUNS}次低产(yield<{DISABLE_YIELD})"
                h["disabled_at"] = h.get("disabled_at") or __import__("datetime").date.today().isoformat()
                changes.append(f"🛑 停用源: {name} (yield={yield_r:.1%})")
            # 7 天复检：停用后手动重新启用
            if not entry.get("enabled", True) and h.get("disabled_at"):
                import datetime
                try:
                    d = datetime.date.fromisoformat(h["disabled_at"])
                    if (datetime.date.today() - d).days >= RECHECK_DAYS:
                        entry["enabled"] = True
                        entry.pop("disabled_reason", None)
                        h["disabled_at"] = ""
                        changes.append(f"🔄 到期复检: {name} 重新启用")
                except ValueError:
                    pass
        elif cand is not None:
            recent = h["runs"][-PROMOTE_RUNS:]
            good = len(recent) >= PROMOTE_RUNS and \
                all(r["yield"] >= PROMOTE_YIELD and r["valid"] >= PROMOTE_MIN_VALID for r in recent)
            if good and not cand.get("promoted"):
                cand["promoted"] = True
                h["promoted_at"] = h.get("promoted_at") or __import__("datetime").date.today().isoformat()
                # 转正：进 sources，并从 candidate_sources 移除
                cfg.setdefault("sources", []).append({
                    "name": cand["name"], "url": cand["url"],
                    "type": cand.get("type", "m3u"),
                    "region": cand.get("region", "global"),
                    "priority": cand.get("priority", 2),
                    "comment": f"{cand.get('comment', '')} [候选转正]",
                })
                cfg["candidate_sources"] = [c for c in cfg.get("candidate_sources", [])
                                            if c.get("name") != name]
                changes.append(f"🏆 候选转正: {name} (yield={yield_r:.1%}, valid={valid})")

    if changes:
        save_config(cfg, CONFIG_PATH)
        logger.info("源健康更新: " + " | ".join(changes))
    else:
        logger.info("源健康无变化")

    with open(state_path, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # noqa: BLE001
        logger.error(f"❌ 源健康更新失败: {e}", exc_info=True)
        sys.exit(1)
