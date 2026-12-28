#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Candidate only. Do not load or change any DVFS setting.
set -euo pipefail
kernel=$(realpath "$1")
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp drivers/cpufreq/mediatek-cpufreq-hw_{main.c,fdvfs.c,fdvfs.h} "$work/"
cat > "$work/Kbuild" <<'EOF'
obj-m := mediatek-cpufreq-hw.o
mediatek-cpufreq-hw-y := mediatek-cpufreq-hw_main.o mediatek-cpufreq-hw_fdvfs.o
EOF
make -C "$kernel" ARCH=arm64 LLVM=1 -j3 M="$work" modules
ko=$work/mediatek-cpufreq-hw.ko
llvm-readelf -h "$ko" | grep AArch64
test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
strings "$ko" | grep -Fx 'mediatek,cpufreq-hw'
modprobe --show-modversions "$ko" > "$work/imports"
for sym in cpufreq_register_driver cpufreq_unregister_driver register_die_notifier unregister_die_notifier; do
    grep -w "$sym" "$work/imports"
done
python3 tools/malachite/drm/audit.py collect "$work"
cp "$work/Module.symvers" "$MALACHITE_EXPORTS/cpufreq.symvers"
