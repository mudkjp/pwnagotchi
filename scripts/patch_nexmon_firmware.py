#!/usr/bin/env python3
import hashlib
import os
import sys

INPUT_SHA256 = "d23e3138716fffd3f4e1de861525d653ee7f52581db7dae3737277ae7298ba64"
OUTPUT_SHA256 = "a196d53d41feff34d874f67fdb4be681785ce1b71a7d5f72e572ca013cf87eb4"

# Byte patches from CoderFX/pwnagotchi-pi-zero-2w-bcm43436b0-firmware-fix
# (MIT), inplace-v7.txt. Only the offset/old/new data is embedded here.
PATCH = [
    (0x00000C, "112000", "9DC003"),
    (0x000030, "112000", "DBC903"),
    (0x0113F4, "05", "FF"),
    (0x011430, "05", "FF"),
    (0x011460, "0A", "FF"),
    (0x01148A, "25", "2A"),
    (0x01148C, "BDDE", "EBFD"),
    (0x019654, "1D", "22"),
    (0x019656, "D8DD", "06FD"),
    (0x019C18, "1D", "22"),
    (0x019C1A, "F6DA", "24FA"),
    (0x0204C8, "1A46C81890F972000133082B0244F8D1002AB8BF0732D20850B2704710B5836893F8", "69B11A46C81890F972000133082B0244F8D1002AB8BF0732D20810B2704700207047"),
    (0x03C064, "0000", "DDF8"),
    (0x03C067, "000000000000000000000000000000000000000000", "C0ACF1050CBCF1020F0AD84CF2940CC0F2030CDCF8"),
    (0x03C07E, "00000000", "0130CCF8"),
    (0x03C085, "00000000000000000000000000", "20704747F2092CC0F2830C6047"),
    (0x03C09C, "000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000", "EFF30880D0F8181044F2D412C0F28002914215D344F29422C0F2800291420FD244F28F21C0F28001C0F818104CF29801C0F20301D1F8"),
    (0x03C0D3, "0000000000", "200132C1F8"),
    (0x03C0D9, "000000000000", "20704742F211"),
    (0x03C0E0, "0000", "C0F2"),
    (0x03C0E5, "00", "47"),
    (0x03C0E8, "0000000000000000000000000000", "4368DFF830C063450AD10830083A"),
    (0x03C0F7, "0000000000000000000000000000000000", "2A0EDD03780B7001300131013AF9D107E0"),
    (0x03C109, "0000000000000000000000000000000000", "2A05DD0B78037001300131013AF9D17047"),
    (0x03C11B, "00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000", "BFFECAADDE10B5416844F2D412C0F28002914212D344F29422C0F2800291420CD244F28F22C0F28002C0F86C204CF25813C0F203031C6801341C6010BD"),
    (0x03C9DA, "000000000000000000000000000000000000000000000000000000", "08980538022806D80598069002480168013101607047704794C003"),
    (0x03CB08, "000000", "21C103"),
    (0x04D056, "CDF73BFF", "002000BF"),
    (0x063132, "A1F34FF0", "D8F7D9FF"),
]


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def main(path):
    with open(path, "rb") as fp:
        original = fp.read()

    current = sha256(original)
    if current == OUTPUT_SHA256:
        print("%s already has the stability patch" % path)
        return 0
    if current != INPUT_SHA256:
        print("%s does not match the supported firmware (sha256=%s)" % (path, current))
        return 1

    data = bytearray(original)
    for offset, old_hex, new_hex in PATCH:
        old = bytes.fromhex(old_hex)
        new = bytes.fromhex(new_hex)

        if data[offset:offset + len(old)] != old:
            raise ValueError("unexpected bytes at 0x%X" % offset)
        data[offset:offset + len(new)] = new

    if sha256(data) != OUTPUT_SHA256:
        raise ValueError("patched firmware hash does not match")

    temp = "%s.tmp" % path
    with open(temp, "wb") as fp:
        fp.write(data)
    os.replace(temp, path)
    print("patched %s" % path)
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch_nexmon_firmware.py <firmware.bin>")
    raise SystemExit(main(sys.argv[1]))
