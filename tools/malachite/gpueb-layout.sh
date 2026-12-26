#!/bin/bash
# Compare compiler layouts without executing target code or touching hardware.
set -euo pipefail
base=$(mktemp -d)
trap 'rm -rf "$base"' EXIT
for version in legacy current; do
    src=$PWD
    if [[ "$version" == legacy ]]; then src=$1; fi
    dir=$base/$version
    mkdir "$dir"
    cp "$src/drivers/gpu/mediatek/gpufreq/v2/include/gpufreq_v2.h" "$dir"
    echo 'obj-m := layout.o' > "$dir/Kbuild"
    cat > "$dir/layout.c" <<'C'
#include <linux/kernel.h>
#include "gpufreq_v2.h"
#define OFFSET(field) offsetof(struct gpufreq_shared_status, field)
const unsigned int layout[] __section(".malachite_layout") __used = {
    sizeof(struct gpufreq_shared_status),
    OFFSET(cur_fgpu), OFFSET(cur_ceiling), OFFSET(cur_floor),
    OFFSET(power_control), OFFSET(working_table_gpu), OFFSET(limit_table)
};
C
    make -s -C "$2" ARCH=arm64 LLVM=1 M="$dir" layout.o
    llvm-readelf -h "$dir/layout.o" | grep 'AArch64'
    llvm-objcopy --dump-section .malachite_layout="$dir/layout.bin" "$dir/layout.o"
done
python3 - "$base" <<'PY'
from pathlib import Path
from struct import unpack
import sys

root = Path(sys.argv[1])
old, new = [unpack("<7I", (root / v / "layout.bin").read_bytes())
            for v in ("legacy", "current")]
fields = "sizeof cur_fgpu cur_ceiling cur_floor power_control working_table_gpu limit_table"
for field, a, b in zip(fields.split(), old, new):
    print(f"GPUEB {field} 6.1={a} 6.12={b}")
if old != new:
    print("::warning::GPUEB shared memory layout differs. Firmware compatibility unverified. Keep GPU port offline.")
PY
