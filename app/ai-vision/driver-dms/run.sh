#!/bin/bash
set -uo pipefail

APP_DIR="$(cd "$(dirname "$0")" && pwd)"
LOG_DIR="$APP_DIR/logs"
LOG_FILE="$LOG_DIR/driver-dms.log"
LOCK_FILE="/run/driver-dms.lock"
PID_FILE="/run/driver-dms.pid"
AP_ENV_FILE="/etc/driver-dms/ap.env"
mkdir -p "$LOG_DIR"

# The AP credential is provisioned outside the app package.  Reject a file
# readable by group or others so it cannot accidentally become a shared secret.
if [ -z "${DMS_AP_PASSWORD:-}" ] && [ -f "$AP_ENV_FILE" ]; then
    ap_env_mode="$(stat -c '%a' "$AP_ENV_FILE" 2>/dev/null || true)"
    if [[ "$ap_env_mode" =~ ^[0-7][0-7][0-7]$ ]] && (( (8#${ap_env_mode:1:2}) == 0 )); then
        set -a
        . "$AP_ENV_FILE"
        set +a
    else
        echo "Driver DMS AP credentials rejected: $AP_ENV_FILE must be owner-only" | tee -a "$LOG_FILE"
        exit 1
    fi
fi

if [ -f "$LOG_FILE" ] && [ "$(stat -c %s "$LOG_FILE")" -gt 1048576 ]; then
    mv -f "$LOG_FILE" "$LOG_FILE.1"
fi

cd "$APP_DIR"

exec 9>"$LOCK_FILE"
if ! flock -n 9; then
    old_pid="$(cat "$PID_FILE" 2>/dev/null || true)"
    if [[ "$old_pid" =~ ^[0-9]+$ ]] && kill -0 "$old_pid" 2>/dev/null; then
        echo "===== Driver DMS handoff old_pid=$old_pid $(date -Is) =====" | tee -a "$LOG_FILE"
        kill -TERM "$old_pid" 2>/dev/null || true
    fi
    if ! flock -w 10 9; then
        echo "Driver DMS handoff failed: lock timeout" | tee -a "$LOG_FILE"
        exit 1
    fi
fi

echo "===== Driver DMS start $(date -Is) =====" | tee -a "$LOG_FILE"
python3 -u main.py > >(tee -a "$LOG_FILE") 2>&1 &
child_pid=$!
echo "$child_pid" > "$PID_FILE"

forward_signal() {
    kill -TERM "$child_pid" 2>/dev/null || true
}
trap forward_signal TERM INT HUP

wait "$child_pid"
status=$?
trap - TERM INT HUP
if [ "$(cat "$PID_FILE" 2>/dev/null || true)" = "$child_pid" ]; then
    rm -f "$PID_FILE"
fi
echo "===== Driver DMS exit status=$status $(date -Is) =====" | tee -a "$LOG_FILE"
exit "$status"
