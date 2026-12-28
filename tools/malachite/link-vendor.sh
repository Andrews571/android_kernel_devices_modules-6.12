#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Strict ARM64 build only. Never load these drivers or change device policy.
set -euo pipefail
kernel=$(realpath "$1")
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
m=$PWD/drivers/misc/mediatek
th=$PWD/drivers/thermal/mediatek
perf=$m/performance
cp "$m"/power_throttling/mtk_{cpu,gpu,md}_power_throttling.c "$out/"
cp "$th"/{thermal_trace,md_cooling,md_cooling_debugfs}.c "$out/"
cp "$m"/cm_mgr/{mtk_cm_ipi,mtk_cm_mgr_common,mtk_cm_mgr_mt6878}.c "$out/"
cp "$m"/ssc/ssc_module.c "$m"/atf/{tfa_debug,atf_log}.c "$out/"
cp "$perf"/perf_ioctl/{ioctl_touch_boost,ioctl_powerhal,perf_ioctl}.c "$out/"
cp "$perf"/{load_track/load_track,uload_ind/uload_ind}.c "$out/"
cp -r "$m/mddp" "$out/"
gz=$m/geniezone
cp "$gz"/gz-trusty/{trusty,smcnr-table,trusty-ipc,trusty-irq,gz-log,trusty-virtio,trusty-mem}.c "$out/"
cp "$gz"/tz_system.c "$gz"/mtee-kree/{kree_mem,tz_mmap}.c "$out/"
cp "$m"/ssc/debug/v2/ssc_dbg_v2.c "$m"/pmic_protect/mtk-pmic-oc-debug.c "$out/"
cp "$m"/sensor/2.0/core/hf_manager.c "$out/"
cp "$m"/usb/c2k_usb/{f_rawbulk,rawbulk,rawbulk_transfer,f_via_atc,f_via_ets,f_via_modem}.c "$out/"
# These two targets use different local headers with the same basename.
mkdir -p "$out"/{af,flash}
cp "$m"/lens/vcm/v4l2/media/mtk-composite.{c,h} "$out/af/"
cp "$m"/flashlight/mtk-composite.{c,h} "$out/flash/"
for lens in main_vcm main2_vcm main3_vcm main4_vcm sub_vcm; do
    cp "$m/lens/vcm/v4l2/$lens/$lens.c" "$out/"
done
cp "$m"/usb/usb_rndis/{u_ether,f_rndis,rndis}.c "$out/"
cp "$m"/{mmstat/trace_mmstat,vmm/mtk-vmm-notifier,performance/perf_ioctl/perf_ioctl_magt}.c "$out/"
cp sound/soc/mediatek/common/mtk-btcvsd.c "$out/"
cp "$m"/cache-auditor/cpuqos_v3/{cpuqos_sys_common,cpuqos_v3_proto}.c "$out/"
cp -r "$m/sched" "$out/"
cp "$m"/cg_ppt/mtk_cg_peak_power_throttling_{core,def,table}.c "$out/"
cp "$m"/vow/ver02/{vow,vow_scp}.c "$out/"
cp sound/soc/mediatek/ultrasound/ultra_common/mtk-scp-ultra.c "$out/"
cp drivers/media/platform/mtk-jpeg/mtk_jpeg_{core,dec_hw,dec_parse,enc_hw}.c "$out/"
mods=(mtk_jpeg mtk-vow mtk-scp-ultra mtk_cg_peak_power_throttling cpuqos_v3 cpufreq_sugov_ext mtk_u_ether mtk_usb_f_rndis trace_mmstat mtk-vmm-notifier mtk_perf_ioctl_magt mtk-btcvsd hf_manager camera_af_media mtk-composite main_vcm main2_vcm main3_vcm main4_vcm sub_vcm
      c2k_usb c2k_usb_f_via_atc c2k_usb_f_via_ets c2k_usb_f_via_modem gz_trusty_mod gz_ipc_mod gz_irq_mod gz_log_mod gz_virtio_mod gz_tz_system mtk-pmic-oc-debug mtk-ssc-dbg-v2 mtk_cpu_power_throttling mtk_gpu_power_throttling mtk_md_power_throttling thermal_trace md_cooling_all mtk_cm_ipi mtk_cm_mgr mtk_cm_mgr_mt6878 mtk-ssc mddp mtk_ioctl_touch_boost mtk_ioctl_powerhal mtk_perf_ioctl load_track uload_ind atf_logger)
