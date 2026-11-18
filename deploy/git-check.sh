#!/usr/bin/env bash
# ============================================================
#  Git 托管环境自检  deploy/git-check.sh
#
#  用法：
#     bash deploy/git-check.sh              # 在项目根目录跑
#     bash deploy/git-check.sh /opt/shiguangwu
#
#  只读取信息，不改任何东西。Git Bash / macOS / Linux 通用。
# ============================================================

set -u

# 允许指定项目目录，默认脚本所在目录的上一级
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="${1:-$(cd "$SCRIPT_DIR/.." && pwd)}"

PASS=0; WARN=0; FAIL=0
ok()   { printf "  \033[32mPASS\033[0m  %s\n" "$1"; PASS=$((PASS+1)); }
warn() { printf "  \033[33mWARN\033[0m  %s\n" "$1"; WARN=$((WARN+1)); }
bad()  { printf "  \033[31mFAIL\033[0m  %s\n" "$1"; FAIL=$((FAIL+1)); }
info() { printf "        %s\n" "$1"; }

echo "============================================================"
echo " Git 托管环境自检"
echo " 目录: $PROJECT_DIR"
echo "============================================================"

cd "$PROJECT_DIR" 2>/dev/null || { echo "目录不存在: $PROJECT_DIR"; exit 1; }

# ---------- 1. 安装与版本 ----------
echo ""
echo "[1] Git 安装"
if command -v git >/dev/null 2>&1; then
  VER="$(git --version | awk '{print $3}')"
  MAJOR="$(echo "$VER" | cut -d. -f1)"
  MINOR="$(echo "$VER" | cut -d. -f2)"
  if [ "$MAJOR" -gt 2 ] || { [ "$MAJOR" -eq 2 ] && [ "$MINOR" -ge 23 ]; }; then
    ok "git $VER"
  else
    warn "git $VER 偏旧，建议 2.23 以上（git switch / git restore 需要）"
  fi
else
  bad "未安装 git —— Debian/Ubuntu: sudo apt install git；macOS: brew install git"
fi

# ---------- 2. 身份 ----------
echo ""
echo "[2] 提交身份（user.name / user.email）"
NAME="$(git config user.name 2>/dev/null || true)"
MAIL="$(git config user.email 2>/dev/null || true)"
if [ -n "$NAME" ] && [ -n "$MAIL" ]; then
  ok "name=$NAME  email=$MAIL"
  case "$NAME" in
    *[0-9][0-9][0-9][0-9]*) warn "user.name 里含数字 ID，建议改成可读名字：git config user.name \"你的昵称\"" ;;
  esac
else
  bad "身份未配置 —— git config --global user.name \"你的名字\" && git config --global user.email \"你的邮箱\""
fi

# ---------- 3. 仓库 ----------
echo ""
echo "[3] 仓库状态"
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  ok "是 git 仓库（$(git rev-parse --show-toplevel)）"
else
  bad "当前目录不是 git 仓库 —— git init -b main"
fi

BRANCH="$(git rev-parse --abbrev-ref HEAD 2>/dev/null || echo '')"
if [ -n "$BRANCH" ] && [ "$BRANCH" != "HEAD" ]; then
  if [ "$BRANCH" = "main" ] || [ "$BRANCH" = "master" ]; then
    ok "当前分支 $BRANCH"
  else
    warn "当前分支 $BRANCH（默认分支通常是 main）"
  fi
else
  warn "处于游离 HEAD 或空仓库，尚未有提交"
fi

# ---------- 4. 远程 ----------
echo ""
echo "[4] 远程仓库"
URL="$(git remote get-url origin 2>/dev/null || true)"
if [ -z "$URL" ]; then
  bad "没有 origin —— git remote add origin git@github.com:<用户名>/<仓库>.git"
else
  ok "origin = $URL"
  case "$URL" in
    git@*|ssh://*) ok "认证方式 SSH（推荐，无需每次输入凭据）" ;;
    https://*)     warn "认证方式 HTTPS —— 需用 Personal Access Token 作为密码，且要存凭据" ;;
    *)             warn "无法识别的协议：$URL" ;;
  esac
fi

