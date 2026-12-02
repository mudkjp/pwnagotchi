#!/usr/bin/env bash
#
# Remove the Nexmon DKMS driver and restore the Raspberry Pi OS firmware that
# was backed up by install_pi_zero_2w.sh.
#
set -euo pipefail

BACKUP_FILE="/var/lib/pwnagotchi/nexmon-backup"
DKMS_NAME="brcmfmac-nexmon"
DKMS_VERSION="6.18"

log() { printf '\033[1;32m==>\033[0m %s\n' "$*"; }
die() { printf '\033[1;31mxxx\033[0m %s\n' "$*" >&2; exit 1; }

[[ "${EUID}" -eq 0 ]] || die "run this script with sudo"

log "removing the Nexmon DKMS module"
dkms remove -m "${DKMS_NAME}" -v "${DKMS_VERSION}" --all >/dev/null 2>&1 || true
rm -f /etc/modprobe.d/brcmfmac-nexmon.conf

if [[ -f "${BACKUP_FILE}" ]]; then
  BACKUP_DIR="$(cat "${BACKUP_FILE}")"
  if [[ -d "${BACKUP_DIR}/brcm" ]]; then
    log "restoring stock firmware from ${BACKUP_DIR}"
    cp -a "${BACKUP_DIR}/brcm/." /lib/firmware/brcm/
    if [[ -d "${BACKUP_DIR}/cypress" ]]; then
      cp -a "${BACKUP_DIR}/cypress/." /lib/firmware/cypress/
    fi
  else
    log "firmware backup ${BACKUP_DIR} is missing, leaving firmware untouched"
  fi
else
  log "no firmware backup recorded, leaving firmware untouched"
fi

depmod -a
log "done; reboot to load the stock driver"
