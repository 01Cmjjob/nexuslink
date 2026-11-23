# -*- coding: utf-8 -*-
"""
NexusLink Server - 中继服务端独立程序（部署 + 多用户管理）

职责：
  · 生成 Linux 一键部署脚本（chisel server + systemd）
  · 管理多用户（users.json：用户名:密码 → 允许的暴露端口正则）
  · 远程部署：SSH 上传二进制 / 写 users.json / 写 systemd / 重启
  · 本机试跑：在这台 Windows 上直接起一个服务端验证配置

v14 变更：
  · 远程部署目标可以保存多台（自己的 / 客户的 / 备用的），下拉即切，
    不用每次重填 IP、SSH 端口、用户、密码
  · 「保存当前」把当前填的服务器存成一条；「删除」删掉选中那条；
    可选「记住密码」（只写在同目录 NexusLinkServer.cfg，不上传）
"""
import os
import re
import sys
import json
import time
import queue
import random
import string
import socket
import threading
import subprocess
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

APP_NAME = "NexusLink Server · 中继服务端（部署 / 多用户）v14"
FONT = ("Microsoft YaHei UI", 9)
FONT_BOLD = ("Microsoft YaHei UI", 9, "bold")
FONT_MONO = ("Consolas", 9)
GREEN = "#0F6E56"
RED = "#A32D2D"
GRAY = "#6B6B6B"
BLUE = "#185FA5"
BG = "#F5F6F8"

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
UNIT_PATH = "/etc/systemd/system/chisel-server.service"
BIN_PATH = "/opt/chisel/chisel"
USERS_PATH = "/opt/chisel/users.json"


def _pf_esc(s):
    return (s or "").replace("%", "%25").replace("|", "%7C").replace("\n", " ")


def _pf_unesc(s):
    return (s or "").replace("%7C", "|").replace("%25", "%")


def pack_srv(name, host, port, user, pwd):
    """一台待部署服务器 → 配置里的一行（| 分隔，字段内 | 转义）。"""
    name = (name or host or "").replace("=", "-").strip()
    return "|".join([_pf_esc(name), _pf_esc((host or "").strip()),
                     _pf_esc((port or "22").strip()),
                     _pf_esc((user or "root").strip()), _pf_esc(pwd)])


def unpack_srv(val):
    p = (val or "").split("|")
    while len(p) < 5:
        p.append("")
    return {"name": _pf_unesc(p[0]).strip(), "host": _pf_unesc(p[1]).strip(),
            "port": _pf_unesc(p[2]).strip() or "22",
            "user": _pf_unesc(p[3]).strip() or "root",
            "pass": _pf_unesc(p[4])}


def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def res_path(name):
    if getattr(sys, "frozen", False):
        base = getattr(sys, "_MEIPASS", app_dir())
        p = os.path.join(base, name)
        if os.path.exists(p):
            return p
    for p in (os.path.join(app_dir(), name),
              os.path.join(app_dir(), "..", "bin", name)):
        p = os.path.abspath(p)
        if os.path.exists(p):
            return p
    return None


def tcp_open(host, port, timeout=2.0):
    try:
        s = socket.create_connection((host, port), timeout=timeout)
        s.close()
        return True, ""
    except Exception as e:
        return False, str(e)


def rand_pass(n=12):
    pool = string.ascii_letters + string.digits
    return "".join(random.choice(pool) for _ in range(n))


