#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
生成 M3U 播放列表（输出到 output/，由 workflow 发布到 gh-pages 分支）。

核心改进（对应评审建议）：
1. 测速结果 = 真实拉流吞吐（speed_kbps）+ 码率/分辨率（probe.py 产出），
   不再是"播放列表文本下载速度"；
2. 名称清洗：去掉 (720p)/[Geo-blocked]/HD 等标注，展示名干净；
3. 去重：按清洗后名称归一化，每频道保留最多 backup_per_channel 个源（主+备）；
4. group-title 用中文分类，不再用源里混杂的英文分组；
5. tvg-id 映射 + #EXTM3U x-tvg-url，可接 EPG；
6. 排序稳定（按名称，不按速度），频道顺序不随每次运行抖动；
7. 失败保护：有效频道数 < 上次 50% 或 < 绝对下限 → 不生成、退出码 2，
   workflow 检测到后跳过发布，绝不用空列表覆盖线上数据；
8. state.json 记录 fail_count / last_seen / best_speed，供下次跳过死链。

退出码：0=成功，2=疑似异常（守护触发，不发布）。
"""

import json
import os
import re
import sys
import traceback
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from common import REPO_ROOT, clean_name, load_config, norm_key

OUTPUT_DIR = os.path.join(REPO_ROOT, "output")
BEIJING_TZ = timezone(timedelta(hours=8))
_CCTV_RE = re.compile(r"^CCTV[- ]?(\d{1,2})\+?$", re.I)
_SATELLITE_RE = re.compile(r"卫视")


def now_str():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_json(path, default):
    if not os.path.exists(path):
        return default
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (ValueError, OSError):
        return default


def epg_id(ch, tvg_ids_by_name):
    """优先级：源自带 tvg-id > 名称精确映射 > CCTV 正则。"""
    if ch.get("tvg_id"):
        return ch["tvg_id"]
    name = clean_name(ch.get("name", ""))
    if name in tvg_ids_by_name:
        return tvg_ids_by_name[name]
    m = _CCTV_RE.match(name)
    if m:
        return f"CCTV{m.group(1)}"
    return ""


def tier_of(ch, tiers):
    speed = ch.get("speed_kbps", 0)
    if ch.get("codec_type") == "audio" and ch.get("status") == "success" and speed >= 32:
        return "low"  # 纯音频（广播）源：只需 ≥32KB/s 就算可用
    if speed >= tiers["high"]:
        return "high"
    if speed >= tiers["medium"]:
        return "medium"
    if speed >= tiers["low"]:
        return "low"
    return "below"


def write_m3u(path, list_name, items, epg_url, when):
    lines = ["#EXTM3U"]
    if epg_url:
        lines[0] += f' x-tvg-url="{epg_url}"'
    lines.append(f"#PLAYLIST:{list_name}")
    lines.append(f"#Generated: {when}")
    lines.append(f"#Channels: {len(items)}")
    for ch in items:
        attrs = []
        tid = ch.get("tvg_id", "")
        if tid:
            attrs.append(f'tvg-id="{tid}"')
        if ch.get("logo"):
            attrs.append(f'tvg-logo="{ch["logo"]}"')
        attrs.append(f'group-title="{ch.get("category", "综合")}"')
        lines.append(f"#EXTINF:-1 {' '.join(attrs)},{ch['name_clean']}")
        lines.append(ch["url"])
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def main():
    cfg = load_config()
    tiers = cfg.get("speed_tiers", {"high": 1000, "medium": 500, "low": 150})
    out_cfg = cfg.get("output_settings", {})
    backup_n = int(out_cfg.get("backup_per_channel", 3))
    abs_min = int(os.environ.get("OUTPUT_MIN_VALID", out_cfg.get("absolute_min_valid", 50)))
    min_ratio = float(os.environ.get("OUTPUT_GUARD_RATIO", out_cfg.get("guard_ratio", 0.5)))
    epg_url = out_cfg.get("epg_url", "")
    feiniu_cfg = cfg.get("feiniu_settings", {})

    channels = load_json(os.path.join(OUTPUT_DIR, "channels.json"), {})
    channel_list = channels.get("channels", []) if isinstance(channels, dict) else channels
    probe = load_json(os.path.join(OUTPUT_DIR, "probe.json"), {})
    state = load_json(os.path.join(OUTPUT_DIR, "state.json"), {})
    epg_map = load_json(os.path.join(REPO_ROOT, "config", "epg_ids.json"), {})
    tvg_ids_by_name = {clean_name(k): v for k, v in epg_map.items()}

    now = datetime.now(timezone.utc)
    now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    ch_state = state.get("channels", {})
    prev_valid = int(state.get("last_valid_count", 0))

    # ---- 合并测速结果 + 更新 fail_count 状态
    valid = 0
    source_valid = defaultdict(int)
    source_total = defaultdict(int)
    for ch in channel_list:
        url = ch.get("url", "")
        src = ch.get("source_name", "?")
        source_total[src] += 1
        pr = probe.get(url)
        st = ch_state.setdefault(url, {"fail_count": 0, "last_seen": "", "best_speed_kbps": 0})
        if pr and pr.get("status") == "success":
            ch.update({
                "status": "success",
                "speed_kbps": pr.get("speed_kbps", 0),
                "bitrate_kbps": pr.get("bitrate_kbps", 0),
                "bytes": pr.get("bytes", 0),
                "duration_s": pr.get("duration_s", 0),
                "codec": pr.get("codec", ""),
                "codec_type": pr.get("codec_type", ""),
                "width": pr.get("width"),
                "height": pr.get("height"),
            })
            st["fail_count"] = 0
            st["best_speed_kbps"] = max(st.get("best_speed_kbps", 0), pr.get("speed_kbps", 0))
            valid += 1
            source_valid[src] += 1
        elif pr:
            ch["status"] = pr.get("status", "failed")
            ch["probe_note"] = pr.get("note", "")
            st["fail_count"] = st.get("fail_count", 0) + 1
        else:
            ch["status"] = "untested"
        st["last_seen"] = now_iso

    # ---- 守护：异常时立即中止，不写任何列表文件
    if prev_valid > 0 and valid < prev_valid * min_ratio:
        print(f"❌ 守护触发: 有效 {valid} < 上次 {prev_valid} × {min_ratio}，"
              f"疑似异常，跳过发布", file=sys.stderr)
        sys.exit(2)
    if valid < abs_min:
        print(f"❌ 守护触发: 有效 {valid} < 绝对下限 {abs_min}，跳过发布", file=sys.stderr)
        sys.exit(2)

    # ---- 频道池：非候选、非广播源、已测成功、有名称
    exclude_sources = {s.get("name") for s in cfg.get("sources", []) if s.get("exclude_from_lists")}
    pool = []
    for ch in channel_list:
        if ch.get("is_candidate") or ch.get("source_name") in exclude_sources:
            continue
        if ch.get("status") != "success":
            continue
        name = clean_name(ch.get("name", ""))
        key = norm_key(name)
        if not key or len(key) < 2 or name.lower() == "unknown":
            continue
        ch["name_clean"] = name
        ch["key"] = key
        ch["tier"] = tier_of(ch, tiers)
        ch["tvg_id"] = epg_id(ch, tvg_ids_by_name)
        pool.append(ch)

    # ---- 去重：每频道保留 backup_n 个源（按速度排序，主+备）
    by_key = defaultdict(list)
    for ch in pool:
        by_key[ch["key"]].append(ch)
    for key, items in by_key.items():
        items.sort(key=lambda x: (x.get("speed_kbps", 0), x.get("bitrate_kbps", 0)),
                   reverse=True)
        by_key[key] = items[:backup_n]
    deduped = [c for items in by_key.values() for c in items]

    def stable_sort(items):
        return sorted(items, key=lambda x: (x["key"], x.get("region", ""),
                                           -x.get("speed_kbps", 0)))

    # ---- 各列表
    lists = {}
    lists["all"] = stable_sort([c for c in deduped if c["tier"] in ("high", "medium", "low")])
    lists["china"] = stable_sort([c for c in deduped
                                  if c.get("region") == "china" and c["tier"] in ("high", "medium")])
    ea_regions = {"hongkong", "taiwan", "macau", "japan", "korea", "southeast_asia"}
    lists["east_asia"] = stable_sort([c for c in deduped
                                      if c.get("region") in ea_regions and c["tier"] == "high"])
    lists["overseas_highspeed"] = stable_sort([c for c in deduped
                                               if c.get("region") != "china" and c["tier"] == "high"])
    for cat in ["新闻", "体育", "影视", "综艺", "少儿", "音乐", "纪录片", "教育", "综合"]:
        lists[f"category_{cat}"] = stable_sort([c for c in deduped if c.get("category") == cat])

    # ---- 飞牛精选：每频道 1 个源
    feiniu_tiers = set(feiniu_cfg.get("china_speed_tier", ["high", "medium"])) | \
                   set(feiniu_cfg.get("overseas_speed_tier", ["high"]))
    feiniu_pool = [c for c in deduped
                   if c.get("region") in feiniu_cfg.get("target_regions", [])
                   and c["tier"] in feiniu_tiers]
    by_key_f = {}
    for c in feiniu_pool:
        cur = by_key_f.get(c["key"])
        if cur is None or c.get("speed_kbps", 0) > cur.get("speed_kbps", 0):
            by_key_f[c["key"]] = c
    feiniu_pool = list(by_key_f.values())

    cctv = [c for c in feiniu_pool if c.get("region") == "china" and "CCTV" in c["key"]]
    cctv.sort(key=lambda x: (int(re.sub(r"\D", "", x["key"]) or 999), x["key"]))
    sats = [c for c in feiniu_pool
            if c.get("region") == "china" and _SATELLITE_RE.search(c["name_clean"])]
    sat_order = feiniu_cfg.get("china_satellite_selection", [])
    sat_rank = {clean_name(s): i for i, s in enumerate(sat_order)}
    sats.sort(key=lambda x: (sat_rank.get(x["name_clean"], 999), -x.get("speed_kbps", 0)))
    rest = [c for c in feiniu_pool if c not in cctv and c not in sats]
    rest.sort(key=lambda x: -x.get("speed_kbps", 0))
    cap = int(feiniu_cfg.get("max_total_channels", 250))
    lists["feiniu"] = (cctv + sats + rest)[:cap]

    # ---- 写文件
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    for name, items in lists.items():
        fname = "feiniu.m3u" if name == "feiniu" else f"{name}.m3u"
        write_m3u(os.path.join(OUTPUT_DIR, fname), name, items, epg_url, now_iso)

    # ---- stats
    tier_counts = defaultdict(int)
    for c in pool:
        tier_counts[c["tier"]] += 1
    region_stats = defaultdict(int)
    for c in pool:
        region_stats[c.get("region", "other")] += 1
    cat_stats = defaultdict(int)
    for c in pool:
        cat_stats[c.get("category", "综合")] += 1
    speeds = [c.get("speed_kbps", 0) for c in pool]
    source_yield = {s: {"valid": source_valid.get(s, 0), "total": source_total.get(s, 0),
                        "yield": round(source_valid.get(s, 0) / max(source_total.get(s, 0), 1), 3)}
                    for s in source_total}
    stats = {
        "generated_at": now_iso,
        "generated_at_beijing": now.astimezone(BEIJING_TZ).strftime("%Y-%m-%d %H:%M:%S"),
        "valid_count": valid,
        "tested_count": len(channel_list),
        "success_rate": round(valid / max(len(channel_list), 1), 4),
        "avg_speed_kbps": round(sum(speeds) / max(len(speeds), 1), 1),
        "tier_counts": dict(tier_counts),
        "region_stats": dict(region_stats),
        "category_stats": dict(cat_stats),
        "lists": {n: len(items) for n, items in lists.items()},
        "source_yield": source_yield,
    }
    with open(os.path.join(OUTPUT_DIR, "stats.json"), "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=1)

    # ---- state
    state["last_valid_count"] = valid
    state["last_run"] = now_iso
    state["channels"] = ch_state
    with open(os.path.join(OUTPUT_DIR, "state.json"), "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False)

    print(f"✅ 生成完成: all={len(lists['all'])} china={len(lists['china'])} "
          f"east_asia={len(lists['east_asia'])} overseas={len(lists['overseas_highspeed'])} "
          f"feiniu={len(lists['feiniu'])} 有效={valid}/{len(channel_list)}")


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        sys.exit(2)
