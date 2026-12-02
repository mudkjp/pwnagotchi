# BCM43436B0 Nexmon firmware stability patch

This directory contains the byte-level stability patch from
[CoderFX/pwnagotchi-pi-zero-2w-bcm43436b0-firmware-fix](https://github.com/CoderFX/pwnagotchi-pi-zero-2w-bcm43436b0-firmware-fix)
(MIT license, see `LICENSE`).

The patch applies to the Nexmon-patched `brcmfmac43436-sdio.bin` shipped by
Kali's `firmware-nexmon` package (SHA-256
`d23e3138716fffd3f4e1de861525d653ee7f52581db7dae3737277ae7298ba64`).
The installer applies it with `scripts/patch_nexmon_firmware.py` when the
firmware matches. `LAYERS.md` describes what each of the eight patch layers
fixes.

Without this patch the Zero 2 W radio can halt after a few minutes of monitor
mode and channel hopping. The driver reports `brcmf_fw_crashed` in dmesg and
the Wi-Fi device disappears until reboot.
