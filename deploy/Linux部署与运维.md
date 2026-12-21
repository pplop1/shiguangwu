# Linux 部署与运维

> 本项目是**零依赖 Node 应用**（没有 `npm install` 这一步，`package.json` 里没有任何 dependencies），
> 所以部署就是「把代码放上去 + 用 node 跑起来」。下面命令全部在 Linux 上执行。
>
> **当前版本：v1.0.0（MIT 开源）**
> GitHub：<https://github.com/pplop1/shiguangwu>
> 飞书文档（含完整部署命令）：<https://my.feishu.cn/docx/Chu1dDbCNoU26pxT3e8ciSdYn6e>
> 更完整的一站式服务器部署命令（含国内网络获取代码、Windows Server、安全清单）：见根目录 **[DEPLOY.md](../DEPLOY.md)**。

---

## 一、环境要求

| 项 | 要求 | 检查命令 |
|---|---|---|
| Node.js | **≥ 18**（用到 `zlib.brotliCompress`、`fs.promises`） | `node -v` |
| 内存 | ≥ 256MB（预热缓存约 1MB，主要看数据量） | `free -h` |
| 磁盘 | ≥ 100MB（含上传图片与日志） | `df -h` |
| 权限 | 能写 `data/` 与 `public/uploads/` | — |

安装 Node（Debian/Ubuntu）：

```bash
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
sudo apt-get install -y nodejs
node -v && npm -v
```

---

## 二、首次部署

```bash
# 1) 取代码（GitHub 直连）
sudo mkdir -p /opt && cd /opt
sudo git clone https://github.com/pplop1/shiguangwu.git shiguangwu
cd shiguangwu
sudo git checkout v1.0.0          # 使用 1.0 正式版

# 国内服务器访问 GitHub 慢时，可改用加速镜像（任选其一）：
# sudo git clone https://ghfast.top/https://github.com/pplop1/shiguangwu.git shiguangwu
# sudo git clone https://gitclone.com/github.com/pplop1/shiguangwu.git shiguangwu

# 2) 目录权限（服务以 www-data 运行）
sudo chown -R www-data:www-data /opt/shiguangwu
sudo mkdir -p data/logs public/uploads
sudo chmod -R 750 data

# 3) 目录权限确认：data/ 必须可写，否则启动会报 EACCES
sudo -u www-data test -w /opt/shiguangwu/data && echo "data 可写 ✅"

# 4) 直接跑（前台，用于首次验证）
sudo -u www-data PORT=4000 node server/server.js
```

另开一个终端验证：

```bash
curl -s http://127.0.0.1:4000/health
# {"ok":true,"uptime":12,"resources":39,...}

# 首页 / 列表 / 后台入口应返回 200
for p in / /list /login /mgr-9f2c7e; do
  echo "$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:4000$p)  $p"
done
```

> 首次启动会自动创建 `data/*.json` 与 `data/.secret.key`。
> **`.secret.key` 必须单独备份** —— 它用来解密「管理员密码可查看」，
> 丢了之后后台里已保存的密码无法再查看（只能重新设置）。

---

## 三、常驻运行（二选一）

### 方案 A：systemd（推荐，系统级）

```bash
# 按你的实际路径/用户修改 deploy/shiguangwu.service 里的 User、WorkingDirectory
sudo cp deploy/shiguangwu.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now shiguangwu

# 状态与日志
sudo systemctl status shiguangwu
sudo journalctl -u shiguangwu -f --lines=100
```

### 方案 B：PM2（更轻，适合非 root）

```bash
sudo npm i -g pm2
pm2 start ecosystem.config.js
pm2 save
pm2 startup            # 按提示执行它输出的那行命令，实现开机自启

pm2 status
pm2 logs shiguangwu --lines 100
pm2 restart shiguangwu
```

> ⚠️ **固定单实例**（`instances: 1` / `Type=simple`）。
> 站长令牌、访问密码通行证密钥、压缩缓存都存在**进程内存**里，
> 开多实例会各存一份，出现「在这台登录、到那台不认」。要横向扩展得先把会话挪到外部存储。

---

## 四、Nginx 反向代理（配域名与 HTTPS）

