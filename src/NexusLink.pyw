# -*- coding: utf-8 -*-
"""
NexusLink - 内网穿透控制台（图形版）v16

两种身份（同一份程序，切换即用）：
  A 远端电脑（内网侧）：把内网设备反向挂到中继服务器，并发布一份"清单"
  B 本机（控制侧）    ：从中继把端口拉回本机；可自动读取远端清单，端口自动分配

v16 变更（默认模板直接带上传文件的示例）：
  · 「载入 MCU / DCIM」默认端口改为 23,22,21,80：多出来的 21 就是 FTP 传文件，
    22 同时可当 SFTP/SSH 用，行名直接写「FTP传文件」「SFTP/SSH」，不用猜
  · 模板带 21 时自动把「FTP 被动端口」填成 30000-30010（用户自己填过就不动），
    并在日志里给出 vsftpd pasv_min_port/pasv_max_port 的对应改法与 sftp 命令
  · 【模板设置…】多一个「FTP 被动端口」字段，两份模板各自可改

v15 变更（FTP 21 / SFTP 22 传文件真正可用）：
  · FTP 是双通道协议：21 只是控制连接，列目录/传文件走的是 PASV 随机高位端口，
    只映射 21 必然「能登录、卡住、421 Timeout」。新增「FTP 被动端口」范围
    （例如 30000-30010）：内网侧按范围把 PASV 端口一起发布，控制侧同号拉回本机，
    再把内网设备 FTP 的 PASV 端口范围改成同一个区间即可正常传文件
  · 清单里带上 pasv 范围，控制侧拉清单时自动填好，不用两头抄
  · SFTP/SSH 走 22 单端口，本来就通；④ 页【上传文件】对 FTP 行会提示 PASV 是否已配
  · Linux 控制侧脚本同步支持 --pasv 起-止（或用 -m 30000-30010:30000-30010 范围写法）

v14 变更（中转服务器不再是写死的一台）：
  · 「中转服务器 + 用户 + 密码」可以保存成多套方案（自己的 / 别人的 / 备用机），
    下拉即选、随时切换，不用改配置文件
  · 【服务器管理】里新增 / 修改 / 删除 / 设为当前；方案存在 [servers] 节，
    重启后仍在，A 服务器挂了直接换 B
  · 输入框仍可直接手填任意 IP:端口（域名也行），不受方案列表限制
  · 程序不预置任何服务器，首次运行中转服务器为空，由用户自己填
  · 内网侧与控制侧仍然各存一套选择（可以分别指向不同服务器）

v13 变更（内网侧 / 控制侧的中转服务器与账号各自独立）：
  · 「中转服务器 + 用户名 + 密码」按身份各存一套（[remote] / [local]），
    切换身份时三个输入框自动换成该身份自己的值，互不覆盖
  · 【连通性测试】用当前身份这一套真连：先验 TCP 端口，再带 --auth 挂一次会话，
    结果分「端口不通 / 认证失败 / 连通」，各自给出下一步；测完关闭会话不占端口
  · 旧配置（server/auth 只在 [common]）自动迁移成两个身份的初始值
  · 修复：自动保存不再把当前身份的值写进另一个身份；只读的检查 IP 框能跟随更新；
    后台线程改用队列回主线程，按钮不会再卡在"测试中…"

v12 变更（专治"远端已发布却全部探活不通"的误报）：
  · 反向端口只在服务端监听、且云安全组一般只放行 8080，从公网直连
    服务器IP:20001 必然 SYN 超时 —— 以前探活就是这么测的，会把健康隧道报成 6 条全不通
  · 远端身份的探活与②页【开始检查】改为「临时回拉」：本机再起一个 chisel 客户端
    把反向端口拉到 127.0.0.1:<39100+> 再真连，验的是控制侧的真实走法
    → 连上 = 中继在听且内网设备可达；dial 报内网设备 = 隧道通但设备不通
  · 启动日志明确写出"这 N 条已发布到中继（服务端 0.0.0.0 监听）"，
    并提示公网直连被防火墙挡属正常，不再让人误判

v11 变更（关闭软件 = 中继端口立即释放）：
  · chisel 子进程全部关进 Windows Job Object（KILL_ON_JOB_CLOSE）：
    NexusLink 正常退出 / 被任务管理器强杀 / 崩溃，内核都会连带杀掉 chisel，
    中继上的 1080 / 19800 / 20001… 立刻释放，不会再留僵尸占端口
  · 点【停止】和关窗口都会 kill + 等进程真死（最多 2.5 秒），服务端马上释放
  · 退出时把释放结果写进日志：断开几个隧道 / 有没有残留

v10 变更（专治 "Server cannot listen on R:1080=>socks"）：
  · 启动即清理上次被强关留下的 chisel.exe 僵尸进程——它们会一直占着中继的
    1080 / 19800，导致新连接整条会话被服务端拒绝（端口一条都发不出去）
  · 单实例保护：同一台电脑只允许跑一个 NexusLink，避免自己抢自己的端口
  · 服务端回 "cannot listen on R:端口" 时自动降级重连并说清是哪个端口被谁占：
      SOCKS 端口冲突 → 本次跳过 SOCKS5，端口映射照常发布
      清单端口冲突   → 自动换到 19801/19802… 并在日志里给出新编号
      设备端口冲突   → 跳过这一条，其余映射照常发布，并提示改端口或清中继旧会话

v9 变更（专治 "telnet 通了但报 connection refused"）：
  · 新增【隧道探活】：逐条真连一次，把故障精确分成三类并直接说人话——
      ① 本机端口没监听（隧道没起来 / 监听地址不对）
      ② 远端没有发布这个端口（内网侧表格空 or 没点启动）→ 这一条就是你遇到的
      ③ 远端发布了但内网设备连不上（设备 IP/端口不对或设备没开机）
  · 启动后自动探活一次，结果写日志 + 填进③连通检查表，状态栏直接告警
  · 拉到的清单为空时不再静默沿用旧端口，明确提示"远端一个端口都没发布"

v8 变更：
  · 虚拟网卡弹窗居中显示、可拖动、可缩放；建好网卡后自动连上服务器
  · 控制侧表格加第 4 列「目标 内网IP:端口」，拉清单时把远端设备地址一起带过来
  · 配置改完自动写盘（700ms 防抖 + 内容比对 + 原子替换），右上角显示保存时间
  · 服务端新增【应用用户（不断线）】：原子替换 users.json 触发 chisel 热重载，
    正在使用的隧道不掉线；改端口 / 换认证模式才需要重启

v6 变更：
  · 映射表只保留 名称 / 端口 / 目标，账号密码备注不再显示（数据仍兼容旧配置）
  · 认证拆成"用户 / 密码"两个框，新增【检测】按钮直接验证认证是否可用
  · ④ 连接速查页去掉账号列；新增【上传文件】，只在本机软件里传，不记录设备账号
  · 监听地址可同时监听 127.0.0.1，虚拟网卡 + SOCKS5 即可访问远端内网其它主机
  · 服务端部署/多用户管理仍为独立程序 NexusLinkServer.exe（新增"上传配置并应用"）
"""
import os
import re
import sys
import json
import time
import queue
import socket
import threading
import subprocess
import tkinter as tk
from collections import deque
from tkinter import ttk, messagebox, filedialog

APP_NAME = "NexusLink · 内网穿透控制台 v16"
APP_VER = 16
FONT = ("Microsoft YaHei UI", 9)
FONT_BOLD = ("Microsoft YaHei UI", 9, "bold")
FONT_MONO = ("Consolas", 9)
GREEN = "#0F6E56"
RED = "#A32D2D"
GRAY = "#6B6B6B"
BLUE = "#185FA5"
ORANGE = "#B45309"
BG = "#F5F6F8"
CARD = "#FFFFFF"

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
MAP_LIMIT = 1000
BATCH_CHARS = 4000

# 中转服务器预填值：默认留空。程序不绑定任何一台服务器，
# 首次运行由用户自己填（或用【服务器管理】保存多套方案随时切换）。
DEFAULT_SERVER = ""
DEFAULT_AUTH_USER = ""
DEFAULT_AUTH_PASS = ""


def _pf_esc(s):
    """配置行用 | 分隔，字段里的 | 用 %7C 转义（密码里可能有）。"""
    return (s or "").replace("%", "%25").replace("|", "%7C").replace("\n", " ")


def _pf_unesc(s):
    return (s or "").replace("%7C", "|").replace("%25", "%")


def pack_server_profile(name, server, user, pwd):
    """一套中转服务器方案 → 配置文件里的一行（用 | 分隔）。"""
    name = (name or "").replace("=", "-").strip()
    return "|".join([_pf_esc(name), _pf_esc((server or "").strip()),
                     _pf_esc(user), _pf_esc(pwd)])


def unpack_server_profile(val):
    parts = [x for x in (val or "").split("|")]
    while len(parts) < 4:
        parts.append("")
    return {"name": _pf_unesc(parts[0]).strip(),
            "server": _pf_unesc(parts[1]).strip(),
            "auth_user": _pf_unesc(parts[2]).strip(),
            "auth_pass": _pf_unesc(parts[3])}


# ---------------------------------------------------------------- 残留进程 / 单实例
def _win_proc_list():
    """列出全部进程 [(pid, ppid, path)]。纯 ctypes 调 Toolhelp32，不依赖
    wmic / tasklist（有的机器被安全策略禁掉了这两个命令）。"""
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.windll.kernel32
    TH32CS_SNAPPROCESS = 0x00000002
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", ctypes.c_long),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    out = []
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snap or snap == INVALID_HANDLE_VALUE:
        return out
    try:
        e = PROCESSENTRY32W()
        e.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        if not k32.Process32FirstW(snap, ctypes.byref(e)):
            return out
        while True:
            pid = int(e.th32ProcessID)
            ppid = int(e.th32ParentProcessID)
            path = ""
            h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if h:
                try:
                    buf = ctypes.create_unicode_buffer(1024)
                    size = wintypes.DWORD(1024)
                    if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                        path = buf.value
                finally:
                    k32.CloseHandle(h)
            out.append((pid, ppid, path, e.szExeFile))
            if not k32.Process32NextW(snap, ctypes.byref(e)):
                break
    finally:
        k32.CloseHandle(snap)
    return out


def kill_stale_chisel(log=None):
    """杀掉本机残留的 chisel.exe（上次被强关留下的孤儿）。

    场景：上次窗口被强关（任务管理器结束 / 崩溃 / 打包版直接 X 掉）时，
    chisel 子进程会变成没人管的孤儿，继续连着中继、把 1080 / 19800 这些
    反向端口死死占住。下次启动时服务端就会回
    "Server cannot listen on R:0.0.0.0:1080=>socks"，整条会话被拒，
    结果就是 20001… 一条端口都发不出去。

    只杀「确实没人管」的：onefile 打包版的可执行文件都在 _MEI 临时目录里，
    或者父进程已经不在了。用户自己手动开的 chisel（父进程还活着）一律不动。
    只有在「本程序还没有自己的 chisel 子进程」时才可调用。
    """
    if os.name != "nt":
        return 0
    try:
        procs = _win_proc_list()
    except Exception as e:
        if log:
            log("[!] 读进程列表失败（可忽略）：%s" % e)
        return 0

    alive = set(p[0] for p in procs)
    targets = []
    for pid, ppid, path, name in procs:
        if (name or "").lower() != "chisel.exe":
            continue
        stale = ("_mei" in (path or "").lower()) or (ppid not in alive)
        if stale:
            targets.append((pid, path))
        elif log:
            log("[*] 检测到正在使用的 chisel.exe（PID %d），不动它" % pid)

    killed = 0
    import ctypes
    PROCESS_TERMINATE = 0x0001
    for pid, path in targets:
        h = ctypes.windll.kernel32.OpenProcess(PROCESS_TERMINATE, False, pid)
        if not h:
            continue
        try:
            if ctypes.windll.kernel32.TerminateProcess(h, 1):
                killed += 1
                if log:
                    log("[*] 已清理残留 chisel.exe（PID %d · %s）" % (pid, path or "路径未知"))
        finally:
            ctypes.windll.kernel32.CloseHandle(h)
    return killed


def ensure_single_instance(name="Global\\NexusLink.Control.v10"):
    """同一台电脑只允许跑一个实例，避免两个进程抢同一批中继端口。

    返回互斥体句柄（必须一直被引用着），已有实例在跑时返回 None。
    """
    if os.name != "nt":
        return True
    try:
        import ctypes
        k32 = ctypes.windll.kernel32
        h = k32.CreateMutexW(None, False, name)
        if k32.GetLastError() == 183:       # ERROR_ALREADY_EXISTS
            if h:
                k32.CloseHandle(h)
            return None
        return h
    except Exception:
        return True


def warn_box(text, title="NexusLink"):
    """不依赖 tkinter 的提示框（单实例判定时窗口还没建出来）。"""
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, text, title, 0x40)
            return
        except Exception:
            pass
    print(text)

BIND_AUTO = "自动（本机同网段）"
VNIC_HINT = "虚拟网卡"
VNIC_SUFFIX = 139          # 虚拟地址默认末位，如 192.168.66.139
VNIC_PREFIX = "NexusLink"  # 独立回环网卡的别名前缀

# 默认设备模板：MCU / DCIM 都是同一套串口服务器形态
# 23 telnet / 22 ssh（同时可当 SFTP 传文件）/ 21 ftp（传文件）/ 80 web
# ftp_pasv 是 FTP 被动端口段：载入模板时自动填进「FTP 被动端口」，
# 设备侧 vsftpd 的 pasv_min_port / pasv_max_port 要改成同一段。
PRESET_PORTS = "23,22,21,80"
PRESET_PASV = "30000-30010"
# 模板里的行名：把「传文件」这件事直接写在名字上，省得自己猜哪个端口能传文件
PRESET_LABEL = {21: "FTP传文件", 22: "SFTP/SSH", 23: "telnet", 80: "http", 443: "https"}

DEFAULT_PRESETS = {
    "mcu": {"name": "MCU", "host": "192.168.66.182", "ports": PRESET_PORTS,
            "ftp_pasv": PRESET_PASV,
            "user": "qwe123", "pass": "qwe123",
            "su_user": "root", "su_pass": "qwe123"},
    "dcim": {"name": "DCIM", "host": "192.168.66.182", "ports": PRESET_PORTS,
             "ftp_pasv": PRESET_PASV,
             "user": "qwe123", "pass": "qwe123",
             "su_user": "root", "su_pass": "qwe123"},
}

PROTO_BY_PORT = {21: "ftp", 22: "ssh", 23: "telnet", 80: "http", 443: "https",
                 3389: "rdp", 8080: "http"}


def row_is_ftp(target, proto=""):
    """这一行是不是 FTP（目标端口 21，或备注里写了 ftp）。"""
    return (str(proto or "").strip().lower() == "ftp"
            or str(target or "").rsplit(":", 1)[-1] == "21")


# ---------------------------------------------------------------- 基础工具
def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def chisel_path():
    name = "chisel.exe" if os.name == "nt" else "chisel"
    if getattr(sys, "frozen", False):
        base = getattr(sys, "_MEIPASS", app_dir())
        p = os.path.join(base, name)
        if os.path.exists(p):
            return p
    here = app_dir()
    for p in (os.path.join(here, name),
              os.path.join(here, "..", "bin", name),
              os.path.join(here, "..", "..", "bin", name)):
        p = os.path.abspath(p)
        if os.path.exists(p):
            return p
    return None


def cfg_file():
    p = os.path.join(app_dir(), "NexusLink.cfg")
    try:
        with open(p, "a", encoding="utf-8"):
            pass
        return p
    except Exception:
        d = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "NexusLink")
        try:
            os.makedirs(d, exist_ok=True)
        except Exception:
            pass
        return os.path.join(d, "NexusLink.cfg")


def norm_server(s):
    s = (s or "").strip()
    if not s:
        return ""
    low = s.lower()
    if low.startswith("http://") or low.startswith("https://"):
        return s
    return "http://" + s


PASV_MAX_SPAN = 64


def parse_pasv(spec):
    """FTP 被动端口范围：'30000-30010' → (30000, 30010)。

    空串、写错、跨度超过 64 个端口都返回 None（避免误填 1-65535）。
    """
    s = (spec or "").strip().replace(" ", "")
    if not s:
        return None
    m = re.match(r"^(\d{1,5})(?:-(\d{1,5}))?$", s)
    if not m:
        return None
    lo = int(m.group(1))
    hi = int(m.group(2) or lo)
    if not (1024 <= lo <= hi <= 65535) or hi - lo + 1 > PASV_MAX_SPAN:
        return None
    return lo, hi


def pasv_ports(spec):
    """范围 → 端口列表；不合法返回 []。"""
    r = parse_pasv(spec)
    return list(range(r[0], r[1] + 1)) if r else []


def split_host_port(s, default_port=8080):
    s = (s or "").strip()
    if not s:
        return "", default_port
    if "://" in s:
        s = s.split("://", 1)[1]
    s = s.split("/", 1)[0]
    if ":" in s:
        h, p = s.rsplit(":", 1)
        if p.isdigit():
            return h, int(p)
    return s, default_port


def fmt_elapsed(sec):
    sec = int(sec)
    if sec < 60:
        return "%ds" % sec
    if sec < 3600:
        return "%dm%02ds" % (sec // 60, sec % 60)
    return "%dh%02dm" % (sec // 3600, (sec % 3600) // 60)


def local_ips():
    """本机可用作监听地址的 IPv4 列表，第一项永远是 127.0.0.1。"""
    ips = ["127.0.0.1", "0.0.0.0"]
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip and ip not in ips and not ip.startswith("169.254."):
                ips.append(ip)
    except Exception:
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.4)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        if ip and ip not in ips:
            ips.insert(1, ip)
    except Exception:
        pass
    return ips


def primary_ip():
    """默认路由所在的网卡 IP；取不到就退回第一个非环回地址。"""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.4)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        if ip and not ip.startswith("127."):
            return ip
    except Exception:
        pass
    for ip in local_ips():
        if ip not in ("127.0.0.1", "0.0.0.0"):
            return ip
    return "127.0.0.1"


def same_subnet(ip_a, ip_b):
    a, b = ip_a.split("."), ip_b.split(".")
    return len(a) == 4 and len(b) == 4 and a[:3] == b[:3]


def valid_ip(s):
    s = (s or "").strip()
    if s.count(".") != 3:
        return False
    for p in s.split("."):
        if not p.isdigit() or not 0 <= int(p) <= 255:
            return False
    return True


def norm_bind(s):
    """规范化监听地址。

    '自动（本机同网段）' → 0.0.0.0：本机回环和同网段地址都能连，
    避免只绑网卡 IP 时连 127.0.0.1 被拒这个坑。
    """
    s = (s or "").strip()
    if not s:
        return "127.0.0.1"
    if s.startswith("自动"):
        return "0.0.0.0"
    if s.startswith(VNIC_HINT):
        # “虚拟网卡 192.168.66.139” → 192.168.66.139
        m = re.search(r"(\d+\.\d+\.\d+\.\d+)", s)
        if m:
            return m.group(1)
        return "127.0.0.1"
    if s.lower() == "localhost":
        return "127.0.0.1"
    if not valid_ip(s):
        return "127.0.0.1"
    return s


def subnet_of(ip):
    """取 /24 网段前缀，192.168.66.81 → 192.168.66"""
    try:
        p = (ip or "").strip().split(".")
        if len(p) == 4:
            return ".".join(p[:3])
    except Exception:
        pass
    return ""


def is_admin():
    if os.name != "nt":
        return True
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def elevate_self():
    """用 UAC 提权重新启动自己（建虚拟网卡必须管理员）。"""
    if os.name != "nt":
        return False, "只有 Windows 需要提权"
    try:
        import ctypes
        if getattr(sys, "frozen", False):
            exe = sys.executable
            params = subprocess.list2cmdline(sys.argv[1:])
        else:
            exe = sys.executable
            params = subprocess.list2cmdline([os.path.abspath(sys.argv[0])] + sys.argv[1:])
        rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, app_dir(), 1)
        if rc > 32:
            return True, ""
        return False, "UAC 被取消或拒绝（返回码 %s）" % rc
    except Exception as e:
        return False, str(e)


