#!/usr/bin/env bash
# ============================================================
# NexusLink 控制侧（Linux）v1.0
#
# 作用：把中继服务器上已经发布好的端口，拉回本机监听。
#       等价于 Windows 客户端里「本机（控制侧）」那一页做的事，
#       只是不需要图形界面 —— 一个 chisel 二进制 + 这个脚本即可。
#
# 快速开始：
#   ./nexuslink-ctl.sh -s 203.0.113.10:8080 -u 用户名 -p 密码 -m 20001:20001
#   ./nexuslink-ctl.sh -c /etc/nexuslink/ctl.conf
#   ./nexuslink-ctl.sh -h
# ============================================================
set -u

PROG="nexuslink-ctl"
VER="1.0"

CHISEL="${CHISEL_BIN:-}"
SERVER=""
AUTH_USER=""
AUTH_PASS=""
BIND="127.0.0.1"
MANIFEST=""
CFG=""
DRY=0
declare -a MAPS=()
declare -a AUTH_ARGS=()

die() { printf '[x] %s\n' "$*" >&2; exit 1; }
say() { printf '[·] %s\n' "$*" >&2; }
ok()  { printf '[√] %s\n' "$*" >&2; }

usage() {
  cat <<EOF
$PROG $VER — 把中继服务器上的端口拉回本机

用法：
  $PROG -s 服务器 -u 用户 -p 密码 -m 本地:中继 [-m ...] [选项]
  $PROG -c /etc/nexuslink/ctl.conf

必填：
  -s, --server  IP:端口            中继服务器，例如 203.0.113.10:8080
  -u, --user    用户名             chisel 认证用户名（与服务端一致；无认证可省）
  -p, --pass    密码               chisel 认证密码

映射（至少一条，或 --manifest / --socks）：
  -m, --map     本地端口:中继端口   例如 -m 20001:20001；可写范围 -m 30000-30010:30000-30010
  -M, --manifest 清单端口           远端勾了「发布清单」时，先拉清单再自动映射全部端口
  -k, --socks   本地端口:中继SOCKS端口  拉远端发布的 SOCKS5，例如 -k 11080:1080
      --pasv    起-止                 FTP 被动端口范围，同号映射，例如 --pasv 30000-30010
                                    （21 只是控制连接，列目录/传文件还要这一段）

其他：
  -b, --bind    监听地址            默认 127.0.0.1；要给别人用填 0.0.0.0 或本机某块网卡 IP
  -c, --config  配置文件            见下面的配置文件格式
  -x, --chisel  chisel 路径         默认依次找 ./chisel、$PATH、/usr/local/bin/chisel
      --dry-run 只打印将要执行的命令，不真连
  -v, --version / -h, --help

配置文件（key=value，# 开头是注释；map / socks 可重复）：
  server=203.0.113.10:8080
  user=nexus
  pass=你的密码
  bind=127.0.0.1
  map=20001:20001
  map=20002:22
  socks=11080:1080
  pasv=30000-30010
  manifest=19800

示例：
  # 只拉两台设备，本机 127.0.0.1 可访问
  $PROG -s 203.0.113.10:8080 -u nexus -p 'pw' -m 20001:20001 -m 20002:22

  # 连远端清单一起拉，端口自动对齐（推荐）
  $PROG -s 203.0.113.10:8080 -u nexus -p 'pw' -M 19800

  # 传 FTP 文件：21 + 被动端口段一起拉（设备 PASV 范围要设成同一段）
  $PROG -s 203.0.113.10:8080 -u nexus -p 'pw' -m 20021:21 --pasv 30000-30010

  # 让局域网内其他机器也能用，并且额外拉一个 SOCKS5
  $PROG -s 203.0.113.10:8080 -u nexus -p 'pw' -b 0.0.0.0 -M 19800 -k 11080:1080
EOF
}

# ---------------------------------------------------------------- HTTP 取数
httpget() {  # $1=url，body 输出到 stdout
  local url="$1" rest host path port
  if command -v curl >/dev/null 2>&1; then
    curl -fsS --max-time 8 "$url"; return $?
  fi
  if command -v wget >/dev/null 2>&1; then
    wget -q -T 8 -O - "$url"; return $?
  fi
  # 兜底：bash 自带 /dev/tcp，去掉响应头
  rest="${url#*://}"
  host="${rest%%/*}"
  if [ "$rest" = "$host" ]; then path="/"; else path="/${rest#*/}"; fi
  port=80
  case "$host" in
    *:*) port="${host##*:}"; host="${host%:*}" ;;
  esac
  exec 3<>"/dev/tcp/$host/$port" || return 1
  printf 'GET %s HTTP/1.0\r\nHost: %s\r\nConnection: close\r\n\r\n' "$path" "$host" >&3
  sed '1,/^\r\{0,1\}$/d' <&3
  exec 3<&- 3>&-
}

