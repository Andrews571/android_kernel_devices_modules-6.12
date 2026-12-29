#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Compile and inspect only. No loading, device access or firmware calls.
set -euo pipefail
kernel=$(realpath "$1")
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
m=$PWD/drivers/misc/mediatek
gz=$m/geniezone
tee=$PWD/drivers/tee/gud/700/MobiCoreDriver
cfg=arch/arm64/configs/mgk_64_k612_defconfig
cp -r drivers/misc/mediatek/trusted_mem "$out/trusted_mem"
cp -r drivers/misc/mediatek/geniezone "$out/geniezone"
cp -r drivers/misc/mediatek/cmdq/mailbox "$out/mailbox"
cp -r drivers/misc/mediatek/cameraisp/pda "$out/pda"
cp -r drivers/dma-buf/heaps "$out/heaps"
cp -r drivers/misc/mediatek/usb/usb_offload "$out/usb_offload"
cp -r drivers/media/platform/mtk-vcu "$out/mtk-vcu"
cp -r drivers/misc/mediatek/widevine_drm "$out/widevine_drm"
cp -r drivers/misc/mediatek/apusys/sapu "$out/sapu"
cp -r drivers/clk/mediatek "$out/mediatek"
# The 6.12 glob lists MT6878 but omits its platform source. Its bandwidth
# callback needs the validated ROI arrays as well as the frame registers.
pda="$out/pda/isp_7sp"
cp "$2/pda_mt6878.c" "$pda/"
python3 - "$pda" "$2" <<'PY'
from pathlib import Path
import sys
folder, donor = map(Path, sys.argv[1:])
header = folder / "camera_pda.h"
source = folder / "camera_pda.c"
proto = "void pda_mmqos_bw_set(struct _pda_a_reg_t_ *PDA_FrameSetting);"
new = "void pda_mmqos_bw_set(struct PDA_Data_t *pda_Pdadata);"
decls = header.read_text().replace(proto, new)
if decls != (donor / header.name).read_text() or decls.count(new) != 1:
    raise ValueError("review MT6878 PDA data layout")
call = "pda_mmqos_bw_set(&g_pda_Pdadata.PDA_FrameSetting);"
src = source.read_text()
if src.count(call) != 1 or not 0 <= src.find("g_pda_Pdadata.ROInumber > PDAROIARRAYMAX") < src.index(call):
    raise ValueError("review PDA ROI validation and callback")
