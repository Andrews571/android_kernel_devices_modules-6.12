#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Build the composite MT6878 DRM object including the real ARR and Xiaomi notifier.
set -euo pipefail
ref=$(realpath "$1")
kernel=$(realpath "$2")
test "$(git -C "$ref" rev-parse HEAD)" = 034b70b1cbe1bb56f134bcb9d462daaec89aec7b
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT
mkdir -p "$root/drivers/gpu"
cp -R "$ref/drivers/gpu/drm" "$root/drivers/gpu/"
ln -s "$ref/drivers/input" "$root/drivers/input"
patch -d "$root" -p1 --fuzz=0 --batch --forward < tools/malachite/display/ack-6.12.patch
G=$root/drivers/gpu/drm/mediatek
M=$PWD/drivers/misc/mediatek
W=$PWD
out=$G/mediatek_v2
for fix in tools/malachite/drm/*.patch; do
    if [[ -f "$fix" ]]; then
        patch -d "$root" -p1 --fuzz=0 --batch --forward < "$fix"
    fi
done
# Keep MI Disp and 6.1 ioctl layouts consistent within this isolated driver.
mkdir -p "$root/include/uapi/drm" "$root/include/linux"
cp "$ref/include/uapi/drm/mediatek_drm.h" "$root/include/uapi/drm/"
cp "$ref/include/linux/leds-mtk.h" "$root/include/linux/"
cat > "$out/Kbuild" <<EOF
LINUXINCLUDE := -I$root/include -I$root/include/uapi -I$out -I$G/dpc -I$G/mml -I$W/include -I$W/include/uapi -I$ref/include -I$ref/include/uapi \$(LINUXINCLUDE)
ccflags-y += -I$G/mediatek_v2 -I$G/mediatek_v2/mi_disp -I$G/mml -I$G/dpc
ccflags-y += -I$M/include -I$M/include/mt-plat -I$M/mtk-interconnect -I$M/cmdq/mailbox -I$M/smi -I$M/mmqos -I$M/mmdvfs
ccflags-y += -I$M/mminfra -I$M/mmp -I$M/spi_slave_drv -I$M/cmdq/bridge -I$M/clkbuf/src -I$M/base/power/include -I$M/pmic -I$W/drivers/iommu -I$W/drivers/devfreq -I$kernel/drivers/gpu/drm -I$kernel/drivers/gpu/drm/display -I$M/leds -I$M/iommu -I$W/sound/common -I$M/slbc -I$M/cmdq -I$M/vcp/rv_v2 -I$M/vcp/include -I$W/drivers/dma-buf/heaps -I$M/extcon
ccflags-y += -DCONFIG_MI_DISP=1 -DCONFIG_MTK_CMDQ_MBOX_EXT_MODULE=1 -DCONFIG_MTK_DEVINFO_MODULE=1 -DCONFIG_DEVICE_MODULES_MTK_SMI_MODULE=1 -DCONFIG_DEVICE_MODULES_DRM_MEDIATEK_MODULE=1 -DCONFIG_DRM_MEDIATEK_V2=1 -DCONFIG_MTK_DPC_MODULE=1 -DCONFIG_MTK_MML_MODULE=1 -DCONFIG_DRM_MEDIATEK_PANEL_MODULE=1 -DCONFIG_MMPROFILE_MODULE=1 -DCONFIG_MTK_MMDVFS_MODULE=1
ccflags-y += -DCONFIG_MI_DISP_NOTIFIER=1 -DCONFIG_MI_DISP_SYSFS=1 -DCONFIG_MI_DISP_PROCFS=1 -DCONFIG_LEDS_MTK_MODULE=1
ccflags-y += -DCONFIG_DRM_PANEL_O16U_36_02_0B_DSC_VDO_MODULE=1 -DCONFIG_DRM_PANEL_O16U_42_02_0A_DSC_VDO_MODULE=1 -DCONFIG_DRM_PANEL_O16U_42_02_0D_DSC_VDO_MODULE=1 -DCONFIG_DRM_PANEL_O16U_44_0F_0C_DSC_VDO_MODULE=1
include \$(src)/Makefile
EOF
if ! make -C "$kernel" ARCH=arm64 LLVM=1 M="$out" -j3 -k DEVICE_MODULES_PATH="$W" MTK_PLATFORM=mt6878 \
    CONFIG_DEVICE_MODULES_DRM_MEDIATEK=m CONFIG_MI_DISP=y CONFIG_MI_DISP_NOTIFIER=y \
    CONFIG_MI_DISP_SYSFS=y CONFIG_MI_DISP_PROCFS=y \
    mediatek-drm.o > "$root/build.log" 2>&1; then
    tail -20 "$root/build.log"
    echo "DRM component objects compiled: $(find "$out" -name '*.o' | wc -l)"
    sed -E "s|$out/||g; s|$W/||g" "$root/build.log" | grep -E 'error:|No rule|undefined symbol' | sort -u
    exit 1
fi
llvm-readelf -h "$out/mediatek-drm.o" | grep AArch64
llvm-nm --defined-only -j "$out/mediatek-drm.o" > "$root/defs"
for sym in drm_register_fps_chg_callback drm_unregister_fps_chg_callback mi_disp_register_client mi_disp_unregister_client mi_disp_notifier_call_chain; do
    grep -Fx "$sym" "$root/defs"
done
llvm-nm -u -j "$out/mediatek-drm.o" | sort -u > "$root/imports"
wc -l "$root/imports"

if [[ -n ${3:-} ]]; then
    # Compare names only. No placeholder CRCs, exported stubs or relaxed modpost.
    sym=("$3"/{gpu,ged,panel,early,cmdq}.symvers)
    awk '{print $2}' "$kernel/Module.symvers" "${sym[@]}" | sort -u > "$root/providers"
    if grep -Ex 'drm_(un)?register_fps_chg_callback|mi_disp_(un)?register_client' "$root/providers"; then
        echo "Unexpected competing DRM provider" >&2
        exit 1
    fi
    comm -23 "$root/imports" "$root/providers" > "$root/pending"
    echo 'Composite DRM imports outside tested providers'
    cat "$root/pending"
    wc -l "$root/pending"
    {
        echo '### MT6878 DRM imports pending provider review'
        echo 'Name comparison only. This does not validate CRCs or module loadability.'
        echo '```text'
        cat "$root/pending"
        echo '```'
    } >> "${GITHUB_STEP_SUMMARY:-/dev/null}"
fi

# Use identical include order and MI options for MML and DRM.
sed '/^include /,$d' "$out/Kbuild" > "$G/mml/Kbuild"
cat >> "$G/mml/Kbuild" <<'EOF'
ccflags-y += -DCONFIG_MTK_AEE_FEATURE_MODULE=1
include $(src)/Makefile
obj-m := mtk-mml.o mtk-mml-mt6878.o
mtk-mml-mt6878-objs := mtk-mml-tp-mt6878.o
EOF
printf '\nobj-m := mediatek-drm.o\n' >> "$out/Kbuild"
printf 'obj-m := mediatek_v2/ mml/\n' > "$G/Kbuild"
args=(ARCH=arm64 LLVM=1 -j3 -k DEVICE_MODULES_PATH="$W" MTK_PLATFORM=mt6878
      CONFIG_DEVICE_MODULES_DRM_MEDIATEK=m CONFIG_MI_DISP=y CONFIG_MI_DISP_NOTIFIER=y
      CONFIG_MI_DISP_SYSFS=y CONFIG_MI_DISP_PROCFS=y CONFIG_MTK_MML=m)
make -C "$kernel" M="$G/mml" "${args[@]}" mtk-mml.o mtk-mml-mt6878.o
llvm-readelf -h "$G/mml/mtk-mml.o" | grep AArch64
if [[ -n ${3:-} ]]; then
    # Use the matching ACK source for the external helper experiment.
    helper=$root/helper
    mkdir "$helper"
    cp "$kernel"/drivers/gpu/drm/{drm_gem_dma_helper,drm_fb_dma_helper}.c "$helper/"
    cp "$kernel"/drivers/gpu/drm/display/{drm_display_helper_mod,drm_dp_dual_mode_helper,drm_dp_helper,drm_dp_mst_topology,drm_dsc_helper}.c "$helper/"
    cat > "$helper/Kbuild" <<EOF
ccflags-y += -I$kernel/drivers/gpu/drm/display -I$kernel/drivers/gpu/drm -DCONFIG_DRM_DISPLAY_DP_HELPER=1
obj-m := drm_dma_helper.o drm_display_helper.o
drm_dma_helper-y := drm_gem_dma_helper.o drm_fb_dma_helper.o
drm_display_helper-y := drm_display_helper_mod.o drm_dp_dual_mode_helper.o drm_dp_helper.o drm_dp_mst_topology.o drm_dsc_helper.o
EOF
    make -C "$kernel" M="$helper" ARCH=arm64 LLVM=1 -j3 -k modules
    sym+=("$helper/Module.symvers")
    make -C "$kernel" M="$G" "${args[@]}" KBUILD_EXTRA_SYMBOLS="${sym[*]}" modules
    for ko in "$out/mediatek-drm.ko" "$G/mml/mtk-mml.ko" "$G/mml/mtk-mml-mt6878.ko" "$helper"/drm_{dma,display}_helper.ko; do
        llvm-readelf -h "$ko" | grep AArch64
        llvm-readelf -SW "$ko" | grep __versions
        test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
        echo "$(basename "$ko") depends on $(modinfo -F depends "$ko")"
    done
    cp "$G/Module.symvers" "$3/drm.symvers"
    sym+=("$3/drm.symvers")
    for symbol in drm_register_fps_chg_callback drm_unregister_fps_chg_callback mi_disp_register_client mi_disp_unregister_client; do
        awk -v s="$symbol" '$2 == s && $3 ~ /\/mediatek-drm$/ {print $2, $3; found=1} END {exit !found}' "$3/drm.symvers"
    done

    # Relink GED without the temporary ARR implementation, preserving all
    # exports consumed by Mali. Never present GED with its own old exports.
    ged=$root/ged
    cp -R tools/malachite/mt6878-ged "$ged"
    sed -i '/^obj-m +=/d' "$ged/Kbuild"
    awk '$3 !~ /\/ged$/' "$3/ged.symvers" > "$root/companions.symvers"
    make -C "$kernel" ARCH=arm64 LLVM=1 M="$ged" -j3 DEVICE_MODULES_PATH="$W" \
        KBUILD_EXTRA_SYMBOLS="$3/gpu.symvers $root/companions.symvers $3/drm.symvers" modules
    modinfo -F depends "$ged/ged.ko" | tr ',' '\n' | grep -Fx mediatek-drm
    awk '$3 ~ /\/ged$/ {print $1, $2}' "$3/ged.symvers" | sort > "$root/before"
    awk '{print $1, $2}' "$ged/Module.symvers" | sort > "$root/after"
    test -s "$root/before"
    diff -u "$root/before" "$root/after"
    echo "GED relinked against mediatek-drm with unchanged export CRCs"

    panel=$G/../panel
    sed '/^include /,$d' "$out/Kbuild" > "$panel/Kbuild"
    panels=(panel-o16u-{36-02-0b,42-02-0a,42-02-0d,44-0f-0c,virtual-default}-dsc-vdo)
    echo "obj-m := ${panels[*]/%/.o}" >> "$panel/Kbuild"
    make -C "$kernel" ARCH=arm64 LLVM=1 M="$(realpath "$panel")" -j3 -k KBUILD_EXTRA_SYMBOLS="${sym[*]}" modules
    for name in "${panels[@]}"; do
        ko=$panel/$name.ko
        llvm-readelf -SW "$ko" | grep __versions
        test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
        echo "$name depends on $(modinfo -F depends "$ko")"
    done
fi

if [[ -n ${MALACHITE_EXPORTS:-} ]]; then
    python3 tools/malachite/drm/audit.py collect "$out" "$G/mml" "$helper" "$ged" "$panel"
fi
