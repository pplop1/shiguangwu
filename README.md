# 📦 拾光坞 · 网盘资源分享网站

> **当前版本：v1.0.0 · MIT 开源**
> 一个开箱即用的网盘资源分享站：**精美前台 + 零依赖后端 + 后台管理**，不用装数据库、不用 `npm install`，`node server/server.js` 就能跑。

**版本 v1.0.0** · **MIT License** · **Node.js ≥ 18** · **GitHub：pplop1/shiguangwu**

**🔗 相关链接**

- **GitHub 仓库**：<https://github.com/pplop1/shiguangwu>
- **飞书文档（使用说明 + 网盘拉新 + 完整部署命令）**：<https://my.feishu.cn/docx/Chu1dDbCNoU26pxT3e8ciSdYn6e>
- **国内直连阅读 README（jsDelivr CDN）**：<https://cdn.jsdelivr.net/gh/pplop1/shiguangwu@v1.0.0/README.md>
- **国内直连阅读部署指南**：<https://cdn.jsdelivr.net/gh/pplop1/shiguangwu@v1.0.0/DEPLOY.md>
- **服务器一键部署指南（完整命令）**：[DEPLOY.md](DEPLOY.md)

> 📡 **国内网络访问 GitHub 较慢时**：可直接用 jsDelivr 阅读文件，或使用 [DEPLOY.md 第三节](DEPLOY.md#三国内网络获取代码无需-vpn) 的加速克隆地址，也可以把仓库导入到 Gitee / GitCode 作为长期国内镜像。

---

## ✨ 功能亮点

- **零依赖运行**：纯 Node.js 原生 `http`，无第三方 npm 依赖、无数据库，`git clone` 后直接启动
- **完整前后台**：首页、全部资源、精选页、分组独立页、搜索/筛选/排序、详情弹窗、登录注册、我的中心、站点公告
- **可配置的登录开关**：后台「用户 → 用户设置」可开启/关闭强制登录，以及单独开关注册入口
- **后台管理**：数据看板、资源/分组/分类/网盘管理、批量导入、失效反馈、用户管理、管理员与权限、操作日志、备份与恢复、版本更新
- **安全与稳定**：scrypt 密码哈希、限流、防越权、CSP 安全响应头、数据原子写盘 + 乐观锁、数据文件损坏隔离（fail-closed）
- **手机端适配**：360 / 390 / 414 / 768 等宽度下布局、表单、导航与弹窗已专门优化
- **开源协议**：MIT License，可自由使用、修改、商用与二次分发

---

## 一、启动

需要 **Node.js ≥ 18**（零依赖，不需要 `npm install`）。

```bash
node server/server.js                 # 默认 4000 端口
PORT=8080 node server/server.js       # 换端口
```

### 🖥️ 部署到服务器（Ubuntu / Debian 快速版）

完整命令（含 Node 安装、systemd、PM2、Nginx、HTTPS、更新、回滚、备份恢复、防火墙）见 **[DEPLOY.md](DEPLOY.md)**。

```bash
# 1) 安装 Node.js 20 与 git / nginx
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
sudo apt-get install -y nodejs git nginx

# 2) 拉取代码
sudo git clone https://github.com/pplop1/shiguangwu.git /opt/shiguangwu
cd /opt/shiguangwu
sudo git checkout v1.0.0

# 3) 配置环境变量（改后台密码 / 端口 / 后台路径）
sudo cp .env.example .env
sudo nano .env

# 4) 目录权限
sudo mkdir -p data/logs public/uploads
sudo chown -R www-data:www-data /opt/shiguangwu

# 5) 用项目自带 systemd 配置常驻运行
sudo cp deploy/shiguangwu.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now shiguangwu
sudo systemctl status shiguangwu --no-pager

# 6) 验证
curl -s http://127.0.0.1:4000/health
```

> 国内服务器访问 GitHub 慢，可把第 2 步替换为：
> `sudo git clone https://ghfast.top/https://github.com/pplop1/shiguangwu.git /opt/shiguangwu`
> 更多方式见 **[DEPLOY.md](DEPLOY.md)**。

> 🔁 改了 `server/` 里的代码**必须重启**；改 `public/` 下的样式和脚本刷新即可（若浏览器仍显示旧样式，重启一次服务以刷新服务端压缩缓存）。

---

## 二、后台入口与默认密码

| 项 | 值 |
|---|---|
| 后台地址 | <http://localhost:4000/mgr-9f2c7e> |
| **默认密码** | **`admin123`** |

> ⚠️ **默认密码仅用于首次安装**。登录后请立刻到「账户设置」改成自己的密码。
> 改过之后以 `data/settings.json` 里的哈希为准，`config.js` 的默认值不再参与校验。

**忘记密码怎么办**：删掉 `data/settings.json` 里的 `adminPasswordHash` 字段，重启服务，
后台就会恢复成默认 `admin123`（改完记得再设一次新密码）。

生产环境更推荐用环境变量注入初始密码：

```bash
ADMIN_PASSWORD='你的强密码' node server/server.js
```

---

## 三、目录说明

```
server/        后端（零依赖 Node）
public/        前端（html / css / js / assets）
deploy/        部署配置（systemd / 运维文档 / 发版工具）
DEPLOY.md      服务器完整部署指南（含国内网络获取代码方式）
LICENSE        开源协议（MIT）
data/          运行数据（自动生成，不进仓库）
public/uploads/ 上传图片（不进仓库）
```

> 仓库里**只有网站主体**：`data/`、`public/uploads/`、测试脚本与开发文档都在 `.gitignore` 中，
> 所以克隆下来不会带上任何用户数据。

---

> 🔑 **后台令牌**：`POST /api/login` 返回随机令牌，请求时放在 `X-Admin-Token` 里。
> 2026-10-28 起**不再支持把后台密码直接当令牌用**（那条兼容路径会让伪造请求触发同步哈希、可打瘫服务）。
> 如果你有老脚本直接传密码，请改成先登录换令牌。

> 🩺 **数据文件损坏时服务会明确报错并要求重启**，不会再把「读不出来」当成「没有数据」。
> 坏文件会被改名成 `xxx.json.corrupt-<时间戳>` 留档，控制台/接口会提示是哪个文件；
> 修好（或从 `data/_restore-backup-*` / `*.bak-*` 还原）后重启服务即可：
> `node server/server.js`，生产环境 `sudo systemctl restart shiguangwu`。

| 地址 | 说明 |
| --- | --- |
| <http://localhost:4000> | 网站首页（给访客看的，**不含任何后台入口**） |
| <http://localhost:4000/list> | 全部资源（**需要登录**才看得到） |
| <http://localhost:4000/featured> | 精选资源（独立页面，与全部资源同一套骨架） |
| <http://localhost:4000/group/通用分组> | 分组独立页（每个分组一个页面 `/group/<分组id>`；侧栏「分组」区直达；老链接 `/list?group=x` 自动 302 过来） |
| `<后台地址>`（默认见 `server/config.js` 的 `adminPath`，可用环境变量 `ADMIN_PATH` 覆盖） | 站长后台（只用后台密码登录） |
| `<协助管理地址>`（`staffPath` / 环境变量 `STAFF_PATH`） | 协助管理员入口（用户名/邮箱 + 密码登录） |
| <http://localhost:4000/health> | 探活接口（给监控 / 部署脚本用，只回运行状态） |

> 前台刻意不放管理入口：访客只能浏览、搜索、筛选；后台只能通过上面的网址直接访问。
> 两个后台入口和前台登录**三套令牌互不通用**：拿协助账号进不去站长入口，反之亦然。
> ⚠️ 老地址 `/admin`、`/admin.html` 一律 404（换了地址才有意义），别再往那儿发链接。
> 🔑 初始后台密码在 `server/config.js` 的 `adminPassword`，**建议改用环境变量 `ADMIN_PASSWORD` 注入**；
> 登录后到后台改一次密码，代码里那个值就不再参与校验了。

---

## 二、目录结构（每个文件管什么，一目了然）

```
share/
├── package.json               ← 项目说明（没有第三方依赖）
│
├── server/                    【后端】纯 Node 原生，无需安装任何库
│   ├── server.js              ← 服务入口：路由 + 静态文件 + 安全头 + 探活
│   ├── config.js              ← ⭐ 配置：端口、后台地址、站名、默认分类、网盘类型
│   ├── db.js / categories.js / netdisks.js  ← 资源 / 分类 / 网盘数据层
│   ├── users.js / admins.js   ← 前台用户 / 后台管理员（口令哈希、登录令牌）
│   ├── settings.js / avatars.js / crypto.js ← 站点设置 / 内置头像 / 可逆加密
│   ├── upload.js / backup.js  ← 图片上传 / 一键备份恢复
│   ├── reports.js / marks.js / announcements.js ← 失效反馈 / 点赞收藏 / 公告
│   └── audit.js / sync.js / ratelimit.js ← 操作日志 / 原子写盘+版本号 / 限流
│
├── data/                      ← 🚫 不要提交到代码仓库（含口令哈希与审计 IP）
│   ├── resources.json         ← ⭐ 所有资源都在这里，记事本也能打开改
│   ├── users.json / admins.json / settings.json …  ← 其余业务数据各一个文件
│   ├── .secret.key            ← 可逆加密密钥（⚠️ 必须与数据分开备份）
│   └── *.bak.json             ← 删除前自动留存的上一版（误删可从这里恢复）
│
├── public/                    【前端】页面 / 样式 / 脚本分开
│   ├── index.html             ← ① 首页
│   ├── list.html              ← ② 全部资源：搜索 / 筛选 / 排序 / 翻页 / 详情弹窗
│   ├── my.html                ← ③ 我的中心：账号、改密码、点赞、收藏
│   ├── login.html             ← ④ 登录 / 注册
│   ├── admin.html             ← 后台（只能通过 /mgr-… 或 /staff-… 进入）
│   ├── favicon.svg            ← 浏览器标签小图标
│   │
│   ├── css/                   ← base / layout / components / responsive / my / admin
│   │   ├── base.css           ← 主题色、字体、全局变量（换配色改这里）
│   │   ├── layout.css         ← 页面骨架：顶栏、侧栏、页头、页脚
│   │   ├── components.css     ← 组件：卡片、按钮、标签、弹窗、分页
│   │   ├── responsive.css     ← 手机 / 平板适配
│   │   ├── my.css             ← 我的中心专用
│   │   └── admin.css          ← 后台专用
│   │
│   ├── js/
│   │   ├── api.js             ← 所有请求后端的代码（接口都在这）
│   │   ├── layout.js          ← ⭐ 各页共用的骨架（顶栏/侧栏/页脚/弹窗/提示）
│   │   ├── ui.js              ← 把数据渲染成 HTML（卡片、详情、联想、分页）
│   │   ├── user.js            ← 头像与登录态
│   │   ├── search.js          ← 搜索框逻辑（联想 / 最近搜索 / 快捷键）
│   │   ├── router.js          ← 前台菜单的「同文档软导航」（切页不闪）
│   │   ├── home.js / list.js / my.js  ← 三个前台页各自的逻辑
│   │   └── admin.js           ← 后台全部交互
│   │
│   ├── assets/covers/         ← 30 张内置封面图（SVG，可随时替换）
│   ├── assets/avatars/        ← 10 张内置头像（SVG）
│   └── uploads/               ← ⭐ 后台上传的图片会自动存到这里（按 年-月 分文件夹）
│
└── tools/                     ← 开发者自测工具，普通使用可以不管
    ├── gen-covers.py          ← 重新批量生成内置封面图
    ├── selftest.js            ← 后端接口自测
    └── ui-check.py            ← 界面自测：真浏览器跑一遍三个页面 + 后台并截图
```

**四个前台页面各司其职**（四个独立 HTML，地址都是干净网址，不带 `.html`）：

| 页面 | 网址 | 干什么 |
| --- | --- | --- |
| ① 首页 | `/` | 站点介绍 + 进入资源库的入口（**不需要登录**）。分类/网盘的筛选、排序都收在列表页里 |
| ② 全部资源 | `/list` | **完整的资源库**：关键词搜索、分类胶囊、网盘筛选、四种排序、翻页；点卡片开**详情弹窗**（`/list?open=<id>` 可直接分享） |
| ③ 我的中心 | `/my` | 账号信息、改密码、换头像、我点赞的、我收藏的 |
| ④ 登录 / 注册 | `/login` | 用户名 / 邮箱 / UID 三种方式登录 |

顶栏、侧栏、页脚、详情弹窗、搜索框由 `layout.js` + `search.js` 统一生成 —— **改一次，各页一起变**。
菜单点击走的是**同文档软导航**（`router.js`）：只换主体内容，顶栏/页脚/弹窗不重建，所以切页不闪。

> 站内跳转走的是真实网址，（不是 `#锚点`），所以浏览器前进后退、收藏、分享链接都正常。
> 搜索结果会带着 `?keyword=xxx` 跳到 ②；在 ② 页面里搜索则是**原地筛选**，体验更顺。
> 老链接 `/r/<id>` 会 302 到 `/list?open=<id>`，分享出去的地址不会失效。

**界面设计规范**（改样式时建议遵守，保持统一）：
- 只用 **一个主色** `--primary`，其余全是中性灰阶；主色只出现在按钮、链接、选中态、提取码这些"重点"上
- 不用渐变、不用彩色光斑、不用 emoji、不做元素位移/缩放动效（加载骨架屏除外）
- 圆角统一 6 / 10 / 12px 三档，阴影只用极轻的两档
- 层级靠 **间距 + 字重 + 浅灰底色** 区分，不靠彩色块

---

## 三、怎么添加资源

1. 打开站长后台地址（默认值见 `server/config.js`，可用 `ADMIN_PATH` 环境变量改），输入后台密码登录
2. 左侧点一下分类，可以**只看这个分类的资源**
3. 点右上角 **「新增资源」** → 填表 → 保存，前台立刻能搜到

必填三项：`资源标题`、`资源分类`、`网盘链接`。其余留空也能保存。

### 一条资源可以挂多个网盘 🆕

同一个资源如果百度、夸克、阿里云盘都有，就点 **「添加一个网盘」** 一行行加：

```
网盘类型        分享链接                          提取码   文件大小
百度网盘        https://pan.baidu.com/s/xxxxxx    ex10    1.20 GB
阿里云盘        https://www.aliyundrive.com/s/…            1.20 GB
[添加一个网盘]
```

- 每行可以单独填**提取码**和**文件大小**（哪个网盘没有提取码就留空）
- 前台访客会在详情弹窗里看到**一行一个网盘**，自带「复制链接 / 打开」，哪个快用哪个
- 搜索也能按网盘名搜到它；按「夸克网盘」筛选时，挂了夸克链接的资源都会出现
- 只想留一个网盘：点那行末尾的垃圾桶图标删掉多余的行即可（至少保留一行）

### 封面图直接上传（不用再填图片网址）

表单里的封面区：**点一下选图，或把图片拖进去**，也支持直接 `Ctrl + V` 粘贴截图。
上传成功后会存到 `public/uploads/年-月/` 并自动填好地址，下方还能从
**「内置封面」**（25 张）或 **「我上传过的」** 图库里点选，不用手动输网址。

> 支持 JPG / PNG / GIF / WEBP，单张不超过 5MB。
> 上传的文件不会被自动删除，方便别的资源复用；想清理直接删 `public/uploads/` 下的图片即可。

### 连续录入多条资源

填完点 **「保存并继续添加」**：资源立刻入库，表单自动清空，
但**分类会保留**，接着填下一条就行，适合批量上传。

### 批量删除资源

1. 表格左边勾选要删的资源（表头那个框 = 选中本页全部）
2. 底部会冒出红色的**批量操作条**，点 **「批量删除」**
3. 确认窗口里会**逐条列出要删的标题**，看清楚再点「删除 N 条」

只想删一条的话，直接点那一行的「删除」按钮即可，走的是同一个确认窗口。

### 删除都会二次确认（不是浏览器自带的弹窗）

删资源、删分类、批量删除都会弹出**站点自己的确认窗口**：
写明操作对象、列出具体条目、危险操作用红色按钮，`Esc` 或点遮罩 = 取消。

> 🔒 安全网：**每次删除前，服务器会自动把上一版数据备份**到
> `data/resources.bak.json` / `categories.bak.json`。
> 万一删错了，把 `.bak.json` 改名回 `.json`（先停掉服务）就能整份恢复。

| 字段 | 说明 |
| --- | --- |
| 标签 | 用逗号分隔，如 `PS,修图,设计`，会影响搜索命中 |
| 提取码 / 文件大小 | 在每条网盘链接那一行里填 |
| 站长精选 | 勾上后卡片封面右下角出现「精选」角标 |
| 版本信息 | 纯展示用，如 `v25.0 中文版` |

---

## 四、分类管理（后台可自定义增删改）

后台点左侧 **「管理分类」**：

- **添加**：填名称（≤12 字）+ 选个颜色，点「添加」。标识（英文 id）留空会自动生成
- **改名**：点铅笔图标，就地改完回车
- **排序**：点 ↑ ↓ 调整顺序，前台筛选栏的顺序跟着变
- **删除**：分类下**还有资源时不允许删**（会提示还有多少个），先把资源改到别的分类即可

改完**立刻同步到前台**，不用重启服务。

> 分类存在 `data/categories.json`。想恢复成 `server/config.js` 里的初始 10 个分类：
> 把 `data/categories.json` 删掉再重启就行。

---

## 五、前台的搜索与筛选

**搜索框在顶栏右侧**（和「拾光坞」同一行，主题按钮左边），访客滚到哪儿都能直接搜。
样式用的是市面上最常见的那种「一体式搜索框」——左边放大镜、中间输入框、右边一个主色「搜索」按钮：

- **点按钮或按回车搜索**：打字停顿一下也会自动出结果
- **搜索联想**：输入时在下方弹出结果（带封面、分类），按 `↑` `↓` 选择、
  `Enter` 打开详情、`Esc` 收起
- **关键词高亮**：结果标题里命中的字会标成蓝色
- **最近搜索**：搜过的词记在本地（最多 6 条），聚焦空搜索框就能看到，可一键清空
- **快捷键**：按 `/` 随时聚焦到搜索框
- **清空**：输入框右侧的 × 一键清空
- 分类胶囊 / 网盘筛选 / 4 种排序 / 网格·列表双视图 / 分页，筛选条件会同步到网址，可以直接分享

> 手机上顶栏放不下「搜索」两个字时，按钮会自动收成一个圆形的放大镜图标，把宽度让给输入框。

页面结构很直接：**顶栏（导航 + 搜索框）→ 资源分类 → 资源列表 → 页脚**。
中间没有首屏大标题那一屏，打开就能直接看到分类和资源。

如果之后想再加回一个首屏文案区，在 `public/index.html` 的 `<main>` 最前面插一个
`<section class="container section">` 即可，样式会跟着 `.section` 走。

---

## 六、常见修改

### 1. 改网站名
首选：后台「站点设置」里改**站点名称**（顶栏品牌、标签页标题、分享卡片一起变）。
改不到的地方是兜底值：`server/config.js` → `siteName: '拾光坞'`。
首页 `public/index.html` 里还有几处 `拾光坞` 的静态文案（`og:description`、`<h1>` 兜底），改名时顺手替换。

### 2. 改后台密码 ⚠️
登录后台 →「站点设置」→ 修改后台密码（存的是 scrypt 哈希，改完立即生效，重启也不丢）。
想用环境变量注入初始密码：启动前 `set ADMIN_PASSWORD=你的密码`（Windows）或
`ADMIN_PASSWORD=你的密码 node server/server.js`（Linux/macOS），优先级高于 `config.js`。

### 3. 改端口（4000 被占用时）
`server/config.js` → `port: 4000` 改成 `8080` 等，然后重启服务。

### 4. 加 / 改网盘类型
`server/config.js` → `netdisks` 数组里加一条：`{ name: '115网盘', color: '#00a950' }`，重启服务。
（分类不用改配置，直接在后台「分类管理」里加。）

### 5. 每页显示多少个资源
`server/config.js` → `pageSize: 9`

### 6. 换整体配色
`public/css/base.css` 顶部（改完按 `Ctrl + F5` 刷新）：

```css
--primary: #2563eb;        /* 主色：按钮、链接、选中态 */
--primary-dark: #1d4ed8;   /* 主色悬停 */
--primary-soft: #eef3ff;   /* 主色浅底（如提取码框） */
```

换成绿色系就填 `#16a34a` / `#15803d` / `#eefbf3`。

### 7. 换内置封面图
把图片丢进 `public/assets/covers/`，后台「图库 → 内置封面」里就会出现它。

---

## 七、接口一览（想二次开发看这里）

后端所有接口都在 `server/server.js` 的 `handleApi()` 里，写得很直白：

| 方法 | 地址 | 说明 |
| --- | --- | --- |
| GET | `/api/site` | 站点配置（站名、分类含数量、网盘、统计） |
| GET | `/api/resources` | 资源列表，支持 `keyword / category / netdisk / sort / page / pageSize` |
| GET | `/api/resources/:id` | 资源详情 |
| POST | `/api/resources/:id/view` | 浏览量 +1 |
| POST | `/api/resources/:id/like` | 点赞 +1 |
| GET | `/api/stats` | 统计信息 |
| GET | `/api/categories` | 分类列表（带每个分类的资源数） |
| GET | `/api/covers` | 内置封面图列表 |
| GET | `/api/uploads` | 已上传的图片列表 |
| POST | `/api/login` | 后台登录（校验密码） |
| POST | `/api/upload` | 上传封面图（multipart 表单，最大 5MB）🔒 |
| POST | `/api/resources` | 新增资源（`links` 数组，可多个网盘）🔒 |
| POST | `/api/resources/batch-delete` | 批量删除 `{ids:[...]}` 🔒 |
| PUT | `/api/resources/:id` | 修改资源 🔒 |
| DELETE | `/api/resources/:id` | 删除资源 🔒 |
| POST | `/api/categories` | 新增分类 🔒 |
| PUT | `/api/categories/:id` | 修改分类（改名 / 换颜色）🔒 |
| DELETE | `/api/categories/:id` | 删除分类 🔒 |
| POST | `/api/categories/:id/move` | 分类上移 / 下移 `{direction:'up'\|'down'}` 🔒 |

🔒 = 需要在请求头带 `X-Admin-Token: 管理密码`。
排序参数 `sort`：`new`（最新）/ `hot`（最多浏览）/ `likes`（最多点赞）/ `title`（按名称）。

### 一条资源长什么样

`data/resources.json` 里每条资源大概是这样（可以直接用记事本改）：

```json
{
  "id": "r2026090101",
  "title": "Adobe Photoshop 2024 中文完整版",
  "description": "含官方安装包与激活补丁…",
  "category": "software",
  "tags": ["PS", "修图", "设计必备"],
  "cover": "/uploads/2026-09/xxxx.png",
  "links": [
    { "netdisk": "百度网盘", "link": "https://pan.baidu.com/s/xxxx", "code": "8k2f", "size": "3.24 GB" },
    { "netdisk": "夸克网盘", "link": "https://pan.quark.cn/s/xxxx", "code": "", "size": "3.24 GB" }
  ],
  "version": "v25.0 中文版",
  "views": 18620,
  "likes": 1264,
  "featured": true,
  "createdAt": "2026-09-01T09:12:00.000Z",
  "updatedAt": "2026-09-01T09:12:00.000Z"
}
```

> 老版本只有一个 `netdisk / link / code / size` 的数据，服务启动时会**自动迁移**成 `links` 数组并写回文件，
> 不需要手动处理（启动日志里会提示"已自动把 N 条资源升级为多网盘格式"）。

---

## 八、常见问题

**Q：`node server/server.js` 提示 command not found？**
说明没装 Node.js。去 <https://nodejs.org> 下载 LTS 版安装，再执行 `node -v` 确认。

**Q：网页打不开，提示"连接不上后端服务"？**
命令行窗口是不是被关了？重新执行 `node server/server.js`。

**Q：改了代码没生效？**
- 改 HTML / CSS / JS：按 `Ctrl + F5` 强制刷新浏览器
- 改 `server/` 里的文件或 `config.js`：关掉窗口重新启动

**Q：上传图片提示格式不支持？**
只支持 JPG / PNG / GIF / WEBP，且单张不超过 5MB。手机截图一般是 PNG，
如果超过 5MB 先用画图或在线工具压缩一下。

**Q：数据会丢吗？怎么备份？**
所有数据都在 `data/` 两个 json 文件里（资源 + 分类），上传的图片在 `public/uploads/`。
把这三样一起复制走就是完整备份；后台的「导出数据」按钮也能导出一份资源 JSON。

**Q：不小心删错了怎么办？**
服务器**每次删除前都会自动备份**上一版：
- 删资源 → `data/resources.bak.json`
- 删分类 → `data/categories.bak.json`

恢复方法：先停掉服务（关掉黑色窗口），把 `resources.bak.json` 改名成 `resources.json`
覆盖回去，再重新启动即可。所以就算误删也丢不了数据。

**Q：同一个资源想在多个网盘都放一份，怎么弄？**
后台新增/编辑资源时点「添加一个网盘」，一行填一个网盘就行，每个网盘可以有自己的提取码和大小。
前台会在详情弹窗里逐个列出来给访客挑。

**Q：想放到服务器上给别人访问？**
整个文件夹传上去，装好 Node.js，运行 `node server/server.js`，再把域名解析到服务器 IP 的 4000 端口。
长期运行建议用 `pm2`：`npm i -g pm2 && pm2 start server/server.js --name share`

---

## 九、改完代码想验证？用自测脚本（可选）

```bash
node tools/selftest.js        # 后端接口自测（145 项）
python tools/ui-check.py      # 界面自测（真浏览器跑一遍三个页面 + 后台，含截图）
python tools/gen-covers.py    # 重新生成内置封面图
```

> `tools/` 是本地开发辅助脚本，默认被 `.gitignore` 排除、不随仓库发布；自行开发时可参考 `deploy/` 下的部署与恢复工具。

**两套测试都是隔离运行的，绝不会动到正式数据**：

- `selftest.js` 复制一份 `data/*.json` 到临时目录，在随机端口上用副本起服务跑测试，
  结束时校验「正式数据一条没变」并清理临时目录
- `ui-check.py` 同样自己起一个隔离服务（随机端口 + 数据副本 + 临时上传目录），
  用本机无头 Chrome 真点一遍前后台；**每次跳转和每次删除前都会校验浏览器确实停在隔离服务上**，
  一旦发现跑到了别的地址立刻中止；结束时也校验正式数据没变

`ui-check.py` 依赖 `requests` / `websocket-client`
（WorkBuddy 环境已装在 `~/.workbuddy/binaries/python/envs/default`）。

> 测试脚本的技术约定：端口一律随机（避免连到上次崩溃残留的服务）；
> 删除/改名一律按**名称精确定位**目标行；删除前必须再确认一次目标是自己造的测试数据；
> 结束时做「正式数据的资源 / 分类条数前后一致」的完整性校验。

---

## 免责声明

本站仅收集整理互联网公开分享的网盘链接，不存储任何文件。
如内容侵犯了您的权益，请联系管理员删除。

---

## 十一、配置与部署（Git 托管 / 开源）

> **项目仓库已公开并采用 MIT 协议开源**：<https://github.com/pplop1/shiguangwu>
> **当前版本：v1.0.0**（GitHub Releases 同步发布）
> **飞书文档（含完整部署命令与网盘拉新说明）**：<https://my.feishu.cn/docx/Chu1dDbCNoU26pxT3e8ciSdYn6e>
> **完整服务器部署指南**：[DEPLOY.md](DEPLOY.md)

### 环境变量

复制模板后按需修改（`.env` 已在 `.gitignore` 中，不会被提交）：

```bash
cp .env.example .env
```

| 变量 | 作用 | 默认 |
|---|---|---|
| `PORT` | 监听端口 | `4000` |
| `ADMIN_PASSWORD` | 后台**初始**密码（后台改过后失效） | `admin123` |
| `ADMIN_PATH` | 后台入口路径 | `/mgr-9f2c7e` |
| `COOKIE_SECURE` | 配置 HTTPS 后设为 `1`，Cookie 带 Secure 标记 | 空 |
| `TRUST_PROXY` | 在可信 Nginx 后可设为 `1`，信任代理转发的客户端 IP | 空 |
| `GITHUB_TOKEN` | 可选；公开仓库检查更新通常无需 Token | 空 |
| `UPDATE_REPO` | 更新源（用户名/仓库名） | `pplop1/shiguangwu` |
| `UPDATE_BRANCH` | 更新分支 | `main` |

命令行传参优先于 `.env`：`PORT=8080 node server/server.js`。

### 后台「版本更新」

左侧菜单 → 「版本更新」：

- 检测新版本优先走 **`git ls-remote origin`**，公开仓库无需 Token；Git 不可用时回退 GitHub API
- 有新版本会弹窗询问；更新只替换代码，`data/` 不在版本控制内，**不会丢数据**
- 更新前自动备份 `data/`；出错可「回滚上一版」
- 重启服务需要 PM2 / systemd 托管，裸 `node` 运行时会提示手动重启

### 国内访问（无需 VPN）

- **直接阅读文档**：`https://cdn.jsdelivr.net/gh/pplop1/shiguangwu@v1.0.0/README.md`
- **加速克隆**：`git clone https://ghfast.top/https://github.com/pplop1/shiguangwu.git`
  或 `git clone https://gitclone.com/github.com/pplop1/shiguangwu.git`
- **长期镜像**：把 GitHub 仓库导入 Gitee / GitCode 后，使用镜像地址克隆（步骤见 [DEPLOY.md](DEPLOY.md)）
- 第三方加速服务可用性可能变化，请以仓库与 [DEPLOY.md](DEPLOY.md) 中的最新说明为准

### 发版

```bash
node deploy/bump-version.js patch "修复问题或更新内容"
git push && git push --tags
```

当前版本：`1.0.0`（`package.json`），对应标签 `v1.0.0`。
详见 **[deploy/Git仓库与版本管理.md](deploy/Git仓库与版本管理.md)**。

---

## 十二、首页文字自定义

后台「站点设置」→ **首页文字** 卡片：

| 形式 | 说明 |
|---|---|
| **普通文字** | 直接写，换行与空行都保留；`<b>` 这类标签会按原文显示 |
| **HTML 代码** | 用 `<p> <strong> <a> <ul> <h3>` 等排版，保存后按代码渲染 |

- 留空 = 使用 `index.html` 里的原生「关于本站」文案（默认行为不变）
- HTML 模式会做白名单净化：脚本、样式、iframe、`on*` 事件、`javascript:` 链接一律移除
- 内容最多 20000 字符
