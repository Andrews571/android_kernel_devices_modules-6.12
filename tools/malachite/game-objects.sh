#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Test real scheduler objects and compare imports. No installation or artifact upload.
set -euo pipefail
python3 tools/malachite/test-game.py
kernel=$(realpath "$1")
x=$(realpath "$2")
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
m=$PWD/drivers/misc/mediatek
th=$PWD/drivers/thermal/mediatek
perf=$m/performance
gz=$m/geniezone
snd=$PWD/sound/soc/mediatek
cp -r "$m/sched" "$out/"
cp "$m/sched/common.c" "$out/sched/scheduler_common.c"
python3 tools/malachite/adapt-game.py "$out" "$x/migt"
cat > "$out/Kbuild" <<EOF
obj-m := scheduler.o cpufreq_sugov_ext.o mtk_core_ctl.o
ccflags-y += -I$out
ccflags-y += -I$th -I$kernel/drivers/thermal -I$m/include -I$m/include/mt-plat -I$m/power_throttling -I$m/sched/core_ctl
ccflags-y += -I$PWD/drivers/gpu/mediatek/gpufreq/v2/include -I$PWD/drivers/gpu/drm/mediatek/mediatek_v2
ccflags-y += -I$m/cm_mgr -I$m/tinysys_scmi -I$m/ssc/inc -I$m/ssc -I$m/atf -I$m/sspm -I$m/sspm/v3
ccflags-y += -I$PWD/drivers/memory/mediatek -I$PWD/drivers/soc/mediatek -I$PWD/include/soc/mediatek
ccflags-y += -I$perf -I$perf/include -I$perf/perf_ioctl -I$perf/fpsgo_v8/base/include -I$perf/uload_ind -I$perf/load_track
ccflags-y += -I$m/mddp -I$m/mddp/include -I$m/mddp/ctrl -I$m/mddp/filter -I$m/mddp/usage
ccflags-y += -DCONFIG_MTK_GPUFREQ_V2=1 -DCONFIG_DEVICE_MODULES_MTK_THERMAL=1 -DCONFIG_MTK_TINYSYS_SSPM_V3=1
ccflags-y += -I$gz/public -I$gz/gz-trusty -I$gz/include -I$gz -I$gz/mtee-kree -I$m/ssc/debug/v2 -I$m/pmic_protect/include
ccflags-y += -DCONFIG_MTK_GZ_KREE=1 -DCONFIG_HAVE_MTK_ENABLE_GENIEZONE=1 -DCONFIG_HAVE_MTK_GZ_LOG=1
ccflags-y += -I$m/sensor/2.0/core -I$m/usb/c2k_usb -I$kernel/drivers/usb/gadget -I$m/lens
ccflags-y += -I$m/usb/usb_rndis -I$kernel/drivers/usb/gadget/udc -I$m/rps -I$m/mmstat -I$PWD/sound/soc/mediatek/common
ccflags-y += -I$m/cache-auditor/cpuqos_v3 -I$m/cache-auditor -I$m/sched -I$m/sched/sugov -I$kernel/kernel -I$PWD/drivers/cpufreq -I$m/include/upower
ccflags-y += -I$m -DCONFIG_MAX_NR_CPUS=8
ccflags-y += -I$m/cg_ppt -I$m/vow/ver02 -I$m/vow -I$m/scp/include -I$m/scp/rv -I$PWD/sound/soc/mediatek/ultrasound/ultra_common
ccflags-y += -I$PWD/drivers/media/platform/mtk-jpeg -I$PWD/drivers/dma-buf/heaps -I$PWD/drivers/iommu/arm/arm-smmu-v3 -I$m/mtk-interconnect
ccflags-y += -I$m/sched/eas -I$m/cci_lite -I$m/cpufreq_lite -I$PWD/include/linux/soc/mediatek -I$m/task_turbo -I$kernel
ccflags-y += -I$perf/touch_boost -I$perf/powerhal_cpu_ctrl
ccflags-y += -I$m/swpm/modules/debug/v1 -I$m/swpm/inc -I$m/swpm/mtk_swpm_fs -I$m/swpm/modules/include -I$m/qos -I$m/pmsr/v3
ccflags-y += -I$m/lpm -I$m/lpm/inc -I$m/lpm/platform -I$m/lpm/inc/lpm_trace_event -I$m/lpm/lpm_trace_event -I$m/lpm/mtk_lpm_fs
ccflags-y += -I$m/lpm/modules -I$m/lpm/modules/include -I$m/lpm/modules/debug -I$m/lpm/modules/debug/v2 -I$m/lpm/modules/debug/v2/cpc -I$m/lpm/modules/debug/sys_res
ccflags-y += -I$m/lpm/modules/platform/v1 -I$m/lpm/modules/platform/v1/suspend -I$m/pbm -I$m/mbraink -I$m/mcupm/include -I$PWD/drivers/gpu/mediatek/gpueb
ccflags-y += -I$m/perf_common -I$m/perf_common/include -I$kernel/include/ufs -I$PWD/drivers/ufs -I$m/cpufreq_v2/inc -I$PWD/drivers/gpu/mediatek/mt-plat
ccflags-y += -I$m/adsp/include -I$m/adsp -I$m/mcupm/v2 -I$m/mcupm/v2/include -I$m/vcp/include -I$m/vcp/rv
ccflags-y += -I$m/sensor/2.0/sensorhub -I$m/audio_ipi/include -I$m/audio_ipi/common -I$m/audio_ipi/v4 -I$m/audio_scp -I$m/aee
ccflags-y += -I$PWD/drivers/clk/mediatek -I$out/clients/mtk-vcodec -I$out/clients/mtk-videobuf -I$PWD/sound/soc/codecs
ccflags-y += -I$snd/audio_dsp -I$snd/audio_scp -I$snd/vow -I$snd/ultrasound -I$snd/ultrasound/ultra_scp
ccflags-y += -I$m/ccci_util -I$m/eccci -I$m/slbc -I$m/irq_monitor -I$m/emi -I$m/emi/inc
ccflags-y += -I$m/aee/aed -I$PWD/drivers/media/platform/mtk-vcu -DCONFIG_DEVICE_MODULES_MTK_SMI_MODULE=1 -DCONFIG_MTK_TINYSYS_SAP_SUPPORT=1
scheduler-y := sched/eas/sched_main.o sched/eas/sched_sys_common.o sched/eas/eas_plus.o sched/eas/rt.o
scheduler-y += sched/eas/shortcut/compress.o sched/eas/shortcut/gather.o sched/eas/balance.o sched/eas/topology.o
scheduler-y += sched/eas/eas_adpf.o sched/util/tsk_util.o sched/scheduler_common.o sched/fair.o
scheduler-y += sched/eas/core_pause.o sched/eas/rotate.o sched/eas/vip.o sched/eas/flt_init.o sched/eas/flt_api.o
scheduler-y += sched/eas/flt_utility_v2.o sched/eas/flt_utility_v3.o sched/eas/flt_utility_v4.o sched/eas/flt_cal_build_utility.o sched/eas/group.o
mtk_core_ctl-y := sched/core_ctl/core_ctl.o sched/core_ctl/sched_avg.o
cpufreq_sugov_ext-y := sched/mtk_energy_model/v3/static_power.o sched/sugov/cpufreq_sugov_main.o sched/sugov/nonlinear_opp_cap.o sched/sugov/dsu_interface.o sched/sugov/sched_version_ctrl.o sched/util/cpu_util.o sched/common.o
scheduler-y += mal-game.o
EOF
config=arch/arm64/configs/mgk_64_k612_defconfig
grep -A4 '^config MAX_NR_CPUS$' "$m/sched/Kconfig" | grep -Eq '^[[:space:]]+default "8"$'
if grep -q '^CONFIG_MAX_NR_CPUS=' "$config"; then grep -qx CONFIG_MAX_NR_CPUS=8 "$config"; fi
for key in MTK_TINYSYS_SAP_SUPPORT MTK_FLASHLIGHT_PT MTK_FLASHLIGHT_PT_STRICT MTK_FLASHLIGHT_DLPT MTK_FLASHLIGHT_PPB MTK_FLASHLIGHT_THERMAL MTK_PERF_TRACKER MTK_CORE_PAUSE MTK_SCHED_BIG_TASK_ROTATE MTK_SCHED_VIP_TASK MTK_SCHED_UPDOWN_MIGRATE MTK_NEWIDLE_BALANCE MTK_THERMAL_AWARE_SCHEDULING MTK_LEAKAGE_AWARE_TEMP MTK_GEARLESS_SUPPORT MTK_OPP_CAP_INFO MTK_OPP_MIN NONLINEAR_FREQ_CTL MTK_EAS MTK_SCHED_FAST_LOAD_TRACKING; do
    grep -qx "CONFIG_$key=y" "$config"
    echo "ccflags-y += -DCONFIG_${key}=1" >> "$out/Kbuild"
