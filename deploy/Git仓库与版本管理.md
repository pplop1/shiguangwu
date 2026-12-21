# Git 仓库连接与版本管理

> ⚠️ **不要用账号密码**。
> GitHub 早已停止支持用密码做 git 操作；把密码写进任何配置、脚本、环境变量都是风险。
> 正确做法是下面两种**可撤销、可限权**的凭证。

---

## 一、仓库可见性与开源协议

仓库已设为 **Public（公开）** 并以 **MIT License** 开源：

- 仓库地址：<https://github.com/pplop1/shiguangwu>
- 开源协议：[LICENSE](../LICENSE)
- 当前版本：`v1.0.0`
- 飞书文档：<https://my.feishu.cn/docx/Chu1dDbCNoU26pxT3e8ciSdYn6e>

验证是否公开（未登录访问应返回 200）：

```bash
curl -s -o /dev/null -w "%{http_code}\n" https://api.github.com/repos/pplop1/shiguangwu
# 200 = 公开；404 = 私有（或不存在）
```

如以后想把某个派生仓库改为私有：GitHub 仓库 → **Settings** → **Danger Zone** → **Change repository visibility** → **Make private**。

---

## 二、给网站配「只读凭据」

网站和仓库之间有**两条独立通道**，权限分开给，互不影响：

| 用途 | 凭证类型 | 权限 | 存放位置 |
|---|---|---|---|
| 后台「检查更新」读最新提交/版本号 | **Personal Access Token** | Contents: **Read-only** | 服务环境变量 `GITHUB_TOKEN` |
| 更新时 `git pull` 拉代码 | **Deploy Key**（SSH 密钥） | **只读**（默认） | 服务器 `~/.ssh/` + 仓库 Deploy keys |

### 2.0 先说结论：公开仓库检查更新**通常不需要** Token

服务端检测新版本时优先走 `git ls-remote origin`；仓库公开后也可以直接访问 GitHub API。所以：

- ✅ 公开仓库可以直接检查更新
- ✅ 不需要 Personal Access Token
- ✅ `git ls-remote` 方式不消耗 GitHub API 的 60 次/小时匿名限额

**只有当服务器无法使用 `git ls-remote`**（比如没装 git / 没有 HTTPS 凭据 / 网络限制），回退到 GitHub API 并触发限流时，才需要配置只读 Token。私有派生仓库则仍需 Token 或 Deploy Key。

### 2.1 生成 Token（仅在回退到 GitHub API 时需要）

1. GitHub → **Settings**（个人设置，不是仓库设置）
2. **Developer settings** → **Personal access tokens** → **Fine-grained tokens** → **Generate new token**
3. 填：
   - Token name：`shiguangwu-update-check`
   - Expiration：90 天（到期重新生成，比永久安全）
   - Repository access：**Only select repositories** → 选 `shiguangwu`
   - Permissions → Repository permissions → **Contents: Read-only**
4. 生成后复制（只显示一次）

配到服务器：

```bash
sudo nano /etc/systemd/system/shiguangwu.service
# [Service] 段加一行：
Environment=GITHUB_TOKEN=github_pat_xxxxxxxxxxxx

sudo systemctl daemon-reload
sudo systemctl restart shiguangwu
```

PM2 则改 `ecosystem.config.js`：

```js
env: {
  NODE_ENV: 'production',
  PORT: 4000,
  GITHUB_TOKEN: 'github_pat_xxxxxxxxxxxx'
}
```

```bash
pm2 restart shiguangwu --update-env
```

> 配好后回到后台「版本更新」页点「检查更新」，应能看到「仓库最新 v1.x.x」。
> 如果仍然 404：确认 token 勾了该仓库、且 `config.js` 里的 `updateRepo` 与仓库名一致。

### 2.2 配 Deploy Key（给 `git pull` 用）

在**服务器上**生成一对专供部署的密钥（不要复用你个人电脑的私钥）：

```bash
sudo -u www-data ssh-keygen -t ed25519 -C "shiguangwu-deploy" -f /var/www/.ssh/shiguangwu_deploy -N ""
sudo cat /var/www/.ssh/shiguangwu_deploy.pub
```

复制公钥 → GitHub 仓库 → **Settings** → **Deploy keys** → **Add deploy key**：
- Title：`shiguangwu-server`
- Key：粘贴上面的公钥
- **Allow write access：不勾**（部署只需要读）

