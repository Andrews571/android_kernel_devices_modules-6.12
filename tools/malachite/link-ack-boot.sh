#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Cross-build upstream first-stage candidates. No module loading or packaging.
set -euo pipefail
kernel=$(realpath "$1")
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
test "$(git -C "$kernel" rev-parse HEAD)" = 105b5745f1d771060aa9fb7f75821f69bb2298fd
for key in ZRAM ZSMALLOC; do grep -qx "CONFIG_$key=m" "$kernel/.config"; done
for key in RESET_CONTROLLER MFD_SYSCON ARM_PMU PERF_EVENTS; do
    grep -qx "CONFIG_$key=y" "$kernel/.config"
done
cp "$kernel/mm/zsmalloc.c" "$out/"
cp "$kernel"/drivers/block/zram/*.{c,h} "$out/"
cp "$kernel"/drivers/power/reset/{reboot-mode,syscon-reboot-mode}.c "$out/"
cp "$kernel/drivers/reset/reset-ti-syscon.c" "$kernel/drivers/perf/arm_dsu_pmu.c" "$out/"
# Follow the ACK compression and Android ioctl choices exactly. The four
# non-memory modules are candidates only, outside the base GKI config.
cp "$kernel/drivers/block/zram/Makefile" "$out/Kbuild"
cat >> "$out/Kbuild" <<'EOF'

obj-m += zsmalloc.o reboot-mode.o syscon-reboot-mode.o reset-ti-syscon.o arm_dsu_pmu.o
EOF
make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$out" modules
for name in zram zsmalloc reboot-mode syscon-reboot-mode reset-ti-syscon arm_dsu_pmu; do
    ko="$out/$name.ko"
    llvm-readelf -h "$ko" | grep AArch64
    llvm-readelf -SW "$ko" | grep __versions
    test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
    echo "$name.ko depends on $(modinfo -F depends "$ko")"
done
python3 tools/malachite/drm/audit.py collect "$out"
