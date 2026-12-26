#!/bin/bash
# Virtual display + window manager + accessibility bus + Fakturama.
set -e
export DISPLAY=:99 HOME=/root GTK_MODULES=gail:atk-bridge NO_AT_BRIDGE=0
Xvfb :99 -screen 0 1920x1080x24 >/dev/null 2>&1 &
until xdpyinfo >/dev/null 2>&1; do sleep 0.2; done
dbus-launch --sh-syntax > /tmp/dbus.env
. /tmp/dbus.env; export DBUS_SESSION_BUS_ADDRESS
openbox >/dev/null 2>&1 &
gsettings set org.gnome.desktop.interface toolkit-accessibility true 2>/dev/null || true
/usr/libexec/at-spi-bus-launcher --launch-immediately >/dev/null 2>&1 &
sleep 1
# Pre-select the workspace, which is all the first-run dialog asks for.
PREFS=/root/.fakturama2/.metadata/.plugins/org.eclipse.core.runtime/.settings
if [ ! -d "$PREFS" ]; then
  mkdir -p /data/workspace "$PREFS"
  printf 'GENERAL_WORKSPACE=/data/workspace\neclipse.preferences.version=1\n' \
    > "$PREFS/com.sebulli.fakturama.rcp.prefs"
fi
cd /opt/fakturama/Fakturama2
./Fakturama -nl en_US >/tmp/fakturama.log 2>&1 &
exec sleep infinity
