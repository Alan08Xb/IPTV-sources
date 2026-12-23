#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""更新 README 中的统计占位符（列表链接表/统计表/源健康表/更新时间）。"""

import json
import os

from common import REPO_ROOT

OUTPUT_DIR = os.path.join(REPO_ROOT, "output")
README = os.path.join(REPO_ROOT, "README.md")

REPO = os.environ.get("GITHUB_REPOSITORY", "Alan08Xb/IPTV-sources")
BASE = f"https://raw.githubusercontent.com/{REPO}/gh-pages"

LIST_META = [
    ("feiniu.m3u", "🎬 飞牛优化版", "**飞牛影视推荐**", "每频道 1 个最快源"),
    ("china.m3u", "🇨🇳 中国大陆", "国内频道", "高速+中速(≥500KB/s)"),
    ("all.m3u", "📦 完整版", "全部可用频道", "全部频道(≥150KB/s)"),
    ("east_asia.m3u", "🌏 东亚", "港澳台+日韩+东南亚", "仅高速(≥1000KB/s)"),
    ("overseas_highspeed.m3u", "🌍 海外高速", "除大陆外所有地区", "仅高速(≥1000KB/s)"),
]
CAT_NAMES = {
    "新闻": "📰", "体育": "⚽", "影视": "🎬", "综艺": "🎭",
    "少儿": "🧒", "音乐": "🎵", "纪录片": "🎥", "教育": "📚", "综合": "📺",
}


def esc(s):
    return str(s).replace("|", "\\|")


def main():
    stats_path = os.path.join(OUTPUT_DIR, "stats.json")
    if not os.path.exists(stats_path):
        print("无 stats.json，跳过 README 更新")
        return 0
    with open(stats_path, encoding="utf-8") as f:
        stats = json.load(f)
    with open(README, encoding="utf-8") as f:
        md = f.read()

    # 列表链接表
    rows = ["| 类型 | 链接 | 适用场景 | 频道数 |", "|---|---|---|---|"]
    for fname, emoji, desc, note in LIST_META:
        count = stats.get("lists", {}).get(fname[:-4], "-")
        rows.append(f"| {emoji} {esc(desc)} | [`{fname}`]({BASE}/{fname}) | {esc(note)} | {count} |")
    for cat, emoji in CAT_NAMES.items():
        count = stats.get("lists", {}).get(f"category_{cat}", "-")
        rows.append(f"| {emoji} {esc(cat)}频道 | [`category_{cat}.m3u`]({BASE}/category_{cat}.m3u) | 按类别分组 | {count} |")
    md = md.replace("<!-- LIST_TABLE -->", "\n".join(rows))

    # 统计表
    lists = stats.get("lists", {})
    region = stats.get("region_stats", {})
    cats = stats.get("category_stats", {})
    tier = stats.get("tier_counts", {})
    valid = stats.get("valid_count", "-")
    tested = stats.get("tested_count", "-")
    rate = stats.get("success_rate", 0)
    rows = [
        "| 指标 | 数值 |",
        "|---|---|",
        f"| 有效频道（真实拉流验证通过） | {valid} / {tested}（{rate * 100:.1f}%） |",
        f"| 完整版条目数（每频道最多 3 个主/备源） | {lists.get('all', '-')} |",
        f"| 平均吞吐 | {stats.get('avg_speed_kbps', 0):.0f} KB/s |",
        f"| 高速(≥1000KB/s)/中速(≥500)/低速(≥150) | {tier.get('high', 0)}/{tier.get('medium', 0)}/{tier.get('low', 0)} |",
        f"| 地区分布 | {('、'.join(f'{k}:{v}' for k, v in sorted(region.items(), key=lambda x: -x[1]))) or '-'} |",
        f"| 类别分布 | {('、'.join(f'{k}:{v}' for k, v in sorted(cats.items(), key=lambda x: -x[1]))) or '-'} |",
    ]
    md = md.replace("<!-- STATS -->", "\n".join(rows))

    # 源健康表
    sy = stats.get("source_yield", {})
    ranked = sorted(sy.items(), key=lambda x: -x[1].get("yield", 0))
    rows = ["| 源 | 有效/总数 | 有效率 |", "|---|---|---|"]
    for name, info in ranked[:8]:
        rows.append(f"| {esc(name)} | {info['valid']}/{info['total']} | {info['yield'] * 100:.0f}% |")
    dead = [n for n, i in ranked if i.get("valid", 0) == 0]
    if dead:
        rows.append(f"| 本次无效源 | {esc('、'.join(dead[:10]))} | 0% |")
    md = md.replace("<!-- SOURCE_HEALTH -->", "\n".join(rows))

    # 最后更新时间（北京时间）
    beijing = stats.get("generated_at_beijing", "-")
    md = md.replace("<!-- LAST_UPDATE -->", beijing)

    with open(README, "w", encoding="utf-8") as f:
        f.write(md)
    print(f"✅ README 更新完成（北京 {beijing}）")
    return 0


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        raise SystemExit(1) from e