class UsersTable(ttk.Frame):
    """用户名 / 密码 / 允许端口白名单。"""

    def __init__(self, parent, on_change=None):
        ttk.Frame.__init__(self, parent)
        self.data = []          # [(user, pass, allow)]
        self.on_change = on_change
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        bar = ttk.Frame(self)
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        ttk.Button(bar, text="添加用户", width=10,
                   command=lambda: self.edit(None)).pack(side="left")
        ttk.Button(bar, text="修改", width=8, command=self.edit).pack(side="left", padx=4)
        ttk.Button(bar, text="删除", width=8, command=self.delete).pack(side="left")
        ttk.Button(bar, text="随机密码", width=10, command=self.fill_random).pack(side="left", padx=4)
        ttk.Button(bar, text="导入JSON", width=10, command=self.import_json).pack(side="left")
        ttk.Button(bar, text="导出JSON", width=10, command=self.export_json).pack(side="left", padx=4)
        self.lbl = ttk.Label(bar, text="", foreground=GRAY)
        self.lbl.pack(side="right")

        cols = ("user", "pass", "allow")
        self.tree = ttk.Treeview(self, columns=cols, show="headings", height=9)
        for c, t, w in (("user", "用户名", 160), ("pass", "密码", 200),
                        ("allow", "允许的暴露端口正则（空=全部）", 460)):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor="w")
        self.tree.grid(row=1, column=0, sticky="nsew")
        sb = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        sb.grid(row=1, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.bind("<Double-1>", lambda e: self.edit())
        self.refresh()

    def set_data(self, rows):
        self.data = [tuple(r) for r in rows]
        self.refresh()

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        for i, (u, p, a) in enumerate(self.data):
            show = (p[:2] + "*" * max(0, len(p) - 2)) if p else ""
            self.tree.insert("", "end", iid=str(i), values=(u, show, a))
        self.lbl.configure(text="共 %d 个用户" % len(self.data))
        if self.on_change:
            self.on_change()

    def _sel(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def edit(self, idx=None):
        if not isinstance(idx, int):
            idx = self._sel()
        cur = self.data[idx] if isinstance(idx, int) and 0 <= idx < len(self.data) else ("", "", "")

        win = tk.Toplevel(self)
        win.title("用户" if not isinstance(idx, int) else "修改用户")
        win.configure(bg=BG)
        win.transient(self.winfo_toplevel())
        win.grab_set()
        win.resizable(False, False)

        vals = []
        for i, (label, v) in enumerate((("用户名", cur[0]), ("密码", cur[1]),
                                        ("允许端口正则", cur[2]))):
            ttk.Label(win, text=label).grid(row=i, column=0, sticky="w",
                                            padx=(16, 8), pady=(12 if i == 0 else 6, 0))
            e = ttk.Entry(win, width=42, font=FONT, show="*" if label == "密码" else "")
            e.insert(0, v)
            e.grid(row=i, column=1, sticky="ew", padx=(0, 16), pady=(12 if i == 0 else 6, 0))
            vals.append(e)

        showv = tk.BooleanVar(value=False)
        ttk.Checkbutton(win, text="显示密码", variable=showv,
                        command=lambda: vals[1].configure(show="" if showv.get() else "*")
                        ).grid(row=3, column=1, sticky="w", padx=(0, 16), pady=(6, 0))
        ttk.Label(win, text="正则匹配的是“服务端暴露端口”，例如 0\\.0\\.0\\.0:(22|23)\\d\\d ；空表示不限制",
                  foreground=GRAY).grid(row=4, column=0, columnspan=2, sticky="w",
                                        padx=16, pady=(8, 0))

        def ok():
            u = vals[0].get().strip()
            p = vals[1].get().strip()
            a = vals[2].get().strip()
            if not u or not p:
                messagebox.showwarning("缺少内容", "用户名和密码都要填", parent=win)
                return
            if ":" in u or ":" in p:
                messagebox.showwarning("不能有冒号", "chisel 用 user:pass 形式，两者都不能含冒号", parent=win)
                return
            for j, r in enumerate(self.data):
                if j != idx and r[0] == u:
                    messagebox.showwarning("重复", "用户名 %s 已存在" % u, parent=win)
                    return
            row = (u, p, a)
            if isinstance(idx, int) and 0 <= idx < len(self.data):
                self.data[idx] = row
            else:
                self.data.append(row)
            self.refresh()
            win.destroy()

        bf = ttk.Frame(win)
        bf.grid(row=5, column=0, columnspan=2, sticky="e", padx=16, pady=14)
        ttk.Button(bf, text="确定", width=9, command=ok).pack(side="right")
        ttk.Button(bf, text="取消", width=9, command=win.destroy).pack(side="right", padx=6)
        win.wait_window()

    def delete(self):
        idx = self._sel()
        if idx is None:
            messagebox.showinfo("提示", "先选中一个用户")
            return
        if messagebox.askyesno("删除", "删除用户 %s ？" % self.data[idx][0]):
            del self.data[idx]
            self.refresh()

    def fill_random(self):
        idx = self._sel()
        if idx is None:
            messagebox.showinfo("提示", "先选中一个用户")
            return
        p = rand_pass(14)
        self.data[idx] = (self.data[idx][0], p, self.data[idx][2])
        self.refresh()
        messagebox.showinfo("新密码", "%s 的新密码：\n\n%s\n\n记得同步改客户端" %
                            (self.data[idx][0], p))

    def import_json(self):
        path = filedialog.askopenfilename(filetypes=[("JSON", "*.json"), ("所有", "*.*")])
        if not path:
            return
        try:
            obj = json.load(open(path, encoding="utf-8"))
            rows = []
            for k, v in obj.items():
                u, p = (k.split(":", 1) + [""])[:2]
                rows.append((u, p, ",".join(v) if isinstance(v, list) else str(v)))
            self.set_data(rows)
            messagebox.showinfo("导入完成", "共 %d 个用户" % len(rows))
        except Exception as e:
            messagebox.showerror("导入失败", str(e))

    def export_json(self):
        path = filedialog.asksaveasfilename(defaultextension=".json",
                                           initialfile="users.json",
                                           filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            obj = {}
            for u, p, a in self.data:
                obj["%s:%s" % (u, p)] = [x.strip() for x in a.split(",") if x.strip()] or [""]
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(obj, fh, ensure_ascii=False, indent=2)
            messagebox.showinfo("导出完成", path)
        except Exception as e:
            messagebox.showerror("导出失败", str(e))


class StatusDialog(tk.Toplevel):
    """服务端部署状态：只读三列视图（分类 / 项目 / 值），可整份复制。"""

    def __init__(self, master, title, items, ok_all, note="", on_refresh=None):
        tk.Toplevel.__init__(self, master)
        self.title(title)
        self.configure(bg=BG)
        self.geometry("980x620")
        self.minsize(760, 430)
        try:
            self.transient(master)
        except Exception:
            pass
        self._items = items
        self._on_refresh = on_refresh

        head = tk.Frame(self, bg="#E7F4EC" if ok_all else "#FBEAEA")
        head.pack(fill="x")
        tk.Label(head, text="✔  部署正常" if ok_all else "✖  发现异常",
                 font=("Microsoft YaHei UI", 11, "bold"),
                 bg=head["bg"], fg=GREEN if ok_all else RED).pack(side="left", padx=14, pady=10)
        tk.Label(head, text=note, font=FONT, bg=head["bg"], fg=GRAY).pack(side="left", padx=4)

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True, padx=12, pady=(10, 4))
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)

        self.tree = ttk.Treeview(body, columns=("g", "k", "v"), show="headings")
        self.tree.heading("g", text="分类")
        self.tree.heading("k", text="项目")
        self.tree.heading("v", text="当前值")
        self.tree.column("g", width=80, anchor="w", stretch=False)
        self.tree.column("k", width=170, anchor="w", stretch=False)
        self.tree.column("v", width=680, anchor="w")
        self.tree.tag_configure("ok", foreground=GREEN)
        self.tree.tag_configure("bad", foreground=RED)
        self.tree.tag_configure("info", foreground="#202020")
        self.tree.tag_configure("odd", background="#F7F8FA")
        self.tree.grid(row=0, column=0, sticky="nsew")

        sb = ttk.Scrollbar(body, orient="vertical", command=self.tree.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=sb.set)

        for i, (g, k, v, level) in enumerate(items):
            tags = (level,) if level in ("ok", "bad") else ("info",)
            if i % 2:
                tags = tags + ("odd",)
            self.tree.insert("", "end", values=(g, k, v), tags=tags)

        bar = ttk.Frame(self)
        bar.pack(fill="x", padx=12, pady=(4, 12))
        ttk.Button(bar, text="复制全部", width=12, command=self._copy).pack(side="left")
        if callable(on_refresh):
            ttk.Button(bar, text="重新检查", width=12, command=self._refresh).pack(side="left", padx=8)
        ttk.Button(bar, text="关闭", width=10, command=self.destroy).pack(side="right")

        self._center_on(master)
        self.bind("<Escape>", lambda e: self.destroy())

    def _center_on(self, master):
        try:
            self.update_idletasks()
            mw, mh = master.winfo_width(), master.winfo_height()
            mx, my = master.winfo_rootx(), master.winfo_rooty()
            w, h = self.winfo_width(), self.winfo_height()
            self.geometry("+%d+%d" % (mx + max(0, (mw - w) // 2), my + max(0, (mh - h) // 3)))
        except Exception:
            pass

    def _copy(self):
        lines = ["分类\t项目\t当前值"]
        for g, k, v, _l in self._items:
            lines.append("%s\t%s\t%s" % (g, k, v))
        try:
            self.clipboard_clear()
            self.clipboard_append("\n".join(lines))
            self.title(self.title().split("  [")[0] + "  [已复制]")
        except Exception:
            pass

    def _refresh(self):
        cb = self._on_refresh
        self.destroy()
        if callable(cb):
            cb()


class ServerApp(tk.Tk):
    def __init__(self):
        tk.Tk.__init__(self)
        self.title(APP_NAME)
        self.geometry("1000x800")
        self.minsize(920, 720)
        self.configure(bg=BG)
        self.logq = queue.Queue()
        self.statusq = queue.Queue()        # 部署状态采集结果（后台线程 → 主线程）
        self.status_win = None
        self.proc = None
        self.srv_list = []                  # 已保存的部署目标（多台）

        style = ttk.Style(self)
        try:
            style.theme_use("vista")
        except Exception:
            pass
        style.configure(".", font=FONT)
        style.configure("Treeview", rowheight=22, font=FONT)
        style.configure("Treeview.Heading", font=FONT_BOLD)

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=10, pady=10)
        self.nb = nb
        self.tab_deploy = ttk.Frame(nb)
        self.tab_users = ttk.Frame(nb)
        self.tab_run = ttk.Frame(nb)
        nb.add(self.tab_deploy, text="  ①  部署到服务器  ")
        nb.add(self.tab_users, text="  ②  多用户管理  ")
        nb.add(self.tab_run, text="  ③  本机试跑 / 日志  ")

        self._build_deploy()
        self._build_users()
        self._build_run()
        self.load_cfg()
        for a in sys.argv:
            if a.startswith("--tab="):
                idx = {"deploy": 0, "users": 1, "run": 2}.get(a.split("=", 1)[1].strip().lower())
                if idx is not None:
                    self.nb.select(idx)
        self.after(100, self._drain)

    # ---------------- 部署页
    def _build_deploy(self):
        f = self.tab_deploy
        f.columnconfigure(1, weight=1)
        f.columnconfigure(3, weight=1)

        ttk.Label(f, text="服务端只需要放行一个端口；客户端（NexusLink.exe）用同样的认证挂上来。",
                  foreground=BLUE).grid(row=0, column=0, columnspan=4, sticky="w", padx=14, pady=(14, 6))

        ttk.Label(f, text="监听端口").grid(row=1, column=0, sticky="w", padx=(14, 6), pady=4)
        self.e_port = ttk.Entry(f, width=10, font=FONT)
        self.e_port.insert(0, "8080")
        self.e_port.grid(row=1, column=1, sticky="w", pady=4)

        self.v_mode = tk.StringVar(value="multi")
        mf = ttk.Frame(f)
        mf.grid(row=1, column=2, columnspan=2, sticky="w", padx=(14, 6), pady=4)
        ttk.Radiobutton(mf, text="多用户（users.json）", value="multi",
                        variable=self.v_mode, command=self._mode_change).pack(side="left")
        ttk.Radiobutton(mf, text="单用户（--auth）", value="single",
                        variable=self.v_mode, command=self._mode_change).pack(side="left", padx=10)

        ttk.Label(f, text="单用户认证").grid(row=2, column=0, sticky="w", padx=(14, 6), pady=4)
        af = ttk.Frame(f)
        af.grid(row=2, column=1, columnspan=3, sticky="ew", padx=(0, 14), pady=4)
        af.columnconfigure(1, weight=1)
        af.columnconfigure(3, weight=1)
        ttk.Label(af, text="用户").grid(row=0, column=0, padx=(0, 6))
        self.e_auth_user = ttk.Entry(af, font=FONT)
        self.e_auth_user.insert(0, "nexus")
        self.e_auth_user.grid(row=0, column=1, sticky="ew")
        ttk.Label(af, text="密码").grid(row=0, column=2, padx=(14, 6))
        self.e_auth_pass = ttk.Entry(af, font=FONT, show="*")
        self.e_auth_pass.grid(row=0, column=3, sticky="ew")
        self.v_show = tk.BooleanVar(value=False)
        ttk.Checkbutton(af, text="显示", variable=self.v_show,
                        command=self._toggle_show).grid(row=0, column=4, padx=(6, 0))
        ttk.Label(af, text="   用户 / 密码都不能含空格和冒号",
                  foreground=GRAY).grid(row=0, column=5, padx=(8, 0))

        ssh = ttk.LabelFrame(f, text=" 远程部署（SSH，可选；不填就只生成脚本自己粘到服务器） ")
        ssh.grid(row=3, column=0, columnspan=4, sticky="ew", padx=14, pady=(10, 4))
        ssh.columnconfigure(1, weight=1)
        ssh.columnconfigure(4, weight=1)
        ttk.Label(ssh, text="服务器 IP").grid(row=0, column=0, sticky="w", padx=(10, 6), pady=4)
        self.e_host = ttk.Entry(ssh, font=FONT)
        self.e_host.grid(row=0, column=1, sticky="ew", pady=4)
        ttk.Label(ssh, text="SSH 端口").grid(row=0, column=2, sticky="w", padx=(10, 6))
        self.e_sshport = ttk.Entry(ssh, width=7, font=FONT)
        self.e_sshport.insert(0, "22")
        self.e_sshport.grid(row=0, column=3, sticky="w")
        ttk.Label(ssh, text="用户").grid(row=0, column=4, sticky="w", padx=(10, 6))
        self.e_sshuser = ttk.Entry(ssh, width=12, font=FONT)
        self.e_sshuser.insert(0, "root")
        self.e_sshuser.grid(row=0, column=5, sticky="w", padx=(0, 10))

        ttk.Label(ssh, text="SSH 密码").grid(row=1, column=0, sticky="w", padx=(10, 6), pady=4)
        pf = ttk.Frame(ssh)
        pf.grid(row=1, column=1, columnspan=5, sticky="ew", pady=4)
        pf.columnconfigure(0, weight=1)
        self.e_sshpass = ttk.Entry(pf, font=FONT, show="*")
        self.e_sshpass.grid(row=0, column=0, sticky="ew")
        self.v_showssh = tk.BooleanVar(value=False)
        ttk.Checkbutton(pf, text="显示", variable=self.v_showssh,
                        command=lambda: self.e_sshpass.configure(
                            show="" if self.v_showssh.get() else "*")).grid(row=0, column=1, padx=(6, 8))

        # 已保存的部署目标：自己的服务器、别人的服务器、备用机都能存，下拉即切
        ttk.Label(ssh, text="已保存服务器").grid(row=2, column=0, sticky="w",
                                                 padx=(10, 6), pady=(0, 6))
        self.cmb_srv = ttk.Combobox(ssh, width=20, font=FONT, state="readonly", values=[])
        self.cmb_srv.grid(row=2, column=1, sticky="w", pady=(0, 6))
        self.cmb_srv.bind("<<ComboboxSelected>>", self._on_srv_pick)
        sf = ttk.Frame(ssh)
        sf.grid(row=2, column=2, columnspan=4, sticky="w", padx=(10, 10), pady=(0, 6))
        ttk.Button(sf, text="保存当前", width=9, command=self.save_srv).pack(side="left")
        ttk.Button(sf, text="删除", width=6, command=self.del_srv).pack(side="left", padx=6)
        self.v_rem = tk.BooleanVar(value=True)
        ttk.Checkbutton(sf, text="记住密码（只存本机，不上传）",
                        variable=self.v_rem).pack(side="left", padx=(6, 0))
        ttk.Label(ssh, text="换服务器就下拉选一台，账号密码一起带出来；这台程序不绑定任何固定服务器。",
                  foreground=GRAY).grid(row=3, column=0, columnspan=6, sticky="w",
                                        padx=(10, 6), pady=(0, 6))

        act = ttk.Frame(f)
        act.grid(row=4, column=0, columnspan=4, sticky="w", padx=14, pady=(8, 2))
        ttk.Button(act, text="生成部署脚本", width=14, command=self.gen_script).pack(side="left")
        ttk.Button(act, text="复制脚本", width=10, command=self.copy_script).pack(side="left", padx=6)
        ttk.Button(act, text="保存为 .sh", width=12, command=self.save_script).pack(side="left")

        act2 = ttk.Frame(f)
        act2.grid(row=5, column=0, columnspan=4, sticky="w", padx=14, pady=(2, 6))
        self.btn_hot = ttk.Button(act2, text="应用用户（不断线）", width=18,
                                  command=self.apply_users_hot)
        self.btn_hot.pack(side="left")
        self.btn_apply = ttk.Button(act2, text="上传全部配置（会重启）", width=20,
                                    command=self.apply_config_ssh)
        self.btn_apply.pack(side="left", padx=8)
        self.btn_deploy = ttk.Button(act2, text="一键远程部署（含安装）", width=20,
                                     command=self.deploy_ssh)
        self.btn_deploy.pack(side="left")
        self.btn_status = ttk.Button(act2, text="查看部署状态", width=14,
                                     command=self.show_status)
        self.btn_status.pack(side="left", padx=8)
        ttk.Label(act2, text="应用用户只热更用户表、不断线；改端口才需重启",
                  foreground=GREEN).pack(side="left", padx=6)

        act3 = ttk.Frame(f)
        act3.grid(row=6, column=0, columnspan=4, sticky="w", padx=14, pady=(0, 2))
        self.lbl_status = ttk.Label(act3, text="尚未检查服务端状态。点【查看部署状态】读取 systemd / 端口 / 在线会话。",
                                    foreground=GRAY)
        self.lbl_status.pack(side="left")
        ttk.Label(act3, text="（只读，不在服务器上改任何东西）", foreground=GRAY).pack(side="left", padx=8)

        f.rowconfigure(7, weight=1)
        self.txt_dep = tk.Text(f, height=16, font=FONT_MONO, bg="#FBFBFC", relief="solid",
                               borderwidth=1, wrap="none")
        self.txt_dep.grid(row=7, column=0, columnspan=4, sticky="nsew", padx=14, pady=(4, 14))
        self.gen_script()

    def _toggle_show(self):
        self.e_auth_pass.configure(show="" if self.v_show.get() else "*")

    def auth_string(self):
        """拼成 chisel 要的 user:pass。"""
        u = self.e_auth_user.get().strip()
        p = self.e_auth_pass.get().strip()
        return "%s:%s" % (u, p) if u else ""

    def _mode_change(self):
        self.gen_script()

    # ---------------- 用户页
    def _build_users(self):
        f = self.tab_users
        f.columnconfigure(0, weight=1)
        f.rowconfigure(2, weight=1)

        ttk.Label(f, text="每个用户 = 一组“用户名:密码”。白名单按“服务端暴露端口”做正则匹配，"
                          "空表示不限制（能挂任意端口）。",
                  foreground=BLUE).grid(row=0, column=0, sticky="w", padx=14, pady=(14, 4))
        ttk.Label(f, text="示例：0\\.0\\.0\\.0:22\\d\\d   → 只允许挂 2200-2299 号暴露端口",
                  foreground=GRAY).grid(row=1, column=0, sticky="w", padx=14)

        self.tbl_users = UsersTable(f, on_change=self.gen_script)
        self.tbl_users.grid(row=2, column=0, sticky="nsew", padx=14, pady=8)

        bar = ttk.Frame(f)
        bar.grid(row=3, column=0, sticky="w", padx=14, pady=(0, 14))
        ttk.Button(bar, text="写入本机 users.json", width=18,
                   command=self.save_users_file).pack(side="left")
        self.btn_hot_users = ttk.Button(bar, text="应用到服务器（不断线）", width=21,
                                        command=self.apply_users_hot)
        self.btn_hot_users.pack(side="left", padx=8)
        ttk.Button(bar, text="上传全部配置（会重启）", width=21,
                   command=self.apply_config_ssh).pack(side="left")
        ttk.Button(bar, text="查看部署状态", width=14,
                   command=self.show_status).pack(side="left", padx=8)
        self.lbl_json = ttk.Label(bar, text="", foreground=GRAY)
        self.lbl_json.pack(side="left", padx=10)

    # ---------------- 试跑页
    def _build_run(self):
        f = self.tab_run
        f.columnconfigure(0, weight=1)
        f.rowconfigure(2, weight=1)

        bar = ttk.Frame(f)
        bar.grid(row=0, column=0, sticky="w", padx=14, pady=(14, 4))
        ttk.Button(bar, text="在本机启动服务端", width=18, command=self.start_local).pack(side="left")
        ttk.Button(bar, text="停止", width=8, command=self.stop_local).pack(side="left", padx=6)
        ttk.Button(bar, text="检查端口", width=10, command=self.check_port).pack(side="left")
        self.lbl_state = ttk.Label(bar, text="未启动", foreground=GRAY)
        self.lbl_state.pack(side="left", padx=10)

        ttk.Label(f, text="这里只在 Windows 上临时验证配置；正式使用请部署到 Linux 服务器（页①）。",
                  foreground=GRAY).grid(row=1, column=0, sticky="w", padx=14, pady=(0, 6))

        self.txt_log = tk.Text(f, height=18, font=FONT, bg="#FBFBFC", relief="solid",
                               borderwidth=1, wrap="none")
        self.txt_log.grid(row=2, column=0, sticky="nsew", padx=14, pady=(0, 14))

    # ---------------- 逻辑
    def auth_text(self):
        if self.v_mode.get() == "single":
            return self.auth_string()
        rows = self.tbl_users.data if hasattr(self, "tbl_users") else []
        if not rows:
            return ""
        return "多用户 %d 个" % len(rows)

    def users_json_text(self):
        obj = {}
        rows = self.tbl_users.data if hasattr(self, "tbl_users") else []
        for u, p, a in rows:
            obj["%s:%s" % (u, p)] = [x.strip() for x in a.split(",") if x.strip()] or [""]
        return json.dumps(obj, ensure_ascii=False, indent=2)

    def gen_script(self):
        if not hasattr(self, "txt_dep"):
            return
        port = self.e_port.get().strip() or "8080"
        mode = self.v_mode.get()
        auth = self.auth_string() or "user:pass"
        if mode == "multi":
            auth_line = "ExecStart=%s server -p %s --reverse --authfile %s --keepalive 15s" % (
                BIN_PATH, port, USERS_PATH)
            users_block = "\nsudo tee %s >/dev/null <<'JSON'\n%s\nJSON\n" % (
                USERS_PATH, self.users_json_text())
        else:
            auth_line = "ExecStart=%s server -p %s --reverse --auth %s --keepalive 15s" % (
                BIN_PATH, port, auth)
            users_block = ""

        script = """set -e
# ---- 1 安装 chisel ----
sudo mkdir -p /opt/chisel
if [ ! -x {bin} ]; then
  echo "下载 chisel ..."
  sudo curl -fL -o /tmp/chisel.gz https://ghfast.top/https://github.com/jpillora/chisel/releases/download/v1.12.0/chisel_1.12.0_linux_amd64.gz
  sudo gunzip -f /tmp/chisel.gz
  sudo mv /tmp/chisel {bin}
  sudo chmod +x {bin}
fi
# ---- 2 用户 / 认证 ----
{users}
# ---- 3 systemd ----
sudo tee {unit} >/dev/null <<'EOF'
[Unit]
Description=NexusLink chisel relay
After=network.target

[Service]
{auth_line}
Restart=always
RestartSec=3
LimitNOFILE=65535

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable chisel-server >/dev/null 2>&1
sudo systemctl restart chisel-server
sleep 1
sudo systemctl --no-pager --lines=8 status chisel-server || true
ss -lntp | grep {port} || true
echo "完成：服务端在 {port} 监听，认证方式 = {mode_cn}"
""".format(bin=BIN_PATH, unit=UNIT_PATH, auth_line=auth_line, users=users_block,
           port=port, mode_cn=("多用户" if mode == "multi" else "单用户"))
        self.txt_dep.delete("1.0", "end")
        self.txt_dep.insert("1.0", script)

    def copy_script(self):
        try:
            self.clipboard_clear()
            self.clipboard_append(self.txt_dep.get("1.0", "end-1c"))
            self.log("[√] 脚本已复制")
        except Exception as e:
            self.log("[!] 复制失败：%s" % e)

    def save_script(self):
        p = filedialog.asksaveasfilename(defaultextension=".sh", initialfile="deploy-chisel.sh",
                                         filetypes=[("Shell", "*.sh")])
        if not p:
            return
        try:
            with open(p, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(self.txt_dep.get("1.0", "end-1c"))
            self.log("[√] 已保存 %s" % p)
        except Exception as e:
            self.log("[!] 保存失败：%s" % e)

    def save_users_file(self):
        p = os.path.join(app_dir(), "users.json")
        try:
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(self.users_json_text() + "\n")
            self.lbl_json.configure(text="已写入 %s" % p, foreground=GREEN)
            self.log("[√] users.json 已写入")
        except Exception as e:
            messagebox.showerror("写入失败", str(e))

    def check_port(self):
        host = self.e_host.get().strip() or "127.0.0.1"
        try:
            port = int(self.e_port.get().strip() or 8080)
        except Exception:
            port = 8080
        ok, err = tcp_open(host, port, 3)
        self.log("[%s] %s:%s %s" % ("√" if ok else "X", host, port, "可连接" if ok else err))
        messagebox.showinfo("端口检查", "%s:%s %s" % (host, port, "可以连接" if ok else "不通\n" + err))

    # ---------------- 远程部署 / 上传配置
    def deploy_ssh(self):
        host = self.e_host.get().strip()
        user = self.e_sshuser.get().strip() or "root"
        pwd = self.e_sshpass.get()
        if not host or not pwd:
            messagebox.showinfo("提示", "远程部署需要填服务器 IP、SSH 用户和密码；\n只想手动部署就复制脚本到服务器执行。")
            return
        if not self._config_ok():
            return
        if not messagebox.askyesno("确认部署",
                                   "将把 chisel 和 systemd 配置写到 %s，并重启 chisel-server。\n\n"
                                   "重启会断开当前已建立的隧道（两端会自动重连）。继续？" % host):
            return
        self.save_cfg()
        self._start_deploy(host, user, pwd, True)

    def apply_config_ssh(self):
        """只把当前配置推到服务器并重启服务，不重装 chisel 二进制。"""
        host = self.e_host.get().strip()
        user = self.e_sshuser.get().strip() or "root"
        pwd = self.e_sshpass.get()
        if not host or not pwd:
            messagebox.showinfo("提示", "上传配置需要填服务器 IP、SSH 用户和密码")
            return
        if not self._config_ok():
            return
        if not messagebox.askyesno(
                "上传配置到服务器",
                "把当前配置推到 %s 并重启 chisel-server？\n\n"
                "· 认证：%s\n"
                "· 监听端口：%s\n"
                "· 不重装 chisel，只更新配置和 systemd\n\n"
                "重启会断开当前隧道（客户端会自动重连）。"
                % (host, self.auth_text(), self.e_port.get().strip())):
            return
        self.save_cfg()
        self._start_deploy(host, user, pwd, False)

    # ---------------- 热更新用户（在线不断线）
    def apply_users_hot(self):
        """只把 users.json 推到服务器，让 chisel 自己热重载用户表。

        chisel 1.10+ 会监听 --authfile 指向的文件，文件一变就地重载，
        已建立的隧道保持不动 —— 所以在用的用户不会掉线，
        新增 / 删除用户、改密码立即生效。
        """
        host = self.e_host.get().strip()
        user = self.e_sshuser.get().strip() or "root"
        pwd = self.e_sshpass.get()
        if not host or not pwd:
            messagebox.showinfo("提示", "热更新需要填服务器 IP 和 SSH 密码。\n"
                                        "不填就先用【生成部署脚本】手动改 users.json。")
            return
        if self.v_mode.get() != "multi":
            messagebox.showinfo("提示", "热更新只对「多用户（users.json）」有效。\n\n"
                                        "单用户（--auth）的密码写在 systemd 启动参数里，"
                                        "改了必须重启。\n"
                                        "可先点【上传全部配置（会重启）】切成多用户，"
                                        "以后改用户就能不断线生效。")
            return
        if not self._config_ok():
            return
        if not messagebox.askyesno(
                "应用到服务器（不断线）",
                "把 %d 个用户推到 %s，让 chisel 热重载？\n\n"
                "· 不重启服务，正在使用的隧道不会中断\n"
                "· 新增 / 删除用户、改密码立即生效\n"
                "· 监听端口和 systemd 完全不动"
                % (len(self.tbl_users.data), host)):
            return
        self._hot_buttons("disabled")
        self.nb.select(2)
        self.log("[*] 开始热更新用户表（服务不重启）")
        threading.Thread(target=self._hot_work, args=(host, user, pwd), daemon=True).start()

    def _hot_buttons(self, state):
        def go():
            for b in (getattr(self, "btn_hot", None), getattr(self, "btn_hot_users", None)):
                if b is not None:
                    b.configure(state=state)
        try:
            self.after(0, go)
        except Exception:
            pass

    def _hot_work(self, host, user, pwd):
        try:
            import paramiko
        except Exception as e:
            self.log("[X] 缺少 paramiko：%s" % e)
            self._hot_buttons("normal")
            return
        port = int(self.e_sshport.get().strip() or 22)
        sport = self.e_port.get().strip() or "8080"
        cli = paramiko.SSHClient()
        cli.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        try:
            self.log("[*] 连接 %s@%s:%d ..." % (user, host, port))
            cli.connect(host, port=port, username=user, password=pwd, timeout=12,
                        allow_agent=False, look_for_keys=False)
            self.log("[√] SSH 已连接（本次不重启服务）")

            def run(cmd, note="", show=True):
                _in, out, err = cli.exec_command(cmd, timeout=30)
                o = out.read().decode("utf-8", "replace").strip()
                e = err.read().decode("utf-8", "replace").strip()
                if note:
                    self.log("[*] %s" % note)
                if show:
                    for line in (o or "").splitlines()[-4:]:
                        self.log("    " + line)
                    for line in (e or "").splitlines()[-3:]:
                        self.log("    ! " + line)
                return o, e

            # 1) 确认服务端确实是 authfile 模式，否则热更新无从谈起
            unit, _ = run("systemctl show -p ExecStart --value chisel-server", show=False)
            self.log("[*] 服务端启动参数：%s" % ((unit or "").strip()[:140] or "(取不到)"))
            if "--authfile" not in (unit or ""):
                self.log("[!] 服务端当前不是多用户模式（没有 --authfile）")
                self.log("    先点【上传全部配置（会重启）】切到多用户，之后改用户就能不断线生效。")
                cli.close()
                return

            # 2) 本地先校验一遍 JSON，坏数据绝不推上去
            text = self.users_json_text() + "\n"
            try:
                json.loads(text)
            except Exception as e:
                self.log("[X] 本地用户表不是合法 JSON：%s" % e)
                cli.close()
                return

            # 3) 先写 .new → 服务器上再校验 → 原子 mv 覆盖
            tmp = USERS_PATH + ".new"
            sftp = cli.open_sftp()
            with sftp.file(tmp, "w") as fh:
                fh.write(text)
            sftp.close()
            run("chmod 600 %s" % tmp, show=False)
            chk, _ = run("python3 -c \"import json;json.load(open('%s'));print('JSON_OK')\""
                         % tmp, show=False)
            if "JSON_OK" not in (chk or ""):
                self.log("[X] 服务器端 JSON 校验没过，已放弃替换（原 users.json 没动）")
                run("rm -f %s" % tmp, show=False)
                cli.close()
                return
            run("cp -a %s %s.bak 2>/dev/null; mv -f %s %s"
                % (USERS_PATH, USERS_PATH, tmp, USERS_PATH),
                "原子替换 users.json（旧文件留下 .bak）")

            # 4) 等 chisel 自己发现文件变了并重载
            self.log("[*] 等 chisel 热重载（最多 8 秒）…")
            ok_reload = False
            for _i in range(8):
                time.sleep(1)
                o2, _e2 = run(
                    "journalctl -u chisel-server -n 40 --no-pager 2>/dev/null "
                    "| grep -i 'reloaded from' | tail -1", show=False)
                if "reload" in (o2 or "").lower():
                    ok_reload = True
                    self.log("    " + (o2 or "").strip())
                    break
            live, _ = run("systemctl is-active chisel-server", show=False)
            live = (live or "").strip()
            self.log("[%s] 服务状态：%s（热更新不会重启它）"
                     % ("√" if live == "active" else "!", live or "?"))
            n = len(self.tbl_users.data)
            if ok_reload:
                self.log("[√] 已热重载 %d 个用户，在线隧道没有断开" % n)
            else:
                self.log("[!] 日志里没抓到 “reloaded from”，可能是 journal 权限或版本差异")
                self.log("    下面用新凭据实际连一次确认；连不上再点【上传全部配置（会重启）】")

            # 5) 用第一组新凭据真连一次（连上就挂起，2.5 秒后杀掉）
            probe = self.probe_auth(host, sport)
            if probe is True:
                self.log("[√] 认证探测通过：用户表现在是生效的")
            elif probe is False:
                self.log("[!] 认证探测失败：新凭据被拒，看上面的输出")
            cli.close()
            self.log("[√] 完成。客户端（NexusLink.exe）用新用户直接连即可")
        except Exception as e:
            self.log("[X] 热更新失败：%s" % e)
        finally:
            self._hot_buttons("normal")

    def probe_auth(self, host, port, seconds=3):
        """用内置 chisel 客户端带第一组凭据连一次，判断新用户是否可用。

        返回 True 可用 / False 被拒 / None 没法测。
        """
        exe = res_path("chisel.exe")
        rows = self.tbl_users.data if hasattr(self, "tbl_users") else []
        if not exe or not rows:
            self.log("[*] 没有本地 chisel 或用户表为空，跳过认证探测")
            return None
        u, p = rows[0][0], rows[0][1]
        cmd = [exe, "client", "--auth", "%s:%s" % (u, p),
               "http://%s:%s" % (host, port)]
        try:
            pr = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True, encoding="utf-8", errors="replace",
                                  creationflags=CREATE_NO_WINDOW)
            try:
                out, _ = pr.communicate(timeout=seconds)
            except subprocess.TimeoutExpired:
                pr.kill()
                out, _ = pr.communicate()
            out = (out or "").strip()
            self.log("[*] 认证探测（%s）→ %s"
                     % (u, out.replace("\n", " / ")[:220] or "连上并保持（正常）"))
            low = out.lower()
            if "401" in low or "invalid auth" in low or "unauthorized" in low:
                return False
            if "connected" in low and "connection error" not in low:
                return True
            # 被拒/超时/还没连上都没有证据，不硬判成功
            return None
        except Exception as e:
            self.log("[!] 认证探测没跑起来：%s" % e)
            return None

    # ---------------- 部署状态（只读体检）
    def show_status(self):
        host = self.e_host.get().strip()
        user = self.e_sshuser.get().strip() or "root"
        pwd = self.e_sshpass.get()
        if not host or not pwd:
            messagebox.showinfo(
                "查看部署状态",
                "需要填服务器 IP 和 SSH 密码。\n\n"
                "状态是 SSH 到服务器上读 systemd / 端口 / journal 会话，全程只读，不改任何文件。")
            return
        self.save_cfg()
        self._status_buttons("disabled")
        self.lbl_status.configure(text="正在读取 %s 的部署状态…" % host, foreground=BLUE)
        self.log("[*] 查看部署状态：%s@%s" % (user, host))
        threading.Thread(target=self._status_work, args=(host, user, pwd), daemon=True).start()

    def _status_buttons(self, state):
        def go():
            b = getattr(self, "btn_status", None)
            if b is not None:
                b.configure(state=state)
        try:
            self.after(0, go)
        except Exception:
            pass

    def _status_work(self, host, user, pwd):
        """SSH 上去把部署状态采一遍。只读命令，不写文件、不重启服务。"""
        try:
            sshport = int(self.e_sshport.get().strip() or 22)
        except Exception:
            sshport = 22
        sport = self.e_port.get().strip() or "8080"
        try:
            import paramiko
        except Exception as e:
            self.statusq.put(("fail", "缺少 paramiko：%s" % e))
            return
        cli = paramiko.SSHClient()
        cli.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        try:
            cli.connect(host, port=sshport, username=user, password=pwd, timeout=12,
                        allow_agent=False, look_for_keys=False)
        except Exception as e:
            self.statusq.put(("fail", "SSH 连接失败（%s@%s:%d）：%s" % (user, host, sshport, e)))
            return

        def run(cmd):
            try:
                _i, o, e = cli.exec_command(cmd, timeout=30)
                out = o.read().decode("utf-8", "replace")
                err = e.read().decode("utf-8", "replace")
                return (out + "\n" + err).strip()
            except Exception:
                return ""

        items, bad = [], []

        def add(group, key, val, level="info"):
            items.append((group, key, str(val), level))
            if level == "bad":
                bad.append("%s %s" % (key, val))

        try:
            # ---- systemd 服务
            active_raw = run("systemctl is-active chisel-server 2>&1")
            missing = ("could not be found" in active_raw or "not-found" in active_raw
                       or "No such file" in active_raw)
            act = "unknown"
            for ln in active_raw.splitlines():
                ln = ln.strip()
                if ln and " " not in ln and "." not in ln:
                    act = ln
                    break

            if missing:
                add("服务", "部署状态", "服务器上还没有 chisel-server（systemd 单元不存在）", "bad")
                add("服务", "下一步", "点【一键远程部署（含安装）】，或把生成的脚本粘到服务器执行", "info")
            else:
                act_map = {"active": ("active（运行中）", "ok"),
                           "activating": ("activating（正在启动）", "bad"),
                           "reloading": ("reloading（重载中）", "info"),
                           "inactive": ("inactive（已停止）", "bad"),
                           "failed": ("failed（启动失败）", "bad"),
                           "deactivating": ("deactivating（正在停止）", "bad")}
                txt, lvl = act_map.get(act, ("%s" % act, "bad"))
                add("服务", "systemd 状态", txt, lvl)

                ena = run("systemctl is-enabled chisel-server 2>&1").splitlines()
                ena = ena[0].strip() if ena else "unknown"
                add("服务", "开机自启",
                    "enabled（已设开机自启）" if ena == "enabled" else "%s（重启机器后不会自动起）" % ena,
                    "ok" if ena == "enabled" else "bad")

                meta = {}
                for ln in run("systemctl show chisel-server -p ActiveEnterTimestamp "
                              "-p NRestarts -p MainPID 2>/dev/null").splitlines():
                    if "=" in ln:
                        k, _s, v = ln.partition("=")
                        meta[k.strip()] = v.strip()
                pid = meta.get("MainPID", "")
                pid = pid if (pid.isdigit() and pid != "0") else ""
                nres = meta.get("NRestarts", "?")
                started = meta.get("ActiveEnterTimestamp", "") or "-"
                if pid:
                    ps = run("ps -o etime=,rss= -p %s 2>/dev/null" % pid).split()
                    up = ps[0] if ps else "-"
                    rss = ("%.1f MB" % (int(ps[1]) / 1024.0)) if len(ps) > 1 and ps[1].isdigit() else "-"
                    add("服务", "运行时长", "%s（PID %s，内存 %s）" % (up, pid, rss), "info")
                else:
                    add("服务", "进程", "没有主进程（服务未运行）", "bad")
                add("服务", "启动时间", started, "info")
                add("服务", "重启次数", "%s 次%s" % (nres, "（频繁重启要查日志）"
                                                if nres.isdigit() and int(nres) > 5 else ""),
                    "bad" if nres.isdigit() and int(nres) > 5 else "info")

            # ---- 二进制与版本
            braw = run("test -x %s && echo EXE || echo NOEXE" % BIN_PATH)
            # 注意 NOEXE 里也含 "EXE"，不能直接用 in 判断
            has_bin = "NOEXE" not in braw and "EXE" in braw
            add("程序", "chisel 二进制",
                ("%s（可执行）" % BIN_PATH) if has_bin else "%s 不存在或不可执行" % BIN_PATH,
                "ok" if has_bin else "bad")
            if has_bin:
                ver = run("%s --version 2>&1 | head -1" % BIN_PATH).strip()
                if ver and "chisel" not in ver.lower():
                    ver = "chisel " + ver
                add("程序", "版本", ver or "(取不到版本号)", "info" if ver else "bad")

            # ---- 认证与启动参数
            execs = run("systemctl show chisel-server -p ExecStart --value 2>/dev/null").strip()
            if execs:
                if "--authfile" in execs:
                    mode = "多用户（--authfile %s）" % USERS_PATH
                    mlvl = "ok"
                elif "--auth" in execs:
                    mode = "单用户（--auth，改密码需重启）"
                    mlvl = "info"
                else:
                    mode = "没有认证参数（任何人都能挂上来）"
                    mlvl = "bad"
                add("认证", "模式", mode, mlvl)
                if "--reverse" not in execs:
                    add("认证", "反向隧道", "启动参数里没有 --reverse，客户端无法发布端口", "bad")
                else:
                    add("认证", "反向隧道", "--reverse 已开启", "ok")

            # ---- 监听端口
            listen_raw = run("ss -lntp 2>/dev/null | grep chisel")
            ports = []
            for ln in listen_raw.splitlines():
                sp = ln.split()
                if len(sp) >= 4 and ":" in sp[3]:
                    ports.append(sp[3].rsplit(":", 1)[1])
            ports = sorted(set(ports), key=lambda x: int(x) if x.isdigit() else 0)
            has_main = sport in ports
            rev = [p for p in ports if p != sport]
            if has_main:
                add("网络", "主端口 %s" % sport, "监听中（chisel）", "ok")
            else:
                add("网络", "主端口 %s" % sport,
                    "没在监听%s" % ("（当前监听：%s）" % " ".join(ports) if ports else ""), "bad")
            if rev:
                show = " ".join(rev[:10]) + (" … 共 %d 个" % len(rev) if len(rev) > 10 else "")
                add("网络", "反向端口", "%s（远端挂上来的）" % show, "info")
            else:
                add("网络", "反向端口", "当前没有内网侧发布端口（只有主端口）", "info")

            try:
                ok_pub, err_pub = tcp_open(host, int(sport), 4)
            except Exception as e:
                ok_pub, err_pub = False, str(e)
            add("网络", "公网可达", "可以连接（云防火墙 / 安全组已放行）" if ok_pub
                else "连不上：%s（安全组没放行 %s？）" % (err_pub, sport),
                "ok" if ok_pub else "bad")

            # ---- 在线连接
            est_raw = run("ss -tnH state established '( sport = :%s )' 2>/dev/null | wc -l" % sport)
            try:
                est = int(est_raw.strip().splitlines()[-1])
            except Exception:
                est = -1
            add("在线", "已建立连接", ("%d 条（每个内网侧/控制侧各占 1 条）" % est) if est >= 0
                else "取不到（ss 无权限或版本差异）", "info" if est >= 0 else "bad")

            peers = run("ss -tnH state established '( sport = :%s )' 2>/dev/null "
                        "| awk '{print $5}' | head -6" % sport)
            peers = [p for p in peers.splitlines() if p.strip()]
            if peers:
                add("在线", "对端地址", "、".join(peers), "info")

            sess = run("journalctl -u chisel-server -n 1500 --no-pager 2>/dev/null "
                       "| grep -E 'session#[0-9]+: (Open|Closed)' | tail -6")
            sess_lines = []
            for ln in sess.splitlines():
                m = re.search(r"session#(\d+):\s*(Open|Closed)", ln)
                if not m:
                    continue
                parts = ["session#%s" % m.group(1)]
                if m.group(2) != "Open":
                    parts.append("(%s)" % m.group(2))
                mu = re.search(r"user=(\S+)", ln)
                ma = re.search(r"addr=([^\s)]+)", ln)
                if mu:
                    parts.append(mu.group(1))
                if ma:
                    parts.append(ma.group(1))
                sess_lines.append(" ".join(parts))
            if sess_lines:
                add("在线", "最近会话", " ｜ ".join(sess_lines[-3:]), "info")
            else:
                add("在线", "最近会话", "日志里没有会话记录（可能刚重启或 journal 被清）", "info")

            # ---- 用户表
            uraw = run("python3 -c \"import json;d=json.load(open('%s'));"
                       "print(len(d));print(','.join(sorted(d.keys())))\" 2>&1" % USERS_PATH)
            ulines = [x.strip() for x in uraw.splitlines() if x.strip()]
            if ulines and ulines[0].isdigit():
                n_u = int(ulines[0])
                names = ulines[1] if len(ulines) > 1 else ""
                add("认证", "用户表", "%d 个用户：%s" % (n_u, names or "-"), "ok")
            elif "--authfile" in execs:
                add("认证", "用户表", "读不到 %s（%s）" % (USERS_PATH, (ulines[0][:60] if ulines else "空")),
                    "bad")
            else:
                add("认证", "用户表",
                    "单用户模式没有 users.json（凭据写在 systemd 的 --auth 里）", "info")

            # ---- 文件
            fraw = run("for p in %s %s %s; do if [ -e \"$p\" ]; then stat -c '%%n|%%s|%%A' \"$p\"; "
                       "else echo \"$p|MISS|\"; fi; done" % (BIN_PATH, USERS_PATH, UNIT_PATH))
            for ln in fraw.splitlines():
                parts = ln.split("|")
                if len(parts) < 3:
                    continue
                path, size, perm = parts[0], parts[1], parts[2]
                if size == "MISS":
                    if path == BIN_PATH:
                        add("文件", "chisel", "缺失：%s（会让服务起不来）" % path, "bad")
                    elif path == USERS_PATH and "--authfile" not in execs:
                        add("文件", "users.json", "单用户模式不使用（认证写在各 systemd 参数里）", "info")
                    else:
                        add("文件", path.rsplit("/", 1)[-1], "缺失：%s" % path, "info")
                else:
                    try:
                        n = int(size)
                        if n < 1024:
                            kb = "%d B" % n
                        elif n < 1024 * 1024:
                            kb = "%.0f KB" % (n / 1024.0)
                        else:
                            kb = "%.1f MB" % (n / 1024.0 / 1024.0)
                    except Exception:
                        kb = "%s B" % size
                    add("文件", path.rsplit("/", 1)[-1], "%s · %s · %s" % (perm, kb, path), "ok")

            ka = run("systemctl cat chisel-server 2>/dev/null "
                     "| grep -o -- '--keepalive [0-9]*s' | head -1")
            mk = re.search(r"--keepalive\s+(\d+)s", ka or "")
            if mk:
                sec = int(mk.group(1))
                if sec > 60:
                    note, lvl = "（偏大：掉线后端口回收很慢，建议 15s）", "bad"
                elif sec >= 30:
                    note, lvl = "（还能再快点：新部署会写成 15s）", "info"
                else:
                    note, lvl = "（掉线后按此间隔判定并回收端口）", "ok"
                add("服务", "keepalive", "%d 秒%s" % (sec, note), lvl)
            else:
                add("服务", "keepalive", "未显式设置（chisel 默认 25s，掉线回收稍慢）", "info")

            # ---- 系统资源
            sysout = run(
                "echo \"OS=$(. /etc/os-release 2>/dev/null; echo $PRETTY_NAME)\"; "
                "echo \"KERNEL=$(uname -r)\"; echo \"CPU=$(nproc)\"; "
                "echo \"UP=$(uptime -p 2>/dev/null)\"; echo \"LOAD=$(cut -d' ' -f1-3 /proc/loadavg)\"; "
                "echo \"MEM=$(free -m | sed -n 2p)\"; echo \"DISK=$(df -h / | tail -1)\"; "
                "echo \"NOW=$(date '+%F %T %Z')\"")
            info = {}
            for ln in sysout.splitlines():
                if "=" in ln:
                    k, _s, v = ln.partition("=")
                    info[k.strip()] = v.strip()
            osname = info.get("OS", "").strip('"') or "Linux"
            add("系统", "操作系统", "%s ｜ 内核 %s ｜ %s 核" %
                (osname, info.get("KERNEL", "?"), info.get("CPU", "?")), "info")
            add("系统", "运行时间", info.get("UP", "-").replace("up ", "") or "-", "info")
            add("系统", "负载", info.get("LOAD", "-"), "info")
            mem = info.get("MEM", "")
            if mem:
                f2 = mem.split()
                if len(f2) >= 3:
                    add("系统", "内存", "已用 %s / %s MB" % (f2[2], f2[1]), "info")
            disk = info.get("DISK", "")
            if disk:
                d = disk.split()
                if len(d) >= 6:
                    add("系统", "磁盘 /", "%s 中已用 %s（%s）" % (d[1], d[2], d[4]), "info")
            add("系统", "服务器时间", info.get("NOW", "-"), "info")

        finally:
            try:
                cli.close()
            except Exception:
                pass

        ok_all = not bad
        self.statusq.put(("ok", {"host": host, "sport": sport, "items": items,
                                 "bad": bad, "ok_all": ok_all}))

    def _status_done(self, kind, payload):
        self._status_buttons("normal")
        if kind == "fail":
            self.lbl_status.configure(text="检查失败：%s" % payload, foreground=RED)
            self.log("[X] 状态检查失败：%s" % payload)
            messagebox.showerror("查看部署状态", payload)
            return

        host, sport = payload["host"], payload["sport"]
        items, bad, ok_all = payload["items"], payload["bad"], payload["ok_all"]

        for g, k, v, _l in items:
            self.log("    [%s] %s = %s" % (g, k, v))
        if ok_all:
            self.log("[√] 部署状态正常：服务在跑、端口在听、公网可达")
            self.lbl_status.configure(
                text="上次检查 %s · 运行正常 · 监听 %s · 已建立连接 %s"
                     % (time.strftime("%H:%M:%S"), sport,
                        next((v.split("（")[0] for g, k, v, _l in items if k == "已建立连接"), "?")),
                foreground=GREEN)
        else:
            self.log("[!] 发现 %d 处问题：%s" % (len(bad), "；".join(bad)))
            self.lbl_status.configure(
                text="上次检查 %s · 发现 %d 处问题：%s"
                     % (time.strftime("%H:%M:%S"), len(bad), "；".join(bad))[:120],
                foreground=RED)

        if self.status_win is not None:
            try:
                self.status_win.destroy()
            except Exception:
                pass
            self.status_win = None
        dlg = StatusDialog(self, "服务端部署状态 · %s:%s" % (host, sport),
                           items, ok_all,
                           note="检查时间 %s" % time.strftime("%Y-%m-%d %H:%M:%S"),
                           on_refresh=self.show_status)
        self.status_win = dlg

    def _config_ok(self):
        if self.v_mode.get() == "single":
            u = self.e_auth_user.get().strip()
            p = self.e_auth_pass.get().strip()
            if not u or not p:
                messagebox.showwarning("认证不完整", "单用户模式：用户和密码都要填")
                return False
            if ":" in u + p or " " in u + p:
                messagebox.showwarning("认证格式", "用户 / 密码不能含空格和冒号")
                return False
        else:
            rows = self.tbl_users.data
            if not rows:
                messagebox.showwarning("没有用户", "多用户模式至少要有 1 个用户")
                return False
            for u, p, _a in rows:
                if not u or not p:
                    messagebox.showwarning("用户不完整", "用户名和密码都要填")
                    return False
        try:
            int(self.e_port.get().strip())
        except Exception:
            messagebox.showwarning("端口不对", "监听端口要是数字")
            return False
        return True

    def _start_deploy(self, host, user, pwd, reinstall):
        (self.btn_deploy if reinstall else self.btn_apply).configure(state="disabled")
        self.nb.select(2)
        self.log("[*] %s" % ("一键远程部署" if reinstall else "上传配置到服务器"))
        threading.Thread(target=self._deploy_work,
                         args=(host, user, pwd, reinstall), daemon=True).start()

    def _deploy_work(self, host, user, pwd, reinstall=True):
        try:
            import paramiko
        except Exception as e:
            self.log("[X] 缺少 paramiko：%s" % e)
            self.after(0, lambda: (self.btn_deploy.configure(state="normal"),
                                   self.btn_apply.configure(state="normal")))
            return
        port = int(self.e_sshport.get().strip() or 22)
        sport = self.e_port.get().strip() or "8080"
        self.log("[*] 连接 %s@%s:%d ..." % (user, host, port))
        cli = paramiko.SSHClient()
        cli.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        try:
            cli.connect(host, port=port, username=user, password=pwd, timeout=12,
                        allow_agent=False, look_for_keys=False)
            self.log("[√] SSH 已连接")

            def run(cmd, note=""):
                _in, out, err = cli.exec_command(cmd, timeout=40)
                o = out.read().decode("utf-8", "replace").strip()
                e = err.read().decode("utf-8", "replace").strip()
                if note:
                    self.log("[*] %s" % note)
                if o:
                    for line in o.splitlines()[-6:]:
                        self.log("    " + line)
                if e:
                    for line in e.splitlines()[-4:]:
                        self.log("    ! " + line)
                return o, e

            # 1) 二进制（只有“一键部署”才处理）
            if reinstall:
                o, _ = run("test -x %s && echo HAVE || echo MISS" % BIN_PATH, "检查 chisel")
                if "MISS" in o:
                    local_bin = res_path("chisel_linux_amd64")
                    run("mkdir -p /opt/chisel")
                    if local_bin:
                        self.log("[*] 上传本机 chisel_linux_amd64 (%d KB)"
                                 % (os.path.getsize(local_bin) // 1024))
                        sftp = cli.open_sftp()
                        sftp.put(local_bin, "/tmp/chisel_nx")
                        sftp.close()
                        run("mv /tmp/chisel_nx %s && chmod +x %s" % (BIN_PATH, BIN_PATH))
                    else:
                        run("curl -fL -o /tmp/c.gz https://ghfast.top/https://github.com/jpillora/chisel/"
                            "releases/download/v1.12.0/chisel_1.12.0_linux_amd64.gz && "
                            "gunzip -f /tmp/c.gz && mv /tmp/c %s && chmod +x %s" % (BIN_PATH, BIN_PATH),
                            "服务器上直接下载 chisel")
            else:
                o, _ = run("test -x %s && echo HAVE || echo MISS" % BIN_PATH, "检查 chisel")
                if "MISS" in o:
                    self.log("[X] 服务器上还没有 chisel，请先点【一键远程部署（含安装）】")
                    cli.close()
                    return

            # 2) 用户/认证
            if self.v_mode.get() == "multi":
                run("mkdir -p /opt/chisel")
                sftp = cli.open_sftp()
                with sftp.file(USERS_PATH, "w") as fh:
                    fh.write(self.users_json_text() + "\n")
                sftp.close()
                run("chmod 600 %s" % USERS_PATH)
                auth_line = ("ExecStart=%s server -p %s --reverse --authfile %s --keepalive 15s"
                             % (BIN_PATH, sport, USERS_PATH))
                self.log("[√] users.json 已写入（%d 个用户）" % len(self.tbl_users.data))
            else:
                auth_line = "ExecStart=%s server -p %s --reverse --auth %s --keepalive 15s" % (
                    BIN_PATH, sport, self.auth_string())
                self.log("[√] 单用户认证已更新")

            # 3) systemd
            unit = """[Unit]
Description=NexusLink chisel relay
After=network.target

[Service]
%s
Restart=always
RestartSec=3
LimitNOFILE=65535

[Install]
WantedBy=multi-user.target
""" % auth_line
            sftp = cli.open_sftp()
            with sftp.file("/tmp/chisel-nx.service", "w") as fh:
                fh.write(unit)
            sftp.close()
            run("mv /tmp/chisel-nx.service %s" % UNIT_PATH, "写入 systemd")
            run("systemctl daemon-reload && systemctl enable chisel-server >/dev/null 2>&1; "
                "systemctl restart chisel-server", "重启服务")
            time.sleep(1.5)
            run("systemctl is-active chisel-server", "服务状态")
            run("ss -lntp | grep %s || true" % sport, "监听检查")
            cli.close()
            ok, err = tcp_open(host, int(sport), 4)
            self.log("[%s] 从本机验证 %s:%s → %s" % ("√" if ok else "X", host, sport,
                                                    "可连接" if ok else err))
            self.log("[√] 完成。客户端认证：%s" % self.auth_text())
            self.log("[*] 客户端（NexusLink.exe）用同样的 用户/密码 挂上来即可")
        except Exception as e:
            self.log("[X] 失败：%s" % e)
        finally:
            self.after(0, lambda: (self.btn_deploy.configure(state="normal"),
                                   self.btn_apply.configure(state="normal")))

    # ---------------- 本机试跑
    def start_local(self):
        if self.proc and self.proc.poll() is None:
            return
        exe = res_path("chisel.exe")
        if not exe:
            messagebox.showerror("缺少文件", "找不到 chisel.exe")
            return
        port = self.e_port.get().strip() or "8080"
        args = [exe, "server", "-p", port, "--reverse"]
        if self.v_mode.get() == "multi":
            p = os.path.join(app_dir(), "users.json")
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(self.users_json_text() + "\n")
            args += ["--authfile", p]
        else:
            args += ["--auth", self.auth_string()]
        self.log("[*] " + " ".join(args))
        try:
            self.proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        stdin=subprocess.DEVNULL, text=True, encoding="utf-8",
                                        errors="replace", bufsize=1, creationflags=CREATE_NO_WINDOW)
        except Exception as e:
            self.log("[X] 启动失败：%s" % e)
            return
        self.lbl_state.configure(text="运行中 · 监听 %s" % port, foreground=GREEN)

        def pump():
            for line in self.proc.stdout:
                self.logq.put(line.rstrip("\r\n"))
            self.logq.put("[*] 服务端已退出")

        threading.Thread(target=pump, daemon=True).start()

    def stop_local(self):
        if self.proc and self.proc.poll() is None:
            self.proc.kill()
        self.lbl_state.configure(text="未启动", foreground=GRAY)
        self.log("[-] 已停止")

    # ---------------- 日志
    def log(self, s):
        self.logq.put(s)

    def _drain(self):
        try:
            while True:
                line = self.logq.get_nowait()
                if int(self.txt_log.index("end-1c").split(".")[0]) > 900:
                    self.txt_log.delete("1.0", "200.0")
                self.txt_log.insert("end", line + "\n")
                self.txt_log.see("end")
        except queue.Empty:
            pass
        try:
            while True:
                kind, payload = self.statusq.get_nowait()
                try:
                    self._status_done(kind, payload)
                except Exception as e:
                    self._status_buttons("normal")
                    self.log("[X] 状态结果展示失败：%r" % (e,))
        except queue.Empty:
            pass
        self.after(120, self._drain)

    # ---------------- 已保存的部署目标（多台）
    def _refresh_srv_combo(self):
        try:
            names = [p.get("name") or p.get("host", "") for p in self.srv_list]
            self.cmb_srv.configure(values=names)
            i = self._cur_srv_index()
            self.cmb_srv.set(names[i] if i >= 0 else "")
        except Exception:
            pass

    def _cur_srv_index(self):
        host = self.e_host.get().strip()
        if not host:
            return -1
        port = self.e_sshport.get().strip() or "22"
        user = self.e_sshuser.get().strip() or "root"
        for i, p in enumerate(self.srv_list):
            if (p.get("host") == host and p.get("port") == port
                    and p.get("user") == user):
                return i
        return -1

    def _on_srv_pick(self, _evt=None):
        i = self.cmb_srv.current()
        if not (0 <= i < len(self.srv_list)):
            return
        p = self.srv_list[i]
        for w, val in ((self.e_host, p.get("host", "")),
                       (self.e_sshport, p.get("port", "22")),
                       (self.e_sshuser, p.get("user", "root")),
                       (self.e_sshpass, p.get("pass", ""))):
            w.delete(0, "end")
            w.insert(0, val)
        self.save_cfg()
        self.log("[*] 已切换到服务器：%s（%s@%s:%s）"
                 % (p.get("name") or p.get("host"), p.get("user"),
                    p.get("host"), p.get("port")))

    def save_srv(self):
        host = self.e_host.get().strip()
        if not host:
            messagebox.showinfo("提示", "先在「服务器 IP」里填一台服务器")
            return
        p = {"name": host, "host": host,
             "port": self.e_sshport.get().strip() or "22",
             "user": self.e_sshuser.get().strip() or "root",
             "pass": self.e_sshpass.get() if self.v_rem.get() else ""}
        i = self._cur_srv_index()
        if i >= 0:
            self.srv_list[i] = p
        else:
            self.srv_list.append(p)
        self._refresh_srv_combo()
        self.save_cfg()
        self.log("[*] 已保存服务器 %s（共 %d 台）%s"
                 % (host, len(self.srv_list),
                    "" if self.v_rem.get() else "；未勾选记住密码，密码不落盘"))

    def del_srv(self):
        i = self.cmb_srv.current()
        if not (0 <= i < len(self.srv_list)):
            i = self._cur_srv_index()
        if not (0 <= i < len(self.srv_list)):
            messagebox.showinfo("提示", "先在「已保存服务器」下拉里选一台")
            return
        p = self.srv_list[i]
        if not messagebox.askyesno("删除服务器", "从列表里删掉「%s」？\n（不会动那台服务器上的任何东西）"
                                   % (p.get("host") or p.get("name"))):
            return
        self.srv_list.pop(i)
        self._refresh_srv_combo()
        self.save_cfg()
        self.log("[*] 已从列表删除 %s（共剩 %d 台）" % (p.get("host"), len(self.srv_list)))

    # ---------------- 配置
    def cfg_path(self):
        return os.path.join(app_dir(), "NexusLinkServer.cfg")

    def load_cfg(self):
        p = self.cfg_path()
        d = {}
        if os.path.exists(p):
            try:
                for raw in open(p, encoding="utf-8"):
                    line = raw.strip()
                    if line and not line.startswith("#") and "=" in line:
                        k, v = line.split("=", 1)
                        d[k.strip()] = v.strip()
            except Exception:
                pass
        if d.get("port"):
            self.e_port.delete(0, "end")
            self.e_port.insert(0, d["port"])
        if d.get("mode") in ("multi", "single"):
            self.v_mode.set(d["mode"])
        au, ap = d.get("auth_user", ""), d.get("auth_pass", "")
        if not au and d.get("auth"):
            au, _sp, ap = d.get("auth", "").partition(":")
        if au:
            self.e_auth_user.delete(0, "end")
            self.e_auth_user.insert(0, au)
        if ap:
            self.e_auth_pass.delete(0, "end")
            self.e_auth_pass.insert(0, ap)
        for k, w in (("ssh_host", self.e_host), ("ssh_user", self.e_sshuser), ("ssh_port", self.e_sshport)):
            if d.get(k):
                w.delete(0, "end")
                w.insert(0, d[k])
        # 已保存的多台部署目标；老配置只有一台 ssh_host，自动迁成第一条
        self.srv_list = []
        keys = sorted([k for k in d if re.match(r"^srv\d+$", k or "")],
                      key=lambda k: int(k[3:]))
        for k in keys:
            p = unpack_srv(d.get(k, ""))
            if p["host"]:
                self.srv_list.append(p)
        if not self.srv_list and d.get("ssh_host"):
            self.srv_list.append({"name": d["ssh_host"], "host": d["ssh_host"],
                                  "port": d.get("ssh_port", "22") or "22",
                                  "user": d.get("ssh_user", "root") or "root",
                                  "pass": d.get("ssh_pass", "")})
        self.v_rem.set(d.get("remember", "1") != "0")
        if self.v_rem.get() and d.get("ssh_pass"):
            self.e_sshpass.delete(0, "end")
            self.e_sshpass.insert(0, d["ssh_pass"])
        self._refresh_srv_combo()
        up = os.path.join(app_dir(), "users.json")
        rows = [("nexus", "Nx7pK2026qLm3", ""),
                ("guestA", "Temp8888", "0\\.0\\.0\\.0:32\\d\\d"),
                ("guestB", "Temp9999", "0\\.0\\.0\\.0:42\\d\\d")]
        if os.path.exists(up):
            try:
                obj = json.load(open(up, encoding="utf-8"))
                rows = []
                for k, v in obj.items():
                    u, p2 = (k.split(":", 1) + [""])[:2]
                    rows.append((u, p2, ",".join(v) if isinstance(v, list) else str(v)))
            except Exception:
                pass
        self.tbl_users.set_data(rows)
        self.gen_script()

    def save_cfg(self):
        try:
            with open(self.cfg_path(), "w", encoding="utf-8") as fh:
                fh.write("# NexusLink Server 配置\n")
                fh.write("port=%s\n" % self.e_port.get().strip())
                fh.write("mode=%s\n" % self.v_mode.get())
                fh.write("auth_user=%s\n" % self.e_auth_user.get().strip())
                fh.write("auth_pass=%s\n" % self.e_auth_pass.get())
                fh.write("ssh_host=%s\n" % self.e_host.get().strip())
                fh.write("ssh_port=%s\n" % self.e_sshport.get().strip())
                fh.write("ssh_user=%s\n" % self.e_sshuser.get().strip())
                fh.write("remember=%s\n" % ("1" if self.v_rem.get() else "0"))
                if self.v_rem.get():
                    fh.write("ssh_pass=%s\n" % self.e_sshpass.get())
                for i, p in enumerate(self.srv_list):
                    fh.write("srv%d=%s\n" % (i + 1, pack_srv(
                        p.get("name", ""), p.get("host", ""), p.get("port", "22"),
                        p.get("user", "root"),
                        p.get("pass", "") if self.v_rem.get() else "")))
        except Exception:
            pass

    def on_close(self):
        self.save_cfg()
        self.stop_local()
        self.destroy()


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        lines = ["version=1", "chisel_win=%s" % res_path("chisel.exe"),
                 "chisel_linux=%s" % res_path("chisel_linux_amd64")]
        for k, v in (("chisel_win", res_path("chisel.exe")),
                     ("chisel_linux", res_path("chisel_linux_amd64"))):
            lines.append("%s_exists=%s" % (k, bool(v) and os.path.exists(v)))
        with open(os.path.join(app_dir(), "selftest-server.txt"), "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        print("\n".join(lines))
        sys.exit(0)

    app = ServerApp()
    app.protocol("WM_DELETE_WINDOW", app.on_close)
    app.mainloop()