服务器上告诉 git 用这把钥匙：

```bash
sudo -u www-data tee -a /var/www/.ssh/config >/dev/null <<'EOF'
Host github-shiguangwu
  HostName github.com
  User git
  IdentityFile /var/www/.ssh/shiguangwu_deploy
  IdentitiesOnly yes
EOF

cd /opt/shiguangwu
sudo -u www-data git remote set-url origin github-shiguangwu:pplop1/shiguangwu.git
sudo -u www-data git fetch --dry-run    # 验证能读到
```

> 用 deploy key 时仓库**不需要**公开，网站也能拉代码 —— 这就是"私人仓库 + 网站可连接"的正确做法。

---

## 三、版本号规范

用的是**语义化版本**（`v主.次.修`），每次更新都带一个：

| 类型 | 什么时候用 | 例子 |
|---|---|---|
| `patch` | 修 bug、改文案、调样式 | 1.1.0 → **1.1.1** |
| `minor` | 新增功能、不改数据结构 | 1.1.0 → **1.2.0** |
| `major` | 改数据结构、不兼容旧版 | 1.1.0 → **2.0.0** |

### 发版一条命令

```bash
node deploy/bump-version.js patch "修了筛选器在窄屏下换行的问题"
# 或 minor / major
```

它会自动：
1. 递增 `package.json` 的 version
2. 提交 `chore(release): v1.1.1 - 说明`
3. 打注解 tag `v1.1.1`
4. 提示推送命令

然后推送：

```bash
git push && git push --tags
```

> 工作区有未提交改动时它会**拒绝执行**，避免把无关改动混进发版提交。

### 版本号在哪里能看到

| 位置 | 显示 |
|---|---|
| 后台「版本更新」页 | 当前版本 `v1.1.1 · d69fe9a` |
| 检查更新的远端列 | 仓库最新 `v1.1.1 · 7fa2c10` |
| `git tag` | `v1.0.0` `v1.1.0` `v1.1.1` … |

---

## 四、日常更新流程（推荐顺序）

```bash
# 1) 本地改代码、测通
node tools/selftest.js          # 后端自检（若本地保留了 tools/）
python tools/ui-check.py        # 界面回归

# 2) 发版（自动改版本号 + 提交 + 打 tag）
node deploy/bump-version.js minor "新增版本更新页"

# 3) 推送代码与标签
git push && git push --tags

# 4) 服务器上：后台 →「版本更新」→ 检查更新 → 立即更新 → 重启服务
#    或手动：
#    cd /opt/shiguangwu && sudo -u www-data git pull --ff-only && sudo systemctl restart shiguangwu
```

---

## 五、常见问题

| 现象 | 原因 | 处理 |
|---|---|---|
| 检查更新 404 | 私有仓库未配 token，或 token 没勾这个仓库 | 见 2.1；确认 `config.js` 的 `updateRepo` |
| 检查更新 403 | 未认证 API 限流（60 次/小时） | 配 token 后额度提到 5000/小时 |
| `git pull` 提示 Permission denied | deploy key 未配或 SSH config 没生效 | 见 2.2，用 `ssh -T git@github-shiguangwu` 验证 |
| `git pull` 提示本地有改动冲突 | 服务器上的代码被手改过 | `git stash` → pull → 按需 `git stash pop` |
| 更新后页面没变化 | 服务没重启 | 后台点「重启服务」，或手动 restart |
| 版本号显示成 commit 而不是 v1.x | 还没打过 tag | `node deploy/bump-version.js minor "..."` |

---

## 六、安全提醒

- ❌ **不要把 GitHub 密码发在聊天、邮件、工单里**。已经发过的，立刻去
  Settings → Password and authentication 改密码，并开启 **2FA**。
- ❌ 不要用「账号密码」做 git 认证，也不要写进任何配置文件。
- ✅ Token 与 Deploy Key 都按**最小权限**给（只读 Contents），并设过期时间。
- ✅ 泄露时立即撤销：Token 在 Settings → Developer settings 删除；Deploy Key 在仓库 Settings → Deploy keys 删除。
- ✅ 本项目的 `data/` 与 `public/uploads/` 从未进入版本控制，所以仓库里**不含**用户数据、密码哈希与上传图片。
