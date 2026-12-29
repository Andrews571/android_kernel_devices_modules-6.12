#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Build only. Never load the diagnostic or platform modules here.
set -euo pipefail
kernel=$(realpath "$1")
legacy=$(realpath "$2")
test "$(git -C "$legacy" rev-parse FETCH_HEAD)" = 034b70b1cbe1bb56f134bcb9d462daaec89aec7b
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
m=$PWD/drivers/misc/mediatek
isp=$PWD/drivers/media/platform/mtk-isp
drm=$PWD/drivers/gpu/drm/mediatek/mediatek_v2
perf=$m/performance
fps=$perf/fpsgo_v3
cfg=arch/arm64/configs/mgk_64_k612_defconfig
git -C "$legacy" checkout -q FETCH_HEAD -- drivers/input/fingerprint/xiaomi_fp \
    drivers/misc/mediatek/{swpm/modules/debug/v6878,lpm/modules/debug/mt6878,lpm/modules/include/mt6878}
cam="$out/donor"
git init -q "$cam"
git -C "$cam" remote add origin https://github.com/mt6878-devs/android_vendor_mediatek_kernel_modules.git
rev=ce0e09550e0952ede49a10b602aa0198f52d625f
git -C "$cam" fetch -q --depth=1 --filter=blob:none origin "$rev"
git -C "$cam" checkout -q "$rev" -- mtkcam/sched/{c2ps,c2ps_ioctl} hbt_driver
cp -r "$cam"/mtkcam/sched/{c2ps,c2ps_ioctl} "$cam/hbt_driver" "$out/"
lm=$legacy/drivers/misc/mediatek
cp -r "$lm"/{swpm/modules/debug/v6878,lpm/modules/debug/mt6878} "$legacy"/drivers/input/fingerprint/xiaomi_fp "$out/"
cp -r "$isp"/{mtk-hcp,mtk-ipesys-me,imgsys} "$m"/{iommu,masp/asfv3,mmdvfs} "$perf"/{fpsgo_v3,frs} "$out/"
mkdir "$out/disp"
cp "$drm/mtk_disp_sec.c" "$out/disp/"
sed -i -e 's/class_create(THIS_MODULE, FP_CLASS_NAME)/class_create(FP_CLASS_NAME)/' \
    -e 's@../../../gpu/drm/mediatek/mediatek_v2/mtk_disp_notify.h@mtk_disp_notify.h@' "$out/xiaomi_fp/fp_driver.c"
