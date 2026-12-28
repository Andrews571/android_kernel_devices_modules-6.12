#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Build-only experiment in the disposable checkout owned by link-mitee.sh.
set -euo pipefail
kernel=$1
work=$2
rev=$3
test "$rev" = 034b70b1cbe1bb56f134bcb9d462daaec89aec7b
# Reuse the pinned 6.1 checkout for the Xiaomi battery interface and pump ICs.
git -C "$work" checkout -q "$rev" -- include/linux/hardware_info.h \
    drivers/misc/mediatek/hardware_info/hardware_info.c \
    drivers/power/supply/{sc8541_charger,bq25960_charger}.c \
    drivers/power/supply/battery_secrete
git -C "$work" apply --check --whitespace=error "$PWD/tools/malachite/battery-6.12.patch"
git -C "$work" apply "$PWD/tools/malachite/battery-6.12.patch"
out="$work/xiaomi"
mkdir "$out"
cp "$work"/drivers/misc/mediatek/hardware_info/hardware_info.c "$out/"
cp "$work"/drivers/power/supply/{sc8541_charger.c,bq25960_charger.c,malachite-cp.h} "$out/"
cp "$work"/drivers/power/supply/battery_secrete/{auth_battery.c,battery_auth_class.c,battery_auth_class.h} "$out/"
python3 tools/malachite/check-battery.py "$out/auth_battery.c"
cat > "$out/Kbuild" <<EOF
ccflags-y += -I$work/include -I$PWD/drivers/power/supply
obj-m := hardware_info.o battery_auth_class.o auth_battery.o sc8541_charger.o bq25960_charger.o
EOF
make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$out" \
    KBUILD_EXTRA_SYMBOLS="$MALACHITE_EXPORTS/charger-class.symvers" modules
for ko in "$out"/*.ko; do
    llvm-readelf -h "$ko" | grep AArch64
    echo "$(basename "$ko") depends on $(modinfo -F depends "$ko")"
done
for binding in battery_auth_class:xiaomi,onewire_gpio sc8541_charger:sc,sc8541-standalone bq25960_charger:bq,bq25960-standalone; do
    strings "$out/${binding%:*}.ko" | grep -F "${binding#*:}"
done
awk '$3 ~ /\/(auth_battery|hardware_info|battery_auth_class)$/ {print}' "$out/Module.symvers" > "$MALACHITE_EXPORTS/xm-auth.symvers"
python3 tools/malachite/drm/audit.py collect "$out"

bash tools/malachite/link-verifiers.sh "$kernel" --collect "$work"
