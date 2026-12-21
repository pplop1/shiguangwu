# 🚀 拾光坞 v1.0.0 服务器部署指南

适用于 **Linux 服务器（云服务器 / VPS / 独立主机）**，以 Ubuntu 22.04 / 24.04、Debian 12 为例，CentOS / Rocky / AlmaLinux 附替代命令。

- 项目仓库：<https://github.com/pplop1/shiguangwu>
- 飞书文档（含部署命令与使用说明）：<https://my.feishu.cn/docx/Chu1dDbCNoU26pxT3e8ciSdYn6e>
- 当前版本：**v1.0.0**（MIT 开源）
- 运行要求：**Node.js ≥ 18**，零第三方依赖，**不需要 `npm install`**，不需要数据库
- 默认端口：**4000**（可用 `.env` 的 `PORT` 修改）
- 默认后台入口：`http://服务器IP:4000/mgr-9f2c7e`（初始密码 `admin123`，首次登录后务必修改）

> 国内服务器如果访问 GitHub 较慢，请直接跳到 [三、国内网络获取代码](#三国内网络获取代码无需-vpn)。

---

## 一、服务器准备

### 1.1 系统更新与基础工具（Ubuntu / Debian）

```bash
sudo apt-get update
sudo apt-get install -y curl git ca-certificates nginx
```

### 1.2 安装 Node.js 20 LTS（Ubuntu / Debian）

```bash
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
sudo apt-get install -y nodejs
node -v    # 应显示 v18+（推荐 v20/v22）
git --version
```

### 1.3 CentOS / Rocky / AlmaLinux 替代命令

```bash
sudo dnf install -y curl git nginx
curl -fsSL https://rpm.nodesource.com/setup_20.x | sudo bash -
sudo dnf install -y nodejs
node -v
```

### 1.4 放行防火墙端口

```bash
# Ubuntu ufw
sudo ufw allow OpenSSH
sudo ufw allow 'Nginx Full'
sudo ufw enable
sudo ufw status

# CentOS / Rocky / AlmaLinux firewalld
sudo firewall-cmd --permanent --add-service=http
sudo firewall-cmd --permanent --add-service=https
sudo firewall-cmd --reload
```

> 如果暂时不用 Nginx、直接通过 `服务器IP:4000` 访问，还需放行 4000 端口（`sudo ufw allow 4000/tcp`）。**生产环境建议使用 Nginx + HTTPS，不要长期直接暴露 4000 端口。**

---

## 二、从 GitHub 获取代码

```bash
sudo mkdir -p /opt/shiguangwu
sudo git clone https://github.com/pplop1/shiguangwu.git /opt/shiguangwu
cd /opt/shiguangwu
sudo git checkout v1.0.0    # 使用 1.0 正式版（也可留在 main 分支）
```

如果服务器未安装 git，也可以下载压缩包：

```bash
curl -fL https://github.com/pplop1/shiguangwu/archive/refs/tags/v1.0.0.tar.gz -o /tmp/shiguangwu.tar.gz
sudo mkdir -p /opt/shiguangwu
sudo tar xzf /tmp/shiguangwu.tar.gz --strip-components=1 -C /opt/shiguangwu
```

---

## 三、国内网络获取代码（无需 VPN）

GitHub 在中国大陆部分地区可能存在访问慢、连接重置等情况。下面是几种**不依赖 VPN** 的获取方式；第三方加速服务的可用性可能变化，失效时换用下一条或改用 Gitee / GitCode 镜像。

### 3.1 使用加速地址克隆（任选其一）

```bash
# 方式 A：ghfast 加速
sudo git clone https://ghfast.top/https://github.com/pplop1/shiguangwu.git /opt/shiguangwu

# 方式 B：gitclone 镜像
sudo git clone https://gitclone.com/github.com/pplop1/shiguangwu.git /opt/shiguangwu

# 方式 C：如果已有 GitHub 仓库可访问但很慢，可改用 GitHub 的 codeload 下载
curl -fL https://ghfast.top/https://github.com/pplop1/shiguangwu/archive/refs/tags/v1.0.0.tar.gz -o /tmp/shiguangwu.tar.gz
```

### 3.2 jsDelivr CDN 直接读取仓库文件（国内可访问）

仓库公开后，可通过 jsDelivr 直接访问 `main` 或 `v1.0.0` 标签下的文件：

```bash
# 查看 README
curl -fL https://cdn.jsdelivr.net/gh/pplop1/shiguangwu@v1.0.0/README.md

# 查看部署指南
curl -fL https://cdn.jsdelivr.net/gh/pplop1/shiguangwu@v1.0.0/DEPLOY.md
```

### 3.3 长期方案：导入到 Gitee / GitCode

1. 打开 [Gitee](https://gitee.com) 或 [GitCode](https://gitcode.com)，登录账号；
2. 选择「新建仓库 / 导入 GitHub 仓库」，粘贴 `https://github.com/pplop1/shiguangwu`；
3. 导入完成后，把下面的克隆地址换成你的 Gitee / GitCode 仓库地址：

```bash
sudo git clone https://gitee.com/你的用户名/shiguangwu.git /opt/shiguangwu
```

> 本仓库的**提交与代码**可以通过上述方式镜像；飞书文档、成员与 Issues 以 GitHub 主仓库为准。

---

## 四、配置与首次启动

```bash
cd /opt/shiguangwu

# 1) 创建运行数据目录（权限必须可写，否则启动报 EACCES）
sudo mkdir -p data/logs public/uploads

# 2) 准备环境变量（.env 已被 .gitignore 忽略，不会进入仓库）
sudo cp .env.example .env
sudo nano .env
```

`.env` 至少修改以下项：

```dotenv
PORT=4000
ADMIN_PASSWORD=请替换成你的强密码
ADMIN_PATH=/mgr-9f2c7e
UPDATE_REPO=pplop1/shiguangwu
UPDATE_BRANCH=main
```

> 建议把 `ADMIN_PATH` 换成自己随机生成的一串路径（例如 `/mgr-a7d21c`），改完重启服务生效。
> 也可以把 `PORT` 改成其他空闲端口；下面示例统一按 4000。

设置目录权限（服务将以 `www-data` 用户运行）：

```bash
sudo chown -R www-data:www-data /opt/shiguangwu
sudo chmod -R 750 /opt/shiguangwu/data

# 确认 data 可写
sudo -u www-data test -w /opt/shiguangwu/data && echo "data 可写 ✅"
```

首次验证启动：

```bash
sudo -u www-data node server/server.js
```

看到 `✅ 拾光坞 已启动` 后，另开一个终端执行：

```bash
curl -s http://127.0.0.1:4000/health
# 期望：{"ok":true,"uptime":...,"resources":0,...}
```

确认无误后按 `Ctrl+C` 停止前台进程，进入常驻运行。

---

## 五、常驻运行：systemd（推荐）

```bash
# 复制项目自带的 service 文件
sudo cp deploy/shiguangwu.service /etc/systemd/system/shiguangwu.service

# 如你修改过目录、运行用户或端口，请按实际修改以下三项：
#   User=www-data
#   WorkingDirectory=/opt/shiguangwu
#   Environment=PORT=4000
sudo nano /etc/systemd/system/shiguangwu.service

sudo systemctl daemon-reload
sudo systemctl enable --now shiguangwu
sudo systemctl status shiguangwu --no-pager
```

常用操作：

```bash
sudo systemctl restart shiguangwu     # 重启
sudo systemctl stop shiguangwu        # 停止
sudo systemctl start shiguangwu       # 启动
sudo journalctl -u shiguangwu -f --lines=100   # 实时日志
tail -f /opt/shiguangwu/data/logs/error-$(date +%F).log
```

> ⚠️ 本项目固定**单实例**运行。站长登录令牌、访问密码通行证密钥与压缩缓存都在进程内存中，开多实例会导致会话不一致。

---

## 六、常驻运行：PM2（备选）

```bash
sudo npm install -g pm2
cd /opt/shiguangwu
sudo -u www-data pm2 start ecosystem.config.js
sudo -u www-data pm2 save
pm2 status
pm2 logs shiguangwu --lines 100

# 开机自启：执行下面命令并按它输出的提示操作
pm2 startup
```

更新代码后：

```bash
pm2 restart shiguangwu --update-env
```

> PM2 和 systemd 二选一即可，不要同时用两个进程管理器拉起同一个实例。

---

## 七、Nginx 反向代理与 HTTPS

### 7.1 写入 Nginx 配置

```bash
sudo nano /etc/nginx/sites-available/shiguangwu
```

内容如下（把 `shiguang.example.com` 换成你自己的域名；如直接用 IP，把 `server_name` 写成 `_`）：

```nginx
server {
    listen 80;
    listen [::]:80;
    server_name shiguang.example.com;

    client_max_body_size 8m;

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

启用并重载：

```bash
sudo ln -s /etc/nginx/sites-available/shiguangwu /etc/nginx/sites-enabled/shiguangwu
sudo nginx -t
sudo systemctl reload nginx
```

### 7.2 申请免费 HTTPS 证书（Let's Encrypt）

```bash
sudo apt-get install -y certbot python3-certbot-nginx
sudo certbot --nginx -d shiguang.example.com
sudo systemctl reload nginx
```

申请完成后，建议在 `/etc/systemd/system/shiguangwu.service`（或 `.env`）中加一行：

```dotenv
COOKIE_SECURE=1
```

然后 `sudo systemctl daemon-reload && sudo systemctl restart shiguangwu`。
若在 Nginx 后面并确认只有可信代理能连到本机，可再加 `TRUST_PROXY=1` 以正确识别客户端 IP（限流与日志使用）。

### 7.3 域名解析

在域名控制台添加 **A 记录**：`@` / `www` → 服务器公网 IP；等待 DNS 生效后用浏览器访问：

```text
https://shiguang.example.com
https://shiguang.example.com/mgr-9f2c7e
```

---

## 八、上线后首次设置

1. 打开后台：`https://你的域名/mgr-9f2c7e`
2. 用 `.env` / `server/config.js` 里的初始管理员密码登录；
3. 进入「账户设置」或「站点设置」修改管理员密码（之后 `ADMIN_PASSWORD` 不再生效）；
4. 进入「用户 → 用户设置」：
   - 开启「用户登录开关」= 访客必须登录/注册才能浏览资源；
   - 关闭 = 游客免登录浏览，点赞/收藏/我的中心仍需登录；
   - 可单独关闭「开放注册」。
5. 进入「站点设置」填好站点名称、图标、页脚与首页文案；
6. 确认 `data/` 与 `public/uploads/` 已加入定时备份（见下一节）。

---

## 九、更新、回滚与备份

### 9.1 手动更新（Git 方式）

```bash
cd /opt/shiguangwu
sudo -u www-data git pull --ff-only
sudo systemctl restart shiguangwu
curl -s http://127.0.0.1:4000/health
```

### 9.2 后台一键更新

后台左侧「版本更新」：检查更新 → 立即更新 → 重启服务 → 出错可回滚上一版。
更新只会替换代码，`data/` 与 `public/uploads/` 不进入版本控制，不会丢数据。

### 9.3 回滚

```bash
cd /opt/shiguangwu
sudo -u www-data git log --oneline -5
sudo -u www-data git checkout <上一个提交或标签>
sudo systemctl restart shiguangwu
```

### 9.4 备份（必须包含 `data/` 与 `public/uploads/`）

```bash
sudo mkdir -p /var/backups/shiguangwu
sudo tar czf /var/backups/shiguangwu/data-$(date +%F).tar.gz \
  -C /opt/shiguangwu data public/uploads
```

> `data/` 内含 `settings.json`、用户口令哈希、审计日志、数据库备份，以及 **`data/.secret.key`**；请妥善保管备份文件，不要公开上传。

### 9.5 恢复

```bash
sudo systemctl stop shiguangwu
sudo tar xzf /var/backups/shiguangwu/data-YYYY-MM-DD.tar.gz -C /opt/shiguangwu
sudo chown -R www-data:www-data /opt/shiguangwu/data /opt/shiguangwu/public/uploads
sudo systemctl start shiguangwu
curl -s http://127.0.0.1:4000/health
```

后台导出的备份文件也可以使用离线恢复工具：

```bash
cd /opt/shiguangwu
node deploy/restore.js /path/to/backup.json --dry-run
node deploy/restore.js /path/to/backup.json --yes
```

### 9.6 定期备份（可选 cron 示例）

```bash
sudo crontab -e
# 每天 04:30 备份，保留最近 14 天
30 4 * * * tar czf /var/backups/shiguangwu/data-$(date +\%F).tar.gz -C /opt/shiguangwu data public/uploads && find /var/backups/shiguangwu -name 'data-*.tar.gz' -mtime +14 -delete
```

---

## 十、部署后验证清单

```bash
# 服务探活
curl -s http://127.0.0.1:4000/health

# 关键页面状态码（登录开关开启时 /list 由前端跳转，页面本身仍返回 200）
for p in / /list /featured /login /mgr-9f2c7e; do
  printf "%s  %s\n" "$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:4000$p)" "$p"
done

# 通过域名访问
curl -I https://shiguang.example.com/health

# 查看监听端口
ss -lntp | grep 4000

# 查看服务日志
sudo journalctl -u shiguangwu -n 100 --no-pager
```

---

## 十一、Windows Server 简要部署

项目同样支持 Windows：

```powershell
# 1) 安装 Node.js 20 LTS（https://nodejs.org）
node -v
git --version

# 2) 获取代码
cd C:\
git clone https://github.com/pplop1/shiguangwu.git
cd shiguangwu
copy .env.example .env
notepad .env
node server\server.js
```

要常驻运行，推荐使用 PM2：

```powershell
npm install -g pm2 pm2-windows-startup
pm2 start ecosystem.config.js
pm2 save
pm2-startup install
```

生产环境请在 Windows 防火墙放行 80/443（由 IIS/Nginx 反代到 `127.0.0.1:4000`），不要把 4000 端口直接暴露到公网。

---

## 十二、常见问题

| 现象 | 原因 | 处理 |
|---|---|---|
| `node: command not found` | 未安装 Node.js 或 PATH 未生效 | 重新登录 SSH，确认 `node -v`，按本文安装 Node 20 |
| `EACCES: permission denied, open 'data/...'` | 运行用户对 `data/` 无写权限 | `sudo chown -R www-data:www-data /opt/shiguangwu` |
| `EADDRINUSE :4000` | 4000 端口被占用 | `ss -lntp \| grep 4000`；杀掉旧进程或修改 `.env` 的 `PORT` 与 Nginx 转发端口 |
| 页面样式全丢 | Nginx 配置或资源缓存问题 | 确认 Nginx 已转发 `/a/`；检查 `sudo nginx -t` |
| 502 Bad Gateway | Node 没启动或端口不一致 | `sudo systemctl status shiguangwu`，核对 `.env` 的 `PORT` 与 Nginx `proxy_pass` |
| 后台打不开 | 访问路径不对 | 使用 `/mgr-9f2c7e`（或你修改后的 `ADMIN_PATH`），旧 `/admin` 已禁用返回 404 |
| 忘记后台密码 | `data/settings.json` 里哈希无法直接查看 | 停服务后删除 `settings.json` 中的 `adminPasswordHash`，重启恢复初始密码，再重新设置强密码 |
| 更新后没变化 | 进程未重启或代码未拉取 | `git pull` 后 `sudo systemctl restart shiguangwu`；后台「版本更新」页点重启 |
| 国内访问 GitHub 慢 | GitHub 网络问题 | 使用本文「三、国内网络获取代码」的加速或镜像方案 |

---

## 十三、安全清单（上线前逐项确认）

- [ ] 已修改默认后台密码，并使用强密码（≥16 位、随机）
- [ ] 已将 `ADMIN_PATH` 改为随机路径，未在公开页面暴露后台入口
- [ ] 已启用 HTTPS（`COOKIE_SECURE=1`）
- [ ] 服务器防火墙只开放 22 / 80 / 443（以及必要管理端口），未对公网直接开放 4000
- [ ] 已配置 `data/` + `public/uploads/` 定时备份，并确认备份文件权限（含 `.secret.key`）
- [ ] `.env`、`data/`、`public/uploads/` 未提交到 GitHub
- [ ] 已阅读并遵守所在平台的版权与推广规则，不发布盗版/违规资源

---

**技术支持与文档**

- GitHub：<https://github.com/pplop1/shiguangwu>
- 飞书文档：<https://my.feishu.cn/docx/Chu1dDbCNoU26pxT3e8ciSdYn6e>
- 开源协议：MIT License（见根目录 [LICENSE](LICENSE)）
