#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
set -euo pipefail
kernel=$(realpath "$1")
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
top="$out/vendor/mediatek/kernel_modules"
mkdir -p "$top"
git init -q "$top"
rev=ce0e09550e0952ede49a10b602aa0198f52d625f
git -C "$top" fetch -q --no-tags --depth=1 https://github.com/mt6878-devs/android_vendor_mediatek_kernel_modules.git "$rev"
git -C "$top" checkout -q "$rev" -- connectivity/{conninfra,connfem,wlan/adaptor,bt/mt66xx,fmradio,gps}
cp -r "$kernel"/net/{wireless,mac80211} "$out/"
conn=vendor/mediatek/kernel_modules/connectivity
cp include/linux/soc/mediatek/mtk_sip_svc.h "$out/malachite_sip.h"
cp tools/malachite/board-compat/*.c "$out/"
cp "$kernel/drivers/dma-buf/sync_debug.h" "$out/"
# Use the pinned ACK's timeline and fence lifetime rules. The Xiaomi device
# has no debugfs registry, deadline ioctl or tracepoint of its own.
sed -e '/^#define CREATE_TRACE_POINTS/d' -e '/^#include "sync_trace.h"/d' \
    -e '/sync_timeline_debug_.*(obj);/d' -e '/trace_sync_timeline(obj);/d' \
    -e '/^static int sw_sync_ioctl_get_deadline(/,/^}/d' \
    -e '/case SW_SYNC_GET_DEADLINE:/,+1d' \
    -e 's/return "sw_sync";/return "mi_sw_sync";/' \
    -e '/const struct file_operations sw_sync_debugfs_fops = {/a\    .owner = THIS_MODULE,' \
    "$kernel/drivers/dma-buf/sw_sync.c" > "$out/timeline.inc"
cat > "$out/Kbuild" <<EOF
subdir-ccflags-y += -I$out -I$PWD/include -I$PWD/include/uapi -I$PWD/drivers/misc/mediatek/include -I$PWD/drivers/misc/mediatek/include/mt-plat
subdir-ccflags-y += -DCONFIG_CFG80211_MODULE=1 -DCONFIG_MAC80211_MODULE=1 -DCONFIG_MAC80211_RC_MINSTREL=1 -DCONFIG_MAC80211_RC_DEFAULT='"minstrel_ht"'
subdir-ccflags-y += -DCONFIG_CFG80211_DEFAULT_PS=1 -DCONFIG_CFG80211_REQUIRE_SIGNED_REGDB=1 -DCONFIG_CFG80211_USE_KERNEL_REGDB_KEYS=1
obj-m := xiaomi_wifi_gpio.o cpumaxfreq.o mi_sw_sync.o wireless/ mac80211/ $conn/conninfra/ $conn/wlan/adaptor/ $conn/bt/mt66xx/6878/ $conn/fmradio/Build/connac2x/ $conn/gps/data_link/plat/v051/
EOF
python3 tools/malachite/radio-port.py "$top/connectivity"
make -s -C "$kernel" ARCH=arm64 LLVM=1 -j4 -k M="$out" DEVICE_MODULES_PATH="$PWD" TOP="$out" TARGET_BUILD_VARIANT=user \
    CONFIG_CFG80211=m CONFIG_MAC80211=m CONFIG_MAC80211_RC_MINSTREL=y CONFIG_CFG80211_USE_KERNEL_REGDB_KEYS=y CONFIG_CFG80211_REQUIRE_SIGNED_REGDB=y \
    CONFIG_MTK_COMBO_CHIP_CONSYS_6878=y CONFIG_MTK_GPS_SUPPORT=y CONFIG_MTK_PLATFORM=mt6878 CONFIG_MTK_FM_CHIP=MT6635_FM CONNAC_VER=2_0 modules
cat "$out/modules.order"