# ---------- 5. SSH 连通性 ----------
echo ""
echo "[5] 连通性"
if [ -n "$URL" ] && { echo "$URL" | grep -q '^git@'; }; then
  HOST="$(echo "$URL" | sed -E 's/^git@([^:]+):.*/\1/')"
  OUT="$(ssh -o BatchMode=yes -o ConnectTimeout=8 -T "git@$HOST" 2>&1 || true)"
  if echo "$OUT" | grep -qi "successfully authenticated"; then
    ok "SSH 到 $HOST 认证成功"
  elif echo "$OUT" | grep -qi "permission denied"; then
    bad "SSH 被拒 —— 公钥没加到 GitHub（Settings → SSH keys）"
    info "本机公钥：$(ls ~/.ssh/*.pub 2>/dev/null | head -1)"
  else
    warn "SSH 检测无结论：$(echo "$OUT" | head -1)"
  fi
elif [ -n "$URL" ]; then
  if git ls-remote --heads origin >/dev/null 2>&1; then
    ok "HTTPS 可读取远程"
  else
    bad "HTTPS 无法读取远程（凭据/Token 问题）"
  fi
fi

# ---------- 6. 与远程同步 ----------
echo ""
echo "[6] 同步状态"
git fetch --quiet origin 2>/dev/null || true
UP="$(git rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>/dev/null || true)"
if [ -z "$UP" ]; then
  warn "当前分支未设置上游 —— git branch -u origin/$BRANCH"
else
  AHEAD="$(git rev-list --count "$UP..HEAD" 2>/dev/null || echo 0)"
  BEHIND="$(git rev-list --count "HEAD..$UP" 2>/dev/null || echo 0)"
  if [ "$AHEAD" = "0" ] && [ "$BEHIND" = "0" ]; then
    ok "与 $UP 完全一致"
  else
    [ "$AHEAD" != "0" ] && warn "本地领先 $AHEAD 个提交未推送 —— git push"
    [ "$BEHIND" != "0" ] && warn "远程领先 $BEHIND 个提交 —— git pull --ff-only"
  fi
fi

DIRTY="$(git status --porcelain 2>/dev/null | wc -l | tr -d ' ')"
if [ "$DIRTY" = "0" ]; then
  ok "工作区干净"
else
  warn "工作区有 $DIRTY 处未提交改动（发版前要先提交或 stash）"
fi

# ---------- 7. 陷阱检查 ----------
echo ""
echo "[7] 敏感文件与换行"
for f in data/ public/uploads/ .env _tmptest/ tools/; do
  [ -e "$f" ] || continue
  if git check-ignore -q "$f" 2>/dev/null; then
    ok "$f 已被 .gitignore 忽略"
  else
    bad "$f 未被忽略！可能把数据/密钥/测试产物提交上去"
  fi
done

if [ -f .gitattributes ]; then
  if grep -q 'eol=lf' .gitattributes; then
    ok ".gitattributes 统一 LF（Linux 部署不会因 CRLF 报错）"
  else
    warn ".gitattributes 存在但没设 eol=lf"
  fi
else
  warn "缺少 .gitattributes —— 建议加：* text=auto eol=lf"
fi

# ---------- 8. 版本 ----------
echo ""
echo "[8] 版本标签"
LAST_TAG="$(git describe --tags --abbrev=0 --match 'v*' 2>/dev/null || true)"
if [ -n "$LAST_TAG" ]; then
  ok "最近标签 $LAST_TAG"
  if [ -f package.json ]; then
    PKG_VER="$(grep -o '"version"[[:space:]]*:[[:space:]]*"[^"]*"' package.json | head -1 | sed -E 's/.*"([^"]*)"$/\1/')"
    info "package.json version = $PKG_VER（应与标签一致）"
    [ "v$PKG_VER" = "$LAST_TAG" ] || warn "两者不一致 —— 用 node deploy/bump-version.js 发版可保持同步"
  fi
else
  warn "还没有 v* 标签 —— node deploy/bump-version.js patch \"说明\""
fi

# ---------- 汇总 ----------
echo ""
echo "============================================================"
printf " 结果：\033[32m%d 通过\033[0m" "$PASS"
[ "$WARN" -gt 0 ] && printf " / \033[33m%d 提醒\033[0m" "$WARN"
[ "$FAIL" -gt 0 ] && printf " / \033[31m%d 失败\033[0m" "$FAIL"
echo ""
echo "============================================================"
[ "$FAIL" -gt 0 ] && exit 1
exit 0
