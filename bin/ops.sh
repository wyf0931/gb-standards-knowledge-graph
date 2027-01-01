#!/usr/bin/env bash
# 国家标准知识图谱本地服务运维脚本
# 用法: bin/ops.sh <start|stop|status|restart> [选项]
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"   # 保证 uv run 能找到 pyproject.toml
RUN_DIR="$ROOT/.run"
PID_FILE="$RUN_DIR/ops.pid"
STATE_FILE="$RUN_DIR/ops.state"
LOG_DIR="$ROOT/logs"
LOG_FILE="$LOG_DIR/serve.log"

DEFAULT_HOST="127.0.0.1"
DEFAULT_PORT="8765"
DEFAULT_DATASET="compulsory"
HEALTH_TIMEOUT=15   # 启动后等待 /api/health 的秒数

die() { echo "错误: $*" >&2; exit 1; }
info() { echo "$*"; }

usage() {
  cat <<'EOF'
用法: bin/ops.sh <命令> [选项]

命令:
  start      后台启动服务（等待 /api/health 就绪）
  stop       停止服务
  restart    重启服务（不传选项时沿用上次 start 的参数）
  status     查看运行状态、PID、访问地址与健康检查

选项:
  -p, --port PORT     监听端口（默认 8765）
      --host HOST     监听地址（默认 127.0.0.1）
      --dataset NAME  默认数据集: compulsory | recommended | guidance（默认 compulsory）
      --open          启动后自动打开浏览器
  -h, --help          显示本帮助

示例:
  bin/ops.sh start
  bin/ops.sh start -p 9000 --dataset recommended --open
  bin/ops.sh restart -p 9100
  bin/ops.sh status
  bin/ops.sh stop

环境变量:
  OPS_PYTHON  指定 Python 解释器（默认依次尝试 uv / .venv/bin/python / python3）
EOF
}

# ---------- 解析参数 ----------
cmd=""
port="$DEFAULT_PORT"; host="$DEFAULT_HOST"; dataset="$DEFAULT_DATASET"; open_flag=0
set_port=0; set_host=0; set_dataset=0; set_open=0

while [ $# -gt 0 ]; do
  case "$1" in
    start|stop|restart|status)
      cmd="$1"; shift ;;
    -p|--port)
      [ $# -ge 2 ] || die "$1 需要端口号"
      port="$2"; set_port=1; shift 2 ;;
    --port=*)
      port="${1#*=}"; set_port=1; shift ;;
    --host)
      [ $# -ge 2 ] || die "--host 需要地址"
      host="$2"; set_host=1; shift 2 ;;
    --host=*)
      host="${1#*=}"; set_host=1; shift ;;
    --dataset)
      [ $# -ge 2 ] || die "--dataset 需要参数"
      dataset="$2"; set_dataset=1; shift 2 ;;
    --dataset=*)
      dataset="${1#*=}"; set_dataset=1; shift ;;
    --open)
      open_flag=1; set_open=1; shift ;;
    -h|--help)
      usage; exit 0 ;;
    *)
      die "未知参数: $1（用 --help 查看用法）" ;;
  esac
done

[ -n "$cmd" ] || { usage; exit 1; }

# restart / status 未显式传参时，沿用上次 start 保存的参数
load_state() {
  [ -f "$STATE_FILE" ] || return 0
  local k v
  while IFS='=' read -r k v; do
    case "$k" in
      host)    [ "$set_host" -eq 0 ] && host="$v" ;;
      port)    [ "$set_port" -eq 0 ] && port="$v" ;;
      dataset) [ "$set_dataset" -eq 0 ] && dataset="$v" ;;
      open)    [ "$set_open" -eq 0 ] && open_flag="$v" ;;
    esac
  done < "$STATE_FILE"
}

save_state() {
  mkdir -p "$RUN_DIR"
  {
    echo "host=$host"
    echo "port=$port"
    echo "dataset=$dataset"
    echo "open=$open_flag"
  } > "$STATE_FILE"
}

# ---------- 校验 ----------
validate_args() {
  case "$port" in
    ''|*[!0-9]*) die "端口必须是数字: $port" ;;
  esac
  [ "$port" -ge 1 ] && [ "$port" -le 65535 ] || die "端口超出范围 (1-65535): $port"
  case "$dataset" in
    compulsory|recommended|guidance) ;;
    *) die "未知数据集: $dataset（可选: compulsory / recommended / guidance）" ;;
  esac
  [ -n "$host" ] || die "--host 不能为空"
}

