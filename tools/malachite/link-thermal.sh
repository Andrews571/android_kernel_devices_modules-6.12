#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Check SoC sensors, virtual skin temperature and display cooling against real exports.
set -euo pipefail
kernel=$(realpath "$1")
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
th=$PWD/drivers/thermal/mediatek
m=$PWD/drivers/misc/mediatek
mods=(thermal_interface soc_temp_lvts vtskin_temp backlight_cooling)
for mod in "${mods[@]}"; do cp "$th/$mod.c" "$out/"; done
# Follow the LVTS BUILD.bazel target. The legacy Makefile's GPU_POWERCHK
# needs a separate MFG0 resource on MT6991/MT6993 that MT6878 does not use.
# Refuse this build if the MT6878 data ever gains such a controller.
python3 - "$out/soc_temp_lvts.c" <<'PY'
import pathlib
import re
import sys

src = pathlib.Path(sys.argv[1]).read_text()
match = re.search(r'static struct lvts_data mt6878_lvts_data\s*=\s*\{(.*?)\n\};', src, re.S)
if not match or "gpu_power_ctrl_id" in match.group(1):
    raise SystemExit("Review MT6878 LVTS GPU controller before building")
if not re.search(r'"mediatek,mt6878-lvts",\s*\.data\s*=\s*\(void \*\)&mt6878_lvts_data', src):
    raise SystemExit("Unexpected MT6878 LVTS binding")
print("MT6878 LVTS uses no separate GPU power controller")
PY
cat > "$out/Kbuild" <<EOF
LINUXINCLUDE := -I$PWD/include -I$PWD/include/uapi \$(LINUXINCLUDE)
ccflags-y += -I$th -I$kernel/drivers/thermal -I$m/include -I$m/include/mt-plat -I$PWD/drivers/leds
ccflags-y += -I$PWD/drivers/gpu/mediatek/gpufreq/v2/include -I$PWD/drivers/gpu/mediatek/gpueb/include
ccflags-y += -DCONFIG_DEVICE_MODULES_MTK_THERMAL=1 -DCONFIG_MTK_GPUFREQ_V2=1 -DCONFIG_DRM_MEDIATEK_V2=1
obj-m := ${mods[*]/%/.o}
EOF
for key in MTK_CMDQ_MBOX_EXT MTK_THERMAL_INTERFACE MTK_SOC_THERMAL_LVTS MTK_VTSKIN_THERMAL MTK_BACKLIGHT_THERMAL MTK_DRAMC MTK_DVFSRC_HELPER MTK_TINYSYS_GPUEB_SUPPORT LEDS_MTK DEVICE_MODULES_DRM_MEDIATEK; do
    grep -qx "CONFIG_$key=m" arch/arm64/configs/mgk_64_k612_defconfig
    echo "ccflags-y += -DCONFIG_${key}_MODULE=1" >> "$out/Kbuild"
done
providers=("$MALACHITE_EXPORTS"/{gpu,early,cmdq,ged,supply,dvfsrc,power,drm}.symvers)
make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$out" KBUILD_EXTRA_SYMBOLS="${providers[*]}" modules
for mod in "${mods[@]}"; do
    ko="$out/$mod.ko"
    llvm-readelf -h "$ko" | grep AArch64
    llvm-readelf -SW "$ko" | grep __versions
    test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
    echo "$mod.ko depends on $(modinfo -F depends "$ko")"
done
strings "$out/soc_temp_lvts.ko" | grep -Fx mediatek,mt6878-lvts
strings "$out/vtskin_temp.ko" | grep -Fx mediatek,mt6878-virtual-tskin
python3 tools/malachite/drm/audit.py collect "$out"
