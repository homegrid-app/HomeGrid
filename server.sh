#!/bin/sh
# HomeGrid su Alpine Linux (LXC Proxmox): installa, avvia e si aggiorna da GitHub.
#
#   sh server.sh install <url-repo-git> [ramo]   # una volta, da root
#   server.sh run                                 # usato dal servizio OpenRC
#   server.sh update                              # usato da cron ogni 5 minuti
#   server.sh models                              # scarica i modelli 3D IKEA mancanti
#   server.sh status | logs
#
# Variabili: HOMEGRID_DIR (/opt/homegrid), HOMEGRID_PORT (8000), HOMEGRID_HOST (0.0.0.0)
set -eu

DIR=${HOMEGRID_DIR:-/opt/homegrid}
PORT=${HOMEGRID_PORT:-8000}
HOST=${HOMEGRID_HOST:-0.0.0.0}
APP_USER=homegrid
SERVICE=homegrid
LOG=/var/log/homegrid.log
PY="$DIR/.venv.nosync/bin/python"

as_user() { su -s /bin/sh "$APP_USER" -c "export HOMEGRID_DIR='$DIR' PIP_NO_CACHE_DIR=1; cd '$DIR' && $1"; }
need_root() { [ "$(id -u)" = 0 ] || { echo "Serve root." >&2; exit 1; }; }

deps() {
  [ -x "$PY" ] || python3 -m venv "$DIR/.venv.nosync"
  "$PY" -m pip install -q --upgrade pip
  "$PY" -m pip install -q -r "$DIR/requirements.txt"
}

install() {
  need_root
  repo=${1:?"uso: sh server.sh install <url-repo-git> [ramo]"}
  branch=${2:-main}
  apk add --no-cache git python3 py3-pip tzdata
  id "$APP_USER" >/dev/null 2>&1 || adduser -S -D -H -h "$DIR" -s /sbin/nologin "$APP_USER"
  if [ ! -d "$DIR/.git" ]; then
    git clone --branch "$branch" "$repo" "$DIR"
  fi
  chown -R "$APP_USER" "$DIR"
  touch "$LOG" && chown "$APP_USER" "$LOG"
  as_user "$(command -v sh) ./server.sh deps"
  as_user "[ -f data/catalog.ikea.json ] || '$PY' -m homegrid fetch || echo 'Catalogo IKEA non scaricato: uso quello di prova.'"
  fetch_models

  cat >/etc/init.d/$SERVICE <<EOF
#!/sbin/openrc-run
name="HomeGrid"
supervisor=supervise-daemon
command="$DIR/server.sh"
command_args="run"
command_user="$APP_USER"
directory="$DIR"
output_log="$LOG"
error_log="$LOG"
respawn_delay=5
export HOMEGRID_DIR="$DIR" HOMEGRID_PORT="$PORT" HOMEGRID_HOST="$HOST"
depend() { need net; }
EOF
  chmod +x /etc/init.d/$SERVICE "$DIR/server.sh"
  rc-update add $SERVICE default
  rc-update add crond default
  # aggiornamento automatico ogni 5 minuti
  crontab -l 2>/dev/null | grep -v "server.sh update" >/tmp/homegrid.cron || true
  echo "*/5 * * * * HOMEGRID_DIR=$DIR $DIR/server.sh update >>$LOG 2>&1" >>/tmp/homegrid.cron
  crontab /tmp/homegrid.cron && rm /tmp/homegrid.cron
  rc-service crond restart
  rc-service $SERVICE restart
  echo "HomeGrid su http://$(hostname -i 2>/dev/null | awk '{print $1}'):$PORT"
}

fetch_models() {
  # riparte da dove era: scarica solo i modelli che mancano
  as_user "'$PY' -m homegrid models" || echo "Modelli 3D non scaricati del tutto: riprova con server.sh models."
}

run() {
  cd "$DIR"
  export PYTHONDONTWRITEBYTECODE=1
  exec "$PY" -m homegrid serve --host "$HOST" --port "$PORT"
}

update() {
  need_root
  cd "$DIR"
  branch=$(as_user "git rev-parse --abbrev-ref HEAD")
  as_user "git fetch -q origin '$branch'"
  old=$(as_user "git rev-parse HEAD")
  new=$(as_user "git rev-parse 'origin/$branch'")
  [ "$old" = "$new" ] && exit 0
  echo "$(date '+%F %T') aggiornamento ${old%"${old#???????}"} -> ${new%"${new#???????}"}"
  # i file non tracciati (catalogo, modelli 3D, venv) restano
  as_user "git reset -q --hard '$new'"
  chmod +x "$DIR/server.sh"
  if as_user "git diff --quiet '$old' '$new' -- requirements.txt"; then :; else
    as_user "$(command -v sh) ./server.sh deps"
  fi
  rc-service $SERVICE restart
}

case "${1:-}" in
  install) shift; install "$@" ;;
  run) run ;;
  update) update ;;
  deps) deps ;;
  models) need_root; fetch_models; rc-service $SERVICE restart ;;
  status) rc-service $SERVICE status ;;
  logs) tail -n 100 -f "$LOG" ;;
  *) sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac
