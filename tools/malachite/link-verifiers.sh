#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Build-only check. Do not probe hardware or select a battery profile.
set -euo pipefail
kernel=$(realpath "$1")
rev=034b70b1cbe1bb56f134bcb9d462daaec89aec7b
if [[ ${2:-} == --collect ]]; then
    work=$(realpath "$3")
    out="$work/xiaomi"
    test "$(git -C "$work" rev-parse "$rev")" = "$rev"
    test -s "$out/Module.symvers"
else
    work=$(mktemp -d)
    trap 'rm -rf "$work"' EXIT
    git init -q "$work"
    git -C "$work" remote add origin https://github.com/mt6878-devs/android_kernel_device_modules.git
    git -C "$work" fetch -q --depth=1 --filter=blob:none origin "$rev"
    git -C "$work" checkout -q "$rev" -- include/linux/hardware_info.h \
        drivers/misc/mediatek/hardware_info/hardware_info.c \
        drivers/power/supply/{sc8541_charger,bq25960_charger}.c \
        drivers/power/supply/battery_secrete
    git -C "$work" apply --whitespace=error "$PWD/tools/malachite/battery-6.12.patch"
    out="$work/providers"
    mkdir "$out"
    cp "$work/drivers/misc/mediatek/hardware_info/hardware_info.c" \
        "$work"/drivers/power/supply/battery_secrete/{battery_auth_class.c,battery_auth_class.h,auth_battery.c} "$out/"
    cat > "$out/Kbuild" <<EOF
ccflags-y += -I$work/include -I$PWD/drivers/power/supply
obj-m := hardware_info.o battery_auth_class.o auth_battery.o
EOF
    make -C "$kernel" ARCH=arm64 LLVM=1 -j3 M="$out" modules
fi
drivers="$work/drivers/power/supply/battery_secrete"
cmp "$drivers/battery_auth_class.h" "$out/battery_auth_class.h"
git -C "$work" apply --whitespace=error "$PWD/tools/malachite/verifiers-6.12.patch"
cat > "$drivers/Kbuild" <<'EOF'
CONFIG_BATT_VERIFY_BY_ST := m
CONFIG_BATT_VERIFY_BY_SLG := m
CONFIG_BATT_VERIFY_BY_DS28E30 := m
include $(src)/Makefile
ccflags-y += -I$(src)/ds28e30lib -I$(src)
EOF
make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$drivers" \
    MY_RELPROD=PROD KBUILD_EXTRA_SYMBOLS="$out/Module.symvers" modules
for pair in slg_verify:acl,slg ds28e30_verify:maxim,ds28e30 stick_verify:st,stick; do
    ko="$drivers/${pair%:*}.ko"
    llvm-readelf -h "$ko" | grep AArch64
    test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
    strings "$ko" | grep -F "${pair#*:}"
    modinfo -F depends "$ko" | tr ',' '\n' | grep -Fx battery_auth_class
    modprobe --show-modversions "$ko" | grep -w auth_device_register
    echo "Linked ${pair%:*} with $(modinfo -F depends "$ko")"
done
if [[ ${2:-} == --collect ]]; then
    python3 tools/malachite/drm/audit.py collect "$drivers"
fi