done
for key in MTK_PEAK_POWER_BUDGET MTK_FLASHLIGHT MTK_VIDEO_LM3644 MTK_PBM MTK_ADSP_V1 MTK_ADSP_V2 MTK_ADSP_V3 MTK_TINYSYS_MCUPM_SUPPORT MTK_TINYSYS_VCP_SUPPORT MTK_TINYSYS_VCP_V2_SUPPORT MTK_SENSORHUB MTK_AUDIO_IPI SND_SOC_MTK_AUDIO_DSP MTK_AUDIODSP_SUPPORT SND_SOC_MTK_OFFLOAD SND_SOC_MT6369_ACCDET DEVICE_MODULES_VIDEO_MEDIATEK_VCODEC MTK_SLBC MT635X_EFUSE MTK_LOW_POWER_MODULE MTK_SWPM_MODULE MTK_SWPM_PERF_ARMV8_PMU MTK_PERF_COMMON MTK_QOS_FRAMEWORK MTK_BLOCK_IO_TRACER MTK_TASK_TURBO MTK_CORE_CTL MEDIATEK_CCI_DEBUG_LITE MEDIATEK_CPUFREQ_DEBUG_LITE MTK_SCHEDULER MTK_SCHED_GROUP_AWARE MTK_JPEG MTK_VOW_SUPPORT MTK_TINYSYS_SCP_SUPPORT MTK_CG_PEAK_POWER_THROTTLING MTK_ULTRASND_PROXIMITY MTK_CPUQOS_V3 MTK_CPUFREQ_SUGOV_EXT MTK_NET_RPS MTK_USB_CONFIGFS_RNDIS MMSTAT_TRACER MTK_VMM_NOTIFIER MTK_PERF_IOCTL_MAGT DEVICE_MODULES_SND_SOC_MTK_BTCVSD MTK_V4L2_FLASHLIGHT MTK_LENS MTK_SENSOR_SUPPORT MTK_ECCCI_C2K_USB MTK_ENABLE_GENIEZONE MTK_GZ_LOG MTK_GZ_VIRTIO MTK_GZ_VIRTIO_IPC MTK_GZ_IRQ MTK_GZ_TZ_SYSTEM \
    MTK_PMIC_PROTECT MTK_SSC_DBG_V2 MTK_LOW_BATTERY_POWER_THROTTLING MTK_BATTERY_OC_POWER_THROTTLING MTK_BATTERY_PERCENT_THROTTLING \
    MTK_CPU_POWER_THROTTLING MTK_GPU_POWER_THROTTLING MTK_MD_POWER_THROTTLING MTK_MD_THERMAL MTK_THERMAL_INTERFACE \
    MTK_THERMAL_TRACE MTK_CM_IPI MTK_CM_MGR MTK_CM_MGR_MT6878 MTK_DRAMC MTK_DVFSRC DEVICE_MODULES_DRM_MEDIATEK \
    MTK_SSC_MODULE MTK_AEE_FEATURE MTK_MDDP_SUPPORT MTK_ECCCI_DRIVER MTK_ATF_LOGGER MTK_LOAD_TRACKER \
    MTK_TINYSYS_SCMI MTK_TINYSYS_SSPM_SUPPORT MTK_FPSGO_V8 MTK_FPSGO_V3; do
    grep -qx "CONFIG_$key=m" arch/arm64/configs/mgk_64_k612_defconfig
    echo "ccflags-y += -DCONFIG_${key}_MODULE=1" >> "$out/Kbuild"
