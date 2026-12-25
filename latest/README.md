# nas-probe — xNAS 国内视角测速备份

本分支由 **xNAS（fnOS）本地 cron** 每次测速后自动重建（孤儿单 commit，force 推送），
与 GitHub Actions 发布的 `gh-pages` **互不影响**，仅作备用。

- 本次运行（北京时间）：2026-12-25 10:09:37
- 待测 / 有效：13821 / 6352（成功率 46.0%）
- 测速耗时：4154s（并发 28，国内家宽出口）
- Actions 基线有效数：9612
- m3u 已生成：是

## 备用订阅链接（需要时替换主订阅）

- 全量：`https://raw.githubusercontent.com/Alan08Xb/IPTV-sources/nas-probe/latest/all.m3u`
- 飞牛精选：`https://raw.githubusercontent.com/Alan08Xb/IPTV-sources/nas-probe/latest/feiniu.m3u`
- 国内：`https://raw.githubusercontent.com/Alan08Xb/IPTV-sources/nas-probe/latest/china.m3u`

## 目录

- `latest/` 最新一轮：m3u 列表、`stats.json`、`summary.json`、`probe.json.gz`
- `history/` 最近 12 次 `probe-YYYYMMDD-HHMM.json.gz` 归档
