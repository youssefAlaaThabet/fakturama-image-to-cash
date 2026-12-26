#!/bin/bash
# First: docker build -t fakturama-dev dev/linux
# dev.sh up      fresh Fakturama with an empty database
# dev.sh run ... run a command inside the container's desktop session
# dev.sh shot F  save a screenshot to F
# dev.sh down    remove the container
set -e
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"; NAME=fakturama-dev
inside() { docker exec "$NAME" bash -c '. /tmp/dbus.env; export DBUS_SESSION_BUS_ADDRESS; exec "$@"' _ "$@"; }
case "$1" in
  up)   docker rm -f "$NAME" >/dev/null 2>&1 || true
        docker run -d --name "$NAME" --init --shm-size=512m -v "$ROOT":/work -w /work \
          "$NAME" /work/dev/linux/start.sh >/dev/null
        for _ in $(seq 60); do
          inside xdotool search --onlyvisible --name '^Fakturama - ' >/dev/null 2>&1 && {
            sleep 6; inside xdotool search --onlyvisible --name '^Fakturama - ' \
              windowsize 1900 1030 windowmove 5 20; sleep 1; echo ready; exit 0; }
          # First run: confirm the pre-filled workspace, then the restart notice.
          for title in '^Information' '^Fakturama Initialization'; do
            inside xdotool search --name "$title" windowactivate --sync key Return \
              >/dev/null 2>&1 && break
          done
          sleep 2
        done; echo "Fakturama did not start" >&2; exit 1 ;;
  run)  shift; inside "$@" ;;
  shot) inside import -window root /tmp/shot.png; docker cp -q "$NAME:/tmp/shot.png" "$2" ;;
  down) docker rm -f "$NAME" ;;
  *)    sed -n '2,6p' "$0" ;;
esac