header.write_text(decls)
source.write_text(src.replace(call, "pda_mmqos_bw_set(&g_pda_Pdadata);"))
PY
# MT6878 uses the MediaTek IOMMU path, matching link-iommu.sh.
cp -r "$m/iommu" "$out/iommu"
cp "$3" "$out/mediatek/clk-fhctl-gpueb.c"
mods=(iommu_gz tmem_ffa gz_main_mod cmdq-sec-drv pda_drv_mt6878 mtk_sec_heap mtk_heap_debug usb_offload mtk-vcu widevine_driver sapu fhctl)
cat > "$out/Kbuild" <<EOF
LINUXINCLUDE := -I$PWD/include -I$PWD/include/uapi \$(LINUXINCLUDE)
ccflags-y += -I$m/include -I$m/include/mt-plat -I$PWD/include/soc/mediatek -I$PWD/include/linux/soc/mediatek
ccflags-y += -I$tee -I$tee/public -I$tee/public/GP -I$m/trusted_mem -I$m/trusted_mem/ffa_v11 -I$m/trusted_mem/include
ccflags-y += -I$gz/public -I$gz/gz-trusty -I$gz/include -I$gz -I$gz/mtee-kree -I$gz/mtee_ut
ccflags-y += -I$m/cmdq/mailbox -I$m/cmdq -I$m/mmp -I$m/smi -I$m/iommu -I$m/mtk-interconnect -I$m/mminfra
ccflags-y += -I$PWD/drivers/iommu -I$PWD/drivers/iommu/arm/arm-smmu-v3 -I$PWD/drivers/dma-buf/heaps -I$PWD/drivers/soc/mediatek
ccflags-y += -I$m/vcp/rv -I$m/vcp/include -I$PWD/drivers/media/platform/mtk-vcu -I$PWD/drivers/media/platform/mtk-vcodec
ccflags-y += -I$m/apusys/sapu -I$m/apusys/sapu/platform -I$m/cameraisp/pda/isp_7sp -I$m/aee/aed
ccflags-y += -I$m/adsp/include -I$m/audio_ipi/include -I$m/usb/usb_offload -I$m/usb/usb_xhci -I$m/usb/usb_boost
ccflags-y += -I$PWD/drivers/usb/mtu3 -I$PWD/sound/soc/mediatek/common -I$kernel/sound/usb -I$kernel/drivers/usb/host
ccflags-y += -I$PWD/drivers/clk/mediatek -I$PWD/drivers/clk/mediatek/common -I$m/mcupm/include -I$PWD/drivers/gpu/mediatek/gpueb
ccflags-y += -I$m/trusted_mem/ssmr -I$m/trusted_mem/ssheap -I$PWD/drivers/gpu/mediatek/gpueb/include
ccflags-y += -DCONFIG_MTK_PROT_MEM_SSHEAP_V2=1
ccflags-y += -DCMDQ_SECURE_MTEE_SUPPORT -DCMDQ_SECURE_SUPPORT -DCMDQ_SECURE_CPR_SUPPORT
ccflags-y += -DCONFIG_MTK_SECURE_MEM_SUPPORT=1
ccflags-y += -DMTK_ADAPTED=1 -DCONFIG_ARM_FFA_TRANSPORT=1 -DMTEE_DEVICES_SUPPORT -DTEE_DEVICES_SUPPORT
ccflags-y += -DCONFIG_DEVICE_MODULES_MTK_SMI_MODULE=1 -DCONFIG_MTK_MMPROFILE_SUPPORT=1 -DCMDQ_DCACHE_INVAL
obj-m := ${mods[*]/%/.o}
iommu_gz-y := iommu/iommu_gz_dummy.o iommu/iommu_pseudo.o iommu/iommu_gz_sec.o
tmem_ffa-y := trusted_mem/dummy.o trusted_mem/alloc_api.o trusted_mem/dev_mgr.o trusted_mem/entry.o trusted_mem/peer_mgr.o trusted_mem/proc.o trusted_mem/region_mgr.o trusted_mem/ssheap_proc.o trusted_mem/ssheap/ssheap_lib.o trusted_mem/ssmr_mgr.o trusted_mem/ssmr/memory_ssmr.o trusted_mem/mtee_devices.o trusted_mem/mtee_impl/mtee_ops.o trusted_mem/mtee_impl/mtee_invoke.o trusted_mem/mtee_impl/tmem_ffa.o trusted_mem/tee_impl/tee_ops.o
# tmem_tee_srcs selected by CONFIG_MTK_SECURE_MEM_SUPPORT.
tmem_ffa-y += trusted_mem/tee_devices.o trusted_mem/tee_impl/tee_invoke.o
# Match gz_main_config in geniezone/config.bzl.
ccflags-y += -DGZ_CHMEM_UT=0 -DGZ_SEC_STORAGE_UT=1
gz_main_mod-y := geniezone/dummy.o geniezone/gz_main.o geniezone/mtee_ut/gz_ut.o geniezone/mtee_ut/gz_shmem_ut.o geniezone/mtee_ut/gz_vreg_ut.o geniezone/gz_ffa.o
cmdq-sec-drv-y := mailbox/cmdq_sec_mtee.o mailbox/cmdq_sec_pkvm.o mailbox/cmdq-sec-mailbox.o mailbox/cmdq-sec-helper.o
pda_drv_mt6878-y := pda/isp_7sp/camera_pda.o pda/isp_7sp/pda_mt6878.o
mtk_sec_heap-y := heaps/mtk_sec_heap_main.o heaps/mtk_tmem_interop.o
mtk_heap_debug-y := heaps/mtk_heap_debug.o
usb_offload-y := usb_offload/provider_afe_sram.o usb_offload/provider_dram.o usb_offload/provider_usb_sram.o usb_offload/usb_offload_common.o usb_offload/usb_offload_hid.o usb_offload/usb_offload_ipi.o usb_offload/usb_offload_mem.o usb_offload/usb_offload_policy.o usb_offload/usb_offload_provider.o usb_offload/usb_offload_trace.o
mtk-vcu-y := mtk-vcu/mtk_vcu.o mtk-vcu/mtk_vcodec_mem.o
widevine_driver-y := widevine_drm/widevine_driver.o
sapu-y := sapu/sapu_driver.o sapu/sapu_init.o sapu/platform/sapu_plat.o sapu/platform/sapu_cb/sapu_cb_common.o sapu/platform/sapu_cb/power/sapu_cb_pwr_ctrl_v1.o sapu/platform/sapu_cb/power/sapu_cb_pwr_ctrl_v2.o
fhctl-y := mediatek/clk-fhctl-ap.o mediatek/clk-fhctl-debug.o mediatek/clk-fhctl-pll.o mediatek/clk-fhctl-mcupm.o mediatek/clk-fhctl-gpueb.o mediatek/clk-fhctl.o
EOF
grep -Fq '"GZ_CHMEM_UT=0"' "$gz/config.bzl"
grep -Fq '"GZ_SEC_STORAGE_UT=1"' "$gz/config.bzl"
grep -qx CONFIG_ARM_FFA_TRANSPORT=m "$cfg"
for key in MTK_GZ_KREE HAVE_MTK_ENABLE_GENIEZONE COMMON_CLK_MTK_FREQ_HOPPING_MCUPM COMMON_CLK_MTK_FREQ_HOPPING_GPUEB; do
    grep -qx "CONFIG_$key=y" "$cfg"
    echo "ccflags-y += -DCONFIG_$key=1" >> "$out/Kbuild"
