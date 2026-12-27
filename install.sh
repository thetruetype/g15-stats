#!/bin/bash
# sudo ./install.sh            install or update, and start
# sudo ./install.sh --remove   remove everything but the settings file
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

user=${SUDO_USER:-}
if [ "$EUID" -ne 0 ] || [ -z "$user" ] || [ "$user" = root ]; then
    echo "Run this with sudo from your own account: sudo ./install.sh"
    exit 1
fi
lib=/usr/local/lib/g15-stats
unit=/etc/systemd/system/g15-stats.service
rules=/etc/udev/rules.d/70-g15-stats.rules
config=$(getent passwd "$user" | cut -d: -f6)/.config/g15-stats.conf

if [ "${1:-}" = "--remove" ]; then
    systemctl disable --now g15-stats.service || true
    rm -rf "$lib"
    rm -f /usr/local/bin/g15-stats "$unit" "$rules"
    systemctl daemon-reload
    udevadm control --reload
    echo "Removed. Your settings are still in $config"
    exit 0
fi

install -d "$lib"
install -m755 g15-stats "$lib/g15-stats"
install -m644 g15_fonts.py "$lib/g15_fonts.py"
ln -sfn "$lib/g15-stats" /usr/local/bin/g15-stats
sed "s/@USER@/$user/" g15-stats.service > "$unit"
chmod 644 "$unit"
install -Dm644 70-g15-stats.rules "$rules"
if [ ! -e "$config" ]; then
    sudo -u "$user" mkdir -p "$(dirname "$config")"
    sudo -u "$user" tee "$config" < g15-stats.conf.example > /dev/null
fi

udevadm control --reload
udevadm trigger --action=add --subsystem-match=hidraw
udevadm trigger --action=add --subsystem-match=leds --sysname-match='g15::*'
udevadm settle
systemctl daemon-reload
systemctl enable g15-stats.service
systemctl restart g15-stats.service

echo
echo "Installed. To change settings, edit this file: $config"
sleep 3
journalctl -u g15-stats.service -n 5 --no-pager
