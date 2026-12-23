#!/usr/bin/env bash
# 发布 output/ 到 gh-pages 分支（force-orphan，每次单个 commit，历史不膨胀）
set -euo pipefail

cd "${GITHUB_WORKSPACE:?需要 GITHUB_WORKSPACE}"
wt="gh-pages-wt"
git worktree remove --force "$wt" 2>/dev/null || true
git worktree prune 2>/dev/null || true
rm -rf "$wt"
git config user.name 'github-actions[bot]'
git config user.email '41898282+github-actions[bot]@users.noreply.github.com'

git worktree add --detach -q "$wt" HEAD
cd "$wt"

if git rev-parse --verify -q origin/gh-pages >/dev/null 2>&1; then
  git reset -q --hard origin/gh-pages
else
  git checkout -q --orphan gh-pages
fi

# 清空工作区（保留 .git），放入新产物
git rm -rfq . 2>/dev/null || true
find . -mindepth 1 -maxdepth 1 ! -name '.git' -exec rm -rf {} +

cp -f ../output/*.m3u ../output/*.json .
git add -A
git -c user.name='github-actions[bot]' \
   -c user.email='41898282+github-actions[bot]@users.noreply.github.com' \
   commit -qm "publish $(date -u +%Y-%m-%dT%H:%M:%SZ)"
for i in 1 2 3; do
  if git push -q --force origin HEAD:gh-pages; then
    echo "✅ 已发布 $(git rev-parse --short HEAD) → gh-pages ($(ls *.m3u | wc -l) 个列表)"
    exit 0
  fi
  sleep 10
done
echo "❌ 推送 gh-pages 失败（重试 3 次后放弃）" >&2
exit 1
