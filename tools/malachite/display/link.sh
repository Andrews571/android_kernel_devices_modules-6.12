#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
set -euo pipefail
kernel=$(realpath "$1")
test -s "$kernel/Module.symvers"
src=tools/malachite/display
bash "$src/test-name.sh"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
rev=034b70b1cbe1bb56f134bcb9d462daaec89aec7b
ref=$tmp/ref
git init -q "$ref"
git -C "$ref" remote add origin https://github.com/mt6878-devs/android_kernel_device_modules.git
git -C "$ref" sparse-checkout set drivers/gpu/drm drivers/input/touchscreen include
git -C "$ref" fetch -q --depth 1 origin "$rev"
git -C "$ref" checkout -q --detach FETCH_HEAD
test "$(git -C "$ref" rev-parse HEAD)" = "$rev"
out=$tmp/modules
mkdir -p "$out/include/uapi/drm"
cp "$ref"/drivers/gpu/drm/mediatek/mediatek_v2/mtk_panel_ext.{c,h} "$out/"
cp "$ref"/include/uapi/drm/mi_disp.h "$out/include/uapi/drm/"
cp "$ref"/drivers/input/touchscreen/tp_get_lcm_name/tp_get_lcd_name.h "$out/"
cp "$src/tp_get_lcd_name.c" "$out/"
cat > "$out/Kbuild" <<EOF
LINUXINCLUDE := -I$out/include -I$PWD/include -I$PWD/include/uapi \$(LINUXINCLUDE)
ccflags-y += -DCONFIG_MI_DISP=1 -DCONFIG_MTK_CMDQ_MBOX_EXT_MODULE=1
obj-m := mtk_panel_ext.o tp_get_lcd_name.o
EOF
make -C "$kernel" ARCH=arm64 LLVM=1 M="$out" -j2 modules
for name in mtk_panel_ext tp_get_lcd_name; do
    ko=$out/$name.ko
    llvm-readelf -h "$ko" | grep AArch64
    llvm-readelf -SW "$ko" | grep __versions
    test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
    modinfo "$ko" | grep -E '^(name|vermagic|depends):'
done
for symbol in get_panel_name goodix_focal_panel_name mtk_panel_ext_create find_panel_ctx find_panel_ext mtk_panel_remove mtk_panel_detach; do
    awk -v s="$symbol" '$2 == s { print $2, $3; found=1 } END { exit !found }' "$out/Module.symvers"
done


if [[ -n ${MALACHITE_EXPORTS:-} ]]; then
    cp "$out/Module.symvers" "$MALACHITE_EXPORTS/panel.symvers"
    bash tools/malachite/drm/build.sh "$ref" "$kernel" "$MALACHITE_EXPORTS"
    bash tools/malachite/touch/link.sh "$kernel" "$ref" "$out" "$MALACHITE_EXPORTS/drm.symvers"
else
    bash tools/malachite/touch/link.sh "$kernel" "$ref" "$out"
fi

if [[ -n ${MALACHITE_EXPORTS:-} ]]; then
    python3 tools/malachite/drm/audit.py collect "$out"
fi
