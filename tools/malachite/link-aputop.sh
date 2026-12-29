#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Keep the 6878 cooler and power sequence together. The new common driver
# registers its own cooler and has no MT6878 match.
set -euo pipefail
kernel=$(realpath "$1")
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
legacy=${2:-$out/donor}
rev=034b70b1cbe1bb56f134bcb9d462daaec89aec7b
if [[ $# == 1 ]]; then
    git init -q "$legacy"
    git -C "$legacy" remote add origin https://github.com/mt6878-devs/android_kernel_device_modules.git
    git -C "$legacy" fetch -q --depth=1 --filter=blob:none origin "$rev"
fi
test "$(git -C "$legacy" rev-parse FETCH_HEAD)" = "$rev"
git -C "$legacy" checkout -q FETCH_HEAD -- drivers/misc/mediatek/apusys/{power,include,debug}
m=$PWD/drivers/misc/mediatek
apu=$legacy/drivers/misc/mediatek/apusys
cp -r "$apu/power" "$out/"
cd "$out/power"
sed -i -e '/^static int apu_top_remove(/,/^}/ {s/static int/static void/;s/return -ENODEV;/return;/;s/return 0;/return;/;}' \
    -e '/\.compatible = "mt[0-9]*,apu_top_3"/{ /mt6878,/!d; }' 3.0/aputop_drv.c
grep -F '"mt6878,apu_top_3"' 3.0/aputop_drv.c
# Select only the matching platform objects, preserving common 2.5 exports.
sed '/^ifneq (.*wildcard/,$d' Makefile > Kbuild
cat >> Kbuild <<EOF
SRC += 3.0/platform/mt6878_aputop.o 3.0/platform/mt6878_ao.o 3.0/platform/mt6878_pwr_func.o apu_top_entry.o
ccflags-y += -I$PWD/2.5/inc -I$PWD/3.0/inc -I$PWD -I$m/include -I$m/include/mt-plat -I$m/../../../include -I$m/../../../include/linux/soc/mediatek
ccflags-y += -DMT6878_PLAT_DATA -DCONFIG_DEVICE_MODULES_MTK_THERMAL=1 -DCONFIG_MTK_AEE_FEATURE_MODULE=1 -DCONFIG_MTK_APUSYS_SUPPORT_MODULE=1
obj-m := apu_top.o
apu_top-y := \$(SRC)
EOF
make -C "$kernel" M="$PWD" ARCH=arm64 LLVM=1 -j4 -k DEVICE_MODULES_PATH="$legacy" apu_top.o