def ps_exe():
    """不依赖 PATH 的 powershell 绝对路径。"""
    root = os.environ.get("SystemRoot") or r"C:\Windows"
    p = os.path.join(root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    return p if os.path.exists(p) else "powershell.exe"


def _decode(b):
    if not b:
        return ""
    for enc in ("utf-8", "gbk", "mbcs"):
        try:
            return b.decode(enc)
        except Exception:
            continue
    return b.decode("utf-8", "replace")


def run_ps(script, timeout=40):
    """跑一段 PowerShell，返回 (rc, 输出文本)。

    先强制控制台输出 UTF-8，避免中文网卡名变成乱码导致解析失败。
    """
    pre = "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; "
    try:
        r = subprocess.run([ps_exe(), "-NoProfile", "-ExecutionPolicy", "Bypass",
                            "-Command", pre + script],
                           capture_output=True, timeout=timeout,
                           creationflags=CREATE_NO_WINDOW)
        out = (_decode(r.stdout) + _decode(r.stderr)).strip()
        return r.returncode, out
    except Exception as e:
        return -1, str(e)


def list_ipv4():
    """[(InterfaceIndex, 网卡别名, IPv4)] —— 只列 IPv4 地址。"""
    rc, out = run_ps(
        "Get-NetIPAddress -AddressFamily IPv4 | ForEach-Object { "
        "\"$($_.InterfaceIndex)|$($_.InterfaceAlias)|$($_.IPAddress)\" }", timeout=25)
    items = []
    if rc == 0 and out:
        for line in out.splitlines():
            p = line.strip().split("|")
            if len(p) != 3:
                continue
            idx, name, ip = p[0].strip(), p[1].strip(), p[2].strip()
            if not ip.count(".") == 3:
                continue
            items.append((idx, name, ip))
    return items


def vnic_state():
    """查本机那张独立虚拟网卡（KM-TEST 环回适配器）的状态。

    只认真正独立的一张网卡；机器上原有的以太网 / WLAN / VMware 网卡一律不碰，
    也绝不会把主网卡上的地址当成虚拟网卡。

    返回 dict：
      exists    设备是否已创建（含被停用的）
      enabled   是否处于启用状态
      instance  PnP 设备实例 ID（彻底移除时用）
      ifindex   网卡的 InterfaceIndex（用序号操作，避免中文名编码问题）
      alias     网卡名
      ip        该网卡上的 IPv4（没有则空）
      stray     旧版本留在别的网卡上的附加地址（仅用于提示清理）
      adapters  本机全部 IPv4 列表
      admin     当前是否管理员
    """
    st = {"exists": False, "enabled": False, "instance": "", "ifindex": "",
          "alias": "", "ip": "", "stray": "", "adapters": [], "admin": is_admin()}
    rows = list_ipv4()
    st["adapters"] = rows

    # 1) 从 PnP 设备里找（能查到被停用的设备）
    rc, out = run_ps(
        "Get-PnpDevice -Class Net -ErrorAction SilentlyContinue | "
        "ForEach-Object { \"$($_.Status)|$($_.InstanceId)|$($_.FriendlyName)\" }", timeout=30)
    if rc == 0 and out:
        for line in out.splitlines():
            p = line.strip().split("|")
            if len(p) < 3:
                continue
            status, inst, name = p[0].strip(), p[1].strip(), "|".join(p[2:]).strip()
            low = (name + " " + inst).lower()
            if not (name.startswith(VNIC_PREFIX) or "loopback" in low
                    or "环回" in name or "km-test" in low or "msloop" in low):
                continue
            st["exists"] = True
            st["instance"] = inst
            st["alias"] = name
            st["enabled"] = (status == "OK")
            break

    # 2) 设备在的话，取 interface index 和 IP
    if st["exists"]:
        rc2, out2 = run_ps(
            "Get-NetAdapter -ErrorAction SilentlyContinue | ForEach-Object { "
            "\"$($_.ifIndex)|$($_.Name)|$($_.InterfaceDescription)|$($_.Status)\" }", timeout=25)
        if rc2 == 0 and out2:
            for line in out2.splitlines():
                p = line.strip().split("|")
                if len(p) < 4:
                    continue
                idx, name, desc, stat = p[0].strip(), p[1].strip(), p[2].strip(), p[3].strip()
                if (name.startswith(VNIC_PREFIX) or "Loopback" in desc
                        or "环回" in desc or "KM-TEST" in desc):
                    st["ifindex"] = idx
                    st["alias"] = name
                    st["enabled"] = (stat == "Up" or stat == "Disconnected" or st["enabled"])
                    for i2, _n, ip in rows:
                        if i2 == idx:
                            st["ip"] = ip
                            break
                    break

    # 3) 旧版本可能在主网卡上追加过 .139 之类的地址 —— 只提示，不当成虚拟网卡
    mine = set(ip for _i, _n, ip in rows)
    for idx, name, ip in rows:
        if st["ifindex"] and idx == st["ifindex"]:
            continue
        if ip == primary_ip():
            continue
        if ip.startswith("192.168.") and ip.endswith(".%d" % VNIC_SUFFIX):
            st["stray"] = ip
            break
    return st


def _ps_quote(s):
    return "'" + (s or "").replace("'", "''") + "'"


def _install_via_setupapi(inf, hwid="*MSLOOP"):
    """不依赖 devcon：自己注册 ROOT 设备节点，再把 kmloop 驱动绑上去。

    这就是 devcon install <inf> *MSLOOP 干的两步：
      1) SetupDiCreateDeviceInfo → 在 ROOT 枚举器下造一个空设备节点
      2) UpdateDriverForPlugAndPlayDevices → 用 inf 里的 kmloop.ndi 绑定驱动
    只新增一张网卡，不碰任何已有设备。
    """
    import ctypes
    from ctypes import wintypes

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", wintypes.DWORD),
                    ("Data2", wintypes.WORD),
                    ("Data3", wintypes.WORD),
                    ("Data4", ctypes.c_ubyte * 8)]

    class SP_DEVINFO_DATA(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD),
                    ("ClassGuid", GUID),
                    ("DevInst", wintypes.DWORD),
                    ("Reserved", ctypes.c_void_p)]

    try:
        setupapi = ctypes.WinDLL("setupapi.dll", use_last_error=True)
        newdev = ctypes.WinDLL("newdev.dll", use_last_error=True)
        ole = ctypes.WinDLL("ole32")
    except Exception as e:
        return False, "加载系统 DLL 失败：%s" % e

    net_guid = GUID()
    r = ole.CLSIDFromString(ctypes.c_wchar_p("{4d36e972-e325-11ce-bfc1-08002be10318}"),
                            ctypes.byref(net_guid))
    if r != 0:
        return False, "解析网卡类 GUID 失败"

    DIGCF_ALLCLASSES = 0x00000004
    SPDRP_HARDWAREID = 0x00000001
    DIF_REGISTERDEVICE = 0x00000019
    INVALID_HANDLE = ctypes.c_void_p(-1).value

    setupapi.SetupDiGetClassDevsW.restype = wintypes.HANDLE
    setupapi.SetupDiGetClassDevsW.argtypes = [ctypes.POINTER(GUID), wintypes.LPCWSTR,
                                              wintypes.HWND, wintypes.DWORD]
    setupapi.SetupDiCreateDeviceInfoW.restype = wintypes.BOOL
    setupapi.SetupDiCreateDeviceInfoW.argtypes = [wintypes.HANDLE, wintypes.LPCWSTR,
                                                  ctypes.POINTER(GUID), wintypes.LPCWSTR,
                                                  wintypes.HWND, wintypes.DWORD,
                                                  ctypes.POINTER(SP_DEVINFO_DATA)]
    setupapi.SetupDiSetDeviceRegistryPropertyW.restype = wintypes.BOOL
    setupapi.SetupDiSetDeviceRegistryPropertyW.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(SP_DEVINFO_DATA), wintypes.DWORD,
        ctypes.c_void_p, wintypes.DWORD]
    setupapi.SetupDiCallClassInstaller.restype = wintypes.BOOL
    setupapi.SetupDiCallClassInstaller.argtypes = [wintypes.DWORD, wintypes.HANDLE,
                                                   ctypes.POINTER(SP_DEVINFO_DATA)]
    setupapi.SetupDiDestroyDeviceInfoList.restype = wintypes.BOOL
    setupapi.SetupDiDestroyDeviceInfoList.argtypes = [wintypes.HANDLE]

    # 必须以「网卡类」打开这个容器，否则 CreateDeviceInfo 会报 SPAPI_E_INVALID_CLASS
    hdev = setupapi.SetupDiGetClassDevsW(ctypes.byref(net_guid), None, None, 0)
    if not hdev or hdev == INVALID_HANDLE:
        return False, "SetupDiGetClassDevs 失败（WinError %d）" % ctypes.get_last_error()

    dev = SP_DEVINFO_DATA()
    dev.cbSize = ctypes.sizeof(SP_DEVINFO_DATA)
    devid = ""
    last_err = 0
    for n in range(0, 64):
        cand = "ROOT\\NET\\%04d" % n
        dev = SP_DEVINFO_DATA()
        dev.cbSize = ctypes.sizeof(SP_DEVINFO_DATA)
        ctypes.set_last_error(0)
        # 注意：这里必须 flags=0 + 显式 DeviceID；
        # 带 DICD_GENERATE_ID 时 Win10/11 会返回 SPAPI_E_INVALID_CLASS，建不出设备。
        if setupapi.SetupDiCreateDeviceInfoW(hdev, cand, ctypes.byref(net_guid),
                                             "NexusLink Virtual Adapter", None,
                                             0, ctypes.byref(dev)):
            devid = cand
            break
        last_err = ctypes.get_last_error()
    if not devid:
        setupapi.SetupDiDestroyDeviceInfoList(hdev)
        return False, "创建 ROOT 设备节点失败（WinError %d / 0x%08X）" % (
            last_err, last_err & 0xFFFFFFFF)

    hb = (hwid + "\0").encode("utf-16-le")
    buf = ctypes.create_string_buffer(hb, len(hb))
    ok_prop = setupapi.SetupDiSetDeviceRegistryPropertyW(
        hdev, ctypes.byref(dev), SPDRP_HARDWAREID, ctypes.cast(buf, ctypes.c_void_p), len(hb))
    ok_reg = setupapi.SetupDiCallClassInstaller(DIF_REGISTERDEVICE, hdev, ctypes.byref(dev))
    setupapi.SetupDiDestroyDeviceInfoList(hdev)
    if not ok_prop or not ok_reg:
        return False, ("注册设备失败（属性 %s / 注册 %s，WinError %d）"
                       % (bool(ok_prop), bool(ok_reg), ctypes.get_last_error()))

    # 绑驱动
    fn = getattr(newdev, "UpdateDriverForPlugAndPlayDevicesW", None)
    if fn is None:
        return False, "newdev.dll 里没有 UpdateDriverForPlugAndPlayDevicesW"
    fn.argtypes = [wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR,
                   wintypes.DWORD, ctypes.POINTER(wintypes.BOOL)]
    fn.restype = wintypes.BOOL
    reboot = wintypes.BOOL(False)
    if not fn(None, hwid, inf, 0x00000001 | 0x00000002, ctypes.byref(reboot)):
        err = ctypes.get_last_error()
        try:
            detail = ctypes.FormatError(err).strip()
        except Exception:
            detail = ""
        return False, ("设备节点已建好，但驱动绑定失败（WinError %d %s）" % (err, detail)).strip()
    return True, "已注册 ROOT 设备并绑定 kmloop 驱动（%s）" % devid


def _install_loopback():
    """在本机创建一张独立的 KM-TEST 环回适配器。返回 (ok, 说明, 方式)。

    不会改动机器上任何已有网卡。
    """
    root = os.environ.get("SystemRoot") or r"C:\Windows"
    inf = os.path.join(root, "inf", "netloop.inf")
    if not os.path.exists(inf):
        return False, ("这台系统里没有 %s，装不了 KM-TEST 环回适配器。\n"
                       "可选：控制面板 → 添加过时硬件 → 手动选择"
                       "「网络适配器 → Microsoft → Microsoft KM-TEST 环回适配器」。" % inf), ""

    # 方式一：机器上刚好有 devcon（Windows SDK 自带）
    rc, out = run_ps(
        "$d = @(\"$env:ProgramFiles\\Windows Kits\\10\\Tools\\*\\*\\devcon.exe\","
        "\"${env:ProgramFiles(x86)}\\Windows Kits\\10\\Tools\\*\\*\\devcon.exe\") | "
        "Get-ChildItem -ErrorAction SilentlyContinue | "
        "Select-Object -First 1 -ExpandProperty FullName; "
        "if($d){ & $d install \"$env:WINDIR\\inf\\netloop.inf\" *MSLOOP 2>&1 | Out-String } "
        "else { 'NO_DEVCON' }", timeout=90)
    if "NO_DEVCON" not in out:
        time.sleep(1.5)
        if vnic_state()["exists"]:
            return True, "devcon 安装成功", "devcon"

    # 方式二：内置实现（注册 ROOT 设备 + 绑定驱动，不依赖任何外部文件）
    ok, msg = _install_via_setupapi(inf)
    if ok:
        time.sleep(1.5)
        if vnic_state()["exists"]:
            return True, msg, "setupapi"
    last = msg

    # 方式三：先把驱动包正式加入驱动库，再重试一次绑定
    run_ps("& \"$env:WINDIR\\System32\\pnputil.exe\" /add-driver "
           "\"$env:WINDIR\\inf\\netloop.inf\" /install 2>&1 | Out-String", timeout=90)
    ok2, msg2 = _install_via_setupapi(inf)
    time.sleep(1.5)
    if vnic_state()["exists"]:
        return True, (msg2 or "已安装 KM-TEST 环回适配器"), "setupapi"
    return False, (last or msg2 or "安装失败"), ""


def vnic_ensure(ip, prefix=24):
    """创建/更新那张独立虚拟网卡，并给它配上 ip/prefix。

    全程只操作这张独立网卡：
      · 机器上原有的以太网 / WLAN / VMware 网卡的 IP、网关、DNS 一律不动
      · 绝不在已有网卡上追加地址
    返回 (ok, 说明, 模式)，模式固定为 "dedicated"。
    """
    ip = (ip or "").strip()
    if not valid_ip(ip):
        return False, "IP 不合法：%s" % ip, ""
    if os.name != "nt":
        return False, "虚拟网卡只在 Windows 上实现", ""
    if not is_admin():
        return False, ("需要管理员权限才能创建虚拟网卡。\n"
                       "请关掉程序 → 右键 NexusLink.exe → 以管理员身份运行。"), ""

    st = vnic_state()

    # 1) 还没有设备 → 先装一张独立网卡
    if not st["exists"]:
        ok, msg, how = _install_loopback()
        if not ok:
            return False, msg, ""
        for _ in range(12):
            time.sleep(0.6)
            st = vnic_state()
            if st["exists"]:
                break
        if not st["exists"]:
            return False, "驱动装上了，但设备没枚举出来。建议重启一次系统再点创建。", ""

    # 2) 设备被停用 → 启用它
    if not st["enabled"] and st["instance"]:
        run_ps("Get-PnpDevice -InstanceId %s -ErrorAction SilentlyContinue | "
               "Enable-PnpDevice -Confirm:$false -ErrorAction SilentlyContinue; 'DONE'"
               % _ps_quote(st["instance"]), timeout=40)
        time.sleep(1.5)
        st = vnic_state()

    # 3) 取 interface index（可能刚启用还没就绪，多等几轮）
    if not st["ifindex"]:
        for _ in range(10):
            time.sleep(0.7)
            st = vnic_state()
            if st["ifindex"]:
                break

    if not st["ifindex"]:
        return False, ("虚拟网卡已创建但还没就绪（网卡索引拿不到）。\n"
                       "等 10 秒再点一次【创建并连接】，或重启系统。"), ""

    idx = st["ifindex"]

    # 4) 给这张独立网卡改名（只为好认；失败不影响功能）
    if not st["alias"].startswith(VNIC_PREFIX):
        # Rename-NetAdapter 不支持 -InterfaceIndex，要从 Get-NetAdapter 管道进去
        run_ps("Get-NetAdapter -InterfaceIndex %s | "
               "Rename-NetAdapter -NewName %s -Confirm:$false -ErrorAction SilentlyContinue; "
               "'DONE'" % (idx, _ps_quote(VNIC_PREFIX)), timeout=25)
        time.sleep(0.8)
        st = vnic_state()

    # 5) 清掉它自己的旧地址，只留这次要的 ip（不碰别的网卡）
    run_ps("Remove-NetIPAddress -InterfaceIndex %s -AddressFamily IPv4 -Confirm:$false "
           "-ErrorAction SilentlyContinue; 'DONE'" % idx, timeout=30)
    rc, out = run_ps(
        "New-NetIPAddress -InterfaceIndex %s -IPAddress %s -PrefixLength %d "
        "-ErrorAction Stop | Out-Null; 'OK'" % (idx, ip, prefix), timeout=35)
    if "OK" not in out:
        # 已经存在同 IP（可能刚被别的网卡占用）时不算失败
        rc2, out2 = run_ps(
            "Get-NetIPAddress -IPAddress %s -ErrorAction SilentlyContinue | "
            "ForEach-Object { \"$($_.InterfaceIndex)|$($_.IPAddress)\" }" % _ps_quote(ip), timeout=20)
        if not any(l.strip().startswith(str(idx) + "|") for l in out2.splitlines()):
            return False, "设 IP 失败：%s" % (out.strip()[:300] or "未知错误"), ""

    # 6) 回读确认
    real = ""
    for _i2, _n2, aip in list_ipv4():
        if _i2 == idx:
            real = aip
            break
    if real != ip:
        # 再等一下让系统刷新
        time.sleep(1.0)
        for _i2, _n2, aip in list_ipv4():
            if _i2 == idx:
                real = aip
                break
    return True, ("已创建独立虚拟网卡「%s」= %s/%d\n"
                  "原网卡（%s）的 IP / 网关 / DNS 都没有改动。"
                  % (VNIC_PREFIX, real or ip, prefix, primary_ip())), "dedicated"


def vnic_remove(ip=""):
    """彻底移除独立虚拟网卡（卸载设备）；也能顺手清掉旧版本留在别的网卡上的地址。

    只删这张独立网卡 / 指定的残留地址，不动任何正常网卡。
    """
    if os.name != "nt":
        return False, "只在 Windows 上实现"
    if not is_admin():
        return False, "需要管理员权限"
    ip = (ip or "").strip()
    st = vnic_state()
    done = []

    if st["exists"]:
        # 优先彻底卸载设备（删掉那张网卡）
        if st["instance"]:
            rc, out = run_ps(
                "& \"$env:WINDIR\\System32\\pnputil.exe\" /remove-device %s 2>&1 | Out-String"
                % _ps_quote(st["instance"]), timeout=60)
            low = out.lower()
            if "success" in low or "成功" in out or rc == 0:
                done.append("已卸载虚拟网卡设备")
            else:
                # 退一步：停用（不删设备）
                run_ps("Get-PnpDevice -InstanceId %s -ErrorAction SilentlyContinue | "
                       "Disable-PnpDevice -Confirm:$false -ErrorAction SilentlyContinue; 'DONE'"
                       % _ps_quote(st["instance"]), timeout=40)
                done.append("已停用虚拟网卡（设备仍在，可再点创建直接复用）")
        time.sleep(1.2)
        st2 = vnic_state()
        if st2["exists"] and not st2["enabled"]:
            pass

    # 顺手清理旧版本遗留的附加地址
    if valid_ip(ip) and ip != primary_ip():
        rc, out = run_ps(
            "if (Get-NetIPAddress -IPAddress %s -ErrorAction SilentlyContinue) { "
            "Remove-NetIPAddress -IPAddress %s -Confirm:$false -ErrorAction SilentlyContinue; "
            "'REMOVED' } else { 'NONE' }" % (_ps_quote(ip), _ps_quote(ip)), timeout=30)
        if "REMOVED" in out:
            done.append("已删除地址 %s" % ip)

    st3 = vnic_state()
    if st3["exists"] and st3["enabled"] and done:
        done.append("（网卡仍处于启用状态，可能没完全卸载）")
    if not done:
        return False, "没有可移除的虚拟网卡"
    return True, "；".join(done)


def pick_virt_ip(prefer_net=""):
    """挑一个虚拟地址：优先远端内网网段 → 本机网段；末位 139 起找一个本机还没用的。"""
    net = subnet_of(prefer_net) or subnet_of(primary_ip()) or ""
    if not net:
        net = "192.168.66"
    mine = set(ip for _i, _n, ip in list_ipv4()) | set(local_ips())
    for last in (VNIC_SUFFIX, 138, 140, 141, 150, 151, 200):
        ip = "%s.%d" % (net, last)
        if ip not in mine:
            return ip
    return "%s.%d" % (net, VNIC_SUFFIX)


def port_free_local(bind, port):
    """本机能否绑定这个地址+端口（即端口是否空闲）。"""
    try:
        port = int(port)
    except Exception:
        return False
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind((bind, port))
        return True
    except Exception:
        return False
    finally:
        try:
            s.close()
        except Exception:
            pass


def tcp_open(host, port, timeout=0.6):
    try:
        s = socket.create_connection((host, port), timeout=timeout)
        s.close()
        return True
    except Exception:
        return False


def next_free_local(bind, used, start=20001):
    p = int(start)
    while p < 65535:
        if str(p) not in used and p not in (8080, 1080) and port_free_local(bind, p):
            return str(p)
        p += 1
    return ""


def next_free_remote(host, used, start=20001, probe=True, budget=80):
    """在中继服务器上找一个没被占用的暴露端口。

    探测方式：能连上就说明服务器上已经有程序（别的会话）在监听 → 换下一个。
    服务器不可达时不做判断，直接按顺序给号。
    """
    p = int(start)
    tries = 0
    while p < 65535 and tries < 4000:
        if str(p) in used or p in (8080, 1080):
            p += 1
            continue
        if probe and tcp_open(host, p, 0.35):
            p += 1
            continue
        return str(p)
    return str(p if p < 65535 else 20001)


# ---------------------------------------------------------------- 配置（分节）
SECTION_ORDER = ("common", "servers", "remote", "local", "preset.mcu", "preset.dcim")


def load_ini(path):
    """读取分节配置。map / lmap 允许多行，其余键后写覆盖前写。"""
    data = {"common": {}, "servers": {}, "remote": {"map": []}, "local": {"lmap": []},
            "preset.mcu": {}, "preset.dcim": {}}
    sec = "common"
    try:
        if not os.path.exists(path):
            return data
        with open(path, "r", encoding="utf-8-sig") as fh:
            for raw in fh:
                line = raw.strip()
                if not line or line.startswith("#") or line.startswith(";"):
                    continue
                if line.startswith("[") and line.endswith("]"):
                    sec = line[1:-1].strip().lower()
                    if sec not in data:
                        data[sec] = {"map": []} if sec == "remote" else {"lmap": []} if sec == "local" else {}
                    continue
                if "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k, v = k.strip(), v.strip()
                if k in ("map", "lmap"):
                    parts = [x.strip() for x in v.split("|")]
                    while len(parts) < 6:
                        parts.append("")
                    data.setdefault(sec, {}).setdefault("map" if k == "map" else "lmap", []).append(tuple(parts[:6]))
                else:
                    data.setdefault(sec, {})[k] = v
    except Exception:
        pass
    # 老版本（v1-v4）是平铺配置：没有节名，map/lmap 会落到 common，这里迁移
    common = data.get("common", {})
    for k in ("map", "lmap"):
        if isinstance(common.get(k), list):
            target = "remote" if k == "map" else "local"
            data[target].setdefault(k, [])
            data[target][k].extend(common.pop(k))
    for k in ("socks", "socksport"):
        if k in common and not data["remote"].get(k):
            data["remote"][k] = common[k]
    for k in ("lsocks", "lsocks_on", "rsocks", "lbind"):
        if k in common and not data["local"].get(k):
            data["local"][k] = common[k]
    if "manifest_port" in common and not data["remote"].get("manifest_port"):
        data["remote"]["manifest_port"] = common["manifest_port"]
    return data


def dumps_ini(sections):
    lines = ["# NexusLink v16 配置（按身份分节，删掉本文件即恢复默认）", ""]
    for name in SECTION_ORDER:
        sec = sections.get(name)
        if sec is None:
            continue
        if name.startswith("preset."):
            lines.append("[%s]" % name)
            for k in ("name", "host", "ports", "ftp_pasv", "user", "pass",
                      "su_user", "su_pass"):
                if k in sec:
                    lines.append("%s=%s" % (k, sec[k]))
            lines.append("")
            continue
        lines.append("[%s]" % name)
        for k, v in sec.items():
            if k in ("map", "lmap"):
                continue
            lines.append("%s=%s" % (k, v))
        for row in sec.get("map", []):
            lines.append("map=" + "|".join(row))
        for row in sec.get("lmap", []):
            lines.append("lmap=" + "|".join(row))
        lines.append("")
    return "\n".join(lines) + "\n"


def save_ini(path, sections):
    """写配置文件（内容没变化就不落盘，避免自动保存频繁擦写）。"""
    text = dumps_ini(sections)
    try:
        with open(path, "r", encoding="utf-8") as fh:
            if fh.read() == text:
                return False
    except Exception:
        pass
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    os.replace(tmp, path)
    return True


def cfg_row(row):
    """把 3 列老格式补齐成 6 列。"""
    row = list(row) + [""] * (6 - len(row))
    return tuple(row[:6])


TARGET_RE = re.compile(r"^[0-9a-zA-Z\.\-_]+:\d+$")


def is_target(s):
    """是不是 内网IP:端口 这种目标串。"""
    return bool(TARGET_RE.match((s or "").strip()))


def local_row(row):
    """控制侧行规整为 (名称, 本地端口, 远端端口, 目标, 账号, 密码)。"""
    row = list(row) + [""] * (6 - len(row))
    return tuple(row[:6])


def local_row_legacy(row):
    """v7 及更早的本地行是 (名称, 本地端口, 远端端口, 账号, 密码, 备注)。"""
    row = list(row) + [""] * (6 - len(row))
    return (row[0], row[1], row[2], "", row[3], row[4])


# ---------------------------------------------------------------- 导入解析
def parse_import(text, mode="remote", limit=MAP_LIMIT, existing=None, alloc=None):
    """解析粘贴文本 → 6 列行。

    mode=remote: 名称, 暴露端口, 目标IP:端口, 账号, 密码, 备注
    mode=local : 名称, 本地端口, 远端端口, 账号, 密码, 备注
    端口留空或非数字 → 自动分配（alloc 回调）
    """
    rows = []
    skipped = 0
    used = set(str(r[1]) for r in (existing or []))
    counter = [20001]

    def auto():
        if alloc:
            return alloc()
        while str(counter[0]) in used or counter[0] in (8080, 1080):
            counter[0] += 1
        p = str(counter[0])
        used.add(p)
        counter[0] += 1
        return p

    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw.strip().lstrip("\ufeff").strip()
        if not line or line.startswith("#") or line.startswith("//"):
            continue
        low = line.lower()
        if ("名称" in line or "name" in low) and ("端口" in line or "port" in low):
            continue

        if any(ch in line for ch in ",\t;"):
            # 逗号/制表符分隔：按单个分隔符切（连续两个分隔符 = 中间空了一列）
            parts = [p.strip() for p in re.split(r"[,\t;]", line)]
            while len(parts) > 1 and not parts[-1]:
                parts.pop()
        else:
            parts = line.split()

        if mode == "remote":
            name = port = target = user = pwd = note = ""
            if len(parts) >= 6:
                name, port, target, user, pwd, note = parts[:6]
            elif len(parts) == 5:
                name, port, target, user, pwd = parts
            elif len(parts) == 4:
                name, port, target, user = parts
            elif len(parts) == 3:
                name, port, target = parts
            elif len(parts) == 2:
                if ":" in parts[1]:
                    name, target = parts[0], parts[1]
                elif ":" in parts[0]:
                    target, port = parts[0], parts[1]
                else:
                    name, target = parts[0], parts[1]
            else:
                target = parts[0]
            if not target:
                skipped += 1
                continue
            if ":" not in target:
                target += ":22"
            if not port.isdigit():
                port = auto()
            else:
                used.add(port)
            if not name:
                name = target.split(":")[0]
            if not note:
                try:
                    note = PROTO_BY_PORT.get(int(target.rsplit(":", 1)[1]), "")
                except Exception:
                    note = ""
            row = (name, port, target, user, pwd, note)
        else:
            name = lp = rp = user = pwd = note = ""
            if len(parts) >= 6:
                name, lp, rp, user, pwd, note = parts[:6]
            elif len(parts) == 5:
                name, lp, rp, user, pwd = parts
            elif len(parts) == 4:
                name, lp, rp, user = parts
            elif len(parts) == 3:
                name, lp, rp = parts
            elif len(parts) == 2:
                lp, rp = parts
            else:
                lp = rp = parts[0]
            if not lp.isdigit():
                lp = auto()
            else:
                used.add(lp)
            if not rp.isdigit():
                rp = lp
            if not name:
                name = "端口" + lp
            row = (name, lp, rp, user, pwd, note)

        row = tuple(x.replace("|", "/") for x in row)
        if row in rows:
            skipped += 1
            continue
        if len(rows) >= limit:
            skipped += 1
            continue
        rows.append(row)
    return rows, skipped


