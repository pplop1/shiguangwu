# Git 代码托管环境搭建与配置

从零到「能提交、能推送、能发版」的完整步骤。所有命令可直接复制执行。

> 配套自检脚本：`bash deploy/git-check.sh`（只读，不改任何东西）

---

## 一、环境检查与基础设置

### 1.1 确认已安装

```bash
git --version
# 期望：git version 2.30 以上（2.23+ 才有 git switch / git restore）
```

未安装：

```bash
# Debian / Ubuntu
sudo apt update && sudo apt install -y git

# CentOS / RHEL
sudo yum install -y git

# macOS
brew install git

# Windows：https://git-scm.com/download/win （或 winget install Git.Git）
```

### 1.2 提交身份（必做）

Git 的每次提交都记录作者，没配会直接拒绝提交。

```bash
git config --global user.name  "你的名字"
git config --global user.email "你的邮箱"
```

> **邮箱决定 GitHub 上的提交归属**。要用 GitHub 账号里已验证的邮箱，
> 否则提交会显示成"未关联用户"。名字只是显示名，可以随便起。

只对当前仓库生效（推荐多项目时用）：

```bash
git config user.name  "你的名字"
git config user.email "你的邮箱"
```

验证：

```bash
git config --get user.name
git config --get user.email
```

### 1.3 常用基础配置

```bash
# 默认分支名用 main（Git 2.28+）
git config --global init.defaultBranch main

# 中文文件名不要被转义成 \344\270\255
git config --global core.quotepath false

# 换行：提交时统一 LF（Linux 部署不会因为 CRLF 报 bad interpreter）
git config --global core.autocrlf false

# 记住冲突时的行为，避免误操作
git config --global pull.ff only        # pull 只做快进，防止悄悄产生合并提交
git config --global push.default simple
```

查看当前所有配置：

```bash
git config --list --show-origin | grep -E "user\.|core\.|pull\.|init\."
```

---

## 二、认证方式（二选一）

> ⚠️ **不要用账号密码**。GitHub 早已停止支持密码做 git 操作。

### 2.1 SSH（推荐，一次配置长期有效）

**第 1 步：生成密钥**（已有可跳过，别覆盖）

```bash
# 查看现有公钥
ls ~/.ssh/*.pub

# 没有就生成一把（邮箱换成你的）
ssh-keygen -t ed25519 -C "your-email@example.com"
# 一路回车即可；想加密码保护就在 passphrase 处输入
```

**第 2 步：把公钥加到 GitHub**

```bash
cat ~/.ssh/id_ed25519.pub
```

复制输出 → GitHub → **Settings** → **SSH and GPG keys** → **New SSH key** → 粘贴 → 保存。

**第 3 步：验证**

```bash
ssh -T git@github.com
# 成功会打印：Hi <用户名>! You've successfully authenticated...
# 注意：即使成功，退出码也是 1，这是正常的
```

**第 4 步（可选）：多把密钥时指定用哪把**

`~/.ssh/config`：

```
Host github-shiguangwu
  HostName github.com
  User git
  IdentityFile ~/.ssh/id_ed25519_shiguangwu
  IdentitiesOnly yes
```

之后 remote 用这个别名：`git@github-shiguangwu:用户名/仓库.git`

### 2.2 HTTPS + Personal Access Token

适合临时使用或没有 SSH 端口的环境。

1. GitHub → **Settings** → **Developer settings** → **Personal access tokens** → **Fine-grained tokens**
2. 选仓库、权限给 **Contents: Read and write**、设过期时间
3. 复制生成的 token（只显示一次）

```bash
git remote set-url origin https://github.com/用户名/仓库.git
# 首次 push 时用户名填 GitHub 用户名，密码填 token（不是账号密码）
```

**建议开启凭据缓存**，避免每次输入：

```bash
# Linux（缓存 1 小时）
git config --global credential.helper 'cache --timeout=3600'

# macOS（存钥匙串）
git config --global credential.helper osxkeychain

# Windows（凭据管理器）
git config --global credential.helper manager
```

---

## 三、仓库初始化 / 关联

### 3.1 已有本地代码，要推到新仓库

```bash
cd /path/to/project
git init -b main                    # 初始化，默认分支 main
git add -A
git commit -m "chore: 初始化仓库"
git remote add origin git@github.com:用户名/仓库.git
git push -u origin main             # -u 记住上游，以后直接 git push
```

### 3.2 远程已有仓库，要拉到本地

```bash
git clone git@github.com:用户名/仓库.git
cd 仓库目录
```

### 3.3 已有本地仓库，改关联到别的远程

```bash
git remote -v                       # 先看现状
git remote set-url origin git@github.com:新用户名/新仓库.git
git remote -v                       # 确认
```

### 3.4 检查关联是否正确

```bash
git remote -v
git ls-remote --heads origin        # 能列出远程分支就说明能连通
```

---

## 四、分支管理

### 4.1 本项目约定

| 分支 | 用途 |
|---|---|
| `main` | 稳定分支，线上部署的就是它 |
| 其他 | 改大功能时临时开，完成后合并回 `main` |

> 小改动（改文案、修样式）直接在 `main` 上提交即可 —— 本项目单人维护，不必强行走分支。

### 4.2 常用命令

```bash
git branch                          # 本地分支
git branch -a                       # 含远程分支
git switch -c feature/xxx           # 新建并切换（2.23+）
git switch main                     # 切回 main

git push -u origin feature/xxx      # 首次推送新分支

# 合并回 main
git switch main
git merge --ff-only feature/xxx
git push

git branch -d feature/xxx           # 删除本地分支
git push origin --delete feature/xxx # 删除远程分支
```

