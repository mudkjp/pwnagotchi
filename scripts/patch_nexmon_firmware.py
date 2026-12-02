#!/usr/bin/env python3
import hashlib
import os
import sys

INPUT_SHA256 = "d23e3138716fffd3f4e1de861525d653ee7f52581db7dae3737277ae7298ba64"
OUTPUT_SHA256 = "a196d53d41feff34d874f67fdb4be681785ce1b71a7d5f72e572ca013cf87eb4"

PATCH_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "..", "vendor", "nexmon-firmware", "inplace-v7.txt")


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
    with open(PATCH_PATH, "r", encoding="utf-8") as fp:
        for line in fp:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            offset, old_hex, new_hex = [part.strip() for part in line.split("|")[:3]]
            offset = int(offset, 16)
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
