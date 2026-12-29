#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Standalone object preflight or integrated module link. No loading or firmware execution.
set -euo pipefail
kernel=$(realpath "$1")
base=$PWD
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
rv=drivers/misc/mediatek/apusys/apusys_rv/2.0/mt6878_plat.c
git -C "$legacy" checkout -q "$rev" -- "$rv"
m=$base/drivers/misc/mediatek
cp -r "$m/apusys" "$out/"
cd "$out/apusys"
mkdir -p apusys_rv/2.0
# In 6.1 this no-op callback returned 1 unconditionally. The 6.12 ops
# struct has no corresponding field. Preserve the secure boot flags.
sed -e '/^static int mt6878_check_apu_exp_irq(/,/^}/d' \
    -e '/\.check_apu_exp_irq = mt6878_check_apu_exp_irq,/d' "$legacy/$rv" > apusys_rv/2.0/mt6878_plat.c
grep -F F_SECURE_BOOT apusys_rv/2.0/mt6878_plat.c
# Mirror the DDK source groups with only the MT6878 remote processor.
shopt -s nullglob
files=(
    midware/3.0/*.c
    midware/3.0/plat/*.c
    midware/3.0/plat/*/*.c
    midware/3.0/plat/ap/sample/*.c
    apu_mem/*.c
    apu_mem/reviser/2.0/common/*.c
    apu_mem/reviser/2.0/platform/*.c
    apu_mem/reviser/2.0/platform/v_1_0/*.c
    apu_mem/reviser/2.0/platform/v_rv/*.c
    apu_mem/apummu/common/*.c
    apu_mem/apummu/platform/*.c
    edma/edma_driver.c
    edma/edma_dbgfs.c
    edma/edma_cmd_hnd.c
    edma/edma_plat_device.c
    edma/edma_v20.c
    edma/edma_v30.c
    edma/edma_rv.c
    mnoc/1.5/common/mnoc_drv.c
    mnoc/1.5/common/mnoc_pmu.c
    mnoc/1.5/common/mnoc_tag.c
    mnoc/1.5/common/mnoc_rv.c
    mnoc/1.5/platform/*.c
    mnoc/1.5/platform/*/*.c
    mnoc/1.5/utilities/*.c
    power/2.5/common/apu-tag.c
    pbm/*.c
    mdla/*/*.c
    mdla/platform/*/*.c
    devapc/*.c
    aiste/*.c
    apusys_rv/*.c
    apusys_ce/*.c
    apusys_ce/*/*.c
    ipi/*.c
    sw_logger/sw_logger.c
    hw_logger/*.c
    hw_logger/*/*.c
    mvpu/common/*.c
    mvpu/platform/v2/*.c
    mvpu/platform/v2/*/*.c
    mvpu/platform/v3/*.c
    mvpu/platform/v3/*/*.c
    aps/*.c
    hds/*.c
    hds/platform/*.c
    hds/platform/1.0/*.c
    core/apusys_core.c
    util/apusys_trace.c
    util/apu_bmap.c
    secure_mem/smmu_device.c
    debug/apu_tags.c
    debug/apu_tp.c
    debug/1.0/common/debug_drv.c
    debug/1.0/platform/debug_plat_device.c
    debug/1.0/platform/debug_platform.c
    vpu/4.5/vpu_tag.c
    vpu/4.5/vpu_met.c
    vpu/4.5/vpu_main.c
    vpu/4.5/vpu_algo.c
    vpu/4.5/vpu_cmd.c
    vpu/4.5/vpu_hw.c
    vpu/4.5/vpu_mem.c
    vpu/4.5/vpu_power.c
    vpu/4.5/vpu_cfg.c
    vpu/4.5/vpu_debug.c
    vpu/4.5/vpu_dump.c
    mnoc/1.5/common/mnoc_dbg.c
    mnoc/1.5/common/mnoc_qos.c
    mnoc/1.5/common/mnoc_qos_sys.c
    apusys_rv/2.0/mt6878_plat.c
)
cat > Kbuild <<EOF
LINUXINCLUDE := -I$base/include -I$base/include/uapi \$(LINUXINCLUDE)
ccflags-y += -I$base/drivers/iommu/arm/arm-smmu-v3 -I$kernel/drivers/iommu -I$m/smi -I$base/include/soc/mediatek
ccflags-y += -I$m/scp/include -I$m/scp/rv -I$kernel -I$base/sound/soc/mediatek/common
ccflags-y += -DCONFIG_DEVICE_MODULES_MTK_SMI_MODULE=1 -DCONFIG_DEVICE_MODULES_MTK_IOMMU_MODULE=1 -DCONFIG_DEVICE_MODULES_ARM_SMMU_V3_MODULE=1
obj-m := apusys.o
apusys-y := ${files[*]/%.c/.o}
ccflags-y += -DMT6878_APUSYS_RV_PLAT_DATA -DLOGGER_V1_PLAT_DATA -DLOGGER_V2_PLAT_DATA
ccflags-y += -DMVPU_V20_PLAT_DATA -DMVPU_V25_PLAT_DATA -DMVPU_V30_PLAT_DATA
ccflags-y += -I$base/include/linux/soc/mediatek -I$base/include -I$base/include/uapi -I$kernel/drivers/rpmsg
ccflags-y += -I$m/include -I$m/include/mt-plat -I$m/tinysys_scmi -I$m/iommu -I$m/slbc -I$m/pbm -I$m/qos
ccflags-y += -I$base/drivers/dma-buf/heaps -I$base/drivers/iommu -I$base/drivers/soc/mediatek/devapc
EOF
for dir in include debug midware/3.0 midware/3.0/plat midware/3.0/plat/ap midware/3.0/plat/ap/sample midware/3.0/plat/cmd_history midware/3.0/plat/dvfs_policy midware/3.0/plat/ext midware/3.0/plat/power_budget midware/3.0/plat/rv midware/3.0/plat/sanity apu_mem apu_mem/reviser/2.0/common apu_mem/reviser/2.0/platform apu_mem/reviser/2.0/platform/v_1_0 apu_mem/reviser/2.0/platform/v_rv apu_mem/apummu/common apu_mem/apummu/platform edma mnoc/1.5/common mnoc/1.5/platform mnoc/1.5/platform/v1_50 mnoc/1.5/platform/v1_51 mnoc/1.5/platform/v1_52 mnoc/1.5/utilities mnoc/1.5/interface debug/1.0/common debug/1.0/platform debug/1.0/interface power/2.5/inc power/3.0/inc power/3.0/inc/platform pbm mdla devapc aiste vpu/4.5 apusys_rv apusys_rv/4.0 apusys_ce apusys_ce/1.0 apusys_ce/2.0 ipi sw_logger hw_logger hw_logger/1.0 hw_logger/2.0 mvpu/common mvpu/platform/v2 mvpu/platform/v2/2.0 mvpu/platform/v2/2.5 mvpu/platform/v3 mvpu/platform/v3/3.0 aps hds hds/platform hds/platform/1.0 util; do
    echo "ccflags-y += -I$PWD/$dir" >> Kbuild
done
sed -nE 's/^(CONFIG_MTK_(APUSYS_[A-Z_]+|QOS_FRAMEWORK|AEE_FEATURE|AEE_AED|AEE_IPANIC|TINYSYS_SCP_SUPPORT|SLBC|PEAK_POWER_BUDGET|PBM|IOMMU_MISC_DBG|TINYSYS_SCMI))=m$/ccflags-y += -D\1_MODULE=1/p;s/^(CONFIG_MTK_APUSYS_[A-Z_]+)=y$/ccflags-y += -D\1=1/p' "$base/arch/arm64/configs/mgk_64_k612_defconfig" >> Kbuild
make -C "$kernel" M="$PWD" ARCH=arm64 LLVM=1 -j4 -k apusys.o
llvm-nm -u apusys.o | awk '{print $NF}' | sort > "$out/imports"
awk '{print $2}' "$kernel/Module.symvers" | sort > "$out/ack"
comm -23 "$out/imports" "$out/ack"
if [[ $# == 1 ]]; then exit 0; fi
providers=("$MALACHITE_EXPORTS"/{gpu,early,cmdq,ged,supply,dvfsrc,power,panel,drm,thermal,modem,peripherals,ffa,mobicore,iommu,mmqos,charging,vendor,media,isp,clients,aputop,xm-auth,cpufreq,blocktag}.symvers)
make -C "$kernel" M="$PWD" ARCH=arm64 LLVM=1 -j4 KBUILD_EXTRA_SYMBOLS="${providers[*]}" modules
llvm-readelf -h apusys.ko | grep AArch64
test "$(modinfo -F vermagic apusys.ko | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
llvm-nm apusys.ko | grep -w 'mt6878_platdata'
strings apusys.ko | grep -F 'mediatek,mt6878-apusys_rv'
echo "apusys.ko depends on $(modinfo -F depends apusys.ko)"
python3 "$base/tools/malachite/drm/audit.py" collect "$PWD"