done

make -C "$kernel" ARCH=arm64 LLVM=1 M="$out" -j3 -k scheduler.o cpufreq_sugov_ext.o mtk_core_ctl.o
make -C "$kernel" ARCH=arm64 LLVM=1 M="$x/migt" CONFIG_XIAOMI_MIGT=m -j3 -k migt.o
llvm-nm -u -j "$x/migt/migt.o" | sort -u > "$out/need"
awk '{print $2}' "$kernel/Module.symvers" "$x"/{mi_schedule,metis}/Module.symvers > "$out/have"
llvm-nm -j --defined-only "$out"/{scheduler,cpufreq_sugov_ext,mtk_core_ctl}.o | sed -n 's/^__export_symbol_//p' >> "$out/have"
sort -uo "$out/have" "$out/have"
comm -23 "$out/need" "$out/have" | grep -vx '__this_module' > "$out/missing" || :
cat "$out/missing"
test ! -s "$out/missing"
for sym in mal_bind_game mal_unbind_game mal_bind_freq mal_unbind_freq core_ctl_set_boost; do
    grep -Fx "$sym" "$out/need"
done
echo "MIGT matched object imports $(wc -l < "$out/need") including Kbuild module metadata"

if [[ ${3:-} == --strict ]]; then
    providers=("$MALACHITE_EXPORTS"/{gpu,early,cmdq,ged,supply,dvfsrc,power,panel,drm,xm-tcpc,thermal,modem,cpufreq,peripherals,blocktag,xm-auth,spi,vcp-status}.symvers)
    # Use the actual vendor exports except the three modules rebuilt below.
    awk '$3 !~ /\/(scheduler|cpufreq_sugov_ext|mtk_core_ctl)$/' "$MALACHITE_EXPORTS/vendor.symvers" > "$x/vendor-rest.symvers"
    providers+=("$x/vendor-rest.symvers")
    make -C "$kernel" ARCH=arm64 LLVM=1 M="$out" -j3 KBUILD_EXTRA_SYMBOLS="${providers[*]}" modules
    make -C "$kernel" ARCH=arm64 LLVM=1 M="$x/migt" CONFIG_XIAOMI_MIGT=m -j3 \
        KBUILD_EXTRA_SYMBOLS="$out/Module.symvers $x/mi_schedule/Module.symvers $x/metis/Module.symvers" modules
    modinfo "$x/migt/migt.ko" | grep -E '^(name|depends|vermagic):'
    mkdir "$out/graph"
    MALACHITE_EXPORTS="$out/graph" python3 tools/malachite/drm/audit.py collect "$out" "$x/mi_schedule" "$x/metis" "$x/migt"
    python3 tools/malachite/verify-game.py "$kernel" "$out/graph"
    bash tools/malachite/check-micode-fpsgo.sh "$kernel" "$out/graph"
fi
