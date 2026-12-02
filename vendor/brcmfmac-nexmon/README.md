# brcmfmac with Nexmon patches

This is the Nexmon-patched `brcmfmac` driver source needed for monitor mode and
frame injection on the Broadcom/Cypress Wi-Fi chips used by Raspberry Pi boards.

Source: https://github.com/jayofelony/brcmfmac-nexmon-dkms at commit
`a4951d42604a1516c66d14dcfeb479ed52dbf7b2` (driver import from
seemoo-lab/nexmon 6.18.39.3). The local `dkms.conf` uses the `6.18` package
version so it can be built with DKMS on Raspberry Pi OS kernels 6.18.x.

The files carry `SPDX-License-Identifier: ISC` headers. See the individual
source files for the copyright notices.
