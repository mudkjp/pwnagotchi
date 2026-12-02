#!/usr/bin/env bash
#
# Install pwnagotchi on a 64-bit Raspberry Pi OS (Trixie or newer) running on a
# Raspberry Pi Zero 2 W. The script builds bettercap for aarch64, installs the
# aarch64 pwngrid binary, the Nexmon-patched brcmfmac driver and firmware, the
# Python project (through uv) and the systemd services.
#
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
KERNEL="$(uname -r)"
ARCH="$(dpkg --print-architecture)"
MODEL="$(tr -d '\0' </proc/device-tree/model 2>/dev/null || true)"
DKMS_NAME="brcmfmac-nexmon"
DKMS_VERSION="6.18"
FIRMWARE_URL="https://http.kali.org/kali/pool/non-free-firmware/f/firmware-nexmon/firmware-nexmon_0.2_all.deb"
FIRMWARE_SHA256="2e0b25cd01df3df877cbf614aaa111c431fc5f0d49ee708e4b99d727dadf008e"
NEXMON_COMMIT="a4951d42604a1516c66d14dcfeb479ed52dbf7b2"
NEXMON_DRIVER_URL="https://github.com/jayofelony/brcmfmac-nexmon-dkms/archive/${NEXMON_COMMIT}.tar.gz"
NEXMON_DRIVER_SHA256="75eb749ea82afe96196afd39144627654dfb235b65a841d0347f650b17af0007"
BETTERCAP_VERSION="v2.42.0"
BETTERCAP_SHA256="cdcce5b68b426c286b0b6aa1aabd2c84f6e891dd3b6e441d4a61de07ccf653a3"
PWNGRID_URL="https://github.com/evilsocket/pwngrid/releases/download/v1.10.3/pwngrid_linux_aarch64_v1.10.3.zip"
VENV_DIR="/opt/pwnagotchi/venv"
BACKUP_FILE="/var/lib/pwnagotchi/nexmon-backup"
REBUILD_NEXMON=0

log() { printf '\033[1;32m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m!!!\033[0m %s\n' "$*"; }
die() { printf '\033[1;31mxxx\033[0m %s\n' "$*" >&2; exit 1; }

if [[ "${1:-}" == "--rebuild-nexmon" ]]; then
  REBUILD_NEXMON=1
fi

[[ "${EUID}" -eq 0 ]] || die "run this script with sudo"
[[ "${ARCH}" == "arm64" ]] || die "this installer only supports 64-bit Raspberry Pi OS (found ${ARCH})"

if [[ -n "${MODEL}" && "${MODEL}" != *"Raspberry Pi Zero 2"* ]]; then
  warn "this does not look like a Raspberry Pi Zero 2 W (model: ${MODEL})"
fi

log "installing system dependencies"
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends \
  ca-certificates curl unzip dkms kmod build-essential \
  libdbus-1-dev libglib2.0-dev libpcap-dev libusb-1.0-0-dev \
  libnetfilter-queue-dev iw net-tools dnsmasq golang-go

# The versioned header package is the one DKMS needs. Fall back to the
# meta-package on images that do not publish a versioned package name.
if ! apt-get install -y "linux-headers-${KERNEL}" >/dev/null 2>&1; then
  apt-get install -y linux-headers-rpi-v8
fi

log "installing uv"
export PATH="/usr/local/bin:${PATH}"
if ! command -v uv >/dev/null 2>&1; then
  TMP_DIR="$(mktemp -d /var/tmp/pwnagotchi-uv.XXXXXX)"
  curl -LsSf https://astral.sh/uv/install.sh -o "${TMP_DIR}/install.sh"
  UV_INSTALL_DIR=/usr/local/bin sh "${TMP_DIR}/install.sh"
  rm -rf "${TMP_DIR}"
fi

log "installing the Python environment"
mkdir -p "$(dirname "${VENV_DIR}")" /opt/pwnagotchi/python

# an older install may have put the managed interpreter under /root, which the
# normal user cannot execute; recreate it in the shared /opt directory.
if [[ -e "${VENV_DIR}/bin/python" ]] && readlink -f "${VENV_DIR}/bin/python" | grep -q '^/root/'; then
  log "recreating the virtualenv outside /root"
  rm -rf "${VENV_DIR}"
fi
UV_PYTHON_INSTALL_DIR=/opt/pwnagotchi/python \
  UV_PROJECT_ENVIRONMENT="${VENV_DIR}" \
  uv sync --project "${REPO_DIR}" --frozen --no-dev