# ---------- Python 运行器 ----------
PY_CMD=()
resolve_python() {
  if [ -n "${OPS_PYTHON:-}" ]; then
    PY_CMD=("$OPS_PYTHON")
    return 0
  fi
  # 优先 uv（会按 uv.lock 自动同步依赖）；探测失败则回退到 .venv / python3
  if command -v uv >/dev/null 2>&1 && [ -f "$ROOT/pyproject.toml" ] \
     && uv run python -c "import sys" >/dev/null 2>&1; then
    PY_CMD=("uv" "run" "python")
    return 0
  fi
  if [ -x "$ROOT/.venv/bin/python" ]; then
    PY_CMD=("$ROOT/.venv/bin/python")
    return 0
  fi
  if command -v python3 >/dev/null 2>&1; then
    PY_CMD=("python3")
    return 0
  fi
  die "找不到可用的 Python（请安装 uv，或创建 .venv，或设置 OPS_PYTHON）"
}

py_probe() {  # stdin 脚本，参数透传
  "${PY_CMD[@]}" - "$@"
}

# ---------- 状态查询 ----------
read_pid() {
  [ -f "$PID_FILE" ] || return 0
  tr -d '[:space:]' < "$PID_FILE"
}

pid_alive() {
  local pid="$1"
  [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null
}

# 端口上正在监听的进程 PID（lsof 不可用时为空）
listener_pid() {
  command -v lsof >/dev/null 2>&1 || return 0
  lsof -ti "tcp:$port" -sTCP:LISTEN 2>/dev/null | head -n 1 || true
}

# 该 PID 是否确实是本项目的 gbkg.serve 进程（按工作目录判定）
is_our_server() {
  local pid="$1"
  [ -n "$pid" ] || return 1
  local cwd=""
  if [ -e "/proc/$pid/cwd" ]; then
    cwd="$(readlink "/proc/$pid/cwd" 2>/dev/null || true)"
  elif command -v lsof >/dev/null 2>&1; then
    cwd="$(lsof -p "$pid" -a -d cwd -Fn 2>/dev/null | sed -n 's/^n//p' | head -n 1)"
  fi
  [ -n "$cwd" ] && [ "$cwd" = "$ROOT" ]
}

port_in_use() {
  local out
  out="$(py_probe "$host" "$port" 2>/dev/null <<'PY'
import socket, sys
host, port = sys.argv[1], int(sys.argv[2])
s = socket.socket()
s.settimeout(0.5)
try:
    s.connect((host, port))
    print("1")
except OSError:
    print("0")
finally:
    s.close()
PY
)"
  [ "$out" = "1" ]
}

health_ok() {
  command -v curl >/dev/null 2>&1 || return 1
  curl -fsS --max-time 1 "http://$host:$port/api/health" >/dev/null 2>&1
}

# ---------- 命令实现 ----------
cmd_start() {
  local pid
  pid="$(read_pid)"
  if pid_alive "$pid"; then
    die "服务已在运行（PID $pid），如需重启请用: bin/ops.sh restart"
  fi
  rm -f "$PID_FILE"

  if port_in_use; then
    local other; other="$(listener_pid)"
    die "端口 $port 已被占用${other:+（PID $other）}，请换端口: bin/ops.sh start -p <PORT>"
  fi

  mkdir -p "$RUN_DIR" "$LOG_DIR"
  {
    echo ""
    echo "===== $(date '+%Y-%m-%d %H:%M:%S') ops.sh start (host=$host port=$port dataset=$dataset open=$open_flag) ====="
  } >> "$LOG_FILE"

  local args=(--host "$host" --port "$port" --dataset "$dataset")
  [ "$open_flag" = "1" ] && args+=(--open)

  nohup "${PY_CMD[@]}" -m gbkg.serve "${args[@]}" >> "$LOG_FILE" 2>&1 &
  local new_pid=$!
  echo "$new_pid" > "$PID_FILE"

  local _i
  for _i in $(seq 1 "$HEALTH_TIMEOUT"); do
    if health_ok; then
      save_state
      info "已启动 ✓  PID $new_pid"
      info "  地址:     http://$host:$port/"
      info "  数据集:   $dataset"
      info "  日志:     $LOG_FILE"
      return 0
    fi
    if ! pid_alive "$new_pid"; then
      tail -n 20 "$LOG_FILE" >&2 || true
      rm -f "$PID_FILE"
      die "服务启动失败（进程已退出），详见 $LOG_FILE"
    fi
    sleep 1
  done

  tail -n 20 "$LOG_FILE" >&2 || true
  kill "$new_pid" 2>/dev/null || true
  rm -f "$PID_FILE"
  die "服务在 ${HEALTH_TIMEOUT}s 内未就绪，已中止"
}

