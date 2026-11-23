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

---

## 五、配置说明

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

## 六、常见问题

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

---

## 七、文件结构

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
├── build-exe.bat              一键打包脚本
└── README.md
```

---

## 八、安全提示

- 中继服务器上的认证密码请用强口令，别用本文档里的示例值
- 暴露端口不要用 22 / 3389 这类常用端口对着公网开放，用高位端口 + 认证
- 多用户模式建议用端口白名单给不同人划范围，避免一个人挂满端口
- 只在你自己拥有或获授权管理的设备上使用

底层 chisel：MIT License · https://github.com/jpillora/chisel
