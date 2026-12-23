# 📺 IPTV 自动更新直播源（仅限自用）

> 🌐 自动采集、真实拉流测速、整理的 IPTV 直播源合集
> ⚡ 每日两次更新（08:00 快速测速 / 18:00 完整采集；GitHub 调度可能有数小时延迟）
> 📅 最后更新: 2026-12-23 14:44:06 (北京时间)

## ✨ 特性

- 🔄 **全自动闭环**：采集 → 真实拉流测速 → 生成 M3U → 发布，无人值守
- 🧪 **真实测速**：`ffmpeg` 拉取 4 秒真实音视频流验证（不是测"播放列表文本下载速度"），
  记录真实吞吐/码率/分辨率/编码，失败可归因（403/超时/DNS/空流…）
- 🧹 **智能去重**：按清洗后频道名归一化，每频道保留最多 3 个源（主+备）
- 📊 **速度分层**：高速(≥1000KB/s)、中速(≥500KB/s)、低速(≥150KB/s)
- 🛡️ **失败守护**：有效频道数较上次骤降 50% 以上时中止发布，绝不用空列表覆盖线上数据
- 🩺 **源健康管理**：死源连续低产自动停用，候选源实测达标自动转正（7 天复检防误杀）
- 🚀 **飞牛优化**：专为飞牛影视定制的精选列表（CCTV 优先 + 卫视精选 + 每频道 1 个最快源）
- 📺 **EPG 支持**：内置 CCTV/卫视/港澳台 tvg-id 映射，M3U 头带 x-tvg-url

## 📥 播放列表链接

| 类型 | 链接 | 适用场景 | 频道数 |
|---|---|---|---|
| 🎬 飞牛优化版 **飞牛影视推荐** | [`feiniu.m3u`](https://raw.githubusercontent.com/Alan08Xb/IPTV-sources/gh-pages/feiniu.m3u) | 每频道 1 个最快源 | 2 |
| 🇨🇳 中国大陆 国内频道 | [`china.m3u`](https://raw.githubusercontent.com/Alan08Xb/IPTV-sources/gh-pages/china.m3u) | 高速+中速(≥500KB/s) | 3 |
| 📦 完整版 全部可用频道 | [`all.m3u`](https://raw.githubusercontent.com/Alan08Xb/IPTV-sources/gh-pages/all.m3u) | 全部频道(≥150KB/s) | 4 |
| 🌏 东亚 港澳台+日韩+东南亚 | [`east_asia.m3u`](https://raw.githubusercontent.com/Alan08Xb/IPTV-sources/gh-pages/east_asia.m3u) | 仅高速(≥1000KB/s) | 0 |
| 🌍 海外高速 除大陆外所有地区 | [`overseas_highspeed.m3u`](https://raw.githubusercontent.com/Alan08Xb/IPTV-sources/gh-pages/overseas_highspeed.m3u) | 仅高速(≥1000KB/s) | 0 |
| 📰 新闻频道 | [`category_新闻.m3u`](https://raw.githubusercontent.com/Alan08Xb/IPTV-sources/gh-pages/category_新闻.m3u) | 按类别分组 | 1 |
| ⚽ 体育频道 | [`category_体育.m3u`](https://raw.githubusercontent.com/Alan08Xb/IPTV-sources/gh-pages/category_体育.m3u) | 按类别分组 | 0 |
| 🎬 影视频道 | [`category_影视.m3u`](https://raw.githubusercontent.com/Alan08Xb/IPTV-sources/gh-pages/category_影视.m3u) | 按类别分组 | 0 |
| 🎭 综艺频道 | [`category_综艺.m3u`](https://raw.githubusercontent.com/Alan08Xb/IPTV-sources/gh-pages/category_综艺.m3u) | 按类别分组 | 0 |
| 🧒 少儿频道 | [`category_少儿.m3u`](https://raw.githubusercontent.com/Alan08Xb/IPTV-sources/gh-pages/category_少儿.m3u) | 按类别分组 | 0 |
| 🎵 音乐频道 | [`category_音乐.m3u`](https://raw.githubusercontent.com/Alan08Xb/IPTV-sources/gh-pages/category_音乐.m3u) | 按类别分组 | 0 |
| 🎥 纪录片频道 | [`category_纪录片.m3u`](https://raw.githubusercontent.com/Alan08Xb/IPTV-sources/gh-pages/category_纪录片.m3u) | 按类别分组 | 0 |
| 📚 教育频道 | [`category_教育.m3u`](https://raw.githubusercontent.com/Alan08Xb/IPTV-sources/gh-pages/category_教育.m3u) | 按类别分组 | 0 |
| 📺 综合频道 | [`category_综合.m3u`](https://raw.githubusercontent.com/Alan08Xb/IPTV-sources/gh-pages/category_综合.m3u) | 按类别分组 | 3 |

## 📊 频道统计

| 指标 | 数值 |
|---|---|
| 有效频道（真实拉流验证通过） | 4 / 8（50.0%） |
| 完整版条目数（每频道最多 3 个主/备源） | 4 |
| 平均吞吐 | 12644 KB/s |
| 高速(≥1000KB/s)/中速(≥500)/低速(≥150) | 3/1/0 |
| 地区分布 | china:3、other:1 |
| 类别分布 | 综合:3、新闻:1 |

## 🩺 源健康（近况）

| 源 | 有效/总数 | 有效率 |
|---|---|---|
| ? | 4/8 | 50% |

## 🖥️ 使用说明

1. **飞牛影视**：设置 → 直播源 → 添加 M3U8 源，粘贴"飞牛优化版"链接
2. **Jellyfin**：直播 → 添加 IPTV 源，粘贴完整版或分类列表，EPG 填
   `https://epg.51zmt.top:8000/e.xml`（与 M3U 头 x-tvg-url 一致）
3. **TiviMate / OTT Navigator / VLC**：直接订阅任意列表链接

## ⚙️ 维护

- **手动增删源**：编辑 `config/sources.json`——`enabled: false` 停用、删除条目移除、
  新源放入 `candidate_sources` 待评估（连续 2 次有效率≥50% 自动转正）
- **测速节点**：GitHub 托管 runner 在美国，对国内源参考价值有限。推荐按
  `deploy/cn-probe/README.md` 在阿里云 FC / 腾讯云 SCF / 国内 VPS 部署一个国内
  测速节点，然后配置仓库 Secrets：`CN_PROBE_URL`、`CN_PROBE_TOKEN`，workflow
  会自动切换到国内节点测速
- **产物存储**：M3U/JSON 发布在 `gh-pages` 分支（force-orphan 单 commit），
  main 分支不存放产物，仓库历史不再膨胀

## ⚠️ 声明

**所有直播源均来自网络公开资源，本项目仅限自用，禁止再分发、禁止商用。**

详见 [LICENSE](LICENSE)。如涉及侵权，请通过仓库 Issues 联系，核实后立即删除。