# 清单 JSON → 每行一个中继端口
manifest_ports() {
  if command -v python3 >/dev/null 2>&1; then
    python3 -c '
import sys, json
try:
    d = json.load(sys.stdin)
except Exception:
    sys.exit(1)
for it in d.get("items") or []:
    p = str(it.get("port", "")).strip()
    if p.isdigit():
        print(p)
'
  else
    grep -o '"port"[[:space:]]*:[[:space:]]*"[0-9][0-9]*"' | grep -o '[0-9][0-9]*'
  fi
}

free_port() {
  local p
  for p in $(seq 21000 21060); do
    if ! (exec 3<>"/dev/tcp/127.0.0.1/$p") 2>/dev/null; then
      echo "$p"; return 0
    fi
  done
  return 1
}

norm_server() {
  local s="$1"
  case "$s" in
    http://*|https://*) printf '%s' "$s" ;;
    *) printf 'http://%s' "$s" ;;
  esac
}

find_chisel() {
  local d
  if [ -n "$CHISEL" ]; then
    [ -x "$CHISEL" ] || die "指定的 chisel 不可执行：$CHISEL"
    return 0
  fi
  d=$(cd "$(dirname "$0")" 2>/dev/null && pwd) || d="."
  for CHISEL in "$d/chisel" "$d/chisel_linux_amd64" /usr/local/bin/chisel /opt/chisel/chisel; do
    [ -x "$CHISEL" ] && return 0
  done
  CHISEL=$(command -v chisel 2>/dev/null || true)
  [ -n "$CHISEL" ] && return 0
  die "找不到 chisel。下载一个放到脚本旁边即可：
    curl -fL -o chisel.gz https://github.com/jpillora/chisel/releases/download/v1.12.0/chisel_1.12.0_linux_amd64.gz
    gunzip -f chisel.gz && mv chisel_1.12.0_linux_amd64 chisel && chmod +x chisel
  或用 -x /路径/chisel 指定。"
}

# ---------------------------------------------------------------- 配置 / 参数
add_map() {  # "本地:中继" / 单个数 / 范围 30000-30010:30000-30010
  local m lp rp llo lhi rlo rhi i
  m="$(printf '%s' "$1" | tr -d '[:space:]')"
  case "$m" in
    *:*) lp="${m%%:*}"; rp="${m#*:}" ;;
    *)   lp="$m"; rp="$m" ;;
  esac
  if [[ "$lp" == *-* || "$rp" == *-* ]]; then
    llo="${lp%%-*}"; lhi="${lp##*-}"
    rlo="${rp%%-*}"; rhi="${rp##*-}"
    [[ "$llo" =~ ^[0-9]+$ && "$lhi" =~ ^[0-9]+$ && "$rlo" =~ ^[0-9]+$ && "$rhi" =~ ^[0-9]+$ ]] \
      || die "范围格式不对：$1（要写成 30000-30010 或 本地起-止:中继起-止）"
    [ $((lhi - llo)) -eq $((rhi - rlo)) ] || die "范围两端数量不一致：$1"
    [ $((lhi - llo)) -le 64 ] || die "范围太大（最多 65 个端口）：$1"
    for ((i = 0; i <= lhi - llo; i++)); do
      MAPS+=("$((llo + i)):$((rlo + i))")
    done
    return 0
  fi
  [[ "$lp" =~ ^[0-9]+$ && "$rp" =~ ^[0-9]+$ ]] \
    || die "映射格式不对：$1（要写成 本地端口:中继端口，或用 30000-30010 范围）"
  MAPS+=("$lp:$rp")
}

read_cfg() {
  local f="$1" line k v
  [ -r "$f" ] || die "配置文件读不到：$f"
  while IFS= read -r line || [ -n "$line" ]; do
    line="${line%$'\r'}"
    case "$line" in ''|\#*) continue ;; esac
    case "$line" in *=*) ;; *) continue ;; esac
    k="${line%%=*}"; v="${line#*=}"
    k="$(printf '%s' "$k" | tr -d '[:space:]')"
    v="${v#"${v%%[![:space:]]*}"}"; v="${v%"${v##*[![:space:]]}"}"
    case "$k" in
      server)   SERVER="$v" ;;
      user)     AUTH_USER="$v" ;;
      pass)     AUTH_PASS="$v" ;;
      bind)     BIND="$v" ;;
      map)      add_map "$v" ;;
      socks)    add_map "$v" ;;
      pasv)     add_map "$v" ;;
      manifest) MANIFEST="$v" ;;
      chisel)   [ -n "$CHISEL" ] || CHISEL="$v" ;;
      *)        say "忽略未知配置项：$k" ;;
    esac
  done < "$f"
}