mods=(mtk_hcp mtk_imgsys_cmdq mtk_imgsys_v4l2 mtk_imgsys_isp7sp mtk-ipesys-me mtk_disp_sec iommu_test sec mtk-mmdvfs-v3-start mtk_fpsgo frs mtk-swpm-dbg-v6878 mtk-swpm-cpu-dbg-v6878 mtk-lpm-dbg-mt6878 xiaomi_spi_tee mtk_c2ps c2ps_perf_ioctl hbt)
cat > "$out/Kbuild" <<EOF
LINUXINCLUDE := -I$PWD/include -I$PWD/include/uapi \$(LINUXINCLUDE)
ccflags-y += -I$m/include -I$m/include/mt-plat -I$PWD/include/soc/mediatek -I$PWD/include/linux/soc/mediatek -I$kernel/kernel
ccflags-y += -I$isp/mtk-hcp -I$isp/mtk-ipesys-me -I$isp/imgsys -I$isp/imgsys/platforms -I$isp/imgsys/platforms/isp71 -I$kernel/include/media
ccflags-y += -I$m/iommu -I$m/mtk-interconnect -I$m/slbc -I$m/smi -I$m/cmdq/mailbox -I$m/mmp -I$m/mmdvfs -I$m/vcp/include
ccflags-y += -I$PWD/drivers/iommu -I$PWD/drivers/iommu/arm/arm-smmu-v3 -I$PWD/drivers/dma-buf/heaps -I$PWD/drivers/soc/mediatek
ccflags-y += -I$drm -I$drm/platform -I$PWD/drivers/gpu/mediatek/ged/include -I$m/masp/asfv3/inc -I$m/trusted_mem -I$m/geniezone/public
ccflags-y += -I$perf -I$perf/include -I$perf/frs -I$perf/perf_ioctl -I$perf/powerhal_cpu_ctrl -I$fps -I$fps/base/include -I$fps/fbt/include -I$fps/fstb -I$fps/composer/include -I$fps/mt-plat
ccflags-y += -I$m/sched -I$m/sched/eas -I$m/sched/sugov -I$m/sched/core_ctl -I$m/cpufreq_lite -I$PWD/drivers/thermal/mediatek -I$m/sspm/v3 -I$m/qos
ccflags-y += -I$m/swpm/inc -I$m/swpm/mtk_swpm_fs -I$m/swpm/modules/include -I$m/swpm/modules/debug/v1 -I$out/v6878 -I$out/v6878/subsys -I$PWD/drivers/gpu/drm/mediatek/mml
ccflags-y += -I$m/lpm/inc -I$m/lpm/inc/lpm_trace_event -I$m/lpm/modules/include -I$m/lpm/modules/common -I$m/lpm/modules/debug/v2 -I$m/lpm/modules/debug/v2/cpc -I$m/lpm/modules/debug/sys_res -I$m/lpm/mtk_lpm_fs
ccflags-y += -I$out/mt6878 -I$lm/lpm/modules/include/mt6878 -I$out/c2ps/common/include -I$out/c2ps/monitor/include -I$out/c2ps/uclamp_regulator/include -I$out/hbt_driver/include
ccflags-y += -DCONFIG_DEVICE_MODULES_MTK_SMI_MODULE=1 -DMTK_IOVA_SINK2KERNEL -DCONFIG_MAX_NR_CPUS=8 -DCONFIG_MTK_HBT -DCONFIG_FP_MTK_PLATFORM
ccflags-y += -DCMDQ_SECURE_MTEE_SUPPORT -DCMDQ_SECURE_SUPPORT -DCMDQ_SECURE_CPR_SUPPORT -DCMDQ_DCACHE_INVAL -DCONFIG_MTK_MMPROFILE_SUPPORT=1
obj-m := ${mods[*]/%/.o}
mtk_hcp-y := mtk-hcp/mtk-hcp.o mtk-hcp/mtk-hcp_isp71.o mtk-hcp/mtk-hcp_isp7s.o mtk-hcp/mtk-hcp_kernelfence.o mtk-hcp/mtk-hcp_isp7sp.o
mtk_imgsys_cmdq-y := imgsys/mtk_imgsys-cmdq.o imgsys/mtk_imgsys-trace.o imgsys/platforms/isp71/mtk_imgsys-cmdq-plat.o imgsys/platforms/isp7s/mtk_imgsys-cmdq-plat.o imgsys/platforms/isp7sp/mtk_imgsys-cmdq-plat.o
mtk_imgsys_v4l2-y := imgsys/mtk_imgsys-v4l2.o imgsys/mtk_imgsys-dev.o imgsys/mtk_imgsys-of.o imgsys/mtk_imgsys-sys.o imgsys/mtk_imgsys-worker.o imgsys/mtk_imgsys-trace.o imgsys/platforms/isp71/mtk_imgsys-debug.o imgsys/platforms/isp71/modules/mtk_imgsys-dip.o imgsys/platforms/isp71/modules/mtk_imgsys-traw.o imgsys/platforms/isp71/modules/mtk_imgsys-pqdip.o imgsys/platforms/isp71/modules/mtk_imgsys-wpe.o imgsys/platforms/isp71/modules/mtk_imgsys-adl.o
mtk_imgsys_isp7sp-y := imgsys/mtk_imgsys-isp7sp.o imgsys/platforms/isp7sp/mtk_imgsys-debug.o imgsys/platforms/isp7sp/modules/mtk_imgsys-dip.o imgsys/platforms/isp7sp/modules/mtk_imgsys-traw.o imgsys/platforms/isp7sp/modules/mtk_imgsys-pqdip.o imgsys/platforms/isp7sp/modules/mtk_imgsys-wpe.o imgsys/platforms/isp7sp/modules/mtk_imgsys-me.o imgsys/platforms/isp7sp/modules/mtk_imgsys-adl.o
mtk-ipesys-me-y := mtk-ipesys-me/mtk-ipesys-me.o
mtk_disp_sec-y := disp/mtk_disp_sec.o
iommu_test-y := iommu/iommu_test.o
sec-y := asfv3/sec/sec_ao.o asfv3/sec/sec_boot_core.o asfv3/sec/sec_lib.o asfv3/sec/sec_mod.o asfv3/sec/sec_mod_core.o asfv3/sec/sec_osal.o
mtk-mmdvfs-v3-start-y := mmdvfs/mtk-mmdvfs-v3-start.o
mtk_fpsgo-y := fpsgo_v3/fpsgo_main.o fpsgo_v3/base/src/fpsgo_base.o fpsgo_v3/base/src/fpsgo_sysfs.o fpsgo_v3/base/src/fpsgo_cpu_policy.o fpsgo_v3/composer/src/fps_composer.o fpsgo_v3/composer/src/fpsgo_adpf.o fpsgo_v3/fbt/src/fbt_cpu.o fpsgo_v3/fbt/src/fbt_cpu_ctrl.o fpsgo_v3/fbt/src/fbt_cpu_ux.o fpsgo_v3/fbt/src/xgf.o fpsgo_v3/fbt/platform/fbt_cpu_platform.o fpsgo_v3/fbt/src/mini_top.o fpsgo_v3/fstb/fstb.o
frs-y := frs/frs.o
mtk-swpm-dbg-v6878-y := v6878/swpm_v6878.o v6878/swpm_v6878_ext.o v6878/swpm_v6878_subsys.o v6878/swpm_v6878_dbg_init.o
mtk-swpm-cpu-dbg-v6878-y := v6878/subsys/swpm_cpu_v6878.o v6878/subsys/swpm_cpu_v6878_dbg_init.o
mtk-lpm-dbg-mt6878-y := mt6878/lpm_logger.o mt6878/lpm_sys_res_plat.o mt6878/lpm_sys_res_mbrain_plat.o
xiaomi_spi_tee-y := xiaomi_fp/fp_driver.o xiaomi_fp/fp_netlink.o xiaomi_fp/fp_platform.o
mtk_c2ps-y := c2ps/c2ps_main.o c2ps/common/src/c2ps_common.o c2ps/common/src/c2ps_sysfs.o c2ps/monitor/src/c2ps_monitor.o c2ps/uclamp_regulator/src/c2ps_uclamp_regulator.o c2ps/uclamp_regulator/src/c2ps_regulator_policy.o
c2ps_perf_ioctl-y := c2ps_ioctl/c2ps_perf_ioctl.o
hbt-y := hbt_driver/src/hbt.o
EOF
for key in VIDEO_MTK_ISP_HCP VIDEO_MTK_ISP_IPESYS VIDEO_MTK_ISP_IMGSYS VIDEO_MTK_ISP_IMGSYS_7SP VIDEO_MTK_ISP_IMGSYS_CMDQ \
    MTK_IOMMU_MISC_TEST MTK_IOMMU_MISC DEVICE_MODULES_MTK_IOMMU MTK_SECURITY_SW_SUPPORT MTK_MMDVFS MTK_MMDVFS_VCP MTK_SLBC \
    MTK_CMDQ_MBOX_EXT MMPROFILE MTK_TRUSTED_MEMORY_SUBSYSTEM MTK_AEE_FEATURE DEVICE_MODULES_DRM_MEDIATEK MTK_FPSGO_V3 MTK_FRS \
    MTK_CPUFREQ_SUGOV_EXT MTK_SCHEDULER MTK_CORE_CTL MTK_C2PS MTK_PERFORMANCE_MODULE MTK_SWPM_MODULE MTK_LOW_POWER_MODULE; do
    grep -qx "CONFIG_$key=m" "$cfg"
    echo "ccflags-y += -DCONFIG_${key}_MODULE=1" >> "$out/Kbuild"
done
providers=("$MALACHITE_EXPORTS"/{gpu,early,cmdq,ged,supply,dvfsrc,power,panel,drm,thermal,modem,peripherals,ffa,mobicore,iommu,mmqos,charging,vendor,media,xm-auth,cpufreq,blocktag}.symvers)
make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$out" KBUILD_EXTRA_SYMBOLS="${providers[*]}" modules
for mod in "${mods[@]}"; do
    ko="$out/$mod.ko"
    llvm-readelf -h "$ko" | grep AArch64
    test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
    echo "$mod.ko depends on $(modinfo -F depends "$ko")"
done
python3 tools/malachite/drm/audit.py collect "$out"