cat > "$out/Kbuild" <<EOF
LINUXINCLUDE := -I$PWD/include -I$PWD/include/uapi \$(LINUXINCLUDE)
ccflags-y += -I$th -I$kernel/drivers/thermal -I$m/include -I$m/include/mt-plat -I$m/power_throttling -I$m/sched/core_ctl
ccflags-y += -I$PWD/drivers/gpu/mediatek/gpufreq/v2/include -I$PWD/drivers/gpu/drm/mediatek/mediatek_v2
ccflags-y += -I$m/cm_mgr -I$m/tinysys_scmi -I$m/ssc/inc -I$m/ssc -I$m/atf -I$m/sspm -I$m/sspm/v3
ccflags-y += -I$PWD/drivers/memory/mediatek -I$PWD/drivers/soc/mediatek -I$PWD/include/soc/mediatek
ccflags-y += -I$perf -I$perf/include -I$perf/perf_ioctl -I$perf/fpsgo_v8/base/include -I$perf/uload_ind -I$perf/load_track
ccflags-y += -I$m/mddp -I$m/mddp/include -I$m/mddp/ctrl -I$m/mddp/filter -I$m/mddp/usage
ccflags-y += -DCONFIG_MTK_GPUFREQ_V2=1 -DCONFIG_DEVICE_MODULES_MTK_THERMAL=1 -DCONFIG_MTK_TINYSYS_SSPM_V3=1
obj-m := ${mods[*]/%/.o}
ccflags-y += -I$gz/public -I$gz/gz-trusty -I$gz/include -I$gz -I$gz/mtee-kree -I$m/ssc/debug/v2 -I$m/pmic_protect/include
ccflags-y += -DCONFIG_MTK_GZ_KREE=1 -DCONFIG_HAVE_MTK_ENABLE_GENIEZONE=1 -DCONFIG_HAVE_MTK_GZ_LOG=1
ccflags-y += -I$m/sensor/2.0/core -I$m/usb/c2k_usb -I$kernel/drivers/usb/gadget -I$m/lens
ccflags-y += -I$m/usb/usb_rndis -I$kernel/drivers/usb/gadget/udc -I$m/rps -I$m/mmstat -I$PWD/sound/soc/mediatek/common
ccflags-y += -I$m/cache-auditor/cpuqos_v3 -I$m/cache-auditor -I$m/sched -I$m/sched/sugov -I$kernel/kernel -I$PWD/drivers/cpufreq -I$m/include/upower
ccflags-y += -I$m -DCONFIG_MAX_NR_CPUS=8
ccflags-y += -I$m/cg_ppt -I$m/vow/ver02 -I$m/vow -I$m/scp/include -I$m/scp/rv -I$PWD/sound/soc/mediatek/ultrasound/ultra_common
ccflags-y += -I$PWD/drivers/media/platform/mtk-jpeg -I$PWD/drivers/dma-buf/heaps -I$PWD/drivers/iommu/arm/arm-smmu-v3 -I$m/mtk-interconnect
mtk-vow-y := vow.o vow_scp.o
mtk_cg_peak_power_throttling-y := mtk_cg_peak_power_throttling_core.o mtk_cg_peak_power_throttling_def.o mtk_cg_peak_power_throttling_table.o
mtk_jpeg-y := mtk_jpeg_core.o mtk_jpeg_dec_hw.o mtk_jpeg_dec_parse.o mtk_jpeg_enc_hw.o
cpuqos_v3-y := cpuqos_sys_common.o cpuqos_v3_proto.o
cpufreq_sugov_ext-y := sched/mtk_energy_model/v3/static_power.o sched/sugov/cpufreq_sugov_main.o sched/sugov/nonlinear_opp_cap.o sched/sugov/dsu_interface.o sched/sugov/sched_version_ctrl.o sched/util/cpu_util.o sched/common.o
mtk_u_ether-y := u_ether.o
mtk_usb_f_rndis-y := f_rndis.o rndis.o
mtk_perf_ioctl_magt-y := perf_ioctl_magt.o
camera_af_media-y := af/mtk-composite.o
mtk-composite-y := flash/mtk-composite.o
c2k_usb-y := f_rawbulk.o rawbulk.o rawbulk_transfer.o
c2k_usb_f_via_atc-y := f_via_atc.o
c2k_usb_f_via_ets-y := f_via_ets.o
c2k_usb_f_via_modem-y := f_via_modem.o
gz_trusty_mod-y := trusty.o smcnr-table.o
gz_ipc_mod-y := trusty-ipc.o
gz_irq_mod-y := trusty-irq.o
gz_log_mod-y := gz-log.o
gz_virtio_mod-y := trusty-virtio.o trusty-mem.o
gz_tz_system-y := tz_system.o tz_mmap.o kree_mem.o
mtk-ssc-dbg-v2-y := ssc_dbg_v2.o
md_cooling_all-y := md_cooling.o md_cooling_debugfs.o
mtk_cm_mgr-y := mtk_cm_mgr_common.o
mtk-ssc-y := ssc_module.o
mtk_ioctl_touch_boost-y := ioctl_touch_boost.o
mtk_ioctl_powerhal-y := ioctl_powerhal.o
mtk_perf_ioctl-y := perf_ioctl.o
atf_logger-y := tfa_debug.o atf_log.o
mddp-y := mddp/ctrl/mddp_dev.o mddp/ctrl/mddp_if.o mddp/ctrl/mddp_ipc.o mddp/ctrl/mddp_sm.o mddp/ctrl/mddpwh_sm.o
mddp-y += mddp/filter/mddp_f_dev.o mddp/filter/mddp_filter.o mddp/usage/mddp_usage.o
EOF
config=arch/arm64/configs/mgk_64_k612_defconfig
grep -A4 '^config MAX_NR_CPUS
for key in MTK_SCHEDULER MTK_SCHED_GROUP_AWARE MTK_JPEG MTK_VOW_SUPPORT MTK_TINYSYS_SCP_SUPPORT MTK_CG_PEAK_POWER_THROTTLING MTK_ULTRASND_PROXIMITY MTK_CPUQOS_V3 MTK_CPUFREQ_SUGOV_EXT MTK_NET_RPS MTK_USB_CONFIGFS_RNDIS MMSTAT_TRACER MTK_VMM_NOTIFIER MTK_PERF_IOCTL_MAGT DEVICE_MODULES_SND_SOC_MTK_BTCVSD MTK_V4L2_FLASHLIGHT MTK_LENS MTK_SENSOR_SUPPORT MTK_ECCCI_C2K_USB MTK_ENABLE_GENIEZONE MTK_GZ_LOG MTK_GZ_VIRTIO MTK_GZ_VIRTIO_IPC MTK_GZ_IRQ MTK_GZ_TZ_SYSTEM \
    MTK_PMIC_PROTECT MTK_SSC_DBG_V2 MTK_LOW_BATTERY_POWER_THROTTLING MTK_BATTERY_OC_POWER_THROTTLING MTK_BATTERY_PERCENT_THROTTLING \
    MTK_CPU_POWER_THROTTLING MTK_GPU_POWER_THROTTLING MTK_MD_POWER_THROTTLING MTK_MD_THERMAL MTK_THERMAL_INTERFACE \
    MTK_THERMAL_TRACE MTK_CM_IPI MTK_CM_MGR MTK_CM_MGR_MT6878 MTK_DRAMC MTK_DVFSRC DEVICE_MODULES_DRM_MEDIATEK \
    MTK_SSC_MODULE MTK_AEE_FEATURE MTK_MDDP_SUPPORT MTK_ECCCI_DRIVER MTK_ATF_LOGGER MTK_LOAD_TRACKER \
    MTK_TINYSYS_SCMI MTK_TINYSYS_SSPM_SUPPORT MTK_FPSGO_V8 MTK_FPSGO_V3; do
    grep -qx "CONFIG_$key=m" arch/arm64/configs/mgk_64_k612_defconfig
    echo "ccflags-y += -DCONFIG_${key}_MODULE=1" >> "$out/Kbuild"
