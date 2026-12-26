#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Requires a fully prepared ACK tree and its unmodified Module.symvers.
set -euo pipefail
kernel=$(realpath "$1")
test -s "$kernel/Module.symvers"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp -R tools/malachite/mt6878-gpu/. "$work/"
cp drivers/soc/mediatek/{mtk-mbox,mtk_tinysys_ipi}.c drivers/rpmsg/mtk_rpmsg_mbox.c "$work/"
m=drivers/misc/mediatek
cp drivers/gpu/mediatek/hal/mtk_gpu_utility.c "$m/pbm/mtk_pbm.c" "$m/mdpm/mtk_mdpm.c" \
   "$m/power_throttling/mtk_dynamic_loading_throttling.c" "$work/"
cp "$m/aee/mrdump"/{mboot_params,mrdump_control,mrdump_helper,mrdump_mini,mrdump_panic,mrdump_arm64}.c "$work/"
cp "$m/aee/aed"/{aed-main,aed-debug,aee-common,slog}.c "$work/"
cp drivers/soc/mediatek/devapc/{devapc-mtk-multi-ao,devapc-mt6878}.c "$work/"
cfg=arch/arm64/configs/mgk_64_k612_defconfig
for key in DEVAPC_MT6878 MTK_GPU_SUPPORT MTK_PBM MTK_MDPM MTK_ECCCI_DRIVER MTK_AEE_FEATURE MTK_AEE_IPANIC MTK_AEE_AED MTK_DYNAMIC_LOADING_POWER_THROTTLING MTK_LOW_BATTERY_POWER_THROTTLING; do
    grep -qx "CONFIG_${key}=m" "$cfg"
    echo "ccflags-y += -DCONFIG_${key}_MODULE=1" >> "$work/Kbuild"
done
grep -qx CONFIG_MTK_GPUFREQ_V2=y "$cfg"
cat >> "$work/Kbuild" <<'EOF'
obj-m += mtk-mbox.o mtk_rpmsg_mbox.o mtk_tinysys_ipi.o
obj-m += mtk_gpu_hal.o mtk_pbm.o mtk_mdpm.o mtk_dynamic_loading_throttling.o mrdump.o
# DEVAPC_MT6878 selects these two features in the vendor Kconfig.
ccflags-y += -DCONFIG_DEVICE_MODULES_MTK_DEVAPC_MODULE=1 -DCONFIG_DEVAPC_ARCH_MULTI_MODULE=1
ccflags-y += -I$(w)/drivers/soc/mediatek/devapc
obj-m += device-apc-common.o device-apc-mt6878.o aee_aed.o
device-apc-common-y := devapc-mtk-multi-ao.o
device-apc-mt6878-y := devapc-mt6878.o
CFLAGS_devapc-mtk-multi-ao.o += -DDBG_ENABLE=1
CFLAGS_devapc-mt6878.o += -DDBG_ENABLE=1
aee_aed-y := aed-main.o aed-debug.o aee-common.o slog.o
mtk_gpu_hal-y := mtk_gpu_utility.o
mrdump-y := mboot_params.o mrdump_control.o mrdump_helper.o mrdump_mini.o mrdump_panic.o mrdump_arm64.o
ccflags-y += -DCONFIG_MTK_GPUFREQ_V2=1 -I$(m)/mdpm -I$(g) -I$(g)/gpueb
ccflags-y += -I$(w)/drivers/gpu/drm/mediatek/mediatek_v2 -I$(m)/aee -I$(m)/mmp -I$(m)/log_store -I$(m)/mtprof -I$(srctree)/kernel -I$(srctree)/drivers/android
ccflags-y += -I$(srctree)/drivers/rpmsg -DCONFIG_MTK_IPI_MODULE=1 -DCONFIG_MTK_MBOX_MODULE=1 -DCONFIG_RPMSG_MTK_MODULE=1 -DCONFIG_MTK_TINYSYS_GPUEB_SUPPORT_MODULE=1
EOF
make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$work" DEVICE_MODULES_PATH="$PWD" modules
# Both consumer objects must use the same MT6878 ABI as the wrapper.
for unit in mtk_gpu_utility mtk_pbm; do
    grep -Fq "$work/include/mtk_gpufreq.h" "$work/.$unit.o.cmd"
    if grep -Fq '/gpufreq/v2/include/gpufreq_v2.h' "$work/.$unit.o.cmd"; then
        echo "Generic GPUFreq header used by $unit" >&2
        exit 1
    fi
done
for name in mtk-mbox mtk_rpmsg_mbox mtk_tinysys_ipi gpueb mtk_gpu_hal mtk_pbm mtk_mdpm \
            mtk_dynamic_loading_throttling mrdump mtk_gpufreq_wrapper mtk_gpufreq_mt6878 \
            device-apc-common device-apc-mt6878 aee_aed; do
    ko=$work/$name.ko
    modinfo "$ko" | grep -E '^(name|depends|vermagic|alias):'
    llvm-readelf -SW "$ko" | grep __versions
    test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
done
grep -w mt6878_gpueb_ready "$work/Module.symvers"