chmod -R a+rX /opt/pwnagotchi
ln -sfn "${VENV_DIR}/bin/pwnagotchi" /usr/local/bin/pwnagotchi

log "building bettercap ${BETTERCAP_VERSION}"
TMP_DIR="$(mktemp -d /var/tmp/pwnagotchi-bettercap.XXXXXX)"
curl -fsSL "https://github.com/bettercap/bettercap/archive/refs/tags/${BETTERCAP_VERSION}.tar.gz" \
  -o "${TMP_DIR}/bettercap.tar.gz"
echo "${BETTERCAP_SHA256}  ${TMP_DIR}/bettercap.tar.gz" | sha256sum -c -
tar -xzf "${TMP_DIR}/bettercap.tar.gz" -C "${TMP_DIR}"
BUILD_DIR="/var/cache/pwnagotchi/build"
install -d "${BUILD_DIR}"
(
  cd "${TMP_DIR}/bettercap-${BETTERCAP_VERSION#v}"
  GOTMPDIR="${BUILD_DIR}" TMPDIR="${BUILD_DIR}" \
    GOMAXPROCS=2 CGO_ENABLED=1 go build -p 2 -trimpath -o /usr/local/bin/bettercap .
)
rm -rf "${TMP_DIR}" "${BUILD_DIR}"

log "installing pwngrid (aarch64)"
download_and_install() {
  local url="$1"
  local name="$2"
  local tmp
  tmp="$(mktemp -d /var/tmp/pwnagotchi-dl.XXXXXX)"

  curl -fsSL "${url}" -o "${tmp}/${name}.zip"
  curl -fsSL "${url%.zip}.sha256" -o "${tmp}/${name}.sha256"
  unzip -q -o "${tmp}/${name}.zip" -d "${tmp}"

  local expected actual
  expected="$(sed -n 's/^SHA256([^)]*)= *//p' "${tmp}/${name}.sha256" | tr -d '[:space:]')"
  actual="$(sha256sum "${tmp}/${name}" | awk '{print $1}')"
  [[ -n "${expected}" && "${expected}" == "${actual}" ]] || die "checksum mismatch for ${name}"
  install -m 0755 "${tmp}/${name}" "/usr/local/bin/${name}"
  rm -rf "${tmp}"
}

download_and_install "${PWNGRID_URL}" pwngrid
ln -sfn /usr/local/bin/bettercap /usr/bin/bettercap
ln -sfn /usr/local/bin/pwngrid /usr/bin/pwngrid

