# NexusLink · 内网穿透控制台

把内网设备的 **SSH / Telnet / HTTP / RDP / 数据库** 端口，经一台有公网 IP 的中继服务器，映射到你在任何地方的电脑上。

图形界面、双击即用（Windows），底层是 [chisel](https://github.com/jpillora/chisel) 反向隧道。**程序不预置任何服务器**，用哪台中继服务器完全由你自己填。

```
                    ┌────────────────────────┐
   你的电脑          │   中继服务器（公网 IP）  │        内网电脑（远端）
  ┌──────────┐      │  NexusLinkServer 部署   │      ┌──────────────────┐
  │ 控制侧    │◄────►│  chisel server --reverse│◄────►│ 内网侧（远端电脑） │
  │ 127.0.0.1│ 隧道  │  只放行 1 个端口 8080   │ 反向  │ 发起到公网中继    │
  │ :20001   │      └────────────────────────┘ 隧道  └────────┬─────────┘
  └──────────┘                                                │ 局域网直连
                                                       ┌──────▼──────┐
                                                       │ 设备 22 / 23 │
                                                       │ 192.168.x.x │
                                                       └─────────────┘
```

内网电脑主动向外连中继服务器，所以**内网侧不需要公网 IP、不需要端口映射、不需要改路由器**。

---

## 一、下载

到 [**Releases**](https://github.com/01Cmjjob/nexuslink/releases) 下载最新版 exe：

| 文件 | 用途 |
|---|---|
| `NexusLink.exe` | 客户端。**同一份程序**，切换「远端电脑（内网侧）」/「本机（控制侧）」两种身份 |
| `NexusLinkServer.exe` | 服务端。只管一件事：把中继服务部署到你的 Linux 服务器（SSH 一键部署 / 生成脚本） |

两个 exe 都是单文件、免安装。首次运行在 exe 同目录生成 `NexusLink.cfg` / `NexusLinkServer.cfg`，删掉即恢复默认。

> 仓库里只有源码，二进制走 Releases。要自己打包：从 chisel 官方 releases 下载
> `chisel.exe`（Windows）与 `chisel_linux_amd64`（Linux）放进 `bin/`，
> `pip install pyinstaller paramiko`，然后运行 `build-exe.bat`。

---

## 二、准备一台中继服务器

任意一台**有公网 IP** 的机器都行，不绑定厂商：

- 云服务器（阿里云 / 腾讯云 / 百度云 / 华为云 / AWS / Vultr …）
- 独立服务器、VPS、带公网 IP 的软路由
- 用域名指向它也可以，客户端直接填 `relay.example.com:8080`

要求：Linux（x86_64）、root 或能 sudo 的账号、SSH 能登录、**安全组/防火墙放行一个端口**（下面用 8080）。

### 部署（二选一）

**方式 A：图形化一键部署（推荐）**

1. 打开 `NexusLinkServer.exe` → ① 部署到服务器
2. 填服务器公网 IP、SSH 端口、SSH 用户、SSH 密码
3. 设置「监听端口」（默认 8080）、选择认证方式：
   - **多用户**：每个用户一组 `用户名:密码`，可限制能挂哪些端口（正则白名单，留空=不限）
   - **单用户**：一组 `用户名:密码`
4. 点【一键远程部署】。程序会通过 SSH 上传 chisel、写 systemd 服务、启动并自检
5. 想确认线上状态：点【查看部署状态】，会列出 systemd、端口监听、在线会话、认证文件等

**方式 B：自己在服务器上跑**

```bash
# 1. 上传 bin/chisel_linux_amd64
scp bin/chisel_linux_amd64 root@你的服务器:/opt/chisel/chisel
ssh root@你的服务器 'chmod +x /opt/chisel/chisel'

# 2. 起服务（--reverse 是反向隧道模式，必须带）
/opt/chisel/chisel server -p 8080 --reverse --auth "用户名:密码" --keepalive 15s
```

长期运行建议交给 systemd（程序里【生成脚本】输出的就是完整的 unit 文件）：

```ini
[Unit]
Description=chisel reverse tunnel server
After=network.target

[Service]
ExecStart=/opt/chisel/chisel server -p 8080 --reverse --authfile /opt/chisel/users.json --keepalive 15s
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
```

> 中继服务器**只需放行一个端口**（上面的 8080）。所有设备端口都走这一条连接。

---

## 三、内网侧：把设备挂上去（在内网电脑上运行）

打开 `NexusLink.exe`，身份选 **「远端电脑（内网侧）」**。

1. **中转服务器**：填 `公网IP:8080`，填用户名 / 密码（和服务端一致）
   - 有多台服务器？点【服务器管理】保存成方案，下拉即切
   - 【连通性测试】会真的带账号去连一次，直接告诉你「端口不通 / 认证失败 / 连通」
2. **设备映射表**：一行一台设备

   | 设备名 | 设备地址 | 暴露端口 |
   |---|---|---|
   | 交换机 | 192.168.1.2:23 | 20001 |
   | 服务器A | 192.168.1.10:22 | 20002 |

   「暴露端口」= 中继服务器上对外开的端口，随便选，别重复。也可以点【自动分配】。
   设备多可以【导入 CSV/表格】（`设备名,IP:端口,暴露端口`），支持搜索、滚动，最多 1000 行。
3. 需要 SOCKS5 代理整个内网？勾上 SOCKS5，填一个暴露端口（例如 1080）
4. 点【启动】

远端如果在控制侧看不到表，可以勾「发布清单」——控制侧能自动拉取这张表，端口自动对齐，不用两头手抄。

### 默认模板自带「传文件」示例

表上方有【载入 MCU】【载入 DCIM】两个按钮，默认端口是 `23,22,21,80`，点一下就得到四行，
行名直接写明哪条能传文件：

| 行名 | 目标 | 用途 |
|---|---|---|
| `MCU-telnet` | 设备:23 | 串口 / CLI |
| `MCU-SFTP/SSH` | 设备:22 | ssh 登录 + **sftp 传文件** |
| `MCU-FTP传文件` | 设备:21 | **FTP 传文件**（自动带 PASV 段） |
| `MCU-http` | 设备:80 | Web 管理页 |

模板里有 21 时，会顺手把「FTP 被动端口」填成 `30000-30010`（你自己填过就不覆盖）；
设备侧 vsftpd 把 `pasv_min_port` / `pasv_max_port` 改成同一段，就能列目录、传文件。
端口列表、账号、PASV 段都能在【模板设置…】里按现场改，MCU / DCIM 两份模板各自保存。

---

## 四、控制侧：把端口拉回本机（在你自己电脑上运行）

打开 `NexusLink.exe`，身份选 **「本机（控制侧）」**。

1. 中转服务器 / 用户名 / 密码：填**同一台**中继服务器
   （内网侧和控制侧各存一套配置，可以分别指向不同服务器，切换身份自动切换）
2. 点【拉取远端清单】，把内网侧那张表拉过来；或者手动填「中继端口 → 本地端口」
3. 点【启动】

现在本机就能直连了：

```bash
telnet 127.0.0.1 20001        # → 内网 192.168.1.2:23
ssh -p 20002 user@127.0.0.1   # → 内网 192.168.1.10:22
```

浏览器、Navicat、MobaXterm、SecureCRT 同理，目标都写 `127.0.0.1:本地端口`。

### 虚拟网卡（可选）

某些设备/软件只认「非 127.0.0.1」的地址，或者需要让局域网里其他机器也能访问这些端口：

- 勾选【虚拟网卡】→ 程序用 Windows 自带的 `Microsoft KM-TEST Loopback` 创建一块**独立**网卡并配一个 IP（例如 `192.168.50.139`）
- 本地监听地址改成这块网卡的 IP，例如 `192.168.50.139:20001`
- **不会改动你原有的网卡、IP、路由**，拔掉/卸载这块虚拟网卡即可完全还原

### 传文件：SFTP 22 / FTP 21

> 不想手填？内网侧点【载入 MCU / DCIM】，FTP 与 SFTP 两行（连同 PASV 段）会一起出现在表里，
> 见上一节「默认模板自带传文件示例」。

**SFTP（推荐，最省事）**：SSH 的 22 端口是单端口协议，映射成 20022 之后直接可用：

```bash
# Windows：FlashFXP / WinSCP / MobaXterm 新建 SFTP 站点
主机 127.0.0.1   端口 20022   用户名/密码 = 设备账号
# 或者本程序 ④ 页选中那一行 → 【上传文件】（账号密码现填，不落盘）
```

```bash
# Linux
sftp -P 20022 用户名@127.0.0.1
lftp sftp://用户名@127.0.0.1:20022
sshfs -p 20022 用户名@127.0.0.1:/ /mnt/remote
```

**FTP（21）为什么只映射 21 会卡住**

FTP 是双通道协议：21 只传命令，`LIST` / `RETR` / `STOR` 会另开一条数据连接。
默认 PASV 模式下，服务端用一段随机高位端口回连客户端——隧道里没映射这段端口，
于是现象就是「账号能登录、目录刷不出来、卡一会儿报 `421 Timeout`、传一半断」。

两种解法：

1. **固定 PASV 端口范围，一起映射**（设备能改配置时首选）

   - 内网设备上的 FTP 服务把 PASV 范围固定下来，例如 vsftpd：
     `pasv_min_port=30000` / `pasv_max_port=30010`（FileZilla Server、IIS FTP 同理，找 Passive port range）
   - 内网侧 ② 页「FTP 被动端口」填 `30000-30010` → 启动时自动把这些端口一起发布
   - 控制侧同样填 `30000-30010`；如果远端勾了「发布清单」，拉清单时会**自动带过来**
   - FTP 客户端连 `127.0.0.1:20021`，并且**关掉「使用 PASV 返回的 IP」**：
     FlashFXP → 站点 → 选项里取消「使用 PASV 模式返回的 IP」；
     FileZilla → 传输设置 → 被动模式 → 取消「使用服务器外部 IP 地址」；
     lftp 用 `set ftp:use-pasv-address no`
   - PASV 段不能和暴露端口重复（程序会报「被映射了两次」）

2. **设备改不了（工控机 / 交换机自带 FTP）→ 走 SOCKS5**

   - 远端勾「开启 SOCKS5 全内网代理」（1080），控制侧勾「拉取 SOCKS5」（11080）
   - FTP 客户端里设 SOCKS5 代理 `127.0.0.1:11080`，数据连接也走代理，不用管 PASV 端口
   - FlashFXP / FileZilla / WinSCP 都支持 SOCKS5

> 一句话：**能选 SFTP 就选 SFTP**；必须用 FTP 就固定 PASV 段并一起映射，或者挂 SOCKS5。

---

## 五、在 Linux 上做控制侧（不装图形界面）

控制侧的全部工作就是「连中继 + 把端口拉到本机监听」，这件事 `chisel` 一条命令就能干完，
所以 Linux 上不需要 exe，也不需要 Wine。仓库里给了现成脚本 `linux/nexuslink-ctl.sh`，
把 Windows 客户端那一页的配置项（服务器 / 账号 / 监听地址 / 映射 / 清单）原样搬成了命令行。

### 1. 装 chisel

```bash
mkdir -p ~/nexuslink && cd ~/nexuslink
curl -fL -o chisel.gz https://github.com/jpillora/chisel/releases/download/v1.12.0/chisel_1.12.0_linux_amd64.gz
gunzip -f chisel.gz && mv chisel_1.12.0_linux_amd64 chisel && chmod +x chisel

# 把脚本放在同一目录（从仓库下载）
curl -fL -o nexuslink-ctl https://raw.githubusercontent.com/01Cmjjob/nexuslink/main/linux/nexuslink-ctl.sh
chmod +x nexuslink-ctl
./nexuslink-ctl -h
```

> 架构不是 x86_64（ARM 服务器、树莓派）就去 releases 页面换 `chisel_1.12.0_linux_arm64.gz`。

### 2. 直接命令行跑

```bash
# 拉两个端口：中继 20001 → 本机 20001，中继 20002 → 本机 20002
./nexuslink-ctl -s 203.0.113.10:8080 -u nexus -p '你的密码' -m 20001:20001 -m 20002:20002

# 远端勾了「发布清单」→ 直接给清单端口，表里所有端口自动对齐（推荐）
./nexuslink-ctl -s 203.0.113.10:8080 -u nexus -p '你的密码' -M 19800

# 顺便把远端的 SOCKS5 也拉过来（本机 11080）
./nexuslink-ctl -s 203.0.113.10:8080 -u nexus -p '你的密码' -M 19800 -k 11080:1080

# 传 FTP 文件：21 + 被动端口段一起拉（设备 PASV 范围要和这一段一致）
./nexuslink-ctl -s 203.0.113.10:8080 -u nexus -p '你的密码' -m 20021:21 --pasv 30000-30010

# 想让同网段其他机器也能连（相当于 Windows 版的“虚拟网卡对外”）
./nexuslink-ctl -s 203.0.113.10:8080 -u nexus -p '你的密码' -M 19800 -b 0.0.0.0
```

参数对照 Windows 客户端：

| Windows 界面 | Linux 参数 |
|---|---|
| 中转服务器 | `-s IP:端口`（`http://` 可省，https 要写全） |
| 用户名 / 密码 | `-u` / `-p` |
| 本地监听地址 | `-b`（默认 `127.0.0.1`） |
| 中继端口 → 本地端口 | `-m 本地:中继`，可写多条 |
| 勾选 SOCKS5 | `-k 本地:中继SOCKS端口` |
| FTP 被动端口 | `--pasv 30000-30010`（等价 `-m 30000-30010:30000-30010`） |
| 【拉取远端清单】 | `-M 清单端口` |
| 【启动】 | 直接回车 |

`--dry-run` 只打印最终生成的 chisel 命令、不真连，用来核对配置最省事。

### 3. 用配置文件 + systemd 常驻

```bash
sudo mkdir -p /etc/nexuslink
sudo cp linux/ctl.conf.example /etc/nexuslink/ctl.conf
sudo chmod 600 /etc/nexuslink/ctl.conf
sudo vi /etc/nexuslink/ctl.conf          # 填服务器 / 账号 / map

sudo install -m 755 linux/nexuslink-ctl.sh /usr/local/bin/nexuslink-ctl
sudo install -m 644 linux/nexuslink-ctl.service /etc/systemd/system/nexuslink-ctl.service
sudo systemctl daemon-reload
sudo systemctl enable --now nexuslink-ctl
systemctl status nexuslink-ctl --no-pager
journalctl -u nexuslink-ctl -f           # 看隧道日志
```

`/etc/nexuslink/ctl.conf` 内容（和界面一一对应）：

```ini
server=203.0.113.10:8080
user=nexus
pass=你的密码
bind=127.0.0.1
map=20001:20001
map=20002:20002
#socks=11080:1080
#pasv=30000-30010
#manifest=19800
```

> `manifest=` 和 `map=` 可以共存：脚本会先拉清单把表里的端口都加上，再补上你手写的映射，重复的本地端口自动跳过。

### 4. 验证

```bash
ss -lntp | grep -E '20001|20002'         # 本机端口已在监听
telnet 127.0.0.1 20001                   # → 内网设备 23
ssh -p 20002 用户名@127.0.0.1            # → 内网设备 22
curl --socks5-hostname 127.0.0.1:11080 https://ifconfig.me   # 出口是内网侧
```

和 Windows 版一样，**中继服务器上不用额外开这些设备端口**，它们只在中继本地监听，
控制侧是通过 8080 这条隧道去取的。

---

## 六、配置说明

客户端 `NexusLink.cfg`（INI，按身份分节，全部可在界面里改）：

```ini
[common]
role=remote            ; 当前身份：remote=内网侧 / local=控制侧
chkserver=203.0.113.10 ; 连通性测试用的地址
chkports=8080

[servers]
p1=我的服务器|203.0.113.10:8080|用户名|密码
p2=备用机|relay.example.com:8443|用户名|密码

[remote]               ; 内网侧自己的中转服务器 + 认证
server=203.0.113.10:8080
auth_user=用户名
auth_pass=密码

[local]                ; 控制侧自己的（可以和上面不同）
server=203.0.113.10:8080
auth_user=用户名
auth_pass=密码
```

- `[remote]` / `[local]` 各存一套，切换身份不会互相覆盖
- `[servers]` 是服务器方案列表，一行一套，`|` 分隔
- 密码是明文存在本机 cfg 里，别把 cfg 发给别人

服务端 `NexusLinkServer.cfg` 存的是待部署服务器的 SSH 信息（含密码）和上次的部署参数。

---

## 七、常见问题

**控制侧日志出现 `dial tcp 127.0.0.1:20001: connection refused`**
→ 中继服务器上根本没发布 20001。回到内网侧确认那一行「暴露端口」填了、并且点了【启动】；
内网侧的「设备地址」也要是**该内网电脑能访问到**的 IP（不是控制侧眼中的 IP）。

**`Server cannot listen on R:1080=>socks`**
→ 中继服务器上这个端口被占了（上一次没退干净的 chisel 进程）。客户端会自动清理孤儿进程并降级；
也可以 `ssh` 上去 `ps -ef | grep chisel` 看残留。当前版本用 Job Object 保证关窗/强杀都会释放端口。

**点了【连通性测试】显示端口通、但会话失败**
→ 认证不对。检查用户名/密码是否和服务端 `--auth` 或 `users.json` 一致（不能含空格和冒号）。

**探活/自检全部失败，但实际能用**
→ 很多云主机只放行了中继端口（8080），设备端口 20001 之类没有对外开——**这是正常的**，因为设备端口只在中继服务器本地监听。以实际连接结果为准。

**服务端改了用户，客户端会掉线吗**
→ 多用户模式用 `--authfile` 热重载：点【应用用户（不断线）】只替换 users.json，已建立的连接不受影响。
改监听端口这类操作才需要重启服务。

**FTP 能登录，但目录刷不出来 / 传文件卡住 / 报 `421 Timeout`**
→ 只映射了 21，PASV 数据端口没走隧道。两种做法：① 把设备 FTP 的被动端口范围固定成
`30000-30010`，内网侧和控制侧的「FTP 被动端口」都填这一段（拉清单会自动带过来），
客户端关掉「使用 PASV 返回的 IP」；② 设备改不了就挂 SOCKS5，FTP 客户端设代理
`127.0.0.1:11080`。详见 [四、传文件](#传文件sftp-22--ftp-21)。能选 SFTP 22 就选 SFTP，单端口不会踩这个坑。

**Linux 控制侧报 `cannot listen on 127.0.0.1:20001` / `bind: address already in use`**
→ 本机这个端口已经被别的程序占了。把 `-m` 左边的本地端口换掉（例如 `-m 30001:20001`），
或者 `ss -lntp | grep 20001` 看是谁。重复映射同一个本地端口时脚本会直接跳过并提示。

**Linux 控制侧 `-b 0.0.0.0` 后同网段机器还是连不上**
→ 看本机防火墙：`sudo ufw allow 20001/tcp` 或 `sudo firewall-cmd --add-port=20001/tcp --permanent && sudo firewall-cmd --reload`。
Windows 版的“虚拟网卡”在 Linux 上等于「监听 0.0.0.0 或某块网卡的 IP」，不需要额外创建网卡。

**Linux 控制侧换了服务器/端口，怎么不重装就生效**
→ `-c` 配置文件模式下，改完 `/etc/nexuslink/ctl.conf` 执行 `sudo systemctl restart nexuslink-ctl`；
清单模式下每次重启都会重新拉一遍远端清单，内网侧改了设备表不用动控制侧。

---

## 八、文件结构

```
NexusLink/
├── src/
│   ├── NexusLink.pyw          客户端（tkinter，单文件）
│   ├── NexusLinkServer.pyw    服务端部署工具
│   └── NexusLink.ico
├── bin/                       （自打包时放入，仓库不含二进制）
│   ├── chisel.exe             Windows 客户端内核（打包时内嵌）
│   └── chisel_linux_amd64     Linux 服务端内核（部署时上传）
├── dist/                      （打包输出，仓库不含二进制）
│   ├── NexusLink.exe          客户端
│   └── NexusLinkServer.exe    服务端部署工具
├── linux/                     Linux 控制侧（不需要 exe）
│   ├── nexuslink-ctl.sh       控制侧脚本：拉端口 / 拉清单 / 拉 SOCKS5
│   ├── ctl.conf.example       配置样例
│   └── nexuslink-ctl.service  systemd 常驻单元
├── build-exe.bat              一键打包脚本
└── README.md
```

---

## 九、安全提示

- 中继服务器上的认证密码请用强口令，别用本文档里的示例值
- 暴露端口不要用 22 / 3389 这类常用端口对着公网开放，用高位端口 + 认证
- 多用户模式建议用端口白名单给不同人划范围，避免一个人挂满端口
- 只在你自己拥有或获授权管理的设备上使用

底层 chisel：MIT License · https://github.com/jpillora/chisel
