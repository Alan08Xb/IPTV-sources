# 🇨🇳 国内测速节点（CN-Probe）

GitHub Actions 托管 runner 跑在美国 Azure 上，测速视角与国内用户完全不同：
国内源（尤其 IPv6、运营商 CDN、带地理封锁的源）在 runner 上要么测不过、要么误判，
产出对飞牛/NAS 用户没有参考价值。

**方案**：把测速这一步放到国内节点执行。本目录是一个零依赖（stdlib + ffmpeg）
的 HTTP 测速服务，任选一种国内部署方式，然后在仓库 Actions Secrets 里配两个变量即可：

| 仓库变量 | 值 |
|---|---|
| `CN_PROBE_URL` | `https://你的域名或函数URL` |
| `CN_PROBE_TOKEN` | 部署时设置的长随机串 |

workflow 检测到 `CN_PROBE_URL` 存在时自动走"国内节点测速"路径（URL 分 4 片并发
POST），否则回退本地 runner 测速（结果仅供全球源参考）。

---

## 方式一：阿里云函数计算 FC（推荐，免运维）

1. 控制台 → 函数计算 FC 3.0 → 创建函数 → **使用自定义运行时 / 容器镜像**。
2. 本目录已含 Dockerfile，先本地构建并推送到 ACR 容器镜像仓库：

```bash
# 在仓库根目录构建
docker build -f deploy/cn-probe/Dockerfile -t cn-probe:latest .
docker tag cn-probe:latest registry.cn-hangzhou.aliyuncs.com/<你的命名空间>/cn-probe:latest
docker push registry.cn-hangzhou.aliyuncs.com/<你的命名空间>/cn-probe:latest
```

3. 创建函数时选择该镜像；**环境变量**填：
   - `CN_PROBE_TOKEN` = 一个长随机串（必填）
   - `PORT` = `8080`
4. 触发器 → 创建 **HTTP 触发器**，打开公网访问，得到函数 URL。
5. 弹性配置建议：并发实例 1、单实例多并发（如 8），超时 10 分钟。

## 方式二：腾讯云云函数 SCF

同上：容器镜像方式部署，环境变量 `CN_PROBE_TOKEN` / `PORT`，创建 API 网关
（或函数 URL）触发器。免费额度约 40 万 GBs/月，本项目每轮测速约 0.5 GBs×4 次，
用量极小。

## 方式三：国内 VPS（阿里云轻量/腾讯云轻量，约 ¥24/月）

```bash
# 任一国内 VPS，装有 Docker
git clone https://github.com/Alan08Xb/IPTV-sources.git
cd IPTV-sources
docker build -f deploy/cn-probe/Dockerfile -t cn-probe .
docker run -d --name cn-probe -p 8080:8080 \
  -e CN_PROBE_TOKEN="$(openssl rand -hex 24)" \
  --restart unless-stopped cn-probe
```

再配一层 Nginx/Caddy HTTPS 反代即可。轻量服务器还会自带几十 GB 流量，
测速消耗的网络流量（每轮约 1-2 GB，取决于源规模）可以忽略。

---

## 验证

```bash
curl http://127.0.0.1:8080/health
# {"ok": true, "ffmpeg": true}

# 单条测试
curl -X POST http://127.0.0.1:8080/probe/one \
  -H "X-Probe-Token: 你的token" \
  -H "Content-Type: application/json" \
  -d '{"urls": ["https://example.com/live.m3u8"]}'
```

## 为什么这样设计

- **真实拉流**：`ffmpeg -c copy` 拉 4 秒真实音视频到临时文件，再用 `ffprobe` 解析
  码率/分辨率/编码——测的是"能不能看、清晰度多少"，不是"播放列表文本下得多快"。
- **失败可归因**：timeout / DNS / TLS / 403 / 空流 / 无音视频流，各有明确原因，
  不再把 302 或错误页算作可用源。
- **通用性**：服务无第三方 Python 依赖，任何国内环境都能跑；workflow 只通过
  HTTP 调用，探针在哪儿跑由 `CN_PROBE_URL` 一个变量决定。