```nginx
server {
    listen 80;
    server_name shiguang.example.com;

    # 上传图片可能较大，放宽请求体
    client_max_body_size 8m;

    # 静态资源带 /a/ 前缀 + 一年 immutable 缓存，交给 Nginx 直出更快
    location /a/ {
        proxy_pass http://127.0.0.1:4000;
        proxy_set_header Host $host;
        proxy_cache_valid 200 30d;
        add_header Cache-Control "public, max-age=31536000, immutable";
    }

    location / {
        proxy_pass http://127.0.0.1:4000;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 60s;
    }
}
```

```bash
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d shiguang.example.com     # 申请证书
```

配了 HTTPS 后，建议在 systemd/PM2 里加 `COOKIE_SECURE=1`，让会话 Cookie 带 `Secure`。

> **注意**：本项目默认**不信任** `X-Forwarded-For`（防伪造 IP 绕过限流）。
> 放在 Nginx 后面且确认代理可信时，可显式设置 `TRUST_PROXY=1`（如已实现该开关）。

---

## 五、日常运维命令

```bash
# 更新代码并重启
cd /opt/shiguangwu
sudo -u www-data git pull
sudo systemctl restart shiguangwu          # systemd
# pm2 restart shiguangwu                   # PM2

# 看日志（应用自己的日志也写到 data/logs/，按天分文件）
tail -f data/logs/error-$(date +%F).log
tail -f data/logs/access-$(date +%F).log

# 健康检查（可接监控）
curl -s http://127.0.0.1:4000/health

# 备份（只备份 data/ 即可；uploads 如果放对象存储可跳过）
tar czf /var/backups/shiguangwu-$(date +%F).tar.gz \
    -C /opt/shiguangwu data public/uploads
```

### 迁移到新服务器

```bash
# 旧机：打包
tar czf site.tgz -C /opt/shiguangwu data public/uploads

# 新机：解包后跑一次离线恢复（会做引用完整性预检）
tar xzf site.tgz -C /opt/shiguangwu
node tools/restore.js --dry-run            # 先演练
node tools/restore.js --yes                # 正式恢复
```

---

## 六、验证清单（部署后逐条跑）

```bash
# 1) 服务活着
curl -s http://127.0.0.1:4000/health | grep '"ok":true'

# 2) 关键页面 200
for p in / /list /featured /my /login /mgr-9f2c7e /staff-x3k9d2; do
  printf "%s  %s\n" "$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:4000$p)" "$p"
done

# 3) 压缩生效（应看到 br 或 gzip）
CSS=$(curl -s http://127.0.0.1:4000/ | grep -oE '/a/[a-z0-9]{8}' | head -1)
curl -sI -H 'Accept-Encoding: br,gzip' "http://127.0.0.1:4000$CSS" | grep -i content-encoding

# 4) 长缓存生效
curl -sI "http://127.0.0.1:4000$CSS" | grep -i cache-control
# 期望: public, max-age=31536000, immutable

# 5) HTML 不缓存（保证改版立刻生效）
curl -sI http://127.0.0.1:4000/list | grep -i cache-control
# 期望: no-store, no-cache, must-revalidate

# 6) 后台可登录（用真实密码）
curl -s -X POST http://127.0.0.1:4000/api/login \
  -H 'Content-Type: application/json' -d '{"password":"你的后台密码"}'
```

---

## 七、常见问题

| 现象 | 原因 | 处理 |
|---|---|---|
| `EACCES: permission denied, open 'data/...'` | 运行用户对 `data/` 无写权限 | `chown -R www-data:www-data data` |
| `EADDRINUSE :4000` | 端口被占 | `ss -lntp \| grep 4000` 找到进程后 kill，或改 `PORT` |
| 页面样式全丢 | 反向代理没转发 `/a/` 路径 | 检查 Nginx `location /a/` |
| 后台改了没生效 | 代理层缓存了 HTML | 确认 `/` 路径不带缓存（本项目 HTML 是 `no-store`） |
| 上传图片 404 | `public/uploads` 未随代码迁移 | 从旧机一起打包，或重新上传 |
| 重启后访客要重输访问密码 | 通行证签名密钥在进程内存，重启即失效 | 设计如此；如要跨重启保留，需把密钥落盘 |

---

## 八、不要做的事