while [ $# -gt 0 ]; do
  case "$1" in
    -s|--server)   SERVER="${2:-}"; shift 2 ;;
    -u|--user)     AUTH_USER="${2:-}"; shift 2 ;;
    -p|--pass)     AUTH_PASS="${2:-}"; shift 2 ;;
    -b|--bind)     BIND="${2:-}"; shift 2 ;;
    -m|--map)      add_map "${2:-}"; shift 2 ;;
    -M|--manifest) MANIFEST="${2:-}"; shift 2 ;;
    -k|--socks)    add_map "${2:-}"; shift 2 ;;
    --pasv|-P)     add_map "${2:-}"; shift 2 ;;
    -c|--config)   CFG="${2:-}"; shift 2 ;;
    -x|--chisel)   CHISEL="${2:-}"; shift 2 ;;
    --dry-run)     DRY=1; shift ;;
    -v|--version)  echo "$PROG $VER"; exit 0 ;;
    -h|--help)     usage; exit 0 ;;
    *) die "不认识的参数：$1（-h 看用法）" ;;
  esac
done

[ -n "$CFG" ] && read_cfg "$CFG"

[ -n "$SERVER" ] || die "没填中继服务器（-s IP:端口）"
SERVER="$(norm_server "$SERVER")"
[ -n "$BIND" ] || BIND="127.0.0.1"

if [ -n "$AUTH_USER$AUTH_PASS" ]; then
  [ -n "$AUTH_USER" ] || die "有密码但没用户名"
  case "$AUTH_USER$AUTH_PASS" in
    *[[:space:]]*) say "警告：chisel 的用户名/密码不支持空格，可能会认证失败" ;;
  esac
  AUTH_ARGS=(--auth "$AUTH_USER:$AUTH_PASS")
fi

find_chisel

# ---------------------------------------------------------------- 拉清单
if [ -n "$MANIFEST" ]; then
  tmp_url="${NEXUSLINK_MANIFEST_URL:-}"
  if [ -n "$tmp_url" ]; then
    json=$(httpget "$tmp_url") || die "取不到清单：$tmp_url"
  else
    lp=$(free_port) || die "本机 21000-21060 没有空闲端口做临时拉取"
    log=$(mktemp -t nexuslink-manifest.XXXXXX)
    say "临时把中继 $MANIFEST 拉到本机 127.0.0.1:$lp 读清单…"
    "$CHISEL" client "${AUTH_ARGS[@]+"${AUTH_ARGS[@]}"}" --keepalive 10s \
      "$SERVER" "127.0.0.1:$lp:127.0.0.1:$MANIFEST" >"$log" 2>&1 &
    tpid=$!
    json=""
    i=0
    while [ $i -lt 40 ]; do
      if json=$(httpget "http://127.0.0.1:$lp/manifest.json" 2>/dev/null) && [ -n "$json" ]; then
        break
      fi
      json=""
      kill -0 "$tpid" 2>/dev/null || break
      i=$((i + 1)); sleep 0.25
    done
    kill "$tpid" 2>/dev/null; wait "$tpid" 2>/dev/null
    [ -n "$json" ] || {
      say "临时隧道的输出："
      sed 's/^/    /' "$log" >&2
      rm -f "$log"
      die "拉不到清单（中继端口 $MANIFEST）。检查：远端是否勾了【发布清单】、端口是否一致、远端是否在线"
    }
    rm -f "$log"
  fi
  ports=$(printf '%s' "$json" | manifest_ports)
  pn=$(printf '%s\n' "$ports" | grep -c '[0-9]' || true)
  [ "${pn:-0}" -gt 0 ] || die "清单里没有端口（远端还没挂设备？）"
  while IFS= read -r p; do
    p="${p%$'\r'}"; p="${p//[[:space:]]/}"
    [ -n "$p" ] && add_map "$p:$p"
  done <<< "$ports"
  ok "清单拉到 $pn 个端口，已全部加入映射"
fi

[ ${#MAPS[@]} -gt 0 ] || die "没有任何映射：用 -m 本地:中继，或 -M 清单端口，或 -k SOCKS"

# ------------------------------------------------ 去重 + 生成 chisel 参数
declare -A SEEN=()
ARGS=(client "${AUTH_ARGS[@]+"${AUTH_ARGS[@]}"}" --keepalive 10s "$SERVER")
for m in "${MAPS[@]}"; do
  lport="${m%%:*}"; rport="${m##*:}"
  [ -n "${SEEN[$lport]:-}" ] && { say "本地端口 $lport 重复，跳过 $m"; continue; }
  SEEN[$lport]=1
  ARGS+=("$BIND:$lport:127.0.0.1:$rport")
done

if [ "$DRY" = "1" ]; then
  printf '%s ' "$CHISEL"; printf '%q ' "${ARGS[@]}"; printf '\n'
  exit 0
fi

say "中继 $SERVER"
say "本机监听 $BIND，共 ${#SEEN[@]} 条映射"
say "关闭：Ctrl+C（或 systemctl stop nexuslink-ctl）"
exec "$CHISEL" "${ARGS[@]}"
