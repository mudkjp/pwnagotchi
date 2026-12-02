#!/usr/bin/env bash
#
# Enable the USB Ethernet gadget on a Raspberry Pi Zero 2 W. The Pi gets
# 10.0.0.2/24 on usb0; the computer connected to the USB data port can use
# 10.0.0.1/24 and reach the Pi at 10.0.0.2.
#
set -euo pipefail

CONFIG="/boot/firmware/config.txt"
CMDLINE="/boot/firmware/cmdline.txt"

log() { printf '\033[1;32m==>\033[0m %s\n' "$*"; }
die() { printf '\033[1;31mxxx\033[0m %s\n' "$*" >&2; exit 1; }

[[ "${EUID}" -eq 0 ]] || die "run this script with sudo"
[[ -f "${CONFIG}" && -f "${CMDLINE}" ]] || die "Raspberry Pi OS boot files not found"

if ! grep -q '^dtoverlay=dwc2$' "${CONFIG}"; then
  log "enabling the dwc2 overlay"
  printf '\n[all]\ndtoverlay=dwc2\n' >> "${CONFIG}"
fi

if ! grep -q 'modules-load=dwc2,g_ether' "${CMDLINE}"; then
  log "loading dwc2 and g_ether at boot"
  sed -i 's/$/ modules-load=dwc2,g_ether/' "${CMDLINE}"
fi

if ! nmcli -t -f NAME connection show | grep -qx 'pwnagotchi-usb'; then
  log "creating the usb0 NetworkManager connection"
  nmcli connection add type ethernet ifname usb0 con-name pwnagotchi-usb \
    ipv4.method manual ipv4.addresses 10.0.0.2/24 ipv6.method disabled \
    connection.autoconnect yes
fi

log "USB gadget configured"
echo
echo "Reboot, then connect to the Pi at 10.0.0.2."
echo "On the host, configure the new USB Ethernet interface with 10.0.0.1/24."
