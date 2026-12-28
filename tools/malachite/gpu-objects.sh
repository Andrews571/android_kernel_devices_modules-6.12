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
bash tools/malachite/mmqos.sh "$2"
cd "$work"
for obj in gpueb.o mtk_gpufreq_wrapper.o mtk_gpufreq_mt6878.o; do
    llvm-readelf -h "$obj" | grep AArch64
done
export LC_ALL=C
# An undefined reference across objects also needs an exported definition.
# ACK 6.12 records these labels before modpost in .export_symbol.
objects=(gpueb.o mtk_gpufreq_wrapper.o mtk_gpufreq_mt6878.o)
for obj in "${objects[@]}"; do
    llvm-nm -u -j "$obj" | sort -u > "$obj.imports"
    llvm-nm -g --defined-only -j "$obj" | sort -u > "$obj.defs"
    llvm-nm -a -j "$obj" | sed -n 's/^__export_symbol_//p' | sort -u > "$obj.exports"
    # The platform driver consumes callbacks and exports no symbols.
    wc -l "$obj.exports"
done
sort -u *.imports > imports
sort -u *.defs > definitions
sort -u *.exports > exports
comm -12 imports definitions > internal
cat internal
comm -23 internal exports > unexported
if [[ -s unexported ]]; then
    echo "Unexported cross-module references"
    cat unexported
    exit 1
fi
grep -x mt6878_gpueb_ready gpueb.o.exports
grep -x mt6878_gpufreq_wrapper_ready mtk_gpufreq_wrapper.o.exports
comm -23 imports definitions > external
echo "External dependencies (ACK or other vendor modules)"
cat external
wc -l internal external
if grep -E '^(gpueb_|get_gpueb_|gpufreq_|gpuppm_|mt6878_gpueb_)' external; then
    echo 'Missing intra-stack provider' >&2
    exit 1
fi