# ---------------------------------------------------------------- Job Object
class _JobGuard(object):
    """把 chisel 子进程关进 Windows Job Object，并设 KILL_ON_JOB_CLOSE。

    效果：只要 NexusLink 这个进程没了（正常退出、任务管理器强杀、崩溃），
    内核会连带把 chisel 一起杀掉，中继上的 1080 / 19800 / 20001… 立刻释放，
    不会再留下"连着但没人管"的僵尸把端口占死。
    Python 的 subprocess 在 Windows 上没有进程组，光 kill 父进程是杀不掉子进程的。
    """

    def __init__(self):
        self.handle = None
        self.ok = False
        if os.name != "nt":
            return
        try:
            import ctypes
            from ctypes import wintypes

            class IO_COUNTERS(ctypes.Structure):
                _fields_ = [("ReadOperationCount", ctypes.c_ulonglong),
                            ("WriteOperationCount", ctypes.c_ulonglong),
                            ("OtherOperationCount", ctypes.c_ulonglong),
                            ("ReadTransferCount", ctypes.c_ulonglong),
                            ("WriteTransferCount", ctypes.c_ulonglong),
                            ("OtherTransferCount", ctypes.c_ulonglong)]

            class BASIC_LIMIT(ctypes.Structure):
                _fields_ = [("PerProcessUserTimeLimit", wintypes.LARGE_INTEGER),
                            ("PerJobUserTimeLimit", wintypes.LARGE_INTEGER),
                            ("LimitFlags", wintypes.DWORD),
                            ("MinimumWorkingSetSize", ctypes.c_size_t),
                            ("MaximumWorkingSetSize", ctypes.c_size_t),
                            ("ActiveProcessLimit", wintypes.DWORD),
                            ("Affinity", ctypes.c_size_t),
                            ("PriorityClass", wintypes.DWORD),
                            ("SchedulingClass", wintypes.DWORD)]

            class EXT_LIMIT(ctypes.Structure):
                _fields_ = [("BasicLimitInformation", BASIC_LIMIT),
                            ("IoInfo", IO_COUNTERS),
                            ("ProcessMemoryLimit", ctypes.c_size_t),
                            ("JobMemoryLimit", ctypes.c_size_t),
                            ("PeakProcessMemoryUsed", ctypes.c_size_t),
                            ("PeakJobMemoryUsed", ctypes.c_size_t)]

            k32 = ctypes.windll.kernel32
            h = k32.CreateJobObjectW(None, None)
            if not h:
                return
            info = EXT_LIMIT()
            info.BasicLimitInformation.LimitFlags = 0x2000   # KILL_ON_JOB_CLOSE
            if not k32.SetInformationJobObject(h, 9, ctypes.byref(info), ctypes.sizeof(info)):
                k32.CloseHandle(h)
                return
            self.handle = h
            self.ok = True
        except Exception:
            self.ok = False

    def add(self, pid):
        if not self.ok or not pid:
            return False
        try:
            import ctypes
            k32 = ctypes.windll.kernel32
            PROCESS_SET_QUOTA, PROCESS_TERMINATE = 0x0100, 0x0001
            h = k32.OpenProcess(PROCESS_SET_QUOTA | PROCESS_TERMINATE, False, int(pid))
            if not h:
                return False
            try:
                return bool(k32.AssignProcessToJobObject(self.handle, h))
            finally:
                k32.CloseHandle(h)
        except Exception:
            return False


_JOB = None


def job_guard():
    global _JOB
    if _JOB is None:
        _JOB = _JobGuard()
    return _JOB


# ---------------------------------------------------------------- 隧道
class Tunnel(object):
    """单个 chisel 子进程：启动 / 停止 / 日志 / 断线自动重连。"""

    def __init__(self, on_log, on_state):
        self.proc = None
        self.stopping = False
        self.on_log = on_log
        self.on_state = on_state
        self.exe = None
        self.args = None
        self._reader = None
        self.started_at = 0
        self.job_ok = False

    def running(self):
        return self.proc is not None and self.proc.poll() is None

    def start(self, exe, args):
        self.exe = exe
        self.args = args
        self.stopping = False
        self._launch()

    def _launch(self):
        try:
            self.proc = subprocess.Popen(
                [self.exe] + self.args,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=CREATE_NO_WINDOW,
            )
        except Exception as e:
            self.on_log("[X] 启动失败：%s" % e)
            self.on_state(False)
            return

        self.started_at = time.time()
        # 关进 Job：NexusLink 一消失，chisel 跟着消失，中继端口自动释放
        self.job_ok = job_guard().add(self.proc.pid)
        self.on_log("[*] 已启动  %s" % time.strftime("%H:%M:%S"))
        self.on_state(True)

        def pump():
            try:
                for line in self.proc.stdout:
                    self.on_log(line.rstrip("\r\n"))
            except Exception:
                pass
            code = self.proc.poll()
            self.on_state(False)
            if not self.stopping:
                self.on_log("[!] 连接断开（退出码 %s），5 秒后自动重连…" % code)
                threading.Timer(5.0, self._retry).start()

        self._reader = threading.Thread(target=pump, daemon=True)
        self._reader.start()

    def _retry(self):
        if not self.stopping and not self.running():
            self._launch()

    def stop(self, wait=2.0):
        self.stopping = True
        try:
            if self.proc and self.proc.poll() is None:
                self.proc.kill()
                try:
                    self.proc.wait(timeout=wait)     # 等它真死，服务端才会立刻释放反向端口
                except Exception:
                    pass
        except Exception:
            pass
        self.on_log("[-] 已停止  %s" % time.strftime("%H:%M:%S"))
        self.on_state(False)


class ClientGroup(object):
    """一组 chisel client 进程；映射多时按字符预算拆批。"""

    def __init__(self, on_log, on_state):
        self.list = []
        self.on_log = on_log
        self.on_state = on_state

    def running(self):
        return any(t.running() for t in self.list)

    def _cb(self, _state):
        self.on_state(self.running())

    @staticmethod
    def split_batches(map_args, max_chars=BATCH_CHARS):
        batches, cur, n = [], [], 0
        for a in map_args:
            if cur and n + len(a) + 1 > max_chars:
                batches.append(cur)
                cur, n = [], 0
            cur.append(a)
            n += len(a) + 1
        if cur:
            batches.append(cur)
        return batches

    def start(self, exe, base_args, map_args):
        self.stop()
        batches = self.split_batches(map_args)
        if len(batches) > 1:
            self.on_log("[*] 共 %d 条映射，超过单进程命令行长度，拆成 %d 个隧道进程"
                        % (len(map_args), len(batches)))
        for i, b in enumerate(batches, 1):
            t = Tunnel(self.on_log, self._cb)
            self.list.append(t)
            if len(batches) > 1:
                self.on_log("[*] 第 %d/%d 批：%d 条映射" % (i, len(batches), len(b)))
            t.start(exe, base_args + b)

    def stop(self, wait=2.0):
        for t in list(self.list):
            t.stop(wait)
        self.list = []
        self.on_state(False)


# ---------------------------------------------------------------- 清单服务
class ManifestServer(object):
    """远端侧发布的清单服务：只监听 127.0.0.1，通过反向映射暴露给控制侧。

    GET /manifest.json  → JSON
    GET /               → 人看的页面
    """

    def __init__(self, port, payload_fn, log):
        self.want = int(port or 19800)
        self.port = None
        self.payload_fn = payload_fn
        self.log = log
        self.httpd = None
        self.thread = None

    def start(self):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        outer = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, fmt, *args):
                return

            def _send(self, code, body, ctype="application/json; charset=utf-8"):
                if isinstance(body, str):
                    body = body.encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                try:
                    payload = outer.payload_fn()
                except Exception as e:
                    self._send(500, json.dumps({"error": str(e)}))
                    return
                if self.path.startswith("/manifest.json") or self.path.startswith("/list"):
                    self._send(200, json.dumps(payload, ensure_ascii=False, indent=1))
                elif self.path in ("/", "/index.html", "/manifest"):
                    rows = "".join(
                        "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>"
                        % (it.get("name", ""), it.get("port", ""), it.get("target", ""),
                           it.get("proto", ""))
                        for it in payload.get("items", []))
                    html = ("<html><meta charset='utf-8'><title>NexusLink 清单</title>"
                            "<body style='font:14px/1.6 Microsoft YaHei,sans-serif;padding:18px'>"
                            "<h3>%s 暴露的端口</h3><table border='1' cellpadding='6' "
                            "style='border-collapse:collapse'><tr><th>名称</th><th>暴露端口</th>"
                            "<th>目标</th><th>协议</th></tr>%s</table>"
                            "<p style='color:#666'>JSON: <a href='/manifest.json'>/manifest.json</a></p>"
                            "</body></html>" % (payload.get("name", "远端"), rows))
                    self._send(200, html, "text/html; charset=utf-8")
                else:
                    self._send(404, "not found", "text/plain; charset=utf-8")

        for off in range(0, 30):
            port = self.want + off
            try:
                self.httpd = ThreadingHTTPServer(("127.0.0.1", port), H)
                self.port = port
                break
            except Exception:
                continue
        if not self.httpd:
            self.log("[!] 清单服务启动失败：%d 起 30 个端口都被占用" % self.want)
            return None
        self.httpd.daemon_threads = True
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        if self.port != self.want:
            self.log("[*] 清单服务：本机 %d 被占，改用 %d" % (self.want, self.port))
        return self.port

    def stop(self):
        if self.httpd:
            try:
                self.httpd.shutdown()
                self.httpd.server_close()
            except Exception:
                pass
            self.httpd = None


# ---------------------------------------------------------------- 映射表格
class MapTable(ttk.Frame):
    """可滚动 / 可搜索 / 可导入导出 / 端口自动分配与占用检测的清单表。

    v6：界面只显示 名称 / 端口 / 目标 三列，账号密码备注不显示，
        但配置里仍保留 6 列结构，老配置和远端清单直接兼容。
    """

    VIS = 3  # 可见列数

    def __init__(self, parent, mode="remote", limit=MAP_LIMIT,
                 alloc=None, check=None, on_change=None):
        ttk.Frame.__init__(self, parent)
        self.mode = mode
        self.limit = limit
        self.alloc = alloc
        self.check_port = check
        self.on_change = on_change
        self.data = []
        self._kw = ""

        if mode == "remote":
            self.headers = ("名称", "暴露端口", "目标 内网IP:端口", "账号", "密码", "备注")
            self.widths = (150, 110, 220, 80, 80, 90)
            self.tip = ("格式：名称,暴露端口,内网IP:端口\n"
                        "端口留空 → 自动分配；只给 IP 会自动补 :22")
            self.VIS = 3
        else:
            # 控制侧 4 列：把远端内网的目标 IP:端口 也带过来，一眼看清拉的是哪台设备
            self.headers = ("名称", "本地端口", "远端端口", "目标 内网IP:端口", "账号", "密码")
            self.widths = (140, 95, 95, 185, 80, 80)
            self.tip = ("格式：名称,本地端口,远端端口,目标内网IP:端口\n"
                        "本地端口留空 → 自动分配；目标由远端清单自动带入，可手动改")
            self.VIS = 4

        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        bar = ttk.Frame(self)
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        ttk.Label(bar, text="搜索").pack(side="left")
        self.v_kw = tk.StringVar()
        e = ttk.Entry(bar, textvariable=self.v_kw, width=14, font=FONT)
        e.pack(side="left", padx=(4, 6))
        self.v_kw.trace_add("write", lambda *a: self.refresh())

        self.btn_import = ttk.Button(bar, text="导入", width=6, command=self.do_import)
        self.btn_import.pack(side="left")
        ttk.Button(bar, text="导出CSV", width=8,
                   command=self.do_export).pack(side="left", padx=2)
        ttk.Button(bar, text="添加", width=6,
                   command=lambda: self.do_edit(None)).pack(side="left")
        ttk.Button(bar, text="编辑", width=6,
                   command=self.do_edit).pack(side="left", padx=2)
        ttk.Button(bar, text="删除", width=6,
                   command=self.do_delete).pack(side="left")
        self.btn_checkall = ttk.Button(bar, text="检测端口", width=9, command=self.do_check_all)
        self.btn_checkall.pack(side="left", padx=(6, 0))

        self.lbl_cnt = ttk.Label(bar, text="", foreground=GRAY)
        self.lbl_cnt.pack(side="right")

        wrap = ttk.Frame(self)
        wrap.grid(row=1, column=0, sticky="nsew")
        wrap.columnconfigure(0, weight=1)
        wrap.rowconfigure(0, weight=1)

        cols = tuple("c%d" % (i + 1) for i in range(self.VIS))
        self.tree = ttk.Treeview(wrap, columns=cols, show="headings", height=7)
        for c, h, w in zip(cols, self.headers[:self.VIS], self.widths[:self.VIS]):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=w, anchor="w")
        self.tree.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.bind("<Double-1>", lambda e: self.do_edit())
        self.tree.tag_configure("bad", foreground=RED)

        self.refresh()

    # ---- 数据
    def set_data(self, rows):
        self.data = [cfg_row(r) for r in rows][:self.limit]
        self.refresh()

    def items(self):
        return list(self.data)

    def count(self):
        return len(self.data)

    def used_ports(self):
        return set(str(r[1]) for r in self.data)

    def add_rows(self, rows, dedup_key=2):
        """追加行，返回 (added, skipped)。按端口去重。"""
        added = 0
        skipped = 0
        used = self.used_ports()
        for r in rows:
            r = cfg_row(r)
            if str(r[1]) in used or len(self.data) >= self.limit:
                skipped += 1
                continue
            used.add(str(r[1]))
            self.data.append(r)
            added += 1
        self.refresh()
        return added, skipped

    def refresh(self):
        kw = self.v_kw.get().strip().lower()
        self.tree.delete(*self.tree.get_children())
        shown = 0
        for i, row in enumerate(self.data):
            if kw and kw not in " ".join(row).lower():
                continue
            self.tree.insert("", "end", iid=str(i), values=tuple(row[:self.VIS]))
            shown += 1
        extra = "" if shown == len(self.data) else "（筛出 %d 条）" % shown
        self.lbl_cnt.configure(text="共 %d / 上限 %d%s" % (len(self.data), self.limit, extra))
        if self.on_change:
            self.on_change()

    def _sel_index(self):
        sel = self.tree.selection()
        if not sel:
            return None
        try:
            return int(sel[0])
        except Exception:
            return None

    # ---- 增删改
    def do_edit(self, idx=None):
        if not isinstance(idx, int):
            if self.tree.selection():
                idx = self._sel_index()
            else:
                idx = None
        cur = self.data[idx] if isinstance(idx, int) and 0 <= idx < len(self.data) else ("", "", "", "", "", "")

        win = tk.Toplevel(self)
        win.title("编辑" if isinstance(idx, int) else "添加")
        win.configure(bg=BG)
        win.resizable(False, False)
        win.transient(self.winfo_toplevel())
        win.grab_set()

        labels = list(self.headers[:self.VIS])
        keep = list(cur[self.VIS:]) + [""] * (6 - self.VIS)   # 隐藏列原值原样保留
        vals = []
        for i, (h, v) in enumerate(zip(labels, cur[:self.VIS])):
            ttk.Label(win, text=h).grid(row=i, column=0, sticky="w", padx=(16, 8),
                                        pady=(12 if i == 0 else 5, 0))
            e = ttk.Entry(win, width=32, font=FONT)
            e.grid(row=i, column=1, sticky="ew", padx=(0, 8), pady=(12 if i == 0 else 5, 0))
            e.insert(0, v)
            vals.append(e)

        def auto_fill():
            p = self.alloc() if self.alloc else ""
            if p:
                vals[1].delete(0, "end")
                vals[1].insert(0, p)
                lbl_hint.configure(text="已自动分配端口 %s" % p, foreground=GREEN)
            else:
                lbl_hint.configure(text="没有可用端口", foreground=RED)

        ttk.Button(win, text="自动分配", command=auto_fill).grid(
            row=len(labels), column=1, sticky="e", padx=(0, 8), pady=(8, 0))
        lbl_hint = ttk.Label(win, text="", foreground=GRAY)
        lbl_hint.grid(row=len(labels), column=0, sticky="w", padx=16, pady=(8, 0))

        ttk.Label(win, text=self.tip, foreground=GRAY, justify="left").grid(
            row=len(labels) + 1, column=0, columnspan=2, sticky="w", padx=16, pady=(8, 0))

        def ok():
            name = vals[0].get().strip()
            port = vals[1].get().strip()
            col3 = vals[2].get().strip()
            col4 = vals[3].get().strip() if len(vals) > 3 else ""
            if self.mode == "remote":
                user, pwd, note = (keep + ["", "", ""])[:3]
            else:
                user, pwd, note = (keep + ["", ""])[:2] + [""]

            if not port:
                port = self.alloc() if self.alloc else ""
                if not port:
                    messagebox.showwarning("端口", "没有可用端口，请手动填一个", parent=win)
                    return
            if not port.isdigit() or not 1 <= int(port) <= 65535:
                messagebox.showwarning("端口不对", "端口必须是 1-65535 的数字", parent=win)
                return
            if not col3:
                messagebox.showwarning("缺少内容", "第三列不能为空", parent=win)
                return

            if self.mode == "remote":
                if ":" not in col3:
                    col3 += ":22"
                if not re.match(r"^[0-9a-zA-Z\.\-_]+:\d+$", col3):
                    messagebox.showwarning("目标不对", "目标要写成 内网IP:端口，例如 192.168.1.50:22", parent=win)
                    return
            else:
                if not col3.isdigit():
                    messagebox.showwarning("远端端口不对", "远端端口必须是数字", parent=win)
                    return
                if col4:
                    if ":" not in col4:
                        col4 += ":22"
                    if not re.match(r"^[0-9a-zA-Z\.\-_]+:\d+$", col4):
                        messagebox.showwarning("目标不对",
                                               "目标要写成 内网IP:端口，例如 192.168.66.81:23；\n"
                                               "留空也可以（仅做备注）。", parent=win)
                        return

            # 表内重复
            for j, r in enumerate(self.data):
                if j != idx and str(r[1]) == port:
                    messagebox.showwarning("端口重复", "端口 %s 已在表里用过" % port, parent=win)
                    return

            # 占用检测
            if self.check_port:
                okp, msg = self.check_port(port, idx)
                if not okp:
                    if not messagebox.askyesno("端口可能被占用",
                                               "%s\n\n仍然保存吗？" % msg, parent=win):
                        return

            if self.mode == "remote":
                row = (name or col3.split(":")[0], port, col3, user, pwd, note)
            else:
                row = (name or ("端口" + port), port, col3, col4, user, pwd)
            if isinstance(idx, int) and 0 <= idx < len(self.data):
                self.data[idx] = row
            else:
                if len(self.data) >= self.limit:
                    messagebox.showwarning("已达上限", "最多 %d 条" % self.limit, parent=win)
                    return
                self.data.append(row)
            self.refresh()
            win.destroy()

        bf = ttk.Frame(win)
        bf.grid(row=len(labels) + 2, column=0, columnspan=2, sticky="e", padx=16, pady=14)
        ttk.Button(bf, text="确定", command=ok, width=9).pack(side="right")
        ttk.Button(bf, text="取消", command=win.destroy, width=9).pack(side="right", padx=6)
        win.wait_window()

    def do_delete(self):
        sel = [int(i) for i in self.tree.selection() if i.isdigit()]
        if not sel:
            messagebox.showinfo("提示", "先选中要删的行（按住 Ctrl 可多选）")
            return
        for i in sorted(sel, reverse=True):
            if 0 <= i < len(self.data):
                del self.data[i]
        self.refresh()

    def do_clear(self):
        if not self.data:
            return
        if messagebox.askyesno("清空", "确定清空全部 %d 条？" % len(self.data)):
            self.data = []
            self.refresh()

    # ---- 端口检测
    def do_check_all(self):
        if not self.data or not self.check_port:
            return
        self.btn_checkall.configure(state="disabled")
        rows = list(self.data)

        def work():
            bad = []
            for i, r in enumerate(rows):
                ok, msg = self.check_port(str(r[1]), i)
                if not ok:
                    bad.append((r[0], r[1], msg))
            self.after(0, lambda: self._check_done(bad))

        threading.Thread(target=work, daemon=True).start()

    def _check_done(self, bad):
        self.btn_checkall.configure(state="normal")
        for iid in self.tree.get_children():
            self.tree.item(iid, tags=())
        bad_ports = set(str(b[1]) for b in bad)
        for i, r in enumerate(self.data):
            if str(r[1]) in bad_ports:
                try:
                    self.tree.item(str(i), tags=("bad",))
                except Exception:
                    pass
        if not bad:
            messagebox.showinfo("端口检测", "全部 %d 条端口都可用" % len(self.data))
        else:
            lines = "\n".join("%s  %s  %s" % b for b in bad[:12])
            extra = "" if len(bad) <= 12 else "\n… 共 %d 条有问题" % len(bad)
            messagebox.showwarning("端口检测", "以下端口有问题：\n\n" + lines + extra)

    # ---- 导入导出
    def do_import(self):
        path = filedialog.askopenfilename(
            title="选择清单文件",
            filetypes=[("清单文件", "*.txt *.csv *.list"), ("所有文件", "*.*")])
        if not path:
            return
        try:
            raw = None
            for enc in ("utf-8-sig", "gbk", "utf-16"):
                try:
                    with open(path, "r", encoding=enc) as fh:
                        raw = fh.read()
                    break
                except UnicodeDecodeError:
                    continue
            if raw is None:
                with open(path, "rb") as fh:
                    raw = fh.read().decode("utf-8", "replace")
        except Exception as e:
            messagebox.showerror("读取失败", str(e))
            return

        rows, skipped = parse_import(raw, self.mode, self.limit - len(self.data),
                                     self.data, self.alloc)
        if not rows:
            messagebox.showinfo("没有可导入的行", "文件里没解析出有效行。\n\n%s" % self.tip)
            return
        added, dup = self.add_rows(rows)
        msg = "已导入 %d 条，当前共 %d 条。" % (added, len(self.data))
        if skipped or dup:
            msg += "\n跳过 %d 条（重复 / 无效 / 超上限）。" % (skipped + dup)
        messagebox.showinfo("导入完成", msg)

    def do_export(self):
        if not self.data:
            messagebox.showinfo("提示", "表是空的，没什么可导出")
            return
        path = filedialog.asksaveasfilename(
            title="导出为 CSV", defaultextension=".csv",
            filetypes=[("CSV 文件", "*.csv")],
            initialfile="NexusLink-%s清单.csv" % ("远端" if self.mode == "remote" else "本机"))
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as fh:
                fh.write(",".join(self.headers[:self.VIS]) + "\n")
                for r in self.data:
                    fh.write(",".join(x.replace(",", "，") for x in r[:self.VIS]) + "\n")
            messagebox.showinfo("导出完成", "已保存到：\n%s" % path)
        except Exception as e:
            messagebox.showerror("导出失败", str(e))


# ---------------------------------------------------------------- 清单拉取
def pull_manifest(server_url, auth, mport, log, wait=10.0):
    """临时起一个 chisel 把远端清单端口拉到本机，读 JSON 后立刻关掉。

    返回 (data|None, err)
    """
    import urllib.request

    exe = chisel_path()
    if not exe:
        return None, "找不到 chisel 可执行文件"
    lp = next_free_local("127.0.0.1", set(), 21000)
    if not lp:
        return None, "本机没有空闲端口做临时拉取"
    args = [exe, "client"]
    if auth:
        args += ["--auth", auth]
    args += ["--keepalive", "10s", server_url, "127.0.0.1:%s:127.0.0.1:%s" % (lp, mport)]

    try:
        p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, text=True, encoding="utf-8",
                             errors="replace", bufsize=1, creationflags=CREATE_NO_WINDOW)
    except Exception as e:
        return None, "启动临时隧道失败：%s" % e

    def pump():
        try:
            for line in p.stdout:
                t = line.rstrip("\r\n")
                if t:
                    log("[清单] " + t)
        except Exception:
            pass

    threading.Thread(target=pump, daemon=True).start()

    ok = False
    t0 = time.time()
    while time.time() - t0 < wait:
        if p.poll() is not None and time.time() - t0 > 3:
            break
        if tcp_open("127.0.0.1", int(lp), 0.3):
            ok = True
            break
        time.sleep(0.25)

    data, err = None, ""
    if not ok:
        err = ("远端清单端口 %s 没有拉起来。可能原因：远端未勾选“发布清单”、"
               "端口填得不一样、远端已掉线。" % mport)
    else:
        try:
            with urllib.request.urlopen("http://127.0.0.1:%s/manifest.json" % lp, timeout=6) as r:
                data = json.loads(r.read().decode("utf-8", "replace"))
        except Exception as e:
            err = "读到清单端口但取不到 JSON：%s" % e
    try:
        p.kill()
    except Exception:
        pass
    return data, err