done
providers=("$MALACHITE_EXPORTS"/{gpu,early,cmdq,ged,supply,dvfsrc,power,panel,drm,xm-tcpc,thermal,modem,cpufreq,peripherals}.symvers)
make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$out" KBUILD_EXTRA_SYMBOLS="${providers[*]}" modules
for mod in "${mods[@]}"; do
    ko="$out/$mod.ko"
    llvm-readelf -h "$ko" | grep AArch64
    test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
    echo "$mod.ko depends on $(modinfo -F depends "$ko")"
done
for pair in camera_af_media:mtk_composite_v4l2_2 mtk-composite:mtk_composite_v4l2_1; do
    strings "$out/${pair%:*}.ko" | grep -Fx "mediatek,${pair#*:}"
done
for pair in mtk_usb_f_rndis:mtk_u_ether mtk_u_ether:rps_perf c2k_usb:ccci_md_all c2k_usb_f_via_atc:c2k_usb c2k_usb_f_via_ets:c2k_usb c2k_usb_f_via_modem:c2k_usb \
    gz_ipc_mod:gz_trusty_mod gz_irq_mod:gz_trusty_mod gz_log_mod:gz_trusty_mod \
    gz_virtio_mod:gz_trusty_mod gz_tz_system:gz_ipc_mod mtk-ssc-dbg-v2:mtk_ssc; do
    modinfo -F depends "$out/${pair%:*}.ko" | tr ',' '\n' | tr '-' '_' | grep -Fx "${pair#*:}"
