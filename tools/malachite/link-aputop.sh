#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Keep the 6878 cooler and power sequence together. The new common driver
# registers its own cooler and has no MT6878 match.
set -euo pipefail
kernel=$(realpath "$1")
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
base=$PWD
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
cp -r "$apu" "$out/apusys"
apu="$out/apusys"
cd "$apu/power"
sed -i -E '/^static int [a-z_]+_remove\(struct platform_device/,/^}/ {s/static int/static void/;s/return 0;/return;/;}' \
    2.5/common/{apu-driver,apu-rpc}.c 2.5/devices/*.c
sed -i 's/^const int _apu_rpc_engid/int _apu_rpc_engid/' 2.5/common/apu-rpc.c
sed -i 's/^static const enum DVFS_USER _apupw_dbg_id2user/static enum DVFS_USER _apupw_dbg_id2user/' 2.5/common/apu-dbg.c
sed -i '1i#include <linux/of_platform.h>' 2.5/common/apu-of.c
sed -i -e '1i#include <linux/property.h>' -e 's/of_device_get_match_data/device_get_match_data/g' 3.0/aputop_drv.c
sed -i -E 's/__assign_str\(([a-z_]+), \1\)/__assign_str(\1)/g' 2.5/inc/events/apu_events.h
sed -i -e '/^static int apu_top_remove(/,/^}/ {s/static int/static void/;s/return -ENODEV;/return;/;s/return 0;/return;/;}' \
    -e '/\.compatible = "mt[0-9]*,apu_top_3"/{ /mt6878,/!d; }' 3.0/aputop_drv.c
grep -F '"mt6878,apu_top_3"' 3.0/aputop_drv.c
# Select only the matching platform objects, preserving common 2.5 exports.
sed '/^ifneq (.*wildcard/,$d' Makefile | sed "s|\$(DEVICE_MODULES_PATH)/drivers/misc/mediatek/apusys|$apu|g" > Kbuild
cat >> Kbuild <<EOF
SRC += 3.0/platform/mt6878_aputop.o 3.0/platform/mt6878_ao.o 3.0/platform/mt6878_pwr_func.o apu_top_entry.o
ccflags-y += -I$PWD/2.5/inc -I$PWD/3.0/inc -I$PWD -I$m/include -I$m/include/mt-plat -I$m/../../../include -I$m/../../../include/linux/soc/mediatek
ccflags-y += -DMT6878_PLAT_DATA -DCONFIG_DEVICE_MODULES_MTK_THERMAL=1 -DCONFIG_MTK_AEE_FEATURE_MODULE=1 -DCONFIG_MTK_AEE_AED_MODULE=1 -DCONFIG_MTK_APUSYS_SUPPORT_MODULE=1
obj-m := apu_top.o
apu_top-y := \$(SRC)
EOF
args=(-C "$kernel" M="$PWD" ARCH=arm64 LLVM=1 -j4 -k DEVICE_MODULES_PATH="$legacy")
if [[ $# == 1 ]]; then
    make "${args[@]}" apu_top.o
    llvm-nm -u apu_top.o | awk '{print $NF}' | sort > "$out/imports"
    awk '{print $2}' "$kernel/Module.symvers" | sort > "$out/ack"
    comm -23 "$out/imports" "$out/ack"
    exit 0
fi
providers=("$MALACHITE_EXPORTS"/{gpu,early,cmdq,ged,supply,dvfsrc,power,panel,drm,thermal,modem,peripherals,ffa,mobicore,iommu,mmqos,charging,vendor,media,isp,clients,xm-auth,cpufreq,blocktag}.symvers)
make "${args[@]}" KBUILD_EXTRA_SYMBOLS="${providers[*]}" modules
llvm-readelf -h apu_top.ko | grep AArch64
test "$(modinfo -F vermagic apu_top.ko | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
strings apu_top.ko | grep -F 'mt6878,apu_top_3'
echo "apu_top.ko depends on $(modinfo -F depends apu_top.ko)"
python3 "$base/tools/malachite/drm/audit.py" collect "$PWD"
cp Module.symvers "$MALACHITE_EXPORTS/aputop.symvers"
cd "$base"
bash tools/malachite/check-apusys.sh "$kernel" "$legacy"