install -d /usr/local/share/bettercap/caplets
install -m 0644 "${REPO_DIR}"/builder/data/usr/local/share/bettercap/caplets/*.cap \
  /usr/local/share/bettercap/caplets/

log "installing the Nexmon brcmfmac driver"
if [[ "${REBUILD_NEXMON}" -eq 1 ]] || ! dkms status -m "${DKMS_NAME}" -v "${DKMS_VERSION}" 2>/dev/null | grep -q installed; then
  TMP_DIR="$(mktemp -d /var/tmp/pwnagotchi-nexmon.XXXXXX)"
  curl -fsSL "${NEXMON_DRIVER_URL}" -o "${TMP_DIR}/nexmon-driver.tar.gz"
  echo "${NEXMON_DRIVER_SHA256}  ${TMP_DIR}/nexmon-driver.tar.gz" | sha256sum -c -
  tar -xzf "${TMP_DIR}/nexmon-driver.tar.gz" -C "${TMP_DIR}"

  rm -rf "/usr/src/${DKMS_NAME}-${DKMS_VERSION}"
  mv "${TMP_DIR}/brcmfmac-nexmon-dkms-${NEXMON_COMMIT}" "/usr/src/${DKMS_NAME}-${DKMS_VERSION}"
  rm -rf "/usr/src/${DKMS_NAME}-${DKMS_VERSION}/debian" "${TMP_DIR}"
  sed -i 's/PACKAGE_VERSION="6.6"/PACKAGE_VERSION="6.18"/' \
    "/usr/src/${DKMS_NAME}-${DKMS_VERSION}/dkms.conf"

  dkms remove -m "${DKMS_NAME}" -v "${DKMS_VERSION}" --all >/dev/null 2>&1 || true
  dkms add -m "${DKMS_NAME}" -v "${DKMS_VERSION}"
  dkms build -m "${DKMS_NAME}" -v "${DKMS_VERSION}" -k "${KERNEL}"
  dkms install -m "${DKMS_NAME}" -v "${DKMS_VERSION}" -k "${KERNEL}" --force
else
  log "Nexmon driver already installed, use --rebuild-nexmon to rebuild it"
fi

log "installing the Nexmon firmware"
TMP_DIR="$(mktemp -d /var/tmp/pwnagotchi-fw.XXXXXX)"
curl -fsSL "${FIRMWARE_URL}" -o "${TMP_DIR}/firmware-nexmon.deb"
echo "${FIRMWARE_SHA256}  ${TMP_DIR}/firmware-nexmon.deb" | sha256sum -c -
dpkg-deb -x "${TMP_DIR}/firmware-nexmon.deb" "${TMP_DIR}/root"

BACKUP_DIR="/var/backups/pwnagotchi/nexmon-$(date +%Y%m%d-%H%M%S)"
install -d "${BACKUP_DIR}/brcm" "${BACKUP_DIR}/cypress"
cp -a /lib/firmware/brcm/. "${BACKUP_DIR}/brcm/" 2>/dev/null || true
cp -a /lib/firmware/cypress/. "${BACKUP_DIR}/cypress/" 2>/dev/null || true
install -d "$(dirname "${BACKUP_FILE}")"
echo "${BACKUP_DIR}" > "${BACKUP_FILE}"

cp -a "${TMP_DIR}/root/usr/lib/firmware/brcm/." /lib/firmware/brcm/
cp -a "${TMP_DIR}/root/usr/lib/firmware/cypress/." /lib/firmware/cypress/ 2>/dev/null || true
install -m 0644 "${TMP_DIR}/root/usr/lib/modprobe.d/rpi-brcmfmac.conf" \
  /etc/modprobe.d/brcmfmac-nexmon.conf
rm -rf "${TMP_DIR}"

# This patch is for the exact firmware shipped by Kali's firmware-nexmon.
# It keeps the radio alive during monitor-mode channel hopping on the Zero 2 W.
if ! python3 "${REPO_DIR}/scripts/patch_nexmon_firmware.py" \
    /lib/firmware/brcm/brcmfmac43436-sdio.bin; then
  warn "firmware stability patch was not applied; skipping"
fi
depmod -a

log "building the libpcap rfmon shim"
cc -shared -fPIC -O2 -o /usr/local/lib/libpcap-rfmon-shim.so \
  "${REPO_DIR}/scripts/pcap_rfmon_shim.c"

log "installing pwnagotchi services and scripts"
install -m 0755 "${REPO_DIR}/builder/data/usr/bin/pwnlib" /usr/bin/pwnlib
install -m 0755 "${REPO_DIR}/builder/data/usr/bin/monstart" /usr/bin/monstart
install -m 0755 "${REPO_DIR}/builder/data/usr/bin/monstop" /usr/bin/monstop
install -m 0755 "${REPO_DIR}/builder/data/usr/bin/bettercap-launcher" /usr/bin/bettercap-launcher
install -m 0755 "${REPO_DIR}/builder/data/usr/bin/pwnagotchi-launcher" /usr/bin/pwnagotchi-launcher
install -m 0644 "${REPO_DIR}"/builder/data/etc/systemd/system/*.service /etc/systemd/system/

install -d /etc/pwnagotchi
if [[ ! -f /etc/pwnagotchi/config.toml ]]; then
  cat > /etc/pwnagotchi/config.toml <<'EOF'
# Raspberry Pi Zero 2 W, headless by default. Enable a display here if you
# have one attached.
ui.display.enabled = false
ai.enabled = true
ai.path = "/root/brain.nn"
main.plugins.auto-update.enabled = false

# Passive mode: do not send deauthentication or association frames. Set these
# to true only on networks you own or have explicit permission to test.
personality.deauth = false
personality.associate = false
main.plugins.grid.report = false
EOF
fi

if [[ ! -f /etc/pwnagotchi/id_ed25519 ]]; then
  /usr/local/bin/pwngrid -generate -keys /etc/pwnagotchi >/dev/null 2>&1 || true
fi

systemctl daemon-reload
systemctl enable pwnagotchi.service bettercap.service pwngrid-peer.service

log "installation complete"
echo
echo "Reboot to load the Nexmon driver and firmware:"
echo "  sudo reboot"
echo
echo "If Wi-Fi does not come back after the reboot, restore the stock driver with:"
echo "  sudo ${REPO_DIR}/scripts/restore_nexmon.sh"
echo
echo "The configuration is in /etc/pwnagotchi/config.toml."