done
python3 tools/malachite/drm/audit.py collect "$out"
 "$m/sched/Kconfig" | grep -Eq '^[[:space:]]+default "8"
for key in MTK_JPEG MTK_VOW_SUPPORT MTK_TINYSYS_SCP_SUPPORT MTK_CG_PEAK_POWER_THROTTLING MTK_ULTRASND_PROXIMITY MTK_CPUQOS_V3 MTK_CPUFREQ_SUGOV_EXT MTK_NET_RPS MTK_USB_CONFIGFS_RNDIS MMSTAT_TRACER MTK_VMM_NOTIFIER MTK_PERF_IOCTL_MAGT DEVICE_MODULES_SND_SOC_MTK_BTCVSD MTK_V4L2_FLASHLIGHT MTK_LENS MTK_SENSOR_SUPPORT MTK_ECCCI_C2K_USB MTK_ENABLE_GENIEZONE MTK_GZ_LOG MTK_GZ_VIRTIO MTK_GZ_VIRTIO_IPC MTK_GZ_IRQ MTK_GZ_TZ_SYSTEM \
    MTK_PMIC_PROTECT MTK_SSC_DBG_V2 MTK_LOW_BATTERY_POWER_THROTTLING MTK_BATTERY_OC_POWER_THROTTLING MTK_BATTERY_PERCENT_THROTTLING \
    MTK_CPU_POWER_THROTTLING MTK_GPU_POWER_THROTTLING MTK_MD_POWER_THROTTLING MTK_MD_THERMAL MTK_THERMAL_INTERFACE \
    MTK_THERMAL_TRACE MTK_CM_IPI MTK_CM_MGR MTK_CM_MGR_MT6878 MTK_DRAMC MTK_DVFSRC DEVICE_MODULES_DRM_MEDIATEK \
    MTK_SSC_MODULE MTK_AEE_FEATURE MTK_MDDP_SUPPORT MTK_ECCCI_DRIVER MTK_ATF_LOGGER MTK_LOAD_TRACKER \
    MTK_TINYSYS_SCMI MTK_TINYSYS_SSPM_SUPPORT MTK_FPSGO_V8 MTK_FPSGO_V3; do
    grep -qx "CONFIG_$key=m" arch/arm64/configs/mgk_64_k612_defconfig
    echo "ccflags-y += -DCONFIG_${key}_MODULE=1" >> "$out/Kbuild"
done
providers=("$MALACHITE_EXPORTS"/{gpu,early,cmdq,ged,supply,dvfsrc,power,panel,drm,xm-tcpc,thermal,modem,cpufreq,peripherals}.symvers)
make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$out" KBUILD_EXTRA_SYMBOLS="${providers[*]}" modules
for mod in "${mods[@]}"; do
    ko="$out/$mod.ko"
    llvm-readelf -h "$ko" | grep AArch64
    test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
    echo "$mod.ko depends on $(modinfo -F depends "$ko")"
done
for pair in camera_af_media:mtk_composite_v4l2_2 mtk-composite:mtk_composite_v4l2_1; do
    strings "$out/${pair%:*}.ko" | grep -Fx "mediatek,${pair#*:}"
done
for pair in mtk_usb_f_rndis:mtk_u_ether mtk_u_ether:rps_perf c2k_usb:ccci_md_all c2k_usb_f_via_atc:c2k_usb c2k_usb_f_via_ets:c2k_usb c2k_usb_f_via_modem:c2k_usb \
    gz_ipc_mod:gz_trusty_mod gz_irq_mod:gz_trusty_mod gz_log_mod:gz_trusty_mod \
    gz_virtio_mod:gz_trusty_mod gz_tz_system:gz_ipc_mod mtk-ssc-dbg-v2:mtk_ssc; do
    modinfo -F depends "$out/${pair%:*}.ko" | tr ',' '\n' | tr '-' '_' | grep -Fx "${pair#*:}"
