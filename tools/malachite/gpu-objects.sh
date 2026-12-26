#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
set -euo pipefail
ref=$1/drivers/gpu/mediatek/gpufreq/v2
test "$(git -C "$1" rev-parse HEAD)" = 034b70b1cbe1bb56f134bcb9d462daaec89aec7b
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp -R tools/malachite/mt6878-gpu/. "$work/"
for h in gpufreq_v2.h gpufreq_ipi.h; do
    cmp "$ref/include/$h" "$work/include/$h"
done
echo 'ccflags-y += -DCONFIG_MTK_GPU_SUPPORT_MODULE=1 -DCONFIG_MTK_GPUFREQ_V2=1 -DCONFIG_MTK_TINYSYS_GPUEB_SUPPORT_MODULE=1 -DCONFIG_MTK_PBM_MODULE=1 -DCONFIG_MTK_AEE_FEATURE_MODULE=1 -DCONFIG_MTK_AEE_IPANIC_MODULE=1' >> "$work/Kbuild"
make -C "$2" ARCH=arm64 LLVM=1 -j2 -k M="$work" DEVICE_MODULES_PATH="$PWD" \
    gpueb.o mtk_gpufreq_wrapper.o mtk_gpufreq_mt6878.o
cd "$work"
for obj in gpueb.o mtk_gpufreq_wrapper.o mtk_gpufreq_mt6878.o; do
    llvm-readelf -h "$obj" | grep AArch64
done
export LC_ALL=C
llvm-nm -u -j gpueb.o mtk_gpufreq_*.o | sort -u > imports
llvm-nm -g --defined-only -j gpueb.o mtk_gpufreq_*.o | sort -u > definitions
comm -23 imports definitions > external
cat external
if grep -E '^(gpueb_|get_gpueb_|gpufreq_|gpuppm_|mt6878_gpueb_)' external; then
    echo 'Missing intra-stack provider' >&2
    exit 1
fi
