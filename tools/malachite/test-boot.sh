#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Test-only unsigned Android 14 GKI boot v4, with init_boot kept separate.
set -euo pipefail
k=$(realpath "$1")
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
git init -q "$out/tools"
git -C "$out/tools" fetch -q --depth 1 https://github.com/LineageOS/android_system_tools_mkbootimg 68697756a3ad6a2f123534b21ad55b9d4a97f0b5
git -C "$out/tools" checkout -q FETCH_HEAD
cd "$out"
grep -qx CONFIG_ARM64_4K_PAGES=y "$k/.config"
lz4 -l -12 -q "$k/arch/arm64/boot/Image" Image.lz4
python3 tools/mkbootimg.py --header_version 4 --pagesize 4096 --kernel Image.lz4 --output boot.img
python3 tools/unpack_bootimg.py --boot_img boot.img --out unpacked
cmp Image.lz4 unpacked/kernel
lz4 -dq unpacked/kernel restored
cmp "$k/arch/arm64/boot/Image" restored
python3 - <<'PY'
from pathlib import Path
import struct
data = Path("boot.img").read_bytes()
size = Path("Image.lz4").stat().st_size
magic, kernel, rd, osver, header = struct.unpack_from("<8s4I", data)
if (magic, kernel, rd, header) != (b"ANDROID!", size, 0, 1584):
    raise ValueError("unexpected GKI header or ramdisk")
if struct.unpack_from("<I", data, 40)[0] != 4 or struct.unpack_from("<I", data, 1580)[0]:
    raise ValueError("expected unsigned v4 test header")
if len(data) != 4096 + ((size + 4095) & ~4095) or len(data) > 67108864:
    raise ValueError("boot layout or partition overflow")
if Path("restored").read_bytes()[56:60] != b"ARMd":
    raise ValueError("bad arm64 Image magic")
print("Verified GKI boot v4 round trip", len(data), "bytes")
PY
sha256sum Image.lz4 boot.img
if [[ -n ${XM_TEST_OUTPUT:-} ]]; then
    cp boot.img "$XM_TEST_OUTPUT/boot-v4.unsigned.test"
fi