done
python3 tools/malachite/drm/audit.py collect "$out"

if grep -q '^CONFIG_MAX_NR_CPUS=' "$config"; then grep -qx CONFIG_MAX_NR_CPUS=8 "$config"; fi
for key in MTK_GEARLESS_SUPPORT MTK_OPP_CAP_INFO MTK_OPP_MIN NONLINEAR_FREQ_CTL MTK_EAS MTK_SCHED_FAST_LOAD_TRACKING; do
    grep -qx "CONFIG_$key=y" "$config"
    echo "ccflags-y += -DCONFIG_${key}=1" >> "$out/Kbuild"
done
for key in MTK_JPEG MTK_VOW_SUPPORT MTK_TINYSYS_SCP_SUPPORT MTK_CG_PEAK_POWER_THROTTLING MTK_ULTRASND_PROXIMITY MTK_CPUQOS_V3 MTK_CPUFREQ_SUGOV_EXT MTK_NET_RPS MTK_USB_CONFIGFS_RNDIS MMSTAT_TRACER MTK_VMM_NOTIFIER MTK_PERF_IOCTL_MAGT DEVICE_MODULES_SND_SOC_MTK_BTCVSD MTK_V4L2_FLASHLIGHT MTK_LENS MTK_SENSOR_SUPPORT MTK_ECCCI_C2K_USB MTK_ENABLE_GENIEZONE MTK_GZ_LOG MTK_GZ_VIRTIO MTK_GZ_VIRTIO_IPC MTK_GZ_IRQ MTK_GZ_TZ_SYSTEM \
    MTK_PMIC_PROTECT MTK_SSC_DBG_V2 MTK_LOW_BATTERY_POWER_THROTTLING MTK_BATTERY_OC_POWER_THROTTLING MTK_BATTERY_PERCENT_THROTTLING \
    MTK_CPU_POWER_THROTTLING MTK_GPU_POWER_THROTTLING MTK_MD_POWER_THROTTLING MTK_MD_THERMAL MTK_THERMAL_INTERFACE \
    MTK_THERMAL_TRACE MTK_CM_IPI MTK_CM_MGR MTK_CM_MGR_MT6878 MTK_DRAMC MTK_DVFSRC DEVICE_MODULES_DRM_MEDIATEK \
    MTK_SSC_MODULE MTK_AEE_FEATURE MTK_MDDP_SUPPORT MTK_ECCCI_DRIVER MTK_ATF_LOGGER MTK_LOAD_TRACKER \
    MTK_TINYSYS_SCMI MTK_TINYSYS_SSPM_SUPPORT MTK_FPSGO_V8 MTK_FPSGO_V3; do
    grep -qx "CONFIG_$key=m" arch/arm64/configs/mgk_64_k612_defconfig
    echo "ccflags-y += -DCONFIG_${key}_MODULE=1" >> "$out/Kbuild"
done
providers=("$MALACHITE_EXPORTS"/{gpu,early,cmdq,ged,supply,dvfsrc,power,panel,drm,xm-tcpc,thermal,modem,cpufreq,peripherals}.symvers)
make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$out" KBUILD_EXTRA_SYMBOLS="${providers[*]}" modules
for mod in "${mods[@]}"; do
    ko="$out/$mod.ko"
    llvm-readelf -h "$ko" | grep AArch64
    test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
    echo "$mod.ko depends on $(modinfo -F depends "$ko")"
done
for pair in camera_af_media:mtk_composite_v4l2_2 mtk-composite:mtk_composite_v4l2_1; do
    strings "$out/${pair%:*}.ko" | grep -Fx "mediatek,${pair#*:}"
done
for pair in mtk_usb_f_rndis:mtk_u_ether mtk_u_ether:rps_perf c2k_usb:ccci_md_all c2k_usb_f_via_atc:c2k_usb c2k_usb_f_via_ets:c2k_usb c2k_usb_f_via_modem:c2k_usb \
    gz_ipc_mod:gz_trusty_mod gz_irq_mod:gz_trusty_mod gz_log_mod:gz_trusty_mod \
    gz_virtio_mod:gz_trusty_mod gz_tz_system:gz_ipc_mod mtk-ssc-dbg-v2:mtk_ssc; do
    modinfo -F depends "$out/${pair%:*}.ko" | tr ',' '\n' | tr '-' '_' | grep -Fx "${pair#*:}"
done
python3 tools/malachite/drm/audit.py collect "$out"