# ---------------------------------------------------------------- 主窗口
class App(tk.Tk):
    def __init__(self):
        tk.Tk.__init__(self)
        self.title(APP_NAME)
        self.geometry("1020x840")
        self.minsize(940, 760)
        self.configure(bg=BG)

        self.logq = queue.Queue()
        self.probeq = queue.Queue()          # 探活结果从后台线程回主线程（after 跨线程不可靠）
        self.chkq = queue.Queue()            # ②页连通检查结果，同样只能主线程填表
        self.authq = queue.Queue()           # 连通性测试结果（后台线程只入队，主线程更新界面）
        self._logbuf = deque(maxlen=600)     # 最近若干行 chisel 输出，探活时用来判断卡在哪一跳
        self._manifest_ports = None          # None=还没拉过；set()=远端一个端口都没发布
        self._probe_job = None
        self._probing = False
        self.role = "remote"
        self.cfgpath = cfg_file()
        self.cfg = load_ini(self.cfgpath)
        self.presets = {}
        self.srv_profiles = []          # 已保存的中转服务器方案（[servers] 节）
        for k, d in DEFAULT_PRESETS.items():
            got = dict(d)
            got.update({kk: vv for kk, vv in self.cfg.get("preset." + k, {}).items() if vv})
            self.presets[k] = got
        self.manifest_srv = None
        self._active_local_ports = set()
        self._pulling = False
        # 服务端端口冲突时的自动降级（只在本次启动内有效）
        self._ov_socks_off = False
        self._ov_manifest_port = ""
        self._ov_skip_ports = set()
        self._adapting = False
        self._adapt_seen = set()
        self._cfg_loading = False
        self._save_job = None
        self.v_vip = tk.StringVar(value="")
        self.vnic_mode = ""
        self.remote_subnet = ""
        self.logpath = os.path.join(app_dir(), "NexusLink.log")
        self.logfh = None
        try:
            if os.path.exists(self.logpath) and os.path.getsize(self.logpath) > 2 * 1024 * 1024:
                os.remove(self.logpath)
            self.logfh = open(self.logpath, "a", encoding="utf-8")
            self.logfh.write("\n===== %s 启动 =====\n" % time.strftime("%Y-%m-%d %H:%M:%S"))
            self.logfh.flush()
        except Exception:
            self.logfh = None

        style = ttk.Style(self)
        try:
            style.theme_use("vista")
        except Exception:
            pass
        style.configure(".", font=FONT)
        style.configure("TNotebook.Tab", padding=(14, 7), font=FONT)
        style.configure("Role.TRadiobutton", font=FONT_BOLD)
        style.configure("Treeview", rowheight=22, font=FONT)
        style.configure("Treeview.Heading", font=FONT_BOLD)

        self._build_top()
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.nb = nb

        self.tab_client = ttk.Frame(nb)
        self.tab_check = ttk.Frame(nb)
        self.tab_quick = ttk.Frame(nb)
        nb.add(self.tab_client, text="  ②  客户端（远端 / 本机）  ")
        nb.add(self.tab_check, text="  ③  连通检查  ")
        nb.add(self.tab_quick, text="  ④  连接速查 / 传文件  ")

        self._build_client()
        self._build_check()
        self._build_quick()

        self.client = ClientGroup(lambda s: self.logq.put(("client", s)),
                                  lambda r: self.after(0, self._set_client_state, r))

        self.load_cfg()
        # 启动第一件事：清掉上次被强关留下的 chisel 僵尸进程。
        # 它们会继续连着中继、把 1080 / 19800 占死，导致这次启动整个会话被服务端拒绝。
        try:
            killed = kill_stale_chisel(lambda s: self.logq.put(("client", s)))
            if killed:
                self._append(self.txt_client,
                             "[*] 已清理 %d 个上次残留的 chisel 进程（它们一直占着中继的反向端口，"
                             "不清掉新连接会被服务端拒绝）" % killed)
        except Exception:
            pass
        self._bind_autosave()
        self.after(80, self._drain_log)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.report_callback_exception = self._on_tk_error

        for a in sys.argv:
            if a.startswith("--tab="):
                idx = {"client": 0, "check": 1, "quick": 2, "server": 0}.get(
                    a.split("=", 1)[1].strip().lower())
                if idx is not None:
                    self.nb.select(idx)
        cli_role = ""
        for a in sys.argv:
            if a.startswith("--role="):
                cli_role = a.split("=", 1)[1].strip().lower()
        if "--autostart" in sys.argv and cli_role in ("remote", "local"):
            self.set_role(cli_role)
            self.after(700, self.start_client)
        elif cli_role in ("remote", "local"):
            self.set_role(cli_role)

    # ---------------- 顶部
    def _build_top(self):
        bar = tk.Frame(self, bg=BG)
        bar.pack(fill="x", padx=14, pady=(12, 4))
        tk.Label(bar, text="NexusLink", font=("Microsoft YaHei UI", 15, "bold"),
                 bg=BG, fg="#1F2328").pack(side="left")
        tk.Label(bar, text="  v13 · 内网侧/控制侧各一套中转服务器+账号 · 连通性测试 · 关闭即释放端口",
                 font=FONT, bg=BG, fg=GRAY).pack(side="left")
        self.lbl_flow = tk.Label(bar, text="", font=FONT, bg=BG, fg=BLUE)
        self.lbl_flow.pack(side="right")
        self.lbl_cfg = tk.Label(bar, text="", font=FONT, bg=BG, fg=GRAY)
        self.lbl_cfg.pack(side="right", padx=(0, 14))

    # ---------------- 页② 客户端
    def _build_client(self):
        f = self.tab_client
        f.columnconfigure(1, weight=1)
        f.columnconfigure(3, weight=2)

        role_box = ttk.LabelFrame(f, text=" 这台电脑的身份（切换后配置自动换成该身份的） ")
        role_box.grid(row=0, column=0, columnspan=4, sticky="ew", padx=14, pady=(10, 4))
        role_box.columnconfigure(1, weight=1)

        self.v_role = tk.StringVar(value="remote")
        ttk.Radiobutton(role_box, text="②-A   我是远端电脑（内网侧）",
                        value="remote", variable=self.v_role,
                        command=self.on_role_change,
                        style="Role.TRadiobutton").grid(row=0, column=0, sticky="w",
                                                        padx=(10, 4), pady=(8, 2))
        ttk.Label(role_box, text="放在被访问的机器上：挂内网设备 + 发布清单给控制侧",
                  foreground=GRAY).grid(row=0, column=1, sticky="w")

        ttk.Radiobutton(role_box, text="②-B   我是本机（控制侧）",
                        value="local", variable=self.v_role,
                        command=self.on_role_change,
                        style="Role.TRadiobutton").grid(row=1, column=0, sticky="w",
                                                        padx=(10, 4), pady=(2, 8))
        ttk.Label(role_box, text="放在你自己电脑上：自动拉清单 → 端口拉回本机",
                  foreground=GRAY).grid(row=1, column=1, sticky="w")

        self.lbl_srv = ttk.Label(f, text="中转服务器")
        self.lbl_srv.grid(row=1, column=0, sticky="w", padx=(14, 6), pady=3)
        self.e_server = ttk.Entry(f, font=FONT)
        self.e_server.grid(row=1, column=1, sticky="ew", pady=3)
        # 已保存的多套中转服务器方案：下拉直接切换（自己的 / 别人的 / 备用机都能放）
        self.cmb_server = ttk.Combobox(f, width=20, font=FONT, state="readonly",
                                       values=[])
        self.cmb_server.grid(row=1, column=2, sticky="w", padx=(8, 6), pady=3)
        self.cmb_server.bind("<<ComboboxSelected>>", self._on_server_pick)
        ttk.Button(f, text="服务器管理", width=11,
                   command=self.manage_servers).grid(row=1, column=3, sticky="e",
                                                     padx=(0, 14), pady=3)
        self.e_server.bind("<KeyRelease>", lambda _e: self._refresh_server_combo(), add="+")
        self.e_server.bind("<FocusOut>", lambda _e: self._refresh_server_combo(), add="+")

        af = ttk.Frame(f)
        af.grid(row=2, column=0, columnspan=4, sticky="ew", padx=14, pady=(2, 0))
        ttk.Label(af, text="认证").pack(side="left")
        ttk.Label(af, text="用户").pack(side="left", padx=(8, 4))
        self.e_user = ttk.Entry(af, width=16, font=FONT)
        self.e_user.pack(side="left")
        ttk.Label(af, text="密码").pack(side="left", padx=(10, 4))
        self.e_pwd = ttk.Entry(af, width=22, font=FONT, show="*")
        self.e_pwd.pack(side="left")
        self.v_show_auth = tk.BooleanVar(value=False)
        ttk.Checkbutton(af, text="显示", variable=self.v_show_auth,
                        command=self._toggle_auth).pack(side="left", padx=(6, 0))
        self.btn_authchk = ttk.Button(af, text="连通性测试", width=12, command=self.check_auth)
        self.btn_authchk.pack(side="left", padx=(8, 0))
        self.lbl_auth = tk.Label(af, text="", font=FONT, bg=BG, fg=GRAY)
        self.lbl_auth.pack(side="left", padx=(8, 0))

        ttk.Label(f, text="中转服务器可填任意一台（公网 IP:端口，也可写域名）；右边下拉是已保存的方案，"
                          "【服务器管理】里能新增/修改/删除。\n"
                          "内网侧与控制侧各存一套选择，切换身份自动切换；【连通性测试】用当前身份这一套真连。"
                          "服务端部署/用户管理请用 NexusLinkServer.exe",
                  foreground=GRAY, justify="left").grid(row=3, column=0, columnspan=4, sticky="w",
                                                        padx=14, pady=(3, 0))

        holder = ttk.Frame(f)
        holder.grid(row=4, column=0, columnspan=4, sticky="nsew", padx=14, pady=(6, 0))
        holder.columnconfigure(0, weight=1)
        holder.rowconfigure(0, weight=1)
        self.frm_remote = ttk.Frame(holder)
        self.frm_local = ttk.Frame(holder)
        self.frm_remote.grid(row=0, column=0, sticky="nsew")
        self._build_remote_pane(self.frm_remote)
        self._build_local_pane(self.frm_local)

        act = ttk.Frame(f)
        act.grid(row=5, column=0, columnspan=4, sticky="w", padx=14, pady=8)
        self.btn_start = ttk.Button(act, text="启动", command=self.start_client, width=18)
        self.btn_start.pack(side="left")
        self.btn_stop = ttk.Button(act, text="停止", command=self.stop_client,
                                   width=8, state="disabled")
        self.btn_stop.pack(side="left", padx=8)
        self.lbl_state = ttk.Label(act, text="未启动", foreground=GRAY)
        self.lbl_state.pack(side="left", padx=8)
        ttk.Button(act, text="隧道探活", width=10,
                   command=lambda: self.probe_tunnel(False)).pack(side="left", padx=(0, 8))
        ttk.Button(act, text="复制启动命令", command=self.copy_client_cmd).pack(side="right")
        self.lbl_release = ttk.Label(act, text="关闭软件会自动释放中继端口", foreground=GRAY)
        self.lbl_release.pack(side="right", padx=(0, 12))

        self.txt_client = self._logbox(f, row=6)
        self._append(self.txt_client, "先选身份 → 填服务器/认证 → 维护表 → 点【启动】")

    def _toggle_auth(self):
        self.e_pwd.configure(show="" if self.v_show_auth.get() else "*")

    # ---- 多台中转服务器（方案）----------------------------------
    def _fill_server_fields(self, server, user, pwd):
        """把一套 服务器/用户/密码 填进输入框（不负责落盘）。"""
        self.e_server.delete(0, "end")
        self.e_server.insert(0, server or "")
        self.e_user.delete(0, "end")
        self.e_user.insert(0, user or "")
        self.e_pwd.delete(0, "end")
        self.e_pwd.insert(0, pwd or "")
        self.e_pwd.configure(show="" if self.v_show_auth.get() else "*")
        self.lbl_auth.configure(text="", fg=GRAY)
        self._sync_chkserver(force=True)
        self._refresh_server_combo()

    def _profile_index_for(self, server=None, user=None):
        srv = (self.e_server.get().strip() if server is None else (server or "").strip())
        usr = (self.e_user.get().strip() if user is None else (user or "").strip())
        for i, p in enumerate(self.srv_profiles):
            if p.get("server", "") == srv and (not usr or p.get("auth_user", "") == usr):
                return i
        return -1

    def _refresh_server_combo(self):
        """下拉框跟着输入框的真实值走：命中哪套方案就显示它的名字。"""
        cmb = getattr(self, "cmb_server", None)
        if cmb is None:
            return
        try:
            names = [p.get("name") or p.get("server", "") for p in self.srv_profiles]
            cmb.configure(values=names)
            i = self._profile_index_for()
            cmb.set(names[i] if i >= 0 else "")
        except Exception:
            pass

    def _on_server_pick(self, _evt=None):
        i = self.cmb_server.current()
        if not (0 <= i < len(self.srv_profiles)):
            return
        p = self.srv_profiles[i]
        self._fill_server_fields(p.get("server", ""), p.get("auth_user", ""),
                                 p.get("auth_pass", ""))
        self._append(self.txt_client, "[*] 已切换到中转服务器方案「%s」：%s ｜ 用户 %s"
                     % (p.get("name") or p.get("server"), p.get("server"),
                        p.get("auth_user")))
        self._touch_cfg()

    def _write_server_profiles(self):
        sec = {}
        for i, p in enumerate(self.srv_profiles):
            sec["p%d" % (i + 1)] = pack_server_profile(
                p.get("name", ""), p.get("server", ""),
                p.get("auth_user", ""), p.get("auth_pass", ""))
        self.cfg["servers"] = sec

    def manage_servers(self):
        """中转服务器方案管理：可以放多台（自己的 / 别人的 / 备用机），下拉即切。"""
        win = tk.Toplevel(self)
        win.title("中转服务器管理 · 可保存多台随时切换")
        win.configure(bg=BG)
        win.transient(self)
        win.resizable(True, True)
        win.minsize(700, 480)
        win.grab_set()
        win.columnconfigure(0, weight=1)
        win.rowconfigure(1, weight=1)

        ttk.Label(win, text="这里保存的是「中转服务器 + 认证」。自己的服务器、别人的服务器、备用机都能放进来；\n"
                            "选中一行点【设为当前】，客户端立刻改用它。直接手填的地址也能一键存成方案。",
                  foreground=GRAY, justify="left").grid(row=0, column=0, columnspan=4,
                                                        sticky="w", padx=14, pady=(12, 6))

        cols = ("name", "server", "user")
        tree = ttk.Treeview(win, columns=cols, show="headings", height=8)
        for c, t, w in (("name", "名称", 170), ("server", "中转服务器 IP:端口", 280),
                        ("user", "用户", 150)):
            tree.heading(c, text=t)
            tree.column(c, width=w, anchor="w")
        tree.grid(row=1, column=0, columnspan=4, sticky="nsew", padx=14)

        v_name, v_srv = tk.StringVar(), tk.StringVar()
        v_user, v_pass = tk.StringVar(), tk.StringVar()
        body = ttk.Frame(win)
        body.grid(row=2, column=0, columnspan=4, sticky="ew", padx=14, pady=(10, 0))
        body.columnconfigure(1, weight=1)
        body.columnconfigure(3, weight=1)
        ttk.Label(body, text="名称").grid(row=0, column=0, sticky="w", padx=(0, 6))
        ttk.Entry(body, textvariable=v_name, font=FONT).grid(row=0, column=1, sticky="ew")
        ttk.Label(body, text="服务器 IP:端口").grid(row=0, column=2, sticky="w", padx=(14, 6))
        ttk.Entry(body, textvariable=v_srv, font=FONT).grid(row=0, column=3, sticky="ew")
        ttk.Label(body, text="用户").grid(row=1, column=0, sticky="w", padx=(0, 6), pady=(6, 0))
        ttk.Entry(body, textvariable=v_user, font=FONT).grid(row=1, column=1, sticky="ew",
                                                             pady=(6, 0))
        ttk.Label(body, text="密码").grid(row=1, column=2, sticky="w", padx=(14, 6), pady=(6, 0))
        e_pw = ttk.Entry(body, textvariable=v_pass, font=FONT, show="*")
        e_pw.grid(row=1, column=3, sticky="ew", pady=(6, 0))
        v_show = tk.BooleanVar(value=True)
        ttk.Checkbutton(body, text="显示密码", variable=v_show,
                        command=lambda: e_pw.configure(show="" if v_show.get() else "*")
                        ).grid(row=2, column=3, sticky="w", pady=(4, 0))

        tip = tk.Label(win, text="", font=FONT, bg=BG, fg=GRAY, anchor="w", justify="left")
        tip.grid(row=3, column=0, columnspan=4, sticky="w", padx=14, pady=(6, 0))

        def refresh(select=None):
            tree.delete(*tree.get_children())
            for i, p in enumerate(self.srv_profiles):
                tree.insert("", "end", iid=str(i),
                            values=(p.get("name", ""), p.get("server", ""),
                                    p.get("auth_user", "")))
            if select is not None and 0 <= select < len(self.srv_profiles):
                tree.selection_set(str(select))
                tree.see(str(select))

        def sel_index():
            s = tree.selection()
            if not s:
                return None
            try:
                return int(s[0])
            except Exception:
                return None

        def on_select(_e=None):
            i = sel_index()
            if i is None or not (0 <= i < len(self.srv_profiles)):
                return
            p = self.srv_profiles[i]
            v_name.set(p.get("name", ""))
            v_srv.set(p.get("server", ""))
            v_user.set(p.get("auth_user", ""))
            v_pass.set(p.get("auth_pass", ""))
            tip.configure(text="正在编辑「%s」；改完点【保存修改】" % p.get("name", ""), fg=GRAY)

        tree.bind("<<TreeviewSelect>>", on_select)

        def collect():
            name = v_name.get().strip()
            srv = v_srv.get().strip()
            user = v_user.get().strip()
            if not name:
                tip.configure(text="先给这套方案起个名字（例如 我的服务器 / 备用机）", fg=RED)
                return None
            if "|" in name or "=" in name:
                tip.configure(text="名称里不能有 | 或 =", fg=RED)
                return None
            if not srv or ":" not in srv or not split_host_port(srv)[1]:
                tip.configure(text="服务器要写成 IP:端口，例如 203.0.113.10:8080", fg=RED)
                return None
            if not user:
                tip.configure(text="认证用户不能为空（要和服务器上的 --auth / users.json 一致）", fg=RED)
                return None
            return {"name": name, "server": srv, "auth_user": user,
                    "auth_pass": v_pass.get()}

        def add_profile():
            p = collect()
            if not p:
                return
            for q in self.srv_profiles:
                if q.get("name") == p["name"]:
                    tip.configure(text="名称「%s」已经用过了，换一个" % p["name"], fg=RED)
                    return
            self.srv_profiles.append(p)
            refresh(len(self.srv_profiles) - 1)
            tip.configure(text="已新增「%s」；点【设为当前】就会切过去" % p["name"], fg=GREEN)

        def save_cur():
            i = sel_index()
            if i is None:
                tip.configure(text="先在列表里选一行，再点【保存修改】", fg=RED)
                return
            p = collect()
            if not p:
                return
            for j, q in enumerate(self.srv_profiles):
                if j != i and q.get("name") == p["name"]:
                    tip.configure(text="名称「%s」已被另一套占用" % p["name"], fg=RED)
                    return
            self.srv_profiles[i] = p
            refresh(i)
            tip.configure(text="已保存修改", fg=GREEN)

        def del_cur():
            i = sel_index()
            if i is None:
                tip.configure(text="先在列表里选一行", fg=RED)
                return
            p = self.srv_profiles[i]
            if not messagebox.askyesno("删除方案", "确定删除「%s」（%s）？"
                                       % (p.get("name"), p.get("server"))):
                return
            self.srv_profiles.pop(i)
            refresh()
            tip.configure(text="已删除；当前正在用的值不会变，只是这套方案不再保存", fg=GRAY)

        def use_cur():
            i = sel_index()
            if i is None:
                tip.configure(text="先在列表里选一行", fg=RED)
                return
            p = self.srv_profiles[i]
            self._fill_server_fields(p.get("server", ""), p.get("auth_user", ""),
                                     p.get("auth_pass", ""))
            self.save_cfg()
            self._append(self.txt_client, "[*] 已把中转服务器切到「%s」：%s"
                         % (p.get("name"), p.get("server")))
            tip.configure(text="已设为当前：%s（%s）"
                          % (p.get("server"), p.get("auth_user")), fg=GREEN)

        def from_current():
            v_name.set(v_name.get().strip() or "当前服务器")
            v_srv.set(self.e_server.get().strip())
            v_user.set(self.e_user.get().strip())
            v_pass.set(self.e_pwd.get())
            tip.configure(text="已带入当前输入框的值，点【新增】保存成方案", fg=BLUE)

        bar = ttk.Frame(win)
        bar.grid(row=4, column=0, columnspan=4, sticky="ew", padx=14, pady=(10, 6))
        ttk.Button(bar, text="新增", width=8, command=add_profile).pack(side="left")
        ttk.Button(bar, text="保存修改", width=10, command=save_cur).pack(side="left", padx=6)
        ttk.Button(bar, text="删除", width=8, command=del_cur).pack(side="left")
        ttk.Button(bar, text="设为当前", width=10, command=use_cur).pack(side="left", padx=6)
        ttk.Button(bar, text="带入当前输入框", width=14,
                   command=from_current).pack(side="left")

        def close():
            self._write_server_profiles()
            self.save_cfg()
            self._refresh_server_combo()
            win.destroy()

        ttk.Button(bar, text="关闭", width=8, command=close).pack(side="right")
        win.protocol("WM_DELETE_WINDOW", close)

        # 打开时带入当前输入框，直接点【新增】就能把手上这台存下来
        v_name.set("")
        v_srv.set(self.e_server.get().strip())
        v_user.set(self.e_user.get().strip())
        v_pass.set(self.e_pwd.get())
        refresh(0 if self.srv_profiles else None)
        if self.srv_profiles:
            on_select()
        tip.configure(text="提示：已保存 %d 套；手填的地址点【带入当前输入框】再【新增】即可保存"
                      % len(self.srv_profiles), fg=GRAY)
        self._center_win(win, 120)

    def auth_string(self):
        """chisel 只认 user:pass 一个字符串，这里把两个框拼起来。"""
        u = self.e_user.get().strip()
        p = self.e_pwd.get()
        if not u and not p:
            return ""
        return "%s:%s" % (u, p)

    # ---- 中转服务器 / 认证：内网侧与控制侧各存一套
    def _server_fields(self):
        return {"server": self.e_server.get().strip(),
                "auth_user": self.e_user.get().strip(),
                "auth_pass": self.e_pwd.get()}

    def _apply_server_fields(self, d, inherit=True):
        """把某一身份的 server/用户名/密码填到输入框。

        d 里没有值时（该身份还没配过）继承当前框里的值，这样第一次切身份
        不会把已经填好的服务器清空。
        """
        d = d or {}
        srv = (d.get("server") or "").strip()
        if not srv and inherit:
            srv = self.e_server.get().strip()
        u = d.get("auth_user", "") or ""
        p = d.get("auth_pass", "") or ""
        if not u and not p and inherit:
            u, p = self.e_user.get().strip(), self.e_pwd.get()
        if not u and not p and d.get("auth"):
            u, _sep, p = d.get("auth", "").partition(":")
        if not srv:
            srv = (self.srv_profiles[0]["server"] if getattr(self, "srv_profiles", None)
                   else DEFAULT_SERVER)
        if not u and not p:
            if getattr(self, "srv_profiles", None):
                u = self.srv_profiles[0].get("auth_user", "")
                p = self.srv_profiles[0].get("auth_pass", "")
            else:
                u, p = DEFAULT_AUTH_USER, DEFAULT_AUTH_PASS
        self._fill_server_fields(srv, u, p)

    def _sync_chkserver(self, force=False):
        """②页检查用的服务器 IP 跟着当前身份的中转服务器走（用户手改过就不覆盖）。"""
        try:
            host = self._server_host()
        except Exception:
            return
        cur = self.e_chkserver.get().strip()
        last = getattr(self, "_last_srv_host", "")
        if force or not cur or cur == last:
            was_disabled = str(self.e_chkserver.cget("state")) == "disabled"
            try:
                if was_disabled:
                    # Entry 在 disabled 状态下程序写入也不生效，临时放开再恢复
                    self.e_chkserver.configure(state="normal")
                self.e_chkserver.delete(0, "end")
                self.e_chkserver.insert(0, host)
            except Exception:
                pass
            finally:
                if was_disabled:
                    try:
                        self.e_chkserver.configure(state="disabled")
                    except Exception:
                        pass
        self._last_srv_host = host

    def check_auth(self):
        """按当前身份填的 中转服务器 / 用户 / 密码 真连一次，验证是否可用。

        远端身份和控制侧身份各有一套配置，这里测的一定是当前身份这一套：
        先验 TCP 端口通不通，再起一个临时 chisel client 带 --auth 验认证。
        """
        role_txt = "内网侧" if self.role == "remote" else "控制侧"
        srv = self.e_server.get().strip()
        user = self.e_user.get().strip()
        auth = self.auth_string()
        if not srv or srv.startswith("1.2.3.4"):
            messagebox.showinfo("提示", "先填中转服务器 IP:端口")
            return
        if not user:
            messagebox.showinfo("提示", "先填认证用户")
            return
        host, port = split_host_port(srv)
        exe = chisel_path()
        if not exe:
            messagebox.showerror("缺少文件", "找不到 chisel 可执行文件，请确认 exe 打包完整")
            return
        # 先把当前这套写进该身份的配置，保证测的就是“配置里的”
        try:
            self.cfg[self.role] = self._collect_section(self.role)
            self.save_cfg()
        except Exception:
            pass
        self.btn_authchk.configure(state="disabled")
        self.lbl_auth.configure(text="测试中…", fg=BLUE)
        self._append(self.txt_client, "[*] 连通性测试（%s）：%s @ %s:%s"
                     % (role_txt, user, host, port))

        def put_log(msg):
            # 后台线程不直接碰控件，日志走队列由主线程输出
            self.logq.put(("client", msg))

        def work():
            # 第一段：端口能不能连上
            t0 = time.time()
            try:
                s = socket.create_connection((host, port), timeout=4)
                s.close()
            except Exception:
                ms = int((time.time() - t0) * 1000)
                self.authq.put(("done", (False,
                                         "服务器 %s:%s 连不上（%d ms）——检查 IP/端口、"
                                         "云防火墙是否放行、服务端是否在跑" % (host, port, ms),
                                         "port")))
                return
            put_log("[*] 端口可达 %s:%s，继续验认证…" % (host, port))

            # 第二段：带用户名密码挂一次
            lp = next_free_local("127.0.0.1", set(), 22000)
            args = [exe, "client", "--auth", auth, "--keepalive", "10s", norm_server(srv),
                    "127.0.0.1:%s:127.0.0.1:1" % lp]
            try:
                p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     stdin=subprocess.DEVNULL, text=True, encoding="utf-8",
                                     errors="replace", bufsize=1, creationflags=CREATE_NO_WINDOW)
            except Exception as e:
                self.authq.put(("done", (False, "启动 chisel 失败：%s" % e, "exec")))
                return

            # 读输出的线程：readline 可能一直阻塞，不能放在判定循环里
            lines = []
            lock = threading.Lock()

            def reader():
                try:
                    for raw in iter(p.stdout.readline, ""):
                        with lock:
                            lines.append(raw.rstrip("\r\n"))
                except Exception:
                    pass

            threading.Thread(target=reader, daemon=True).start()

            verdict = None
            t0 = time.time()
            while time.time() - t0 < 9:
                with lock:
                    snap = list(lines)
                for t in snap:
                    low = t.lower()
                    if "401" in t or "unauthorized" in low or ("auth" in low and "fail" in low):
                        verdict = (False, "认证被拒：用户名或密码不对（服务端要求的不是这一对）", "auth")
                        break
                    if "cannot listen" in low or "cannot accept" in low:
                        # 服务端已为这个会话分配端口，说明认证已过，只是映射被拒
                        verdict = (True, "认证通过（映射端口被占用，不影响登录）", "ok")
                        break
                    if "connected" in low:
                        verdict = (True, "认证通过，已挂上服务器", "ok")
                        break
                if verdict:
                    break
                if p.poll() is not None and not snap:
                    break
                time.sleep(0.12)
            try:
                p.kill()
            except Exception:
                pass
            if verdict is None:
                with lock:
                    snap = list(lines)
                tail = " | ".join(snap[-3:]) if snap else "无输出"
                if any("401" in x or "unauthorized" in x.lower() for x in snap):
                    verdict = (False, "认证被拒：用户名或密码不对", "auth")
                else:
                    verdict = (False, "没拿到认证结果：%s" % tail, "unknown")
            self.authq.put(("done", verdict))

        threading.Thread(target=work, daemon=True).start()

    def _auth_done(self, ok, msg, stage="ok"):
        self.btn_authchk.configure(state="normal")
        head = {"ok": "✔ 连通", "port": "✘ 端口不通",
                "auth": "✘ 认证失败", "exec": "✘ 启动失败"}.get(stage, "✘ 未通过")
        if ok:
            head = "✔ 连通"
        self.lbl_auth.configure(text="%s：%s" % (head, msg[:34]), fg=GREEN if ok else RED)
        self._append(self.txt_client, ("[√] " if ok else "[!] ") + head + "：" + msg)
        try:
            role_txt = "内网侧" if self.role == "remote" else "控制侧"
            self._append(self.txt_client, "[*] 以上结果对应「%s」这套配置：%s ｜ %s"
                         % (role_txt, self.e_server.get().strip(), self.e_user.get().strip()))
        except Exception:
            pass

    # ---- 远端面板
    def _build_remote_pane(self, p):
        p.columnconfigure(0, weight=1)
        p.rowconfigure(3, weight=1)

        socks = ttk.Frame(p)
        socks.grid(row=0, column=0, sticky="w")
        self.v_socks = tk.BooleanVar(value=True)
        ttk.Checkbutton(socks, text="开启 SOCKS5 全内网代理", variable=self.v_socks).pack(side="left")
        ttk.Label(socks, text="   服务端端口").pack(side="left")
        self.e_socksport = ttk.Entry(socks, width=7, font=FONT)
        self.e_socksport.insert(0, "1080")
        self.e_socksport.pack(side="left")

        mf = ttk.Frame(p)
        mf.grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.v_manifest = tk.BooleanVar(value=True)
        ttk.Checkbutton(mf, text="发布清单（控制侧可自动拉取端口列表）",
                        variable=self.v_manifest).pack(side="left")
        ttk.Label(mf, text="   清单端口").pack(side="left")
        self.e_manifest_port = ttk.Entry(mf, width=7, font=FONT)
        self.e_manifest_port.insert(0, "19800")
        self.e_manifest_port.pack(side="left")
        ttk.Label(mf, text="（中继上要空着，一般不用改）", foreground=GRAY).pack(side="left")

        ftpf = ttk.Frame(p)
        ftpf.grid(row=2, column=0, sticky="w", pady=(6, 0))
        ttk.Label(ftpf, text="FTP 被动端口").pack(side="left")
        self.e_rpasv = ttk.Entry(ftpf, width=13, font=FONT)
        self.e_rpasv.insert(0, "")
        self.e_rpasv.pack(side="left", padx=(4, 6))
        ttk.Label(ftpf, text="填 起-止（如 30000-30010）：目标 :21 的行会把这些 PASV 端口也发布出去；"
                             "设备 FTP 的 PASV 端口范围要改成同一段", foreground=GRAY).pack(side="left")

        box = ttk.LabelFrame(p, text=" 内网设备清单（中继暴露端口 → 目标内网 IP:端口） ")
        box.grid(row=3, column=0, sticky="nsew", pady=(6, 0))
        box.columnconfigure(0, weight=1)
        box.rowconfigure(0, weight=1)

        top = ttk.Frame(box)
        top.grid(row=0, column=0, sticky="ew", padx=8, pady=(6, 0))
        ttk.Label(top, text="默认模板（含传文件）：").pack(side="left")
        ttk.Button(top, text="载入 MCU", width=11,
                   command=lambda: self.load_preset("mcu")).pack(side="left")
        ttk.Button(top, text="载入 DCIM", width=11,
                   command=lambda: self.load_preset("dcim")).pack(side="left", padx=4)
        ttk.Button(top, text="模板设置…", width=11,
                   command=self.edit_presets).pack(side="left")
        self.lbl_preset = ttk.Label(top, text="", foreground=GRAY)
        self.lbl_preset.pack(side="left", padx=10)

        self.tbl_remote = MapTable(box, mode="remote",
                                   alloc=self._alloc_remote, check=self._check_remote,
                                   on_change=self._touch_cfg)
        self.tbl_remote.grid(row=1, column=0, sticky="nsew", padx=8, pady=6)

    # ---- 本机面板
    def _build_local_pane(self, p):
        p.columnconfigure(0, weight=1)
        p.rowconfigure(3, weight=1)

        top = ttk.Frame(p)
        top.grid(row=0, column=0, sticky="w")
        self.v_lsocks = tk.BooleanVar(value=True)
        ttk.Checkbutton(top, text="拉取 SOCKS5", variable=self.v_lsocks).pack(side="left")
        ttk.Label(top, text="   本地").pack(side="left")
        self.e_lsocks = ttk.Entry(top, width=7, font=FONT)
        self.e_lsocks.insert(0, "11080")
        self.e_lsocks.pack(side="left")
        ttk.Label(top, text="← 远端").pack(side="left")
        self.e_rsocks = ttk.Entry(top, width=7, font=FONT)
        self.e_rsocks.insert(0, "1080")
        self.e_rsocks.pack(side="left")
        ttk.Label(top, text="    FTP 被动端口").pack(side="left")
        self.e_lpasv = ttk.Entry(top, width=13, font=FONT)
        self.e_lpasv.insert(0, "")
        self.e_lpasv.pack(side="left")
        ttk.Label(top, text="填 起-止，与远端一致即可传 FTP 文件（SFTP 不用填）",
                  foreground=GRAY).pack(side="left", padx=(4, 0))

        bf = ttk.Frame(p)
        bf.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        ttk.Label(bf, text="监听地址").pack(side="left")
        self.v_lbind = tk.StringVar(value="127.0.0.1")
        self.cmb_lbind = ttk.Combobox(bf, textvariable=self.v_lbind, width=26, font=FONT,
                                      values=self._bind_values())
        self.cmb_lbind.pack(side="left", padx=(4, 6))
        self.cmb_lbind.bind("<<ComboboxSelected>>", lambda e: self._refresh_usage())
        self.cmb_lbind.bind("<KeyRelease>", lambda e: self._refresh_usage())
        ttk.Button(bf, text="虚拟网卡…", width=11,
                   command=self.vnic_dialog).pack(side="left")
        self.v_dual = tk.BooleanVar(value=True)
        ttk.Checkbutton(bf, text="同时监听 127.0.0.1",
                        variable=self.v_dual,
                        command=self._refresh_usage).pack(side="left", padx=(8, 0))
        self.lbl_bindhint = tk.Label(bf, text="", font=FONT, bg=BG, fg=GRAY)
        self.lbl_bindhint.pack(side="left", padx=(8, 0))

        mf = ttk.Frame(p)
        mf.grid(row=2, column=0, sticky="w", pady=(6, 0))
        self.v_autopull = tk.BooleanVar(value=True)
        ttk.Checkbutton(mf, text="启动时自动拉取远端清单（端口自动分配）",
                        variable=self.v_autopull).pack(side="left")
        ttk.Label(mf, text="   远端清单端口").pack(side="left")
        self.e_mpull = ttk.Entry(mf, width=7, font=FONT)
        self.e_mpull.insert(0, "19800")
        self.e_mpull.pack(side="left")
        ttk.Button(mf, text="立即拉取", width=9,
                   command=lambda: self.pull_now(False)).pack(side="left", padx=(6, 0))

        box = ttk.LabelFrame(p, text=" 要拉到本机的端口（本地端口 ← 远端暴露端口 · 右侧显示远端内网目标） ")
        box.grid(row=3, column=0, sticky="nsew", pady=(6, 0))
        box.columnconfigure(0, weight=1)
        box.rowconfigure(0, weight=1)
        self.tbl_local = MapTable(box, mode="local",
                                  alloc=self._alloc_local, check=self._check_local,
                                  on_change=self._touch_cfg)
        self.tbl_local.grid(row=0, column=0, sticky="nsew", padx=8, pady=6)

        hint = ttk.Frame(p)
        hint.grid(row=4, column=0, sticky="ew", pady=(5, 0))
        self.lbl_usage = tk.Label(hint, justify="left", anchor="w", font=FONT, bg=BG,
                                  fg="#3A3F44", text="")
        self.lbl_usage.pack(side="left")
        self._refresh_usage()

    def _elevate(self):
        """提权重启自己（建虚拟网卡要管理员）。"""
        ok, err = elevate_self()
        if ok:
            self._on_close()
        else:
            messagebox.showwarning(
                "提权失败",
                (err or "") + "\n\n也可以右键 NexusLink.exe → 以管理员身份运行。")

    def _connect_after_vnic(self):
        """虚拟网卡配好后直接连上，不用再点一次启动。"""
        if self.client.running():
            self._append(self.txt_client,
                         "[*] 隧道已在运行；新地址会在下次启动时生效（可先点【停止】再启动）")
            return
        if not self.e_server.get().strip() or self.e_server.get().strip().startswith("1.2.3.4"):
            self._append(self.txt_client, "[!] 还没填中转服务器地址，先填好再启动")
            return
        self._append(self.txt_client, "[*] 虚拟网卡就绪 → 自动启动连接")
        self.start_client()

    def _bind_values(self):
        vip = ""
        if hasattr(self, "v_vip"):
            vip = self.v_vip.get().strip()
        vals = [BIND_AUTO]
        if valid_ip(vip):
            vals.append("%s %s" % (VNIC_HINT, vip))
        for ip in local_ips():
            if ip not in vals:
                vals.append(ip)
        return vals

    def _center_win(self, win, delay=80):
        """把弹窗居中到主窗口（主窗口还没出来就居中到屏幕），并提到最前。

        延后一拍再做：窗口刚创建时 winfo_width 还是 1，算出来的位置是错的。
        """
        def place():
            try:
                win.update_idletasks()
                w, h = win.winfo_width(), win.winfo_height()
                if w <= 50 or h <= 50:
                    w, h = win.winfo_reqwidth(), win.winfo_reqheight()
                sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
                px, py = self.winfo_rootx(), self.winfo_rooty()
                pw, ph = self.winfo_width(), self.winfo_height()
                if pw <= 1 or ph <= 1:
                    px, py, pw, ph = 0, 0, sw, sh
                x = px + (pw - w) // 2
                y = py + (ph - h) // 3
                x = max(0, min(x, sw - w))
                y = max(0, min(y, sh - h))
                win.geometry("%dx%d+%d+%d" % (w, h, x, y))
                win.lift()
                try:
                    win.focus_force()
                except Exception:
                    pass
            except Exception:
                pass

        try:
            win.after(delay, place)
        except Exception:
            place()

    def vnic_dialog(self):
        """虚拟网卡窗口：在本机新建一张独立网卡，给它配一个内网同网段地址。"""
        win = tk.Toplevel(self)
        win.title("虚拟网卡（独立一张，不动原网卡）")
        win.configure(bg=BG)
        win.transient(self)
        win.resizable(True, True)
        win.minsize(560, 420)
        win.grab_set()

        cur = ""
        raw = self.v_lbind.get().strip()
        if raw.startswith(VNIC_HINT):
            m = re.search(r"(\d+\.\d+\.\d+\.\d+)", raw)
            if m:
                cur = m.group(1)
        if not cur:
            cur = pick_virt_ip(getattr(self, "remote_subnet", ""))

        ttk.Label(win, text="在本机新建一张独立网卡，配一个和“远端内网”同网段的地址。",
                  foreground=BLUE).grid(row=0, column=0, columnspan=3, sticky="w",
                                        padx=14, pady=(12, 2))
        ttk.Label(win, text="只新增一张「NexusLink」虚拟网卡，你原来的以太网 / WLAN / VMware\n"
                            "网卡的 IP、网关、DNS 全部不动，也不会往它们身上加地址。\n"
                            "不想要了随时点【移除】，删掉的就是这张网卡。",
                  foreground=GRAY, justify="left").grid(row=1, column=0, columnspan=3,
                                                       sticky="w", padx=14, pady=(0, 8))

        ttk.Label(win, text="虚拟 IP").grid(row=2, column=0, sticky="w", padx=(14, 6))
        v_ip = tk.StringVar(value=cur)
        ttk.Entry(win, textvariable=v_ip, width=20, font=FONT).grid(row=2, column=1, sticky="w")
        ttk.Label(win, text="/24").grid(row=2, column=2, sticky="w", padx=(6, 14))

        net = subnet_of(getattr(self, "remote_subnet", "")) or subnet_of(primary_ip())
        ttk.Label(win, text="默认取远端内网网段 %s.*，可手动改成任意合法 IP。" % (net or "192.168.66"),
                  foreground=GRAY).grid(row=3, column=0, columnspan=3, sticky="w",
                                        padx=14, pady=(4, 0))

        lbl = tk.Label(win, justify="left", anchor="w", font=FONT, bg=BG, fg=GRAY, text="")
        lbl.grid(row=4, column=0, columnspan=3, sticky="w", padx=14, pady=(8, 0))

        lbl_adv = tk.Label(win, justify="left", anchor="w", font=FONT, bg=BG, fg=GRAY, text="")
        lbl_adv.grid(row=5, column=0, columnspan=3, sticky="w", padx=14, pady=(4, 0))

        def show_state(s=None):
            if s is None:
                s = vnic_state()
            if s["exists"] and s["enabled"] and s["ip"]:
                txt = "状态：独立虚拟网卡「%s」已就绪 = %s" % (s["alias"], s["ip"])
                col = GREEN
            elif s["exists"] and s["enabled"]:
                txt = "状态：独立虚拟网卡「%s」已存在，但还没配 IP" % s["alias"]
                col = ORANGE
            elif s["exists"]:
                txt = "状态：虚拟网卡设备已创建但处于停用状态，点创建会自动启用"
                col = ORANGE
            else:
                txt = "状态：还没有虚拟网卡（点【创建并连接】会自动新建一张）"
                col = GRAY
            if not s["admin"]:
                txt += "\n需要以管理员身份运行本程序才能创建 / 移除。"
                col = RED
            lbl.configure(text=txt, fg=col)
            adv = ""
            if s["stray"]:
                adv = ("提醒：%s 是旧版本加在别的网卡上的地址（不是虚拟网卡），"
                       "不影响使用；想清掉就点【移除】。" % s["stray"])
            else:
                adv = ("本机网卡：%s" % "、".join(
                    "%s(%s)" % (n, ip) for _i, n, ip in s["adapters"][:4]) if s["adapters"] else "")
            lbl_adv.configure(text=adv)

        def do_create():
            ip = v_ip.get().strip()
            if not valid_ip(ip):
                messagebox.showwarning("IP 不对", "请填合法 IPv4，例如 192.168.66.139", parent=win)
                return
            lbl.configure(text="正在创建虚拟网卡，首次会装驱动，请稍等 5~20 秒…", fg=BLUE)
            win.update_idletasks()
            ok, msg, mode = vnic_ensure(ip)
            self._append(self.txt_client, ("[√] " if ok else "[!] ") + msg.replace("\n", " / "))
            if ok:
                self.vnic_mode = mode
                self.v_vip.set(ip)
                self.cmb_lbind.configure(values=self._bind_values())
                self.v_lbind.set("%s %s" % (VNIC_HINT, ip))
                self._refresh_usage()
                show_state()
                messagebox.showinfo("虚拟网卡",
                                    msg + "\n\n已自动选为监听地址，接着自动连服务器。",
                                    parent=win)
                self._touch_cfg()
                self.after(500, self._connect_after_vnic)
            else:
                show_state()
                messagebox.showwarning("创建失败", msg, parent=win)

        def do_remove():
            if not messagebox.askyesno("确认",
                                       "会卸载「NexusLink」这张虚拟网卡。\n"
                                       "你原来的网卡完全不受影响。继续？", parent=win):
                return
            ok, msg = vnic_remove(v_ip.get().strip())
            self._append(self.txt_client, ("[√] " if ok else "[!] ") + "移除虚拟网卡：" + msg)
            if ok:
                self.v_vip.set("")
                self.cmb_lbind.configure(values=self._bind_values())
                if self.v_lbind.get().strip().startswith(VNIC_HINT):
                    self.v_lbind.set("127.0.0.1")
                self._refresh_usage()
            show_state()

        bf = ttk.Frame(win)
        bf.grid(row=6, column=0, columnspan=3, sticky="e", padx=14, pady=12)
        ttk.Button(bf, text="创建并连接", width=13, command=do_create).pack(side="right")
        ttk.Button(bf, text="检查", width=8, command=show_state).pack(side="right", padx=6)
        ttk.Button(bf, text="移除", width=8, command=do_remove).pack(side="right")
        ttk.Button(bf, text="关闭", width=8, command=win.destroy).pack(side="right", padx=6)
        if not is_admin():
            ttk.Button(bf, text="以管理员身份重启", width=16,
                       command=self._elevate).pack(side="left")
        win.protocol("WM_DELETE_WINDOW", win.destroy)
        # 内容区也能拖着走（标题栏之外多一个拖拽点）
        def _drag_start(e):
            win._drag = (e.x_root - win.winfo_x(), e.y_root - win.winfo_y())
        def _drag_move(e):
            d = getattr(win, "_drag", None)
            if d:
                win.geometry("+%d+%d" % (e.x_root - d[0], e.y_root - d[1]))
        for w in (win, lbl, lbl_adv):
            w.bind("<Button-1>", _drag_start, add="+")
            w.bind("<B1-Motion>", _drag_move, add="+")
        lbl.configure(text="正在检查本机网卡…", fg=GRAY)

        def first_check():
            # 查网卡要起 PowerShell，放后台线程，别让弹窗白屏
            def work():
                try:
                    s = vnic_state()
                except Exception:
                    s = None

                def back():
                    if s:
                        if not v_ip.get().strip() and (s.get("ip") or ""):
                            v_ip.set(s["ip"])
                        show_state(s)
                    else:
                        lbl.configure(text="检查网卡失败，点【检查】重试", fg=RED)

                try:
                    win.after(0, back)
                except Exception:
                    pass

            threading.Thread(target=work, daemon=True).start()

        win.after(120, first_check)
        self._center_win(win)

    # ---- 端口策略
    def _server_host(self):
        return split_host_port(self.e_server.get().strip())[0]

    def _alloc_remote(self):
        host = self._server_host()
        used = self.tbl_remote.used_ports() if hasattr(self, "tbl_remote") else set()
        if hasattr(self, "e_socksport") and self.v_socks.get():
            used.add(self.e_socksport.get().strip())
        if self.v_manifest.get():
            used.add(self.e_manifest_port.get().strip())
        for p_ in pasv_ports(self.e_rpasv.get()):
            used.add(str(p_))
        return next_free_remote(host, used, 20001, probe=bool(host))

    def _check_remote(self, port, idx=None):
        port = str(port)
        if idx is not None:
            for j, r in enumerate(self.tbl_remote.data):
                if j != idx and str(r[1]) == port:
                    return False, "端口 %s 在表里重复" % port
        host = self._server_host()
        if not host:
            return True, ""
        if tcp_open(host, int(port), 0.5):
            return False, "中继 %s:%s 已经有别的会话在监听" % (host, port)
        return True, ""

    def resolve_bind(self):
        raw = self.v_lbind.get().strip()
        if raw.startswith("自动"):
            return "0.0.0.0"
        return norm_bind(raw)

    def _probe_bind(self, bind):
        """探测端口是否空闲用的地址：监听地址还没落到本机（虚拟网卡未建）时用 127.0.0.1 代理探测。"""
        bind = bind or "127.0.0.1"
        if bind == "0.0.0.0":
            return bind
        return bind if bind in local_ips() else "127.0.0.1"

    def _alloc_local(self):
        bind = self.resolve_bind()
        used = self.tbl_local.used_ports() if hasattr(self, "tbl_local") else set()
        used |= self._active_local_ports
        if self.v_lsocks.get():
            used.add(self.e_lsocks.get().strip())
        for p_ in pasv_ports(self.e_lpasv.get()):
            used.add(str(p_))
        return next_free_local(self._probe_bind(bind), used, 20001)

    def _check_local(self, port, idx=None):
        port = str(port)
        bind = self.resolve_bind()
        if idx is not None:
            for j, r in enumerate(self.tbl_local.data):
                if j != idx and str(r[1]) == port:
                    return False, "端口 %s 在表里重复" % port
        if port in self._active_local_ports:
            return True, ""
        if port_free_local(self._probe_bind(bind), int(port)):
            return True, ""
        return False, "%s:%s 已被其它程序占用" % (self._probe_bind(bind), port)

    # ---- 模板
    def load_preset(self, key):
        p = self.presets.get(key) or DEFAULT_PRESETS[key]
        host = (p.get("host") or "").strip()
        if not valid_ip(host):
            messagebox.showwarning("模板", "模板里的 IP 不合法：%s" % host)
            return
        ports = [x.strip() for x in re.split(r"[,，\s]+", p.get("ports") or PRESET_PORTS) if x.strip()]
        used = self.tbl_remote.used_ports()
        targets = set(r[2] for r in self.tbl_remote.data)
        rows = []
        for pt in ports:
            if not pt.isdigit():
                continue
            target = "%s:%s" % (host, pt)
            if target in targets:
                continue
            exposed = next_free_remote(self._server_host(), used, 20001,
                                       probe=bool(self._server_host()))
            used.add(exposed)
            proto = PROTO_BY_PORT.get(int(pt), pt)
            label = PRESET_LABEL.get(int(pt), proto)
            rows.append(("%s-%s" % (p.get("name", key.upper()), label), exposed, target,
                         p.get("user", ""), p.get("pass", ""), proto))
        if not rows:
            messagebox.showinfo("模板", "这些设备已经在表里了（同一 IP:端口），没有新增。\n"
                                        "如果 DCIM 是另一台设备，请在【模板设置】里改成它的 IP。")
            return
        added, _ = self.tbl_remote.add_rows(rows)
        msg = "已载入 %s 默认：%s → %s，账号 %s / 密码 %s；su %s / %s" % (
            p.get("name", key.upper()), host, "/".join(ports), p.get("user", ""),
            p.get("pass", ""), p.get("su_user", ""), p.get("su_pass", ""))
        # 模板带 21 时，顺手把 FTP 被动端口填好（用户自己填过就不动），
        # 否则 FTP 只能登录、列目录/传文件会卡在 421。
        filled_pasv = ""
        if 21 in [int(x) for x in ports if x.isdigit()] and not self.e_rpasv.get().strip():
            filled_pasv = (p.get("ftp_pasv") or PRESET_PASV).strip()
            if filled_pasv:
                self.e_rpasv.insert(0, filled_pasv)
        self.lbl_preset.configure(text="已载入 %s（+%d 条）" % (p.get("name", key.upper()), added),
                                 foreground=GREEN)
        self._append(self.txt_client, "[*] " + msg)
        for r in rows:
            if r[5] == "ftp":
                self._append(self.txt_client,
                             "[*] 传文件：FTP 走 %s → %s；控制侧把【FTP 被动端口】填 %s（拉清单会自动带入）"
                             % (r[1], r[2], filled_pasv or self.e_rpasv.get().strip() or PRESET_PASV))
            elif r[5] == "ssh":
                self._append(self.txt_client,
                             "[*] 传文件：SFTP/SSH 走 %s → %s，sftp -P %s root@127.0.0.1，不用填被动端口"
                             % (r[1], r[2], r[1]))
        if filled_pasv:
            self._append(self.txt_client,
                         "[*] 已填 FTP 被动端口 %s；设备 vsftpd 里 pasv_min_port/pasv_max_port 要改成同一段"
                         % filled_pasv)
        self._refresh_quick()

    def edit_presets(self):
        win = tk.Toplevel(self)
        win.title("设备默认模板")
        win.configure(bg=BG)
        win.resizable(False, False)
        win.transient(self)
        win.grab_set()

        fields = (("name", "名称"), ("host", "IP"), ("ports", "端口（逗号分隔）"),
                  ("ftp_pasv", "FTP 被动端口"), ("user", "账号"), ("pass", "密码"),
                  ("su_user", "su 用户"), ("su_pass", "su 密码"))
        boxes = {}
        for col, key in enumerate(("mcu", "dcim")):
            lf = ttk.LabelFrame(win, text=" %s " % key.upper())
            lf.grid(row=0, column=col, sticky="nsew", padx=(14 if col == 0 else 6, 14 if col else 6),
                    pady=12)
            ents = {}
            for i, (k, label) in enumerate(fields):
                ttk.Label(lf, text=label).grid(row=i, column=0, sticky="w", padx=(10, 6), pady=4)
                e = ttk.Entry(lf, width=22, font=FONT, show="*" if "pass" in k else "")
                e.insert(0, self.presets[key].get(k, ""))
                e.grid(row=i, column=1, sticky="ew", padx=(0, 10), pady=4)
                ents[k] = e
            boxes[key] = ents
        ttk.Label(win, text="端口里写 21 就会自动发布 FTP 数据连接；"
                            "FTP 被动端口填 起-止，与设备 vsftpd 的 pasv_min_port/max_port 一致。",
                  foreground=GRAY).grid(row=1, column=0, columnspan=2, sticky="w",
                                        padx=14, pady=(0, 4))

        def ok():
            for key, ents in boxes.items():
                for k, _ in fields:
                    self.presets[key][k] = ents[k].get().strip()
            self.save_cfg()
            win.destroy()
            self._append(self.txt_client, "[*] 模板已保存")

        bf = ttk.Frame(win)
        bf.grid(row=2, column=0, columnspan=2, sticky="e", padx=14, pady=(0, 12))
        ttk.Button(bf, text="保存", command=ok, width=9).pack(side="right")
        ttk.Button(bf, text="取消", command=win.destroy, width=9).pack(side="right", padx=6)

    # ---- 监听地址
    def _refresh_usage(self):
        if not hasattr(self, "lbl_usage"):
            return
        raw = self.v_lbind.get().strip()
        b = self.resolve_bind()
        want_port = (self.tbl_local.data[0][1] if getattr(self, "tbl_local", None) and self.tbl_local.data else "2223")
        ls = self.e_lsocks.get().strip() or "11080"
        is_vnic = raw.startswith(VNIC_HINT)
        if raw.startswith("自动"):
            hint = "全部网卡 · 同网段 %s 可连" % primary_ip()
            col = ORANGE
        elif is_vnic:
            if b in local_ips():
                hint = "✔ 虚拟网卡 %s（远端内网同网段）" % b
                col = GREEN
            else:
                hint = "⚠ 虚拟网卡 %s 还没建，点【虚拟网卡…】" % b
                col = RED
        elif b == "127.0.0.1":
            hint = "仅本机可连"
            col = GRAY
        elif b == "0.0.0.0":
            hint = "局域网内其它电脑也能连"
            col = ORANGE
        else:
            if b in local_ips():
                hint = "✔ 本机网卡地址"
                col = GREEN
            else:
                hint = "⚠ 不在本机网卡上，点【虚拟网卡…】"
                col = RED
        self.lbl_bindhint.configure(text=hint, fg=col)

        host = b if b != "0.0.0.0" else primary_ip()
        dual = bool(getattr(self, "v_dual", None) and self.v_dual.get()
                    and b not in ("127.0.0.1", "0.0.0.0"))
        local_host = host
        if b == "127.0.0.1" or dual:
            local_host = "127.0.0.1"
        self.lbl_usage.configure(
            text=("本机：telnet %s %s ｜ ssh user@%s -p %s ｜ sftp -P %s user@%s\n"
                  "局域网/内网其它主机：SOCKS5 %s:%s（主机填远端内网真实 IP）%s")
                 % (local_host, want_port, local_host, want_port, want_port, local_host,
                    host, ls,
                    ("　｜　也监听 %s" % host) if (dual and b != "127.0.0.1") else ""))

    # ---------------- 页③ 连通检查
    def _build_check(self):
        f = self.tab_check
        f.columnconfigure(3, weight=1)

        ttk.Label(f, text="中转服务器 IP").grid(row=0, column=0, sticky="w", padx=(14, 6), pady=(14, 4))
        self.e_chkserver = ttk.Entry(f, width=22, font=FONT)
        self.e_chkserver.grid(row=0, column=1, sticky="w", pady=(14, 4))

        ttk.Label(f, text="端口（逗号分隔）").grid(row=0, column=2, sticky="w", padx=(14, 6), pady=(14, 4))
        self.e_chkports = ttk.Entry(f, font=FONT)
        self.e_chkports.insert(0, "8080")
        self.e_chkports.grid(row=0, column=3, sticky="ew", padx=(0, 14), pady=(14, 4))

        bar = ttk.Frame(f)
        bar.grid(row=1, column=0, columnspan=4, sticky="w", padx=14, pady=(4, 8))
        self.btn_check = ttk.Button(bar, text="开始检查", command=self.run_check, width=14)
        self.btn_check.pack(side="left")
        self.lbl_chkhint = ttk.Label(bar, text="   逐个测试能否连上，等价于 telnet 过去",
                                     foreground=GRAY)
        self.lbl_chkhint.pack(side="left")

        f.rowconfigure(2, weight=1)
        cols = ("port", "state", "ms", "note")
        self.tree = ttk.Treeview(f, columns=cols, show="headings", height=12)
        for c, t, w in (("port", "端口", 100), ("state", "状态", 110),
                        ("ms", "耗时", 90), ("note", "说明", 520)):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor="w")
        self.tree.tag_configure("ok", foreground=GREEN)
        self.tree.tag_configure("bad", foreground=RED)
        self.tree.grid(row=2, column=0, columnspan=4, sticky="nsew", padx=14, pady=(0, 14))

    # ---------------- 页④ 连接速查
    def _build_quick(self):
        f = self.tab_quick
        f.columnconfigure(0, weight=1)
        f.rowconfigure(1, weight=1)

        bar = ttk.Frame(f)
        bar.grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 6))
        ttk.Button(bar, text="刷新", width=8, command=self._refresh_quick).pack(side="left")
        ttk.Button(bar, text="复制选中命令", width=14,
                   command=self.copy_quick).pack(side="left", padx=6)
        ttk.Button(bar, text="上传文件", width=10,
                   command=self.upload_dialog).pack(side="left")
        ttk.Button(bar, text="打开SFTP", width=10,
                   command=self.open_sftp).pack(side="left", padx=6)
        ttk.Label(bar, text="   双击一行也能复制命令", foreground=GRAY).pack(side="left")

        cols = ("name", "lport", "target", "proto", "cmd")
        self.tree_q = ttk.Treeview(f, columns=cols, show="headings", height=10)
        for c, t, w in (("name", "名称", 170), ("lport", "本地端口", 90),
                        ("target", "目标", 200), ("proto", "协议", 80),
                        ("cmd", "登录命令", 420)):
            self.tree_q.heading(c, text=t)
            self.tree_q.column(c, width=w, anchor="w")
        self.tree_q.grid(row=1, column=0, sticky="nsew", padx=14)
        self.tree_q.bind("<Double-1>", lambda e: self.copy_quick())

        self.lbl_file = tk.Label(f, justify="left", anchor="w", font=FONT, bg=BG, fg="#3A3F44",
                                 text="")
        self.lbl_file.grid(row=2, column=0, sticky="ew", padx=14, pady=(8, 14))

    def _quick_rows(self):
        remotes = {}
        for name, port, target, user, pwd, note in self.tbl_remote.data:
            remotes[str(port)] = (name, target, user, pwd, note)
        rows = []
        for name, lport, rport, ltarget, user, pwd in self.tbl_local.data:
            r = remotes.get(str(rport))
            if not user and ltarget and not is_target(ltarget):
                user, ltarget = ltarget, ""      # 旧配置遗留：第 4 位其实是账号
            target = ltarget if is_target(ltarget) else (r[1] if r else "远端:%s" % rport)
            if not user and r:
                user = r[2]
            if not pwd and r:
                pwd = r[3]
            proto = ((r[4] if r else "") or "").lower()
            if not proto:
                try:
                    proto = PROTO_BY_PORT.get(int(target.rsplit(":", 1)[1]), "")
                except Exception:
                    proto = ""
            rows.append((name, lport, target, proto, user, pwd,
                         self._cmd_for(proto, lport, target, user)))
        return rows

    @staticmethod
    def _cmd_for(proto, lport, target, user):
        proto = (proto or "").lower()
        tport = ""
        try:
            tport = target.rsplit(":", 1)[1]
        except Exception:
            pass
        u = user or "user"
        if proto == "telnet" or tport == "23":
            return "telnet 127.0.0.1 %s" % lport
        if proto in ("ssh", "sftp") or tport == "22":
            return "ssh %s@127.0.0.1 -p %s" % (u, lport)
        if proto == "ftp" or tport == "21":
            return "ftp 127.0.0.1 %s" % lport
        if tport in ("80", "8080") or proto == "http":
            return "http://127.0.0.1:%s" % lport
        if tport == "443" or proto == "https":
            return "https://127.0.0.1:%s" % lport
        return "127.0.0.1:%s" % lport

    def _refresh_quick(self):
        if not hasattr(self, "tree_q"):
            return
        self.tree_q.delete(*self.tree_q.get_children())
        rows = self._quick_rows()
        for i, (name, lport, target, proto, user, pwd, cmd) in enumerate(rows):
            self.tree_q.insert("", "end", iid=str(i),
                               values=(name, lport, target, proto or "-", cmd))
        sftp_line = ""
        for name, lport, target, proto, user, pwd, cmd in rows:
            if proto in ("ssh", "sftp") or target.endswith(":22"):
                sftp_line = ("传文件：选中这一行 → 点【上传文件】，账号密码现填、软件不保存；\n"
                             "             也可以直接拖到文件管理器：sftp://127.0.0.1:%s" % lport)
                break
        ftp_line = ""
        for name, lport, target, proto, user, pwd, cmd in rows:
            if proto == "ftp" or target.endswith(":21"):
                pv = self.e_lpasv.get().strip()
                if parse_pasv(pv):
                    ftp_line = ("传文件（FTP 被动 %s 已映射）：选中这一行 → 点【上传文件】；"
                                "外部 FTP 客户端地址 127.0.0.1:%s，账号密码照填，"
                                "必须关掉「使用 PASV 返回的 IP」" % (pv, lport))
                else:
                    ftp_line = ("传文件（FTP）：21 只能登录，列目录/上传还要 PASV 数据端口 —— "
                                "到②页把「FTP 被动端口」填成设备的 PASV 范围；"
                                "或者直接走 SFTP 22")
                break
        self.lbl_file.configure(text="\n".join([x for x in (sftp_line, ftp_line) if x])
                                or "表里还没有 SSH / FTP 端口；连上后这里会自动给出传文件入口。")

    def copy_quick(self):
        sel = self.tree_q.selection()
        if not sel:
            messagebox.showinfo("提示", "先选一行")
            return
        vals = self.tree_q.item(sel[0], "values")
        cmd = vals[4] if len(vals) > 4 else ""
        try:
            self.clipboard_clear()
            self.clipboard_append(cmd)
            self._append(self.txt_client, "[√] 已复制：%s" % cmd)
        except Exception as e:
            self._append(self.txt_client, "[!] 复制失败：%s" % e)

    def open_sftp(self):
        sel = self.tree_q.selection()
        rows = self._quick_rows()
        if not rows:
            messagebox.showinfo("提示", "先拉取/启动，表里有 SSH 端口才能开 SFTP")
            return
        pick = rows[0]
        if sel:
            try:
                pick = rows[int(sel[0])]
            except Exception:
                pass
        name, lport, target, proto, user, pwd, cmd = pick
        if not (proto in ("ssh", "sftp") or target.endswith(":22")):
            for r in rows:
                if r[3] in ("ssh", "sftp") or r[2].endswith(":22"):
                    name, lport, target, proto, user, pwd, cmd = r
                    break
        subprocess.Popen(["explorer.exe", "sftp://127.0.0.1:%s" % lport],
                         creationflags=CREATE_NO_WINDOW)

    # ---------------- 内置上传（账号密码只在这一次用，不落盘）
    def _pick_quick_row(self, need=("ssh", "sftp", "ftp")):
        rows = self._quick_rows()
        if not rows:
            messagebox.showinfo("提示", "表是空的，先拉取清单或启动隧道")
            return None
        sel = self.tree_q.selection()
        if sel:
            try:
                return rows[int(sel[0])]
            except Exception:
                pass
        for r in rows:
            if r[3] in need or r[2].endswith(":22") or r[2].endswith(":21"):
                return r
        return rows[0]

    def upload_dialog(self):
        pick = self._pick_quick_row()
        if not pick:
            return
        name, lport, target, proto, _user, _pwd, _cmd = pick
        is_ftp = (proto == "ftp") or target.endswith(":21")

        win = tk.Toplevel(self)
        win.title("上传文件 → %s（127.0.0.1:%s）" % (name, lport))
        win.configure(bg=BG)
        win.transient(self)
        win.resizable(False, False)

        desc = ("走的是已经建好的隧道，文件直接落到远端设备上。\n"
                "这里的账号密码只用于本次上传，不会写进配置。")
        if is_ftp:
            pv = self.e_lpasv.get().strip()
            if parse_pasv(pv):
                desc += "\nFTP 被动端口 %s 已映射（远端设备的 PASV 范围要一样）。" % pv
            else:
                desc += ("\n注意：FTP 被动端口没填，能登录但列目录/上传会卡住（421 Timeout）；"
                         "回②页把「FTP 被动端口」填成设备的 PASV 范围，或改用 SFTP 22。")
        ttk.Label(win, text=desc, foreground=GRAY, justify="left").grid(
            row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(12, 6))
        ttk.Label(win, text="目标").grid(row=1, column=0, sticky="w", padx=(14, 8))
        ttk.Label(win, text="%s   （%s 127.0.0.1:%s）"
                  % (name, "FTP" if is_ftp else "SFTP", lport)).grid(row=1, column=1, sticky="w")

        ttk.Label(win, text="用户").grid(row=2, column=0, sticky="w", padx=(14, 8), pady=4)
        e_user = ttk.Entry(win, width=30, font=FONT)
        e_user.insert(0, "root")
        e_user.grid(row=2, column=1, sticky="w", pady=4)

        ttk.Label(win, text="密码").grid(row=3, column=0, sticky="w", padx=(14, 8), pady=4)
        e_pwd = ttk.Entry(win, width=30, font=FONT, show="*")
        e_pwd.grid(row=3, column=1, sticky="w", pady=4)

        ttk.Label(win, text="远端目录").grid(row=4, column=0, sticky="w", padx=(14, 8), pady=4)
        e_dir = ttk.Entry(win, width=30, font=FONT)
        e_dir.insert(0, "/tmp" if not is_ftp else "/")
        e_dir.grid(row=4, column=1, sticky="w", pady=4)

        ttk.Label(win, text="本地文件").grid(row=5, column=0, sticky="w", padx=(14, 8), pady=4)
        v_files = tk.StringVar(value="")
        ttk.Entry(win, textvariable=v_files, width=44, font=FONT, state="readonly").grid(
            row=5, column=1, sticky="w", pady=4)

        picked = []

        def choose():
            paths = filedialog.askopenfilenames(title="选择要上传的文件", parent=win)
            if paths:
                picked[:] = list(paths)
                v_files.set("%d 个文件：%s" % (len(picked), os.path.basename(picked[0]))
                            + (" 等" if len(picked) > 1 else ""))

        ttk.Button(win, text="选择文件…", width=11, command=choose).grid(
            row=5, column=2, sticky="w", padx=(6, 14))

        prog = ttk.Progressbar(win, length=420, mode="determinate")
        prog.grid(row=6, column=0, columnspan=3, sticky="w", padx=14, pady=(8, 0))
        lbl = tk.Label(win, text="", font=FONT, bg=BG, fg=GRAY)
        lbl.grid(row=7, column=0, columnspan=3, sticky="w", padx=14, pady=(4, 0))

        def do_upload():
            if not picked:
                messagebox.showinfo("提示", "先选要上传的文件", parent=win)
                return
            user = e_user.get().strip()
            pwd = e_pwd.get()
            rdir = e_dir.get().strip() or ("/" if is_ftp else "/tmp")
            if not user:
                messagebox.showinfo("提示", "填设备账号", parent=win)
                return
            prog.configure(value=0, maximum=len(picked))
            lbl.configure(text="连接中…", fg=BLUE)

            def work():
                total = 0
                for i, path in enumerate(picked, 1):
                    base = os.path.basename(path)
                    rpath = rdir.rstrip("/") + "/" + base
                    self.logq.put(("client", "[*] 上传 %s → %s" % (base, rpath)))
                    try:
                        if is_ftp:
                            import ftplib
                            ftp = ftplib.FTP()
                            ftp.connect("127.0.0.1", int(lport), timeout=15)
                            ftp.login(user, pwd)
                            ftp.set_pasv(True)     # 必须被动模式，主动模式过不了隧道
                            with open(path, "rb") as fh:
                                ftp.storbinary("STOR " + rpath, fh)
                            try:
                                ftp.quit()
                            except Exception:
                                pass
                        else:
                            import paramiko
                            cli = paramiko.SSHClient()
                            cli.set_missing_host_key_policy(paramiko.AutoAddPolicy())
                            cli.connect("127.0.0.1", port=int(lport), username=user, password=pwd,
                                        timeout=15, allow_agent=False, look_for_keys=False)
                            sftp = cli.open_sftp()
                            sftp.put(path, rpath)
                            sftp.close()
                            cli.close()
                        total += 1
                        self.logq.put(("client", "[√] 已上传 %s（%d KB）"
                                       % (rpath, os.path.getsize(path) // 1024)))
                    except Exception as e:
                        self.logq.put(("client", "[!] %s 上传失败：%s" % (base, e)))
                    self.after(0, lambda i=i: prog.configure(value=i))

            threading.Thread(target=work, daemon=True).start()
            lbl.configure(text="已开始，进度见日志", fg=GREEN)

        bf = ttk.Frame(win)
        bf.grid(row=8, column=0, columnspan=3, sticky="e", padx=14, pady=12)
        ttk.Button(bf, text="开始上传", width=11, command=do_upload).pack(side="right")
        ttk.Button(bf, text="关闭", width=8, command=win.destroy).pack(side="right", padx=6)
        win.wait_window()

    # ---------------- 通用控件
    def _logbox(self, parent, row):
        parent.rowconfigure(row, weight=1)
        wrap = ttk.Frame(parent)
        wrap.grid(row=row, column=0, columnspan=4, sticky="nsew", padx=14, pady=(0, 10))
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        txt = tk.Text(wrap, height=7, font=FONT, bg="#FBFBFC", relief="solid",
                      borderwidth=1, wrap="none")
        txt.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=txt.yview)
        sb.grid(row=0, column=1, sticky="ns")
        txt.configure(yscrollcommand=sb.set, state="disabled")
        return txt

    def _append(self, txt, line):
        txt.configure(state="normal")
        if int(txt.index("end-1c").split(".")[0]) > 800:
            txt.delete("1.0", "200.0")
        txt.insert("end", line + "\n")
        txt.see("end")
        txt.configure(state="disabled")
        if getattr(self, "logfh", None):
            try:
                self.logfh.write("%s %s\n" % (time.strftime("%H:%M:%S"), line))
                self.logfh.flush()
            except Exception:
                pass

    def _drain_log(self):
        try:
            while True:
                which, line = self.logq.get_nowait()
                if which == "client":
                    self._logbuf.append(line)
                    self._append(self.txt_client, line)
                    if "cannot listen on" in line:
                        try:
                            self._on_listen_fail(line)
                        except Exception as e:
                            self._append(self.txt_client, "[!] 端口降级处理异常：%r" % (e,))
        except queue.Empty:
            pass
        try:
            while True:
                results, auto = self.probeq.get_nowait()
                try:
                    self._show_probe(results, auto)
                except Exception as e:
                    self._probing = False
                    self._append(self.txt_client, "[!] 探活结果展示失败：%r" % (e,))
        except queue.Empty:
            pass
        try:
            while True:
                res, why = self.chkq.get_nowait()
                try:
                    self._apply_chk(res, why)
                except Exception as e:
                    self._append(self.txt_client, "[!] 检查结果展示失败：%r" % (e,))
        except queue.Empty:
            pass
        try:
            while True:
                kind, payload = self.authq.get_nowait()
                if kind == "done":
                    ok, msg, stage = payload
                    self._auth_done(ok, msg, stage)
        except queue.Empty:
            pass
        self.after(120, self._drain_log)

    # ---------------- 服务端端口冲突：自动降级
    def _on_listen_fail(self, line):
        """服务端回 "Server cannot listen on R:0.0.0.0:1080:socks"。

        含义：这个反向端口在中继上已经有人占了 —— 九成是上次被强关留下的
        chisel 僵尸进程还连着中继。chisel 的做法是整条会话直接拒掉，
        所以日志里会看到 20001… 一条都没发布。这里按端口种类自动降级，
        让其余映射照常挂上去，并把原因说清楚。
        """
        m = re.search(r"cannot listen on R:(?:[^:]*:)?(\d+)(?::|=>)(\S+)", line)
        if not m:
            return
        port, target = m.group(1), m.group(2)
        key = port + "|" + target
        if key in self._adapt_seen:
            return
        self._adapt_seen.add(key)

        if self.role != "remote":
            self._append(self.txt_client,
                         "[!] 本地端口 %s 起不来（被别的程序占用），换个本地端口再启动。" % port)
            return

        note = ""
        if target == "socks":
            if getattr(self, "_ov_socks_off", False):
                return
            self._ov_socks_off = True
            sp = self.e_socksport.get().strip() or "1080"
            note = ("[!] 中继的 SOCKS5 端口 %s 已被另一个会话占着（多半是上次的 chisel 没退干净）。\n"
                    "    本次已自动跳过 SOCKS5，端口映射照常发布。\n"
                    "    要 SOCKS5 就把【SOCKS 端口】改成 11081 再启动。" % sp)
        elif (self.manifest_srv and target == "127.0.0.1:%s" % self.manifest_srv.port):
            cur = getattr(self, "_ov_manifest_port", "") or self.e_manifest_port.get().strip() or "19800"
            try:
                base = int(cur)
            except Exception:
                base = 19800
            newp = ""
            for cand in range(base + 1, base + 7):
                if str(cand) not in self._adapt_seen_ports():
                    newp = str(cand)
                    break
            if not newp:
                self._ov_skip_ports.add(port)
            self._ov_manifest_port = newp or ""
            if newp:
                note = ("[!] 中继的清单端口 %s 已被占用 → 本次清单自动改到 %s。\n"
                        "    控制侧【远端清单端口】要填 %s。" % (cur, newp, newp))
            else:
                note = "[!] 中继的清单端口 %s 已被占用，且连续几个备用端口都不可用，本次不发布清单。" % cur
        else:
            self._ov_skip_ports.add(port)
            name = ""
            for nm, p, t, _u, _p, _n in self.tbl_remote.items():
                if p == port:
                    name = nm
                    break
            note = ("[!] 中继端口 %s 已被另一个会话占着 → 本次跳过「%s」这条映射（其余照常发布）。\n"
                    "    固定这个端口就换一个号；想立刻全部恢复，在服务器上执行：\n"
                    "    systemctl restart chisel-server" % (port, name or port))

        self._append(self.txt_client, note)
        self._restart_after_adapt()

    def _adapt_seen_ports(self):
        got = set()
        for k in self._adapt_seen:
            got.add(k.split("|")[0])
        if getattr(self, "_ov_manifest_port", ""):
            got.add(self._ov_manifest_port)
        try:
            got.add(self.e_manifest_port.get().strip())
        except Exception:
            pass
        return got

    def _restart_after_adapt(self):
        """降级后重连：先让旧进程退干净（服务端会话要时间释放），再重新拼参数启动。"""
        if getattr(self, "_adapting", False):
            return
        self._adapting = True

        def rel():
            try:
                self.client.stop()
                self._cancel_probe_job()
                self._do_start()
            except Exception as e:
                self._append(self.txt_client, "[!] 自动重连失败：%r" % (e,))
            finally:
                self.after(1500, lambda: setattr(self, "_adapting", False))

        self.after(1200, rel)

    # ---------------- 角色切换（配置跟着换）
    def set_role(self, role):
        if role not in ("remote", "local"):
            role = "remote"
        self.role = role
        self.v_role.set(role)
        try:
            self.lbl_srv.configure(text="中转服务器（%s）" %
                                   ("内网侧" if role == "remote" else "控制侧"))
        except Exception:
            pass
        if role == "remote":
            self.frm_local.grid_remove()
            self.frm_remote.grid(row=0, column=0, sticky="nsew")
            self.btn_start.configure(text="启动（远端电脑）")
            self.lbl_flow.configure(text="链路：服务器 ← 本机(远端) ← 内网设备")
        else:
            self.frm_remote.grid_remove()
            self.frm_local.grid(row=0, column=0, sticky="nsew")
            self.btn_start.configure(text="启动（本机控制侧）")
            self.lbl_flow.configure(text="链路：本机 → 服务器 → 远端电脑 → 内网设备")
        try:
            if role == "remote":
                self.lbl_chkhint.configure(
                    text="   远端身份：填要验的反向端口号，走中继回拉实测（直连公网端口会被云防火墙挡）")
                self.e_chkserver.configure(state="disabled")
            else:
                self.lbl_chkhint.configure(text="   逐个测试能否连上，等价于 telnet 过去")
                self.e_chkserver.configure(state="normal")
        except Exception:
            pass
        self._refresh_usage()

    def on_role_change(self):
        want = self.v_role.get()
        if want == self.role:
            return
        if self.client.running():
            messagebox.showwarning("先停止", "隧道正在运行，请先点【停止】再切换身份。")
            self.v_role.set(self.role)
            return
        # 存下当前身份的配置，再载入目标身份的配置
        self.cfg[self.role] = self._collect_section(self.role)
        self.set_role(want)
        self._apply_section(want, self.cfg.get(want, {}))
        other = "内网侧" if want == "remote" else "控制侧"
        self._append(self.txt_client, "[*] 已切换身份：%s（已载入该身份的中转服务器/用户名/密码与表）" %
                     ("远端电脑（内网侧）" if want == "remote" else "本机（控制侧）"))
        self._append(self.txt_client, "[*] 当前中转服务器（%s）：%s ｜ 用户 %s" %
                     (other, self.e_server.get().strip(), self.e_user.get().strip()))
        self.save_cfg()

    # ---------------- 参数拼装
    def build_client_args(self):
        srv = self.e_server.get().strip()
        if not srv or srv.startswith("1.2.3.4"):
            return None, None, "请先把中转服务器改成你自己的公网 IP:端口"
        base = ["client"]
        auth = self.auth_string()
        if auth:
            base += ["--auth", auth]
        base += ["--keepalive", "10s", norm_server(srv)]

        maps = []
        if self.role == "remote":
            if self.v_socks.get() and not getattr(self, "_ov_socks_off", False):
                sp = self.e_socksport.get().strip() or "1080"
                maps.append("R:0.0.0.0:%s:socks" % sp)
            if self.v_manifest.get() and self.manifest_srv and self.manifest_srv.port:
                mp = (getattr(self, "_ov_manifest_port", "")
                      or self.e_manifest_port.get().strip() or "19800")
                maps.append("R:0.0.0.0:%s:127.0.0.1:%s" % (mp, self.manifest_srv.port))
            skip = getattr(self, "_ov_skip_ports", set())
            for _, port, target, _u, _p, _n in self.tbl_remote.items():
                if port in skip:
                    continue
                if ":" not in target:
                    return None, None, "目标要写成 内网IP:端口，例如 192.168.66.182:23"
                if not port.isdigit():
                    return None, None, "暴露端口必须是数字：%s" % port
                maps.append("R:0.0.0.0:%s:%s" % (port, target))
            # FTP 被动模式：21 只是控制连接，列目录/传文件走 PASV 高位端口，
            # 不一起发布就会出现「能登录、卡住、421 Timeout」。
            pr = parse_pasv(self.e_rpasv.get())
            if pr:
                ftp_hosts = []
                for _n, _p2, tgt, _u, _p3, proto in self.tbl_remote.items():
                    if row_is_ftp(tgt, proto) and ":" in tgt:
                        h = tgt.rsplit(":", 1)[0]
                        if h not in ftp_hosts:
                            ftp_hosts.append(h)
                if not ftp_hosts:
                    return None, None, ("填了「FTP 被动端口」，但表里没有目标 :21 的行；"
                                        "要么加一条 FTP 设备，要么把这个框清空")
                for h in ftp_hosts:
                    for pp in range(pr[0], pr[1] + 1):
                        maps.append("R:0.0.0.0:%d:%s:%d" % (pp, h, pp))
            if not maps:
                return None, None, "至少要有一条端口映射，或勾选 SOCKS5 / 发布清单"
        else:
            bind = self.resolve_bind()
            binds = [bind]
            if (getattr(self, "v_dual", None) and self.v_dual.get()
                    and bind not in ("127.0.0.1", "0.0.0.0")):
                binds.append("127.0.0.1")
            if self.v_lsocks.get():
                lp = self.e_lsocks.get().strip() or "11080"
                rp = self.e_rsocks.get().strip() or "1080"
                for bnd in binds:
                    maps.append("%s:%s:127.0.0.1:%s" % (bnd, lp, rp))
            for _, lport, rport, _t, _u, _p in self.tbl_local.items():
                for bnd in binds:
                    maps.append("%s:%s:127.0.0.1:%s" % (bnd, lport, rport))
            # FTP 被动端口：远端发布了哪一段，这里就同号拉回哪一段
            pr = parse_pasv(self.e_lpasv.get())
            if pr:
                for pp in range(pr[0], pr[1] + 1):
                    for bnd in binds:
                        maps.append("%s:%d:127.0.0.1:%d" % (bnd, pp, pp))
            if not maps:
                return None, None, "至少要拉一条端口，或勾选 SOCKS5 代理"

        seen = {}
        for m in maps:
            parts = m.split(":")
            if m.startswith("R:"):
                key, side = ("R", parts[2]), "服务端暴露端口"
            else:
                key, side = ("L", parts[0], parts[1]), "本地端口"
            if key in seen:
                return None, None, "%s %s 被映射了两次，请删掉一条" % (side, key[-1])
            seen[key] = 1
        return base, maps, ""

    def copy_client_cmd(self):
        base, maps, err = self.build_client_args()
        if base is None:
            messagebox.showwarning("配置不完整", err)
            return
        exe = chisel_path() or "chisel.exe"
        cmd = '"%s" %s' % (exe, " ".join(base + maps))
        try:
            self.clipboard_clear()
            self.clipboard_append(cmd)
            self._append(self.txt_client, "[√] 命令已复制（%d 条映射，%d 字符）"
                         % (len(maps), len(cmd)))
        except Exception as e:
            self._append(self.txt_client, "[!] 复制失败：%s" % e)

    # ---------------- 清单
    def _manifest_payload(self):
        items = []
        net = ""
        for name, port, target, user, pwd, note in self.tbl_remote.items():
            proto = note or ""
            if not proto:
                try:
                    proto = PROTO_BY_PORT.get(int(target.rsplit(":", 1)[1]), "")
                except Exception:
                    proto = ""
            if not net:
                host = target.rsplit(":", 1)[0] if ":" in target else target
                if valid_ip(host):
                    net = subnet_of(host)
            items.append({"name": name, "port": port, "target": target,
                          "user": user, "pass": pwd, "proto": proto})
        socks = ""
        if self.v_socks.get():
            socks = self.e_socksport.get().strip()
        return {"app": "NexusLink", "version": 6, "name": socket.gethostname(),
                "ts": int(time.time()), "socks": socks, "subnet": net,
                "pasv": self.e_rpasv.get().strip(), "items": items}

    def pull_now(self, autostart):
        if self._pulling:
            return
        self._pulling = True
        srv = norm_server(self.e_server.get())
        auth = self.auth_string()
        try:
            mport = int(self.e_mpull.get().strip() or 19800)
        except Exception:
            mport = 19800
        self._append(self.txt_client, "[*] 正在从 %s 拉取远端清单（端口 %d）…" % (srv, mport))

        def work():
            try:
                data, err = pull_manifest(srv, auth, mport, lambda s: self.logq.put(("client", s)))
            except Exception as e:
                data, err = None, "拉取过程异常：%r" % e
            if data is None:
                self.logq.put(("client", "[!] 拉取失败：%s" % err))
                self.after(0, lambda: setattr(self, "_pulling", False))
                if autostart:
                    self.logq.put(("client", "[!] 自动拉取未成功，按当前表启动"))
                    self.after(0, self._do_start)
                return
            self.after(0, lambda: self._apply_manifest(data, autostart))

        threading.Thread(target=work, daemon=True).start()

    def _apply_manifest(self, data, autostart):
        items = data.get("items") or []
        self._manifest_ports = set(str(it.get("port")) for it in items if it.get("port"))
        if not items:
            n = self.tbl_local.count()
            self._append(self.txt_client,
                         "[!] 远端清单是空的：远端电脑现在一个端口都没发布（表格空 / 没点启动）")
            if n:
                self._append(self.txt_client,
                             "[!] 本地表这 %d 条是上次留下来的，telnet 会全部报 "
                             "\"connect: connection refused\"。要么到远端把端口加上，"
                             "要么把这些行删掉。" % n)
                self.lbl_state.configure(text="运行中 · 远端没发布端口", foreground=ORANGE)
            self._pulling = False
            if autostart:
                self._do_start()
            return
        self._append(self.txt_client, "[√] 收到 %s 的清单：%d 条端口（%s）" %
                     (data.get("name", "远端"), len(items), time.strftime("%H:%M:%S")))
        if data.get("subnet"):
            self.remote_subnet = "%s.0" % str(data["subnet"]).strip()
            vip = pick_virt_ip(self.remote_subnet)
            self.v_vip.set(vip)
            try:
                self.cmb_lbind.configure(values=self._bind_values())
            except Exception:
                pass
            self._append(self.txt_client,
                         "[*] 远端内网网段 %s.* ｜ 虚拟网卡可建成 %s（点【虚拟网卡…】）"
                         % (data["subnet"], vip))
        if data.get("socks") and self.v_lsocks.get():
            try:
                self.e_rsocks.delete(0, "end")
                self.e_rsocks.insert(0, str(data["socks"]))
            except Exception:
                pass
        # 远端配了 FTP 被动端口，控制侧自动同号拉回来
        if data.get("pasv") and parse_pasv(str(data.get("pasv"))):
            try:
                self.e_lpasv.delete(0, "end")
                self.e_lpasv.insert(0, str(data["pasv"]).strip())
                self._append(self.txt_client,
                             "[*] 远端 FTP 被动端口 %s 已自动带入（FTP 21 可传文件）"
                             % str(data["pasv"]).strip())
            except Exception:
                pass

        bind = self.resolve_bind()
        pb = self._probe_bind(bind)
        used = self.tbl_local.used_ports() | self._active_local_ports
        if self.v_lsocks.get():
            used.add(self.e_lsocks.get().strip())
        byremote = {str(r[2]): i for i, r in enumerate(self.tbl_local.data)}
        added = updated = 0
        for it in items:
            rport = str(it.get("port", ""))
            if not rport:
                continue
            if rport in byremote:
                i = byremote[rport]
                old = self.tbl_local.data[i]
                self.tbl_local.data[i] = (it.get("name") or old[0], old[1], rport,
                                          it.get("target", "") or old[3],
                                          it.get("user", "") or old[4],
                                          it.get("pass", "") or old[5])
                updated += 1
                continue
            lp = rport if (rport not in used and port_free_local(pb, int(rport))) else None
            if not lp:
                lp = next_free_local(pb, used, 20001)
            if not lp:
                continue
            used.add(str(lp))
            self.tbl_local.data.append((it.get("name") or ("端口" + rport), str(lp), rport,
                                        it.get("target", ""), it.get("user", ""),
                                        it.get("pass", "")))
            added += 1
        self.tbl_local.refresh()
        self._pulling = False
        self._append(self.txt_client, "[√] 本地表已更新：新增 %d 条，更新 %d 条；监听地址 %s"
                     % (added, updated, bind))
        self._refresh_quick()
        self.save_cfg()
        if autostart:
            self._do_start()

    # ---------------- 启停
    def start_client(self):
        if self.client.running():
            return
        # 每次人工点启动都从原始配置开始，不被上一次的降级残留影响
        self._ov_socks_off = False
        self._ov_manifest_port = ""
        self._ov_skip_ports = set()
        self._adapt_seen = set()
        self._adapting = False
        if self.role == "local" and self.v_autopull.get() and self.tbl_local.count() == 0:
            self.save_cfg()
            self.pull_now(True)
            return
        if self.role == "local" and self.v_autopull.get():
            # 表里已有内容，也先刷一遍清单，保证端口没变
            self.save_cfg()
            self.pull_now(True)
            return
        self._do_start()

    def _do_start(self):
        # 远端身份：先把清单服务拉起来，再拼映射参数
        if self.role == "remote" and self.v_manifest.get():
            if not self.manifest_srv:
                try:
                    mport = int(self.e_manifest_port.get().strip() or "19800")
                except Exception:
                    mport = 19800
                self.manifest_srv = ManifestServer(
                    mport, self._manifest_payload,
                    lambda s: self.logq.put(("client", s)))
                got = self.manifest_srv.start()
                if got:
                    self._append(self.txt_client, "[*] 清单服务已就绪：127.0.0.1:%d" % got)
        base, maps, err = self.build_client_args()
        if base is None:
            messagebox.showwarning("配置有误", err)
            self._pulling = False
            return
        exe = chisel_path()
        if not exe:
            messagebox.showerror("缺少文件", "找不到 chisel 可执行文件，请确认 exe 打包完整")
            self._pulling = False
            return

        self.save_cfg()
        if self.role == "remote":
            n = self.tbl_remote.count()
            self._append(self.txt_client, "[*] 身份：远端电脑 ｜ 映射 %d 条 ｜ 服务器 %s" %
                         (n, self.e_server.get().strip()))
            if n == 0:
                self._append(self.txt_client,
                             "[!] 注意：内网设备清单是空的 —— 这次只发布了 SOCKS5，"
                             "控制侧拉不到任何端口，telnet 会报 connection refused。"
                             "请在表格里加 目标内网IP:端口（或用【载入 MCU/DCIM】）再启动。")
            else:
                self._append(self.txt_client,
                             "[*] 这 %d 条端口已发布到中继（服务端 0.0.0.0 监听），"
                             "控制侧拉到本机 127.0.0.1 即可用。" % n)
                self._append(self.txt_client,
                             "[*] 提示：反向端口只对隧道内有效，从公网直连 服务器IP:端口 "
                             "通常被云防火墙挡住，属正常，别据此判断失败。")
            if self.v_manifest.get() and self.manifest_srv and self.manifest_srv.port:
                self._append(self.txt_client, "[*] 清单已在 %d 发布，控制侧填 %s 即可自动取列表" %
                             (self.manifest_srv.port, self.e_manifest_port.get().strip()))
            pv = parse_pasv(self.e_rpasv.get())
            if pv:
                self._append(self.txt_client,
                             "[*] FTP 被动端口 %d-%d 一并发布（%d 条）：设备 FTP 的 PASV 范围"
                             "要设成同一段，否则 21 能登录但列目录卡住"
                             % (pv[0], pv[1], pv[1] - pv[0] + 1))
        else:
            self._active_local_ports = set(str(r[1]) for r in self.tbl_local.items())
            if self.v_lsocks.get():
                self._active_local_ports.add(self.e_lsocks.get().strip())
            self._append(self.txt_client, "[*] 身份：本机 ｜ 拉回 %d 条 ｜ 监听 %s" %
                         (self.tbl_local.count(), self.resolve_bind()))
            pv = parse_pasv(self.e_lpasv.get())
            if pv:
                self._active_local_ports.update(str(p_) for p_ in range(pv[0], pv[1] + 1))
                self._append(self.txt_client,
                             "[*] FTP 被动端口 %d-%d 同号拉回本机（%d 条）"
                             % (pv[0], pv[1], pv[1] - pv[0] + 1))
        self.client.start(exe, base, maps)
        self._refresh_quick()
        self._schedule_probe()

    def _schedule_probe(self, delay=2500):
        """启动后等握手完成，自动探活一次，把不通的端口直接点名。"""
        self._probe_mark = len(self._logbuf)
        self._probe_deadline = time.time() + 14
        self._cancel_probe_job()

        def tick():
            self._probe_job = None
            if not self.client.running():
                return
            try:
                new = list(self._logbuf)[self._probe_mark:]
            except Exception:
                new = []
            if any("Connected" in x for x in new) or time.time() > self._probe_deadline:
                self.after(500, lambda: self.probe_tunnel(True))
                return
            self._probe_job = self.after(600, tick)

        self._probe_job = self.after(delay, tick)

    def _cancel_probe_job(self):
        if self._probe_job:
            try:
                self.after_cancel(self._probe_job)
            except Exception:
                pass
            self._probe_job = None

    def stop_client(self):
        self._cancel_probe_job()
        self._probing = False
        self._active_local_ports = set()
        n = len(self.client.list)
        self.client.stop(2.5)
        if self.manifest_srv:
            self.manifest_srv.stop()
            self.manifest_srv = None
            self._append(self.txt_client, "[*] 清单服务已停止")
        if self.role == "remote" and n:
            self._append(self.txt_client,
                         "[*] 已断开 %d 个隧道进程，中继服务器上的反向端口已全部释放" % n)

    def run_check(self):
        raw = self.e_chkports.get().replace("，", ",").replace(" ", ",").replace(";", ",")
        ports = [int(p) for p in raw.split(",") if p.strip().isdigit()]
        if not ports:
            messagebox.showinfo("提示", "请填写要检查的端口")
            return

        self.tree.delete(*self.tree.get_children())
        self.btn_check.configure(state="disabled")

        # 远端身份：反向端口在服务端监听，公网直连会被云安全组挡掉（只放 8080），
        # 这里沿用控制侧的走法——临时回拉到本机 127.0.0.1 再真连，结论才可信。
        if self.role == "remote":
            info = {}
            for name, port, target, _u, _p, _n in self.tbl_remote.items():
                info[str(port)] = (name, target)
            rows = []
            for p in ports:
                nm, tg = info.get(str(p), ("", ""))
                rows.append((nm, p, p, tg))
            # 主线程先算好 chisel 参数（后台线程读 tk 变量会崩）
            pre_base, _pm, pre_err = self.build_client_args()

            def work_remote():
                try:
                    if pre_base is None:
                        res, why = None, pre_err or "配置不完整"
                    else:
                        res, why = self._probe_via_pull(rows, pre_base)
                except Exception as e:
                    res, why = None, "回拉异常：%r" % (e,)
                self.chkq.put((res, why))

            threading.Thread(target=work_remote, daemon=True).start()
            return

        host = self.e_chkserver.get().strip()
        if not host:
            self.btn_check.configure(state="normal")
            messagebox.showinfo("提示", "请填写中转服务器 IP")
            return

        def work():
            for port in ports:
                t0 = time.time()
                ok = tcp_open(host, port, 3)
                ms = int((time.time() - t0) * 1000)
                note = "可以连接" if ok else "不通（远端未启动 / 防火墙 / 端口未放行）"
                self.after(0, self._add_result, port, ok, ms, note)
            self.after(0, lambda: self.btn_check.configure(state="normal"))

        threading.Thread(target=work, daemon=True).start()

    def _apply_chk(self, res, why):
        """②页 回拉检查的结果落地（主线程）。"""
        try:
            self.btn_check.configure(state="normal")
        except Exception:
            pass
        if res is None:
            self._add_result("--", False, 0, "回拉验证不可用：%s" % why)
            return
        for label, ok, ms, note in res:
            self._add_result(label, ok, ms, note)

    def _add_result(self, port, ok, ms, note):
        self.tree.insert("", "end", tags=("ok" if ok else "bad",),
                         values=(port, "可以连接" if ok else "不通", "%d ms" % ms, note))

    # ---------------- 隧道探活（真连一次，判断卡在哪一跳）
    def _dial_errors_since(self, start):
        """取第 start 行之后 chisel 报的 dial 目标，例如 127.0.0.1:20001 / 192.168.66.81:23。"""
        try:
            buf = list(self._logbuf)[start:]
        except Exception:
            return []
        return self._dial_targets_in(buf)

    def _dial_targets_in(self, lines):
        """从给定的日志行里抽出 dial 目标地址。"""
        out = []
        for line in lines:
            for m in re.finditer(r"dial tcp ([0-9A-Za-z\.\-]+:\d+)", line):
                out.append(m.group(1))
        return out

    def _pull_handshake(self, port, timeout=1.0):
        """连一次回拉出来的本地端口，判断回源是否真到了设备。

        chisel 的反向映射里，服务端 dial 内网设备失败时不会把错误发给客户端
        （实测：只有服务端日志有 conn#N: Stream error，客户端一行都不打），
        但那条流会被立刻关掉 —— 在本地表现就是连上后立刻收到 EOF。

        返回 'eof'（立刻被关 → 对端不可达）/ 'data'（设备有响应）/ 'quiet'（连接保持）。
        """
        s = socket.socket()
        s.settimeout(timeout)
        try:
            s.connect(("127.0.0.1", port))
        except Exception:
            return "fail"
        try:
            d = s.recv(1)
            return "eof" if d == b"" else "data"
        except socket.timeout:
            return "quiet"
        except Exception:
            return "eof"
        finally:
            try:
                s.close()
            except Exception:
                pass

    def _free_local_port(self, start, used):
        """从 start 起找一个本机没被占用的 127.0.0.1 端口，用于临时回拉。"""
        p = start
        while p < start + 500:
            if p in used:
                p += 1
                continue
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                s.bind(("127.0.0.1", p))
                used.add(p)
                return p
            except Exception:
                p += 1
            finally:
                try:
                    s.close()
                except Exception:
                    pass
        return None

    def _probe_via_pull(self, rows, base=None, timeout=9.0):
        """远端身份专用：临时起一个 chisel 客户端，把反向端口拉回本机 127.0.0.1 再真连。

        为什么不能直连「服务器公网IP:反向端口」：反向端口只对「服务端本机 + 隧道内」有意义，
        云服务器的安全组一般只放行 8080，公网直连 20001 一定 SYN 超时，会被误判成"没发布"。
        这里临时回拉的正是控制侧的走法，验的是整条链路：服务端有没有在听 -> 内网设备通不通。

        注意：base（chisel 参数）必须由主线程算好传进来 —— 读 tkinter 变量不能跨线程。

        rows: [(name, port, rport, target)]；返回 ([(label, ok, ms, note)], "")，失败返回 (None, 原因)。
        """
        if base is None:
            base, _maps, err = self.build_client_args()
            if not base:
                return None, err or "配置不完整"
        exe = chisel_path()
        if not exe:
            return None, "找不到 chisel.exe"

        used = set()
        plan = []
        for name, port, rport, target in rows:
            lp = self._free_local_port(39100, used)
            if not lp:
                continue
            plan.append((str(name), str(port), str(rport), str(target or ""), lp))
        if not plan:
            return None, "本机没有空闲端口做临时回拉（从 39100 起找）"

        args = [exe] + list(base) + ["127.0.0.1:%d:127.0.0.1:%s" % (lp, rp)
                                     for _n, _p, rp, _t, lp in plan]
        local_lines = []          # 临时回拉进程自己的输出
        lock = threading.Lock()
        row_start = len(self._logbuf)   # 主隧道日志起点：设备连不上的 dial 由它报出来
        try:
            proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    stdin=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW)
        except Exception as e:
            return None, "临时回拉进程启动失败：%s" % e

        try:
            try:
                job_guard().add(proc.pid)
            except Exception:
                pass

            def pump():
                try:
                    for raw in iter(proc.stdout.readline, b""):
                        line = raw.decode("utf-8", "replace").rstrip()
                        if not line:
                            continue
                        with lock:
                            local_lines.append(line)
                        self.logq.put(("client", "[回拉] " + line))
                except Exception:
                    pass

            threading.Thread(target=pump, daemon=True).start()

            deadline = time.time() + timeout
            ready = set()
            while time.time() < deadline and len(ready) < len(plan):
                for _n, _p, _rp, _t, lp in plan:
                    if lp in ready:
                        continue
                    if tcp_open("127.0.0.1", lp, 0.8):
                        ready.add(lp)
                if len(ready) < len(plan):
                    time.sleep(0.25)

            results = []
            for name, port, rport, target, lp in plan:
                t0 = time.time()
                if lp not in ready:
                    results.append((port, False, int((time.time() - t0) * 1000),
                                    "中继上 %s 没有监听：这条反向映射没发布上去" % rport))
                    continue
                # 本地端口连上只说明 chisel 接受了连接（它先 accept 再回源），
                # 真正通不通看两件事：
                #   ① 连接是否被立刻关掉（服务端 dial 设备失败 → 本地收到 EOF）
                #   ② 回拉进程/主隧道日志里的 dial tcp 报错
                loop = "127.0.0.1:%s" % rport
                state = self._pull_handshake(lp)
                time.sleep(0.4)
                with lock:
                    errs = self._dial_targets_in(local_lines)
                errs = errs + self._dial_errors_since(row_start)
                ms = int((time.time() - t0) * 1000)
                if target and target in errs:
                    results.append((port, False, ms,
                                    "隧道已通，但内网设备 %s 连不上（IP/端口错或设备没开机）" % target))
                elif loop in errs:
                    results.append((port, False, ms,
                                    "中继上 %s 没有监听：这条反向映射没发布上去" % rport))
                elif state == "eof":
                    results.append((port, False, ms,
                                    "隧道已通，但内网设备 %s 立刻断开（端口没开或拒绝连接）" % target))
                elif state == "fail":
                    results.append((port, False, ms,
                                    "本机回拉端口 %s 连不上：回拉进程没起来" % lp))
                else:
                    results.append((port, True, ms,
                                    "已通 → 中继 %s ｜ 目标 %s" % (rport, target or "-")))
            return results, ""
        finally:
            try:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=3)
            except Exception:
                pass

    def probe_tunnel(self, auto=False):
        """逐条连一次本机监听端口，用 chisel 的报错把故障定位到具体一跳。"""
        if not self.client.running():
            if not auto:
                messagebox.showinfo("隧道探活", "隧道还没启动，先点【启动】。")
            return
        if getattr(self, "_probing", False):
            return

        jobs = []
        if self.role == "local":
            bind = self.resolve_bind()
            tries = [bind]
            if bind not in ("127.0.0.1", "0.0.0.0"):
                tries.append("127.0.0.1")     # 勾了"同时监听 127.0.0.1"时兜底
            for name, lport, rport, target, _u, _p in self.tbl_local.items():
                jobs.append(("local", str(name), str(lport), str(rport), str(target or ""), tries))
        else:
            host = self._server_host()
            for name, port, target, _u, _p, _n in self.tbl_remote.items():
                jobs.append(("remote", str(name), str(port), str(port), str(target or ""), [host]))

        if not jobs:
            if not auto:
                messagebox.showinfo("隧道探活", "表里还没有端口，先加一条再探活。")
            return

        cap = 30 if auto else 60
        if len(jobs) > cap:
            self._append(self.txt_client, "[*] 表里 %d 条，本次先探前 %d 条（其余端口用③页按端口号单查）"
                         % (len(jobs), cap))
            jobs = jobs[:cap]

        self._probing = True
        self._append(self.txt_client, "[*] 隧道探活：%d 条端口，逐条真连一次…" % len(jobs))
        # 读 tk 变量只能在主线程，先把 chisel 参数算好再交给后台线程
        pre_base = None
        if self.role == "remote":
            pre_base, _pm, _pe = self.build_client_args()

        def work():
            # 远端身份：不能直连公网反向端口（云安全组只放 8080，必然超时误判），
            # 改为临时把端口拉回本机再真连，验的是整条链路。
            if self.role == "remote":
                rows = [(name, port, rport, target)
                        for _kind, name, port, rport, target, _hosts in jobs]
                res, why = self._probe_via_pull(rows, pre_base)
                if res is None:
                    self.probeq.put(([("--", False, 0, "回拉验证不可用：%s" % why)], auto))
                else:
                    self.probeq.put((res, auto))
                return

            results = []
            for kind, name, port, rport, target, hosts in jobs:
                t0 = time.time()
                row_start = len(self._logbuf)      # 每条单独算起点，避免上一条的报错串到下一条
                ok = False
                for h in hosts:
                    try:
                        pnum = int(port)
                    except Exception:
                        continue
                    if tcp_open(h, pnum, 1.2):
                        ok = True
                        break
                if not ok:
                    ms = int((time.time() - t0) * 1000)
                    results.append((port, False, ms,
                                    "%s 没在监听：隧道没起来，或监听地址填的不是 %s"
                                    % (hosts[0], hosts[0])))
                    continue
                # 本机已经 accept 了（chisel 先接受再回源），等它把回源结果吐到日志里
                time.sleep(0.5)
                errs = self._dial_errors_since(row_start)
                ms = int((time.time() - t0) * 1000)
                hit_loop = "127.0.0.1:%s" % rport
                if kind == "local":
                    if hit_loop in errs:
                        note = ("远端没发布 %s：到【远端电脑(内网侧)】把端口 %s 和目标 IP:端口 加上，"
                                "再点【启动】" % (rport, rport))
                        results.append((port, False, ms, note))
                    elif target and target in errs:
                        results.append((port, False, ms,
                                        "远端已发布，但内网设备 %s 连不上（IP/端口不对或设备没开机）"
                                        % target))
                    elif (self._manifest_ports is not None
                          and rport not in self._manifest_ports):
                        results.append((port, False, ms,
                                        "远端清单里没有 %s：远端电脑现在一个端口都没发布"
                                        % rport))
                    else:
                        results.append((port, True, ms,
                                        "已通 → 远端 %s%s" % (rport,
                                                              (" ｜ 目标 " + target) if target else "")))
                else:
                    if target and target in errs:
                        results.append((port, False, ms,
                                        "已发布到中继，但本机连内网设备 %s 失败" % target))
                    else:
                        results.append((port, True, ms,
                                        "已发布到中继 → %s" % (target or "socks")))
            self.probeq.put((results, auto))

        threading.Thread(target=work, daemon=True).start()

    def _show_probe(self, results, auto):
        self._probing = False
        try:
            self.tree.delete(*self.tree.get_children())
        except Exception:
            pass
        bad = []
        for port, ok, ms, note in results:
            try:
                self.tree.insert("", "end", tags=("ok" if ok else "bad",),
                                 values=(port, "可以连接" if ok else "不通", "%d ms" % ms, note))
            except Exception:
                pass
            if not ok:
                bad.append(port)
        self._append(self.txt_client, "[%s] 探活完成：%d 条，通 %d 条，不通 %d 条%s"
                     % ("√" if not bad else "!", len(results), len(results) - len(bad),
                        len(bad), ("（%s）" % "、".join(bad)) if bad else ""))
        if bad:
            hint = ("远端电脑没有发布这些端口：%s\n\n"
                    "在【远端电脑(内网侧)】的表格里加上 目标内网IP:端口，点【启动】；\n"
                    "中继服务器上应能看到这些端口在监听，控制侧再点【启动】重拉清单。"
                    % "、".join(bad)) if self.role == "local" else (
                    "这些端口验不通：%s\n\n"
                    "已经通过中继临时回拉实测（不依赖公网直连服务器端口）。\n"
                    "看日志里 [回拉] 开头的行：出现 cannot listen 说明端口被别的会话占了；\n"
                    "出现 dial tcp 内网IP:端口 说明中继已通、但内网设备连不上。"
                    % "、".join(bad))
            self.lbl_state.configure(text="运行中 · %d 条不通（看③连通检查）" % len(bad),
                                     foreground=ORANGE)
            if auto:
                self._append(self.txt_client, "[!] " + hint.replace("\n\n", " ｜ ").replace("\n", " "))
            else:
                self.nb.select(1)
                messagebox.showwarning("隧道探活", hint)
        else:
            self._set_client_state(True)

    # ---------------- 状态
    def _set_client_state(self, running):
        self.btn_start.configure(state="disabled" if running else "normal")
        self.btn_stop.configure(state="normal" if running else "disabled")
        if running:
            txt = "运行中 · 已挂到中继" if self.role == "remote" else "运行中 · 端口已拉回本机"
        else:
            txt = "未启动"
        self.lbl_state.configure(text=txt, foreground=GREEN if running else GRAY)

    # ---------------- 配置
    def _collect_section(self, role):
        fld = self._server_fields()
        if role == "remote":
            d = {"socks": "1" if self.v_socks.get() else "0",
                 "socksport": self.e_socksport.get().strip(),
                 "manifest": "1" if self.v_manifest.get() else "0",
                 "manifest_port": self.e_manifest_port.get().strip(),
                 "ftp_pasv": self.e_rpasv.get().strip(),
                 "map": [tuple(r) for r in self.tbl_remote.items()]}
        else:
            d = {"lsocks_on": "1" if self.v_lsocks.get() else "0",
                 "lsocks": self.e_lsocks.get().strip(),
                 "rsocks": self.e_rsocks.get().strip(),
                 "ftp_pasv": self.e_lpasv.get().strip(),
                 "lbind": self.v_lbind.get().strip() or "127.0.0.1",
                 "dual": "1" if self.v_dual.get() else "0",
                 "autopull": "1" if self.v_autopull.get() else "0",
                 "mport": self.e_mpull.get().strip(),
                 "ver": "2",
                 "lmap": [tuple(r) for r in self.tbl_local.items()]}
        d.update(fld)
        return d

    def _apply_section(self, role, d):
        # 中转服务器 / 用户名 / 密码：每个身份独立一套
        self._apply_server_fields(d)
        if role == "remote":
            self.v_socks.set(d.get("socks", "1") != "0")
            if d.get("socksport"):
                self.e_socksport.delete(0, "end")
                self.e_socksport.insert(0, d["socksport"])
            self.v_manifest.set(d.get("manifest", "1") != "0")
            if d.get("manifest_port"):
                self.e_manifest_port.delete(0, "end")
                self.e_manifest_port.insert(0, d["manifest_port"])
            self.e_rpasv.delete(0, "end")
            if d.get("ftp_pasv"):
                self.e_rpasv.insert(0, d["ftp_pasv"])
            maps = d.get("map") or []
            self.tbl_remote.set_data(maps)
        else:
            self.v_lsocks.set(d.get("lsocks_on", "1") != "0")
            for key, widget in (("lsocks", self.e_lsocks), ("rsocks", self.e_rsocks),
                                ("mport", self.e_mpull), ("ftp_pasv", self.e_lpasv)):
                if d.get(key):
                    widget.delete(0, "end")
                    widget.insert(0, d[key])
            if not d.get("ftp_pasv"):
                self.e_lpasv.delete(0, "end")
            self.v_lbind.set(d.get("lbind", "127.0.0.1"))
            if hasattr(self, "v_dual"):
                self.v_dual.set(d.get("dual", "1") != "0")
            self.v_autopull.set(d.get("autopull", "1") != "0")
            if hasattr(self, "cmb_lbind"):
                self.cmb_lbind.configure(values=self._bind_values())
            lm = d.get("lmap") or []
            # v7 及更早的本地行是 账号/密码/备注；v8 起第 4 列改成“目标”
            if str(d.get("ver", "")) != "2":
                lm = [local_row_legacy(r) for r in lm]
            self.tbl_local.set_data(lm)
        self._refresh_usage()
        self._refresh_quick()

    def _load_server_profiles(self, common):
        """读 [servers] 节；没有就按当前配置生成第一套，保证开箱即用。"""
        raw = self.cfg.get("servers") or {}
        def order(k):
            m = re.match(r"^p(\d+)$", (k or "").strip())
            return (0, int(m.group(1))) if m else (1, 0)
        out = []
        for k in sorted(raw.keys(), key=order):
            p = unpack_server_profile(raw.get(k, ""))
            if p["server"]:
                if not p["name"]:
                    p["name"] = p["server"]
                out.append(p)
        if not out:
            srv = (common.get("server") or "").strip()
            u = common.get("auth_user", "") or ""
            pwd = common.get("auth_pass", "") or ""
            if not u and not pwd and common.get("auth"):
                u, _sep, pwd = common.get("auth", "").partition(":")
            if not srv:
                srv = DEFAULT_SERVER
            if not u and not pwd:
                u, pwd = DEFAULT_AUTH_USER, DEFAULT_AUTH_PASS
            # 程序不预置服务器：srv 为空就不造「空方案」，让用户自己填 / 自己加
            out = [{"name": "我的中转服务器" if srv == DEFAULT_SERVER else "当前服务器",
                    "server": srv, "auth_user": u, "auth_pass": pwd}] if srv else []
        self.srv_profiles = out

    def load_cfg(self):
        self._cfg_loading = True
        data = self.cfg
        common = data.get("common", {})
        self._load_server_profiles(common)
        # 中转服务器 / 认证：v13 起按身份各存一套。旧配置（只在 common 里）
        # 迁移成两个身份的初始值，用户切一次身份就能各自改。
        base = {"server": (common.get("server") or "").strip(),
                "auth_user": common.get("auth_user", "") or "",
                "auth_pass": common.get("auth_pass", "") or ""}
        if not base["auth_user"] and not base["auth_pass"] and common.get("auth"):
            base["auth_user"], _sep, base["auth_pass"] = common.get("auth", "").partition(":")
        if not base["server"]:
            base["server"] = self.srv_profiles[0]["server"] if self.srv_profiles else DEFAULT_SERVER
        if not base["auth_user"] and not base["auth_pass"]:
            if self.srv_profiles:
                base["auth_user"] = self.srv_profiles[0].get("auth_user", "")
                base["auth_pass"] = self.srv_profiles[0].get("auth_pass", "")
            else:
                base["auth_user"], base["auth_pass"] = DEFAULT_AUTH_USER, DEFAULT_AUTH_PASS
        for r in ("remote", "local"):
            sec = data.setdefault(r, {})
            for k, v in base.items():
                if not (sec.get(k) or "").strip() and v:
                    sec[k] = v

        self._apply_server_fields(base)
        self.e_chkserver.delete(0, "end")
        self.e_chkserver.insert(0, common.get("chkserver", self._server_host()))
        self.e_chkports.delete(0, "end")
        self.e_chkports.insert(0, common.get("chkports", "8080"))
        self.v_vip.set(common.get("vip", ""))
        self.vnic_mode = common.get("vnic_mode", "")

        role = common.get("role", "remote")
        if role not in ("remote", "local"):
            role = "remote"
        self.role = role
        self._apply_section("remote", data.get("remote", {}))
        self._apply_section("local", data.get("local", {}))
        self.set_role(role)
        # 两个身份都 apply 过一遍，最后把当前身份这一套填回输入框
        self._apply_server_fields(data.get(role, {}), inherit=False)
        self.e_chkserver.delete(0, "end")
        self.e_chkserver.insert(0, common.get("chkserver", self._server_host()))
        self._last_srv_host = self._server_host()
        self.e_pwd.configure(show="*")
        self._refresh_quick()
        self._refresh_server_combo()
        try:
            self._append(self.txt_client,
                         "[*] 已加载 %d 套中转服务器方案，当前用 %s（右边下拉可切换，"
                         "【服务器管理】可增删）" % (len(self.srv_profiles), self.e_server.get()))
        except Exception:
            pass
        self._cfg_loading = False

    def save_cfg(self):
        try:
            fld = self._server_fields()
            self.cfg["common"] = {
                "role": self.role,
                "server": fld["server"],
                "auth_user": fld["auth_user"],
                "auth_pass": fld["auth_pass"],
                "chkserver": self.e_chkserver.get().strip(),
                "chkports": self.e_chkports.get().strip(),
                "vip": self.v_vip.get().strip() if hasattr(self, "v_vip") else "",
                "vnic_mode": getattr(self, "vnic_mode", ""),
            }
            # 只写「当前身份」这一节：输入框显示的是当前身份的值，
            # 若把两个身份都按当前框写，切换身份时会互相覆盖。
            self.cfg[self.role] = self._collect_section(self.role)
            self._write_server_profiles()
            for k in ("mcu", "dcim"):
                self.cfg["preset." + k] = dict(self.presets.get(k, DEFAULT_PRESETS[k]))
            return save_ini(self.cfgpath, self.cfg)
        except Exception as e:
            self._append(self.txt_client, "[!] 配置保存失败：%s" % e)
            return False

    # ---- 配置自动保存（改一下就写盘，不用手动点保存）
    def _bind_autosave(self):
        def walk(w):
            for c in w.winfo_children():
                yield c
                for g in walk(c):
                    yield g

        for w in walk(self):
            try:
                cls = w.winfo_class()
            except Exception:
                continue
            if cls in ("TEntry", "Entry", "TCombobox", "Combobox", "TSpinbox", "Spinbox"):
                for ev in ("<KeyRelease>", "<FocusOut>", "<<ComboboxSelected>>",
                           "<ButtonRelease-1>"):
                    w.bind(ev, self._touch_cfg, add="+")
            elif cls in ("TCheckbutton", "Checkbutton", "TRadiobutton", "Radiobutton"):
                w.bind("<ButtonRelease-1>", self._touch_cfg, add="+")

    def _touch_cfg(self, *_a):
        if getattr(self, "_cfg_loading", False):
            return
        if getattr(self, "_save_job", None):
            try:
                self.after_cancel(self._save_job)
            except Exception:
                pass
        self._save_job = self.after(700, self._autosave_now)

    def _autosave_now(self):
        self._save_job = None
        if getattr(self, "_cfg_loading", False):
            return
        changed = self.save_cfg()
        try:
            self.lbl_cfg.configure(
                text=("配置已自动保存 %s" if changed else "配置无变化 %s")
                     % time.strftime("%H:%M:%S"),
                fg=GREEN if changed else GRAY)
        except Exception:
            pass

    def _on_tk_error(self, exc, val, tb):
        import traceback
        msg = "".join(traceback.format_exception(exc, val, tb))
        try:
            self._append(self.txt_client, "[X] 内部错误：%s" % val)
        except Exception:
            pass
        if getattr(self, "logfh", None):
            try:
                self.logfh.write(msg + "\n")
                self.logfh.flush()
            except Exception:
                pass

    def _on_close(self):
        if getattr(self, "_save_job", None):
            try:
                self.after_cancel(self._save_job)
            except Exception:
                pass
            self._save_job = None
        try:
            self.save_cfg()
        except Exception:
            pass
        # 退出前把隧道进程收干净：kill + 等它真死，服务端才会立刻释放反向端口。
        # Job Object 兜底——就算这一步没走完，NexusLink 一退出 chisel 也会被内核带走。
        pids = [t.proc.pid for t in self.client.list if t.proc]
        self.client.stop(2.5)
        if self.manifest_srv:
            self.manifest_srv.stop()
        left = []
        try:
            alive = set(p[0] for p in _win_proc_list())
            left = [p for p in pids if p in alive]
        except Exception:
            pass
        if pids:
            msg = ("[*] 退出：已断开 %d 个隧道进程，中继端口已释放" % len(pids)) if not left \
                else ("[!] 退出：还有 %d 个隧道进程未退出 %s（下次启动会自动清理）" % (len(left), left))
            if getattr(self, "logfh", None):
                try:
                    self.logfh.write("%s %s\n" % (time.strftime("%H:%M:%S"), msg))
                    self.logfh.flush()
                except Exception:
                    pass
        if getattr(self, "logfh", None):
            try:
                self.logfh.close()
            except Exception:
                pass
        self.destroy()