- ❌ 不要用 `npm install`（本项目零依赖，装了反而可能引入版本冲突）
- ❌ 不要开多实例/多 worker（内存态会话会分裂）
- ❌ 不要把 `data/.secret.key` 提交到仓库或放进公开备份
- ❌ 不要在 `/a/` 路径上加 `?v=` 或改缓存策略（URL 已含内容指纹）
- ❌ 不要用 CRLF 保存 `.sh` 脚本（`.gitattributes` 已统一 LF，克隆时保持默认即可）

---

## 九、版本更新（后台一键更新）

后台左侧菜单 **「版本更新」** 会读取 GitHub 上的最新提交，和本地 git HEAD 比对。

### 9.1 为什么更新不会丢数据

仓库里**只有网站代码**（`server/`、`public/`），`data/` 与 `public/uploads/` 从项目第一天起就在
`.gitignore` 里，**从未进入版本控制**。所以 `git pull` 只会替换代码文件，碰不到数据。

更新流程还额外做了三件事：
1. 更新前把 `data/` 里的全部 JSON 与 `.secret.key` 备份到 `data/_pre-update-<时间>/`
2. 更新后统计 `data/` 里的 JSON 数量，确认数据还在
3. 记住更新前的 commit，出问题可一键「回滚上一版」

### 9.2 前置条件

| 条件 | 说明 |
|---|---|
| 必须是 `git clone` 下来的目录 | 否则无法 `git pull`，页面会提示「不是 git 仓库」 |
| 服务器能访问 `api.github.com` 或 `git ls-remote` 可用 | 离线环境可忽略此页，手动 `git pull` |
| **公开仓库通常不需要 `GITHUB_TOKEN`** | 仓库已开源，优先走 `git ls-remote`；仅当服务器无法用 git 访问 GitHub、回退到 API 且触发匿名限流时才需要配置只读 Token |

```bash
# 可选：仅当 git ls-remote 不可用并回退 API 时需要
# 生成一个只读的 fine-grained token（Repository permissions -> Contents: Read-only）
sudo nano /etc/systemd/system/shiguangwu.service
# 在 [Service] 段加一行：
Environment=GITHUB_TOKEN=ghp_你的token

sudo systemctl daemon-reload && sudo systemctl restart shiguangwu
```

PM2 则在 `ecosystem.config.js` 的 `env` 里加 `GITHUB_TOKEN: '...'`。

### 9.3 使用步骤

1. 打开后台 → 左侧「版本更新」
2. 点 **检查更新**：显示当前版本、仓库最新版本、最新提交说明
3. 有新版本时页面会**弹窗询问**是否更新
4. 点「立即更新」→ 自动备份数据 → `git fetch` + 快进合并
5. 更新后点「重启服务」（**需要 PM2 / systemd 托管**，未托管时页面会拒绝并提示手动重启）
6. 出问题点「回滚上一版」

> 服务必须在 PM2 或 systemd 下运行，网页重启才有意义（`process.exit` 后由守护进程拉起）。
> 裸 `node server/server.js` 前台运行时，页面会明确拒绝重启，避免把站点搞停。

### 9.4 手动更新（等价操作）

```bash
cd /opt/shiguangwu
sudo -u www-data git pull --ff-only
sudo systemctl restart shiguangwu
```

如果提示有本地改动冲突：

```bash
sudo -u www-data git stash          # 暂存本地改动
sudo -u www-data git pull --ff-only
sudo -u www-data git stash pop      # 需要的话再取回
```

---

## 十、仓库里有什么 / 没什么

```
server/        后端（24 个文件）
public/        前端（91 个文件：html / css / js / assets）
deploy/        部署配置与文档（含离线恢复脚本 restore.js）
package.json   ecosystem.config.js   README.md   .gitignore   .gitattributes
```

**不在仓库里**（`.gitignore` 固定排除）：

| 目录 | 原因 |
|---|---|
| `data/` | 用户口令哈希、审计 IP、后台密码哈希、运行日志 |
| `public/uploads/` | 用户上传图片 |
| `_tmptest/` `tools/` `_audit/` `docs/` | 测试脚本、截图、开发文档，不属于网站主体 |

> 因此 `git clone` 下来的仓库是「干净的网站主体」，部署后第一次启动会自动创建 `data/`。
