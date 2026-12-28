#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Assemble unsigned layout tests only. Keep the original overlay image intact.
set -euo pipefail
k=$(realpath "$1")
out=$(realpath "$2")
git init -q "$out/tools"
git -C "$out/tools" fetch -q --depth 1 https://github.com/LineageOS/android_system_tools_mkbootimg 68697756a3ad6a2f123534b21ad55b9d4a97f0b5
git -C "$out/tools" checkout -q FETCH_HEAD
d=arch/arm64/boot/dts/mediatek
clang -E -nostdinc -undef -D__DTS__ -x assembler-with-cpp -Iinclude -Iarch/arm64/boot/dts \
    -I"$d" -I"$k/include" -I"$k/scripts/dtc/include-prefixes" "$d/mt6878.dts" -o "$out/soc.dts"
dtc -q -@ -I dts -O dtb -o "$out/new.dtb" "$out/soc.dts"
cd "$out"
test "$(git hash-object dtbo.img)" = 104608dcde05aca64aa3457ef05e3d8607dbf4e2
python3 - <<'PY'
from pathlib import Path
import struct
image = Path("dtbo.img").read_bytes()
header = struct.unpack_from(">16I", image)
if header[:8] != (0xd7b7ab1e, 84017, 32, 32, 1, 32, 2048, 0) or header[8:10] != (83953, 64):
    raise ValueError("unexpected pinned overlay table")
Path("overlay.dtbo").write_bytes(image[64:84017])
blob = Path("new.dtb").read_bytes()
if struct.unpack_from(">2I", blob) != (0xd00dfeed, len(blob)):
    raise ValueError("bad new base DTB")
# Same Android single-entry table layout as the reference mt6878.dtb.
table = struct.pack(">16I", 0xd7b7ab1e, len(blob)+64, 32, 32, 1, 32, 2048, 0,
                    len(blob), 64, 0, 0, 0, 0, 0, 0)
Path("dtb.img").write_bytes(table + blob)
PY
fdtoverlay -i new.dtb -o merged.dtb overlay.dtbo
printf 'androidboot.serialconsole=0\n' > bootconfig
cmdline='bootopt=64S3,32N2,64N2 rcupdate.rcu_expedited=1 rcu_nocbs=all rcutree.enable_rcu_lazy log_buf_len=1024K sysctl.kernel.sched_pelt_multiplier=4 cgroup.memory=nokmem cgroup_disable=memory'
for profile in standard ISE; do
    fragment="$MALACHITE_EXPORTS/test-$profile/modules.cpio.lz4"
    image="$profile.img"
    python3 tools/mkbootimg.py --header_version 4 --pagesize 4096 --base 0x3fff8000 \
        --kernel_offset 0x8000 --ramdisk_offset 0x26f08000 --tags_offset 0x07c88000 \
        --dtb_offset 0x07c88000 --dtb dtb.img --vendor_bootconfig bootconfig \
        --vendor_cmdline "$cmdline" --vendor_boot "$image" \
        --ramdisk_type dlkm --ramdisk_name modules --vendor_ramdisk_fragment "$fragment"
    python3 tools/unpack_bootimg.py --boot_img "$image" --out "$profile"
    cmp "$fragment" "$profile/vendor_ramdisk00"
    cmp dtb.img "$profile/dtb"
    cmp bootconfig "$profile/bootconfig"
    python3 - "$image" "$fragment" <<'PY'
from pathlib import Path
import struct
import sys
img, fragment = map(Path, sys.argv[1:])
data = img.read_bytes()
size = fragment.stat().st_size
dt = Path("dtb.img").stat().st_size
bc = Path("bootconfig").stat().st_size
def align(n):
    return (n + 4095) & ~4095
if struct.unpack_from("<8s5I", data) != (b"VNDRBOOT", 4, 4096, 0x40000000, 0x66f00000, size):
    raise ValueError("invalid vendor boot v4 offsets")
if struct.unpack_from("<IIQ4I", data, 2096) != (2128, dt, 0x47c80000, 108, 1, 108, bc):
    raise ValueError("invalid DTB or ramdisk table header")
pos = 4096 + align(size) + align(dt)
if struct.unpack_from("<III32s", data, pos) != (size, 0, 3, b"modules".ljust(32, bytes(1))):
    raise ValueError("unexpected DLKM entry")
if len(data) != pos + 4096 + align(bc) or len(data) > 67108864:
    raise ValueError("vendor_boot layout exceeds partition or has wrong padding")
print("Verified vendor_boot layout", img, len(data), "bytes, remaining", 67108864-len(data))
PY
    tail -c +65 "$profile/dtb" > "$profile/base.dtb"
    fdtoverlay -i "$profile/base.dtb" -o "$profile/merged.dtb" overlay.dtbo
    cmp merged.dtb "$profile/merged.dtb"
done
