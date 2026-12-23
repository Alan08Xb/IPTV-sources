#!/usr/bin/env bash
# 发布 output/ 到 gh-pages 分支（force-orphan，每次单个 commit，历史不膨胀）
set -euo pipefail

repo="${GITHUB_REPOSITORY:?需要 GITHUB_REPOSITORY(owner/repo)}"
wt="gh-pages-wt"
rm -rf "$wt"
mkdir -p "$wt"
cd "$wt"

git init -q
git remote add origin "https://github.com/${repo}.git"
# 用 GITHUB_TOKEN 注入认证头（GitHub Actions 自动提供）
if [ -n "${GITHUB_TOKEN:-}" ]; then
  git config http.https://github.com/.extraheader "AUTHORIZATION: basic $(printf 'x-access-token:%s' "$GITHUB_TOKEN" | base64 | tr -d '\n')"
fi

if git fetch -q --depth=1 origin gh-pages 2>/dev/null; then
  git checkout -q -B gh-pages origin/gh-pages
else
  git checkout -q --orphan gh-pages
fi

git rm -rfq . 2>/dev/null || true
# 产物：output 下全部 m3u/json（state.json 也随分支走，供下轮恢复）
cp -f ../output/*.m3u ../output/*.json .

git add -A
git -c user.name='github-actions[bot]' \
   -c user.email='41898282+github-actions[bot]@users.noreply.github.com' \
   commit -qm "publish $(date -u +%Y-%m-%dT%H:%M:%SZ)"
git push -q --force origin gh-pages
echo "✅ 已发布 $(git rev-parse --short HEAD) → gh-pages ($(ls *.m3u | wc -l) 个列表)"