# Ensure configuration changes cannot silently remove provider paths.
check_deps() {
    local consumer=$1 provider deps
    shift
    deps=$(modinfo -F depends "$work/$consumer.ko" | tr ',' '\n' | tr '-' '_')
    for provider in "$@"; do
        if ! grep -Fxq "$provider" <<< "$deps"; then
            echo "$consumer is missing $provider" >&2
            exit 1
        fi
    done
}
check_deps mtk_gpufreq_mt6878 mtk_gpufreq_wrapper mrdump
check_deps mtk_gpufreq_wrapper gpueb mtk_tinysys_ipi mtk_gpu_hal mtk_pbm device_apc_common
check_deps device-apc-mt6878 device_apc_common
check_deps device-apc-common aee_aed
check_deps mtk_pbm mtk_mdpm mtk_dynamic_loading_throttling
check_deps gpueb mtk_tinysys_ipi mtk_mbox
check_deps mtk_tinysys_ipi mtk_rpmsg_mbox mtk_mbox
check_deps mtk_rpmsg_mbox mtk_mbox
echo "MT6878 GPUFreq provider checks passed"

# Intersection of ELF imports in FMIUI ged.ko with the three provider
# export tables at f999ba382c37626a336fe054672f3f048924ba38. Names only.
export LC_ALL=C
awk '{n=split($3,p,"/"); print p[n] "\t" $2}' "$work/Module.symvers" | sort -u > "$work/actual"
sort -u tools/malachite/ged-provider-symbols.tsv > "$work/expected"
test "$(wc -l < "$work/expected")" -eq 69
comm -23 "$work/expected" "$work/actual" > "$work/missing"
if [[ -s "$work/missing" ]]; then
    echo "Missing GED provider exports"
    cat "$work/missing"
    exit 1
fi
echo "69/69 reference GED provider names matched"

# Compile GED separately to keep the verified provider graph intact.
ged="$work/ged"
cp -R tools/malachite/mt6878-ged "$ged"
cp "$m/qos"/{mtk_qos_common,mtk_qos_bound,mtk_qos_sysfs,mtk_qos_share,qos-v6893,mtk_qos_scmi}.c "$ged/"
cp "$m/sspm/v3"/{sspm_helper,sspm_logger_impl,sspm_plt,sspm_reservedmem,sspm_sysfs,sspm_timesync}.c "$ged/"
cp "$m/tinysys_scmi"/{tinysys-scmi-drv,tinysys}.c "$ged/"
cp drivers/dma-buf/heaps/{mtk-deferred-free-helper,mtk_cache_pool,mtk_dmabuf_monitor,mtk_page_pool,mtk_system_heap}.c "$ged/"
cp drivers/memory/mediatek/{dramc,dramc_bin,emi-cen,emi-isu,emi-dbg,mtk-emi-mpu}.c "$ged/"
cp drivers/gpu/drm/mediatek/mediatek_v2/mtk_drm_arr.c "$ged/"
make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$ged" DEVICE_MODULES_PATH="$PWD" ged.o
llvm-readelf -h "$ged/ged.o" | grep AArch64
llvm-nm -u -j "$ged/ged.o" | sort -u > "$ged/imports"
awk '{print $2}' "$kernel/Module.symvers" "$work/Module.symvers" | sort -u > "$ged/providers"
comm -23 "$ged/imports" "$ged/providers" > "$ged/pending"
echo "GED imports outside ACK and GPU providers"
cat "$ged/pending"
wc -l "$ged/imports" "$ged/pending"

make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$ged" DEVICE_MODULES_PATH="$PWD" \
    KBUILD_EXTRA_SYMBOLS="$work/Module.symvers" modules
modinfo "$ged/ged.ko" | grep -E '^(name|depends|vermagic|alias):'
llvm-readelf -SW "$ged/ged.ko" | grep __versions

# The reference GED has eight direct dependencies. ARR is a standalone
# provider in this smoke test only, never load it beside mediatek-drm.
for name in ged mtk_gpu_qos mtk_qos sspm_v3 tinysys-scmi system_heap \
            mtk_dramc emi emi-mpu mtk_drm_arr; do
    ko=$ged/$name.ko
    test -s "$ko"
    test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
    llvm-readelf -SW "$ko" | grep __versions
    echo "$name depends on $(modinfo -F depends "$ko")"
done
(
    work=$ged
    check_deps ged mtk_gpufreq_wrapper mtk_gpu_hal system_heap mtk_drm_arr gpueb mtk_tinysys_ipi sspm_v3 mtk_gpu_qos
    check_deps mtk_gpu_qos mtk_gpu_hal mtk_gpufreq_wrapper mtk_qos
    check_deps sspm_v3 tinysys_scmi
)
# Module exports of the second build must satisfy all remaining imports
# except __this_module, which Kbuild generates during final linkage.
awk '{print $2}' "$ged/Module.symvers" | sort -u > "$ged/extra"
comm -23 "$ged/pending" "$ged/extra" > "$ged/left"
test "$(cat "$ged/left")" = __this_module
echo "GED: 8 direct providers and 24 module version sections verified"

bash tools/malachite/mali/build.sh "$kernel" "$work"

if [[ -n ${MALACHITE_EXPORTS:-} ]]; then
    cp "$work/Module.symvers" "$MALACHITE_EXPORTS/gpu.symvers"
    # The composite DRM driver supplies its own ARR callbacks.
    awk '$3 !~ /\/mtk_drm_arr$/ {print}' "$ged/Module.symvers" > "$MALACHITE_EXPORTS/ged.symvers"
fi

if [[ -n ${MALACHITE_EXPORTS:-} ]]; then
    python3 tools/malachite/drm/audit.py collect "$work" "$ged"
fi