### 4.3 让 main 与远程保持一致

```bash
git fetch --prune                   # 拉取远程信息，顺手清掉已删除的远程分支引用
git status -sb                      # 看领先/落后多少
git pull --ff-only                  # 只做快进合并，有冲突就直接失败（更安全）
```

---

## 五、日常提交与推送

### 5.1 标准流程

```bash
git status                          # 1. 看改了什么
git diff                            # 2. 看具体内容
git add -A                          # 3. 暂存（或 git add 指定文件）
git commit -m "fix: 修正筛选器在窄屏下的换行"   # 4. 提交
git push                            # 5. 推送
```

### 5.2 提交信息规范（本项目实际用法）

| 前缀 | 用途 | 例子 |
|---|---|---|
| `feat:` | 新功能 | `feat: 后台新增版本更新页` |
| `fix:` | 修 bug | `fix: 登录后刷新页面点击失效` |
| `perf:` | 性能 | `perf: 资源打包 11→2 请求` |
| `docs:` | 文档 | `docs: 补充 Linux 部署说明` |
| `chore:` | 杂项/发版 | `chore(release): v1.1.2 - ...` |
| `security:` | 安全 | `security: 堵住 CSRF 的 Cookie 兜底路径` |

### 5.3 发版（每次更新都带版本号）

```bash
node deploy/bump-version.js patch "这一版改了什么"
# → 自动改 package.json、提交 chore(release)、打 tag vX.Y.Z

git push && git push --tags
```

版本习惯：**末位递增**（1.1.0 → 1.1.1 → 1.1.2），`minor` 只用于里程碑。

### 5.4 常见操作的撤销

```bash
git restore 文件                     # 丢弃工作区改动（未 add）
git restore --staged 文件            # 从暂存区撤回（已 add，未 commit）
git commit --amend -m "新的说明"      # 改最后一次提交信息（未推送前）
git reset --hard HEAD                # ⚠️ 清空所有未提交改动（不可恢复）
git revert <commit>                  # 安全撤销某个已推送的提交（产生新提交）
```

> ⚠️ 已推送的提交**不要用** `reset --hard` + `push --force`，会改写历史。
> 用 `git revert` 生成一条反向提交。

---

## 六、验证清单（逐条跑，全绿即环境就绪）

```bash
# 1) 版本
git --version

# 2) 身份
git config --get user.name && git config --get user.email

# 3) 仓库
git rev-parse --is-inside-work-tree

# 4) 远程
git remote -v

# 5) 连通性（SSH 会返回 1，看输出里是否有 successfully authenticated）
ssh -T git@github.com

# 6) 能读到远程分支
git ls-remote --heads origin

# 7) 同步状态
git fetch --prune && git status -sb

# 8) 试提交（空提交，不产生实际改动）
git commit --allow-empty -m "test: 环境验证" && git push && git log --oneline -1

# 9) 版本标签
git tag --list "v*" | sort -V

# 10) 一键自检
bash deploy/git-check.sh
```

`git-check.sh` 会检查 8 组项目并给出 PASS / WARN / FAIL 与修复建议：

```
[1] Git 安装          [2] 提交身份        [3] 仓库状态      [4] 远程仓库
[5] 连通性            [6] 同步状态        [7] 敏感文件与换行 [8] 版本标签
```

---

## 七、常见问题

| 现象 | 原因 | 处理 |
|---|---|---|
| `Permission denied (publickey)` | 公钥没加到 GitHub，或用的密钥不对 | `ssh -T git@github.com` 先验证；多密钥时配 `~/.ssh/config` |
| `Host key verification failed` | 首次连接没确认指纹 | `ssh-keyscan github.com >> ~/.ssh/known_hosts` |
| `Authentication failed` (HTTPS) | 用了账号密码 | 改用 Personal Access Token |
| `Please tell me who you are` | 没配 user.name/email | 见 1.2 |
| `Updates were rejected` | 远程有本地没有的提交 | `git pull --ff-only` 后再 push |
| `fatal: refusing to merge unrelated histories` | 两个仓库各自有提交历史 | 确认可合并后 `git pull --allow-unrelated-histories` |
| 中文文件名显示成 `\344\270\255` | 默认转义 | `git config --global core.quotepath false` |
| Linux 上脚本报 `bad interpreter` | 文件是 CRLF 换行 | 用 `.gitattributes` 统一 `eol=lf`（本项目已有） |
| `data/` 被误提交 | `.gitignore` 没生效 | `git rm -r --cached data/` 后提交；确认 `.gitignore` 含 `data/` |
| push 很慢 / 超时 | 网络问题 | 重试；或配代理 `git config --global http.proxy http://127.0.0.1:7890` |

---

## 八、本项目的现状（已配置好，供对照）

| 项 | 值 |
|---|---|
| 仓库 | `git@github.com:pplop1/shiguangwu.git` |
| 协议 | SSH（用 `~/.ssh/id_ed25519`） |
| 默认分支 | `main` |
| 提交身份 | `user.name=shiguangwu`，`user.email=<你的 GitHub 邮箱>`（仓库级） |
| 版本标签 | `v1.1.0` → `v1.1.1` → `v1.1.2` |
| 忽略规则 | `data/`、`public/uploads/`、`.env`、`_tmptest/`、`tools/`、`_audit/`、`docs/` |
| 换行 | `.gitattributes` 统一 `eol=lf` |
| 发版 | `node deploy/bump-version.js patch "说明"` |

自检命令：

```bash
bash deploy/git-check.sh
```
