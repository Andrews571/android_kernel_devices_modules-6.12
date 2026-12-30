#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Invoked on a disposable, pinned checkout by display/link.sh.
set -euo pipefail
kernel=$1
ref=$2
providers=$3
test "$(git -C "$ref" rev-parse HEAD)" = 034b70b1cbe1bb56f134bcb9d462daaec89aec7b
patch -d "$ref" -p1 --batch --fuzz=0 < tools/malachite/touch/ack-6.12.patch
out=$ref/drivers/input/touchscreen
bash tools/malachite/touch/test-probe.sh "$out"
notifier=mi_disp_notifier
symbols="$providers/Module.symvers"
extra=mi_disp_notifier.o
if [[ -n ${4:-} ]]; then
    notifier=mediatek-drm
    symbols+=" $4"
    extra=
else
cp "$ref/drivers/gpu/drm/mediatek/mediatek_v2/mi_disp/mi_disp_notifier.c" "$out/"
# Standalone provider for the link check only. Full DRM owns this notifier.
printf '\n#include <linux/module.h>\nMODULE_LICENSE("GPL v2");\n' >> "$out/mi_disp_notifier.c"
fi
cat > "$out/Kbuild" <<EOF
LINUXINCLUDE := -I$PWD/include -I$PWD/include/uapi -I$ref/include -I$ref/include/uapi \$(LINUXINCLUDE)
ccflags-y += -DCONFIG_MI_DISP=1 -DCONFIG_MI_DISP_NOTIFIER=1 -I$out -I$out/xiaomi_touch
obj-m := xiaomi_touch_common.o $extra gt9916r.o
xiaomi_touch_common-y := xiaomi_touch/xiaomi_touch_core.o xiaomi_touch/xiaomi_touch_knock_data.o
gt9916r-y := GT9916R/goodix_brl_spi.o GT9916R/goodix_ts_core.o GT9916R/goodix_brl_hw.o GT9916R/goodix_cfg_bin.o GT9916R/goodix_ts_utils.o GT9916R/goodix_brl_fwupdate.o GT9916R/goodix_ts_gesture.o GT9916R/goodix_ts_inspect.o GT9916R/goodix_ts_tools.o
EOF
make -C "$kernel" M="$out" ARCH=arm64 LLVM=1 -j3 -k KBUILD_EXTRA_SYMBOLS="$symbols" modules
for name in xiaomi_touch_common ${extra%.o} gt9916r; do
    ko=$out/$name.ko
    llvm-readelf -h "$ko" | grep AArch64
    llvm-readelf -SW "$ko" | grep __versions
    test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
    modinfo "$ko" | grep -E '^(name|vermagic|depends):'
done
modinfo -F depends "$out/gt9916r.ko" | tr ',' '\n' > "$out/deps"
for provider in xiaomi_touch_common tp_get_lcd_name "$notifier"; do
    grep -Fx "$provider" "$out/deps"
done

if [[ -n ${MALACHITE_EXPORTS:-} ]]; then
    python3 tools/malachite/drm/audit.py collect "$out"
fi

if [[ -n ${4:-} && -n ${MALACHITE_EXPORTS:-} ]]; then
    ft=$out/ft3683g
    python3 tools/malachite/touch/focal.py "$ft"
    cat > "$ft/Kbuild" <<EOF
LINUXINCLUDE := -I$PWD/include -I$PWD/include/uapi -I$ref/include -I$ref/include/uapi \$(LINUXINCLUDE)
ccflags-y += -DCONFIG_MI_DISP=1 -DCONFIG_MI_DISP_NOTIFIER=1 -I$out -I$out/xiaomi_touch -I$ft
include $ft/Makefile
EOF
    make -C "$kernel" M="$ft" ARCH=arm64 LLVM=1 -j3 -k KBUILD_EXTRA_SYMBOLS="$symbols $out/Module.symvers" modules
    modinfo -F depends "$ft/ft3683g.ko" | tr ',' '\n' > "$ft/deps"
    for provider in xiaomi_touch_common tp_get_lcd_name mediatek-drm; do
        grep -Fx "$provider" "$ft/deps"
    done
    modinfo -F alias "$ft/ft3683g.ko" | grep -F 'Cfocaltech_ts'
    mkdir -p "$MALACHITE_EXPORTS/xiaomi"
    MALACHITE_EXPORTS="$MALACHITE_EXPORTS/xiaomi" python3 tools/malachite/drm/audit.py collect "$ft"
fi