done
grep -A2 '^config MTK_SECURE_MEM_SUPPORT' "$m/trusted_mem/Kconfig" | grep -w 'default y'
grep -A2 '^config MTK_PROT_MEM_SSHEAP_V2' "$m/trusted_mem/Kconfig" | grep -w 'default y'
for key in MTK_PKVM_SMMU MTK_PKVM_TMEM DEVICE_MODULES_MTK_IOMMU MTK_TRUSTED_MEMORY_SUBSYSTEM MTK_GZ_MAIN MTK_GZ_TZ_SYSTEM MTK_ENABLE_GENIEZONE TRUSTONIC_TEE_SUPPORT MICROTRUST_TEE_SUPPORT \
    MTK_CMDQ_MBOX_EXT MMPROFILE MTK_MMDVFS MTK_IOMMU_MISC MTK_IOMMU_MISC_SECURE MTK_CAMERA_ISP_PDA_SUPPORT \
    DMABUF_HEAPS_MTK_MM DMABUF_HEAPS_DEBUG DEVICE_MODULES_DMABUF_HEAPS_SYSTEM MTK_APUSYS_SUPPORT MTK_WIDEVINE_DRM \
    MTK_USB_OFFLOAD MTK_AUDIO_IPI MTK_AUDIODSP_SUPPORT MTK_USB_BOOST VIDEO_MEDIATEK_VCU DEVICE_MODULES_VIDEO_MEDIATEK_VCODEC \
    MTK_TINYSYS_MCUPM_SUPPORT MTK_TINYSYS_VCP_SUPPORT MTK_AEE_FEATURE COMMON_CLK_MTK_FREQ_HOPPING; do
    grep -qx "CONFIG_$key=m" "$cfg"
    echo "ccflags-y += -DCONFIG_${key}_MODULE=1" >> "$out/Kbuild"
done
providers=("$MALACHITE_EXPORTS"/{gpu,early,cmdq,ged,supply,dvfsrc,power,panel,drm,thermal,modem,peripherals,ffa,mobicore,iommu,mmqos,charging,vendor}.symvers)
make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$out" KBUILD_EXTRA_SYMBOLS="${providers[*]}" modules
for mod in "${mods[@]}"; do
    ko="$out/$mod.ko"
    llvm-readelf -h "$ko" | grep AArch64
    test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
    echo "$mod.ko depends on $(modinfo -F depends "$ko")"
done
python3 tools/malachite/drm/audit.py collect "$out"
cp "$out/Module.symvers" "$MALACHITE_EXPORTS/media.symvers"
