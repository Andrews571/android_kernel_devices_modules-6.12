#!/bin/bash
# Experimental Kbuild only. Do not install these objects alongside the common wrapper.
set -euo pipefail
w=$PWD
m=$w/drivers/misc/mediatek
g=$w/drivers/gpu/mediatek
ref=$1/drivers/gpu/mediatek/gpufreq/v2
test "$(git -C "$1" rev-parse HEAD)" = 034b70b1cbe1bb56f134bcb9d462daaec89aec7b
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp "$ref"/{gpufreq_v2,gpufreq_debug,gpufreq_history,gpu_misc,gpuppm,gpufreq_mt6878}.c "$work"
cp -R "$ref/include" "$work"
cd "$work"
# Keep all GPUEB-facing types from 6.1 together. Only adapt Linux APIs.
sed -i -e 's/static int __gpufreq_pdrv_remove/static void __gpufreq_pdrv_remove/' \
       -e '/^static void __gpufreq_pdrv_remove(.*)$/,/^}/ { /return GPUFREQ_SUCCESS;/d; }' gpufreq_mt6878.c
sed -i 's/__assign_str(str0, string)/__assign_str(str0)/; s/__assign_str(str1, sub_string)/__assign_str(str1)/' include/gpu_hardstop.h
sed -i 's|<mt-plat/mboot_params.h>|<mboot_params.h>|' include/gpufreq_common.h
sed -i 's/int power_count = 0, active_count = 0;/int power_count = 0;/' gpufreq_v2.c
cmp "$ref/include/gpufreq_v2.h" include/gpufreq_v2.h
cmp "$ref/include/gpufreq_ipi.h" include/gpufreq_ipi.h
cat > Kbuild <<EOF
LINUXINCLUDE := -I$work/include -I$w/include -I$w/include/uapi \$(LINUXINCLUDE)
ccflags-y += -I$g/ged/include -I$g/gpueb/include -I$g/mt-plat -I$m/include -I$m/include/mt-plat -I$m/base/power/include -I$w/drivers/clk/mediatek -I$m/power_throttling -I$m/pbm -I$m/aee/aed -I$m/aee/mrdump
ccflags-y += -DCONFIG_MTK_GPU_SUPPORT_MODULE=1 -DCONFIG_MTK_GPUFREQ_V2=1 -DCONFIG_MTK_TINYSYS_GPUEB_SUPPORT_MODULE=1 -DCONFIG_MTK_PBM_MODULE=1 -DCONFIG_MTK_AEE_FEATURE_MODULE=1 -DCONFIG_MTK_AEE_IPANIC_MODULE=1
obj-m := mtk_gpufreq_wrapper.o mtk_gpufreq_mt6878.o
mtk_gpufreq_wrapper-y := gpufreq_v2.o gpufreq_history.o gpufreq_debug.o gpu_misc.o
mtk_gpufreq_mt6878-y := gpuppm.o gpufreq_mt6878.o
EOF
make -C "$2" ARCH=arm64 LLVM=1 -j2 -k M="$work" mtk_gpufreq_wrapper.o mtk_gpufreq_mt6878.o
llvm-readelf -h mtk_gpufreq_*.o | grep AArch64
llvm-nm -u -j mtk_gpufreq_*.o | sort -u