cmd_stop() {
  local pid; pid="$(read_pid)"
  local lpid; lpid="$(listener_pid)"

  if [ -n "$lpid" ] && ! is_our_server "$lpid"; then
    die "端口 $port 上的进程（PID $lpid）不是本项目的 gbkg.serve，拒绝停止"
  fi

  local targets=()
  pid_alive "$pid" && targets+=("$pid")
  if [ -n "$lpid" ] && [ "$lpid" != "$pid" ] && is_our_server "$lpid"; then
    targets+=("$lpid")
  fi

  if [ "${#targets[@]}" -eq 0 ]; then
    rm -f "$PID_FILE"
    info "服务未运行（端口 $port 空闲）"
    return 0
  fi

  local t
  for t in "${targets[@]}"; do
    kill "$t" 2>/dev/null || true
  done

  local _i
  for _i in $(seq 1 8); do
    local still=0
    for t in "${targets[@]}"; do pid_alive "$t" && still=1; done
    [ "$still" -eq 0 ] && break
    sleep 1
  done

  for t in "${targets[@]}"; do
    pid_alive "$t" && kill -9 "$t" 2>/dev/null || true
  done

  rm -f "$PID_FILE"
  info "已停止 ✓  （端口 $port 已释放）"
}

cmd_status() {
  local pid; pid="$(read_pid)"
  local lpid; lpid="$(listener_pid)"
  local running=0

  if pid_alive "$pid"; then running=1; fi
  if [ -n "$lpid" ] && is_our_server "$lpid"; then running=1; fi

  info "状态:     $([ "$running" -eq 1 ] && echo '运行中 ●' || echo '未运行 ○')"
  [ -n "$pid" ] && info "PID:      $pid$(pid_alive "$pid" && echo '' || echo '（已失效）')"
  [ -n "$lpid" ] && [ "$lpid" != "$pid" ] && info "监听进程: $lpid"
  info "地址:     http://$host:$port/"
  info "数据集:   $dataset"
  info "日志:     $LOG_FILE"

  if [ "$running" -eq 1 ]; then
    if health_ok; then
      info "健康检查: OK"
      command -v curl >/dev/null 2>&1 && curl -fsS --max-time 2 "http://$host:$port/api/health" && echo
      return 0
    else
      info "健康检查: 失败（进程在但 /api/health 无响应）"
      return 1
    fi
  fi
  return 3  # LSB 约定：3 = 未运行
}

cmd_restart() {
  # 1) 先用“上次保存的参数”定位并停止旧实例
  local new_port="$port" new_host="$host" new_dataset="$dataset" new_open="$open_flag"
  local sp="$set_port" sh="$set_host" sd="$set_dataset" so="$set_open"
  set_port=0; set_host=0; set_dataset=0; set_open=0
  load_state
  validate_args
  cmd_stop
  # 2) 再按本次参数启动（未显式指定的项沿用旧值）
  port="$new_port"; host="$new_host"; dataset="$new_dataset"; open_flag="$new_open"
  set_port="$sp"; set_host="$sh"; set_dataset="$sd"; set_open="$so"
  load_state
  validate_args
  cmd_start
}

# ---------- 主流程 ----------
case "$cmd" in
  status)
    load_state
    resolve_python
    validate_args
    cmd_status
    ;;
  stop)
    load_state
    resolve_python
    validate_args
    cmd_stop
    ;;
  start)
    resolve_python
    validate_args
    cmd_start
    ;;
  restart)
    resolve_python
    cmd_restart
    ;;
esac
