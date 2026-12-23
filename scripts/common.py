#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""公共工具：配置加载、名称清洗、频道分类、M3U/TXT 解析。"""

import json
import logging
import os
import re

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("iptv")

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_config(path=None):
    with open(path or os.path.join(REPO_ROOT, "config", "sources.json"), "r", encoding="utf-8") as f:
        return json.load(f)


def save_config(cfg, path=None):
    with open(path or os.path.join(REPO_ROOT, "config", "sources.json"), "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
        f.write("\n")


# ---------------------------------------------------------------- 名称清洗
_BRACKET_RE = re.compile(r"[\(\[\{【】】（）].*?[\)\]\}】（）]")


def clean_name(name: str) -> str:
    """展示名：去掉分辨率/地区/状态标注，如 'CCTV-13 HD (1080p) [Geo-blocked]' → 'CCTV-13'。"""
    if not name:
        return ""
    s = str(name)
    s = _BRACKET_RE.sub("", s)
    s = s.replace("【", "").replace("】", "").replace("（", "").replace("）", "").replace("[", "").replace("]", "").replace("(", "").replace(")", "")
    # 再清一遍裸的清晰度/地区标注（可能不带括号）
    s = re.sub(r"\b(?:HD|SD|FHD|UHD|4K|8K|1080[PpIi]?|720[PpIi]?|576[PpIi]?|480[PpIi]?|360[PpIi]?)\b", "", s)
    s = re.sub(r"\b(?:Geo-blocked|Not 24/7|24/7|English|Chinese|Latin|Portuguese|Spanish|Hindi|Tamil|Korean|Japanese)\b", "", s, flags=re.I)
    s = re.sub(r"\s+", " ", s).strip(" -—|·")
    return s


def norm_key(name: str) -> str:
    """去重键：删除标注、标点、大小写后比较，'CCTV-13 HD (1080p)' 与 'cctv13' 视为同一频道。"""
    s = clean_name(name)
    s = re.sub(r"[\s\-\_\.·|:：/\\]", "", s)
    return s.upper()


# ---------------------------------------------------------------- 分类
CATEGORY_KEYWORDS = {
    "新闻": ["新闻", "NEWS", "资讯", "财经", "BLOOMBERG", "CNN", "FNN", "NHK World", "CGTN"],
    "体育": ["体育", "SPORT", "足球", "篮球", "高尔夫", "网球", "F1", "NBA", "NFL", "NHL", "MLB", "ESPN", "TNT Sports", "ELEVEN", "DAZN"],
    "影视": ["电影", "影视", "MOVIE", "剧场", "影院", "HBO", "CINEMAX", "STAR", "AMC", "Paramount", "Lifetime", "SYFY", "AXN"],
    "综艺": ["综艺", "娱乐", "ENTERTAINMENT", "COMEDY", "MTV", "VH1", "E! ", "Lifestyle"],
    "少儿": ["少儿", "卡通", "儿童", "动漫", "ANIME", "ANIMATION", "KIDS", "CARTOON", "Nickelodeon", "Nick Jr", "Disney", "Boomerang"],
    "音乐": ["音乐", "MUSIC", "MV", "演唱会", "WOWOW", "SPACE SHOWER"],
    "纪录片": ["纪录", "探索", "DISCOVERY", "DOCUMENTARY", "国家地理", "NAT GEO", "HISTORY", "CRIME", "WILD", "科学"],
    "教育": ["教育", "学习", "英语", "公开课", "COURSE"],
}


def get_category(name: str) -> str:
    name_upper = (name or "").upper()
    for cat, kws in CATEGORY_KEYWORDS.items():
        for kw in kws:
            kw_upper = kw.upper()
            if kw_upper in name_upper:
                return cat
    return "综合"


# 各省份/直辖市/自治区关键词（中文子串，无歧义）
_CHINA_PROVINCES = [
    "北京", "上海", "天津", "重庆", "河北", "山西", "辽宁", "吉林", "黑龙江",
    "江苏", "浙江", "安徽", "福建", "江西", "山东", "河南", "湖北", "湖南",
    "广东", "海南", "四川", "贵州", "云南", "陕西", "甘肃", "青海", "内蒙古",
    "广西", "西藏", "宁夏", "新疆", "深圳", "厦门", "大连", "青岛", "宁波",
    "珠海", "汕头", "佛山", "东莞", "无锡", "苏州", "温州", "泉州",
]

_HK_KW = ["TVB", "翡翠", "明珠", "凤凰", "香港", "VIUTV", "ViuTV", "HOY", "开电视", "RTHK", "有线", "HKC", "奇妙电视", "香港卫视"]
_TW_KW = ["台视", "中视", "华视", "民视", "公视", "三立", "东森", "中天", "TVBS", "年代", "八大", "纬来", "龙华", "爱尔达", "非凡", "大爱", "人间", "客家", "博斯", "ELEVEN", "台湾"]
_MO_KW = ["澳亚", "澳门", "莲花", "TDM", "MASTV"]
_JP_KW = ["NHK", "日テレ", "テレビ朝日", "テレビ東京", "フジテレビ", "TOKYO MX", "WOWOW", "NTV", "TV Asahi", "Fuji TV", "AT-X", "ANIMAX", "日本", "TBS"]
_KR_KW = ["KBS", "MBC", "SBS", "EBS", "JTBC", "tvN", "MBN", "YTN", "TV조선", "OCN", "Tooniverse", "韩国", "아리랑"]
_USA_WORDS = ["ABC", "NBC", "CBS", "FOX", "PBS", "CNN", "MSNBC", "CNBC", "BLOOMBERG", "ESPN", "C-SPAN", "ION", "TNT", "USA NETWORK", "AMC", "HBO", "SHOWTIME", "NEWSNATION", "NEWSMAX", "BRAVO", "SYFY", "TLC", "HISTORY"]
_SEA_KW = ["Channel 8", "Channel 5", "Channel U", "SURIA", "VASANTHAM", "CNA", "TV3", "NTV7", "8TV", "TV9", "RTM", "ASTRO", "GMM", "MONO", "INDOSIAR", "SCTV", "RCTI", "ANTV", "KOMPAS", "TVRI", "VTV", "HTV", "新加坡", "马来西亚", "泰国", "印尼", "菲律宾", "越南"]

_CCTV_RE = re.compile(r"^CCTV[- ]?\d|央视|中央\d|CGTN", re.I)
_WEISHI_RE = re.compile(r"卫视")

_LATIN_BOUNDARY_RE = re.compile(
    r"\b(?:%s)\b" % "|".join(sorted(_USA_WORDS, key=len, reverse=True)), re.I
)


def classify(name: str, group: str = "", source_region: str = "") -> str:
    """判断地区。优先级：结构规则 > 关键词 > 源声明地区。
    拉丁缩写一律词边界匹配，杜绝 'BS' 把 CBS 误判成日本台；短歧义词
    （如 TBS）交给源声明地区裁决。
    """
    n = name or ""
    if _CCTV_RE.search(n):
        return "china"
    if _WEISHI_RE.search(n):
        return "china"
    if any(k in n for k in _CHINA_PROVINCES):
        return "china"
    if any(k in n for k in _HK_KW):
        return "hongkong"
    if any(k in n for k in _TW_KW):
        return "taiwan"
    if any(k in n for k in _MO_KW):
        return "macau"
    if any(k in n for k in _JP_KW):
        return "japan"
    if any(k in n for k in _KR_KW):
        return "korea"
    if _LATIN_BOUNDARY_RE.search(n):
        return "usa"
    if any(k in n for k in _SEA_KW):
        return "southeast_asia"
    if source_region in ("china", "hongkong", "taiwan", "macau", "japan", "korea", "usa", "southeast_asia", "global"):
        return source_region if source_region != "global" else "other"
    return "other"


# ---------------------------------------------------------------- 解析
_ATTR_RE = re.compile(r'([\w-]+)="([^"]*)"')
_URL_RE = re.compile(r"https?://[^\s\"']+", re.I)


def parse_m3u(text: str):
    """解析 M3U 文本 → [{name,url,group,logo,tvg_id,tvg_name}]。"""
    channels = []
    extinf = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#EXTINF"):
            extinf = line
            continue
        if line.startswith("#"):
            continue
        if not _URL_RE.match(line):
            continue
        url = _URL_RE.match(line).group(0)
        ch = {"url": url}
        if extinf:
            name = extinf.split(",", 1)[-1].strip() if "," in extinf else ""
            attrs = dict(_ATTR_RE.findall(extinf))
            ch["name"] = name
            ch["group"] = attrs.get("group-title", "")
            ch["logo"] = attrs.get("tvg-logo", "")
            ch["tvg_id"] = attrs.get("tvg-id", "")
            ch["tvg_name"] = attrs.get("tvg-name", "")
        else:
            ch["name"] = "unknown"
            ch["group"] = ""
            ch["logo"] = ""
            ch["tvg_id"] = ""
            ch["tvg_name"] = ""
        channels.append(ch)
        extinf = None
    return channels


def parse_txt(text: str):
    """解析 TXT 源（支持 '频道名,url'、'url'、'#频道名' 分组注释等常见格式）。"""
    channels = []
    group = ""
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#"):
            group = line.lstrip("#").strip() if not line.startswith("#EXT") else group
            continue
        url = _URL_RE.search(line)
        if not url:
            continue
        url = url.group(0)
        # 逗号分隔：name,url 或 url,name
        name = "unknown"
        left = line[:url.start()].strip(" ,，")
        right = line[url.end():].strip(" ,，")
        if left:
            name = left
        elif right:
            name = right
        elif group:
            name = group
        channels.append({"url": url, "name": name, "group": group, "logo": "", "tvg_id": "", "tvg_name": ""})
    return channels
