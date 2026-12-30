#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
kernel=$(realpath "$1")
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
top="$out/vendor/mediatek/kernel_modules"
mkdir -p "$top"
git init -q "$top"
git -C "$top" fetch -q --no-tags --depth=1 https://github.com/mt6878-devs/android_vendor_mediatek_kernel_modules.git ce0e09550e0952ede49a10b602aa0198f52d625f
git -C "$top" checkout -q FETCH_HEAD -- connectivity/{conninfra,connfem,wlan/adaptor}
git -C "$top" fetch -q --no-tags --depth=1 https://github.com/drtechn27/android_vendor_mediatek_kernel_modules-6.12.git b0f5d61fd12ac927c0f2c5d0375c18b31f921d73
git -C "$top" checkout -q FETCH_HEAD -- connectivity/wlan/core/gen4m
conn=vendor/mediatek/kernel_modules/connectivity
drv=$conn/wlan/core/gen4m
cp include/linux/soc/mediatek/mtk_sip_svc.h "$out/malachite_sip.h"
python3 tools/malachite/radio-port.py "$top/connectivity"
grep -F 'CONNAC2X2_SOC7_0' "$out/$drv/Kbuild.6878"
# The older WMT adaptor calls the whole-chip reset gate L0. Both
# interfaces use a single uint8_t, separate from the driver reset gate.
grep -Fq 'void update_driver_l0_reset_status(uint8_t' "$out/$conn/wlan/adaptor/wmt_cdev_wifi.c"
grep -Fq 'void update_whole_chip_rst_status(uint8_t' "$out/$drv/os/linux/include/gl_rst.h"
grep -qx CONFIG_MTK_CONNSYS_DEDICATED_LOG_PATH=y arch/arm64/configs/mgk_64_k612_defconfig
cat > "$out/Kbuild" <<EOF
subdir-ccflags-y += -I$out -I$PWD/include -I$PWD/include/uapi -I$PWD/drivers/misc/mediatek/include -I$PWD/drivers/misc/mediatek/include/mt-plat
subdir-ccflags-y += -DCONFIG_CFG80211_MODULE=1 -DCONFIG_MAC80211_MODULE=1 -DCONFIG_MAC80211_RC_MINSTREL=1 -DCONFIG_MAC80211_RC_DEFAULT='"minstrel_ht"'
subdir-ccflags-y += -DCONFIG_CFG80211_DEFAULT_PS=1 -DCONFIG_CFG80211_REQUIRE_SIGNED_REGDB=1 -DCONFIG_CFG80211_USE_KERNEL_REGDB_KEYS=1
subdir-ccflags-y += -DCONFIG_MTK_ECCCI_DRIVER_MODULE=1 -DCONFIG_MTK_AEE_FEATURE_MODULE=1 -DCONFIG_MTK_MDDP_SUPPORT_MODULE=1
subdir-ccflags-y += -DCONFIG_DEVICE_MODULES_DRM_MEDIATEK_MODULE=1 -DCONFIG_PMIC_DUAL_LBAT_SERVICE_MODULE=1
subdir-ccflags-y += -Dupdate_whole_chip_rst_status=update_driver_l0_reset_status
obj-m := $drv/
EOF
providers=()
target="$drv/wlan_drv_gen4m_6878.o"
if [[ $# == 2 ]]; then
    providers=("$MALACHITE_EXPORTS"/{gpu,early,cmdq,ged,supply,dvfsrc,power,panel,drm,thermal,modem,peripherals,ffa,mobicore,iommu,mmqos,charging,vendor,media,isp,clients,radio,xm-auth,cpufreq,blocktag}.symvers)
    target=modules
fi
make -s -C "$kernel" KBUILD_EXTRA_SYMBOLS="${providers[*]}" ARCH=arm64 LLVM=1 -j4 -k M="$out" DEVICE_MODULES_PATH="$PWD" TOP="$out" TARGET_BUILD_VARIANT=user \
    CONFIG_ARCH_MEDIATEK=y CONFIG_MTK_CONNSYS_DEDICATED_LOG_PATH=y CONFIG_PMIC_LBAT_SERVICE=m CONFIG_MTK_ECCCI_DRIVER=m CONFIG_CFG80211=m CONFIG_MAC80211=m CONFIG_MTK_MDDP_SUPPORT=m CONFIG_MTK_COMBO_WIFI=m \
    CONFIG_MTK_COMBO_CHIP_CONSYS_6878=y CONFIG_MTK_PLATFORM=mt6878 "$target"
llvm-nm -u "$out/$drv/wlan_drv_gen4m_6878.o" | awk '{print $NF}' | sort > "$out/imports"
awk '{print $2}' "$kernel/Module.symvers" | sort > "$out/ack"
comm -23 "$out/imports" "$out/ack"
grep -qx update_driver_l0_reset_status "$out/imports"
if grep -Eq '^(fw_log_wifi_inf_(de)?init|wifi_fwlog_event_func_register|update_whole_chip_rst_status)
ko="$out/$drv/wlan_drv_gen4m_6878.ko"
llvm-readelf -h "$ko" | grep AArch64
test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
echo "wlan_drv_gen4m_6878.ko depends on $(modinfo -F depends "$ko")"
cp "$ko" "$out/"
python3 tools/malachite/drm/audit.py collect "$out"
 "$out/imports"; then
    exit 1
fi
if [[ $# == 1 ]]; then exit 0; fi
ko="$out/$drv/wlan_drv_gen4m_6878.ko"
llvm-readelf -h "$ko" | grep AArch64
test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
echo "wlan_drv_gen4m_6878.ko depends on $(modinfo -F depends "$ko")"
cp "$ko" "$out/"
python3 tools/malachite/drm/audit.py collect "$out"
