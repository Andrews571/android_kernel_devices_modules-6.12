#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
set -euo pipefail
kernel=$1
work=$2
vendor=$work/vendor
rev=ce0e09550e0952ede49a10b602aa0198f52d625f
path=gpu/gpu_mali/mali_avalon/mali-r44p1
git init -q "$vendor"
git -C "$vendor" remote add origin https://github.com/mt6878-devs/android_vendor_mediatek_kernel_modules.git
git -C "$vendor" config remote.origin.promisor true
git -C "$vendor" config remote.origin.partialclonefilter blob:none
git -C "$vendor" sparse-checkout set "$path"
git -C "$vendor" fetch -q --depth 1 --filter=blob:none origin "$rev"
git -C "$vendor" checkout -q --detach FETCH_HEAD
test "$(git -C "$vendor" rev-parse HEAD)" = "$rev"

git -C "$vendor" apply --directory="$path" "$PWD/tools/malachite/mali/ack-6.12.patch"
drivers=$vendor/$path/drivers
symbols="$work/Module.symvers $work/ged/Module.symvers"
build() {
    local dir=$1
    shift
    make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$dir" DEVICE_MODULES_PATH="$PWD" \
        BUILD_RULE=OOT MTK_PLATFORM_VERSION=mt6878 CONFIG_MTK_GPU_SUPPORT=m \
        CONFIG_MALI_PLATFORM_NAME=mt6878 CONFIG_MALI_KUTF=n CONFIG_MTK_GPU_COMMON_DVFS_SUPPORT=y \
        KCFLAGS="-I$work/ged/include -I$work/include -I$work -DCONFIG_MTK_GPU_COMMON_DVFS_SUPPORT=1 -DCONFIG_MTK_GPUFREQ_V2=1 -DCONFIG_MTK_GPU_SUPPORT_MODULE=1" \
        KBUILD_EXTRA_SYMBOLS="$symbols" "$@"
}
verify() {
    local ko=$1
    llvm-readelf -h "$ko" | grep AArch64
    llvm-readelf -SW "$ko" | grep __versions
    test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
    modinfo "$ko" | grep -E '^(name|depends|vermagic|alias):'
}
failed=0
for pair in protected_memory_allocator:prot_alloc memory_group_manager:mgm; do
    name=${pair%:*}
    dir=$drivers/base/arm/$name
    if build "$dir" "CONFIG_MALI_${name^^}=y" modules; then
        verify "$dir/mali_${pair#*:}_mt6878_r44.ko"
        symbols+=" $dir/Module.symvers"
    else
        failed=1
    fi
done

midgard=$drivers/gpu/arm/midgard
build "$midgard" mali_kbase_core_linux.o mali_kbase_mem_linux.o mali_kbase_mem_pool.o platform/mt6878/mali_kbase_config_mt6878.o
cmd=$midgard/platform/mt6878/.mali_kbase_config_mt6878.o.cmd
grep -Fq "$work/include/mtk_gpufreq.h" "$cmd"
grep -Fq "$work/ged/include/ged_dvfs.h" "$cmd"
test "$failed" = 0
build "$midgard" modules
verify "$midgard/mali_kbase_mt6878_r44.ko"

# A successful link must actually use both board providers.
deps=$(modinfo -F depends "$midgard/mali_kbase_mt6878_r44.ko" | tr ',' '\n' | tr '-' '_')
for provider in ged mtk_gpufreq_wrapper mtk_gpu_hal emi; do
    grep -Fxq "$provider" <<< "$deps" || { echo "Missing Mali dependency: $provider"; exit 1; }
done
echo "Mali r44: 3 ARM64 modules verified with GED and GPUFreq"

if [[ -n ${MALACHITE_EXPORTS:-} ]]; then
    python3 tools/malachite/drm/audit.py collect "$drivers/base/arm/protected_memory_allocator" "$drivers/base/arm/memory_group_manager" "$midgard"
fi