# ---------------------------------------------------------------- 入口
if __name__ == "__main__":
    if "--selftest" in sys.argv:
        lines = []
        exe = chisel_path()
        lines.append("version=5")
        lines.append("chisel_path=%s" % exe)
        lines.append("exists=%s" % (os.path.exists(exe) if exe else False))
        if exe:
            try:
                r = subprocess.run([exe, "--version"], capture_output=True, text=True,
                                   timeout=20, creationflags=CREATE_NO_WINDOW)
                lines.append("chisel_version=%s" % ((r.stdout or r.stderr or "").strip()))
            except Exception as e:
                lines.append("chisel_error=%s" % e)
        lines.append("primary_ip=%s" % primary_ip())
        lines.append("local_ips=%s" % ",".join(local_ips()))
        lines.append("bind_auto=%s" % norm_bind(BIND_AUTO))
        lines.append("free_20001=%s" % port_free_local("127.0.0.1", 20001))
        lines.append("alloc_local=%s" % next_free_local("127.0.0.1", set(), 20001))
        p = os.path.join(app_dir(), "selftest.txt")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        print("\n".join(lines))
        sys.exit(0)

    # 单实例：两个 NexusLink 同时跑会互相抢 1080 / 19800 这些中继端口
    _MUTEX = True
    if "--multi" not in sys.argv:
        _MUTEX = ensure_single_instance()
        if _MUTEX is None:
            warn_box("NexusLink 已经在运行了。\n\n"
                     "同一台电脑开两个会把中继端口抢成 \"Server cannot listen\"，"
                     "所以这里不再启动第二个。\n\n"
                     "请用已经打开的那个窗口；确实要开第二个，请加参数 --multi。",
                     "NexusLink · 已在运行")
            sys.exit(0)

    app = App()
    app.mainloop()
