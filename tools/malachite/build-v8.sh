#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Keep the V3 baseline separate; compile the V8 provider and its FRS client together.
set -euo pipefail
kernel=$(realpath "$1")
out=$(realpath "$2")
m=$PWD/drivers/misc/mediatek
perf=$m/performance
fps=$perf/fpsgo_v8
drm=$PWD/drivers/gpu/drm/mediatek/mediatek_v2
cp -r "$perf"/{fpsgo_v8,frs} "$out/"
sed -i '/^#define pr_fmt/i #undef pr_fmt' "$out/fpsgo_v8/fbt/src/fbt_cpu_ctrl.c"
grep -q 'spid_list, spid_list_num,' "$fps/fbt/src/xgf.c"
cat > "$out/Kbuild" <<EOF
obj-m := mtk_fpsgo.o frs.o
mtk_fpsgo-y := fpsgo_v8/fpsgo_main.o fpsgo_v8/base/src/fpsgo_base.o fpsgo_v8/base/src/fpsgo_sysfs.o fpsgo_v8/base/src/fpsgo_cpu_policy.o fpsgo_v8/composer/src/fps_composer.o fpsgo_v8/composer/src/fpsgo_adpf.o fpsgo_v8/fbt/src/fbt_cpu.o fpsgo_v8/fbt/src/fbt_cpu_ctrl.o fpsgo_v8/fbt/src/xgf.o fpsgo_v8/fbt/platform/fbt_cpu_platform.o fpsgo_v8/fbt/src/mini_top.o fpsgo_v8/fstb/fstb.o
frs-y := frs/frs.o
ccflags-y += -DCONFIG_MTK_OPP_CAP_INFO=1 -DCONFIG_NONLINEAR_FREQ_CTL=1
ccflags-y += -I$PWD/include -I$kernel -I$m/cache-auditor/cpuqos_v3 -I$perf/game/kernel_core_ctrl
ccflags-y += -I$fps/fstb/include -I$m/base/power/include -I$m/cm_mgr -I$m/video/include -I$m/dfrc
ccflags-y += -I$drm/../dpc -I$drm/mi_disp -I$m/sspm -I$m/mmqos -I$m/mminfra -I$kernel/drivers/gpu/drm -I$kernel/drivers/gpu/drm/display
ccflags-y += -DCONFIG_MTK_GPU_COMMON_DVFS_SUPPORT=1 -DCONFIG_MTK_SCHED_VIP_TASK=1 -DCONFIG_MTK_SCHED_FAST_LOAD_TRACKING=1 -DCONFIG_MTK_GEARLESS_SUPPORT=1
ccflags-y += -I$m/include -I$m/include/mt-plat -I$PWD/include/soc/mediatek -I$PWD/include/linux/soc/mediatek -I$kernel/kernel
ccflags-y += -I$drm -I$drm/platform -I$PWD/drivers/gpu/mediatek/ged/include -I$m/masp/asfv3/inc -I$m/trusted_mem -I$m/geniezone/public
ccflags-y += -I$perf -I$perf/include -I$perf/frs -I$perf/perf_ioctl -I$perf/powerhal_cpu_ctrl -I$fps -I$fps/base/include -I$fps/fbt/include -I$fps/fstb -I$fps/composer/include -I$fps/mt-plat
ccflags-y += -I$m/sched -I$m/sched/eas -I$m/sched/sugov -I$m/sched/core_ctl -I$m/cpufreq_lite -I$PWD/drivers/thermal/mediatek -I$m/sspm/v3 -I$m/qos
ccflags-y += -DCONFIG_DEVICE_MODULES_MTK_SMI_MODULE=1 -DMTK_IOVA_SINK2KERNEL -DCONFIG_MAX_NR_CPUS=8 -DCONFIG_MTK_HBT -DCONFIG_FP_MTK_PLATFORM
EOF
for key in MTK_FPSGO_V8 MTK_POWER_RL_V2 MTK_FRS MTK_SCHEDULER MTK_CPUFREQ_SUGOV_EXT MTK_CORE_CTL MTK_PERFORMANCE_MODULE DEVICE_MODULES_DRM_MEDIATEK MTK_GPU_SUPPORT MTK_SCHED_GROUP_AWARE MTK_CPUQOS_V3; do
    if grep -qx "CONFIG_$key=m" arch/arm64/configs/mgk_64_k612_defconfig; then
        echo "ccflags-y += -DCONFIG_${key}_MODULE=1" >> "$out/Kbuild"
    fi
done
if [[ ${3:-} == --objects ]]; then
    make -C "$kernel" ARCH=arm64 LLVM=1 M="$out" -k -j3 mtk_fpsgo.o frs.o
    llvm-nm -u -j "$out/mtk_fpsgo.o" | sort -u > "$out/need"
    awk '{print $2}' "$kernel/Module.symvers" | sort -u > "$out/have"
    comm -23 "$out/need" "$out/have" | awk '{print "V8_EXTERNAL", $1}'
    exit
fi
providers=("$MALACHITE_EXPORTS"/{gpu,early,cmdq,ged,supply,dvfsrc,power,panel,drm,thermal,modem,peripherals,ffa,mobicore,iommu,mmqos,charging,vendor,media,xm-auth,cpufreq,blocktag}.symvers)
make -C "$kernel" ARCH=arm64 LLVM=1 M="$out" -j3 KBUILD_EXTRA_SYMBOLS="${providers[*]}" modules
modinfo -F depends "$out/frs.ko" | tr ',' '\n' | grep -Fx mtk_fpsgo
