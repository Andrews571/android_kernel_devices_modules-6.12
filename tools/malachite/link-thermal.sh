#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Check SoC sensors, virtual skin temperature and display cooling against real exports.
set -euo pipefail
kernel=$(realpath "$1")
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
th=$PWD/drivers/thermal/mediatek
m=$PWD/drivers/misc/mediatek
mods=(thermal_interface soc_temp_lvts vtskin_temp backlight_cooling wifi_cooling)
for mod in "${mods[@]}"; do cp "$th/$mod.c" "$out/"; done
conn=$m/connectivity
cp "$conn"/common/{connectivity_build_in_adapter,wmt_build_in_adapter}.c "$out/"
cp "$conn"/power_throttling/{adapter,core}.c "$out/"
mods+=(connadp)
grep -qx CONFIG_MTK_LOW_BATTERY_POWER_THROTTLING=m arch/arm64/configs/mgk_64_k612_defconfig
# Consumers of the completed DRM and AEE providers. Only the staging
# directory is modified. No system services or drivers are started here.
cp drivers/thermal/thermal-generic-adc.c "$out/"
cp drivers/nvmem/mt635x-efuse.c "$out/nvmem-mt635x-efuse.c"
cp drivers/soc/mediatek/{mtk-pm-domain-disable-unused,mtk-dvfsrc-start}.c "$out/"
cp "$m"/power_throttling/{mtk_low_battery_throttling,mtk_bp_thl}.c "$out/"
# Share one callback table across Xiaomi fuel gauge and native 6.12 users.
# A cold-charge request cannot override a stricter voltage-derived limit.
cat >> "$out/mtk_low_battery_throttling.c" <<'C'

int xm_cold_throttle(unsigned int level);
int xm_cold_throttle(unsigned int level)
{
	unsigned int voltage, system;
	int ret = 0;

	if (level != 1 && level != 3)
		return -EINVAL;
	mutex_lock(&exe_thr_lock);
	if (!lbat_data || lbat_data->lbat_thl_stop || lbat_data->ppb_mode ||
	    lbat_data->hpt_mode) {
		ret = -EAGAIN;
		goto out;
	}
	if (level == 1 && lbat_data->cur_thl_lv <= 1)
		goto out;
	voltage = convert_to_thl_lv(LBAT_INTR_1, lbat_data->temp_cur_stage,
				    lbat_data->l_lbat_lv);
	system = convert_to_thl_lv(LVSYS_INTR, lbat_data->temp_cur_stage,
				   lbat_data->lvsys_lv);
	level = MAX(level, MAX(voltage, system));
	if (level >= LOW_BATTERY_LEVEL_NUM) {
		ret = -ERANGE;
		goto out;
	}
	exec_throttle(level, voltage >= system ? LBAT_INTR_1 : LVSYS_INTR, 0, level);
out:
	mutex_unlock(&exe_thr_lock);
	return ret;
}
EXPORT_SYMBOL_GPL(xm_cold_throttle);
C
mods+=(thermal-generic-adc nvmem-mt635x-efuse mtk-pm-domain-disable-unused mtk-dvfsrc-start mtk_low_battery_throttling mtk_bp_thl)
cp drivers/leds/{leds-mtk-disp,leds-mtk-pwm,regulator-vibrator}.c "$out/"
cp drivers/clocksource/timer-mediatek.c "$m/vmm_spm/mtk-vmm-spm.c" "$out/"
cp "$m"/{pidmap/pidmap,mtprintk/mtk_printk_ctrl}.c "$out/"
cp "$m"/sda/{cache-parity,bus-parity,dbg_error_flag,dbgtop-drm,last_bus}.c "$out/"
cp "$m"/power_throttling/{pmic_lvsys_notify,mtk_battery_oc_throttling}.c "$out/"
mods+=(leds-mtk-disp leds-mtk-pwm regulator-vibrator timer-mediatek mtk-vmm-spm pidmap mtk_printk_ctrl cache-parity bus-parity dbg_error_flag dbgtop-drm last_bus pmic_lvsys_notify mtk_battery_oc_throttling)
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
connadp-y := connectivity_build_in_adapter.o wmt_build_in_adapter.o adapter.o core.o
conn_flags := -I$kernel -I$kernel/drivers/mmc/core -I$m/base/power/include -I$m/clkbuf/src -I$m/eccci
conn_flags += -I$PWD/drivers/clk/mediatek -I$PWD/drivers/pinctrl/mediatek -I$conn/common -I$conn/power_throttling
conn_flags += -DCONFIG_MTK_LOW_BATTERY_POWER_THROTTLING_MODULE=1
CFLAGS_connectivity_build_in_adapter.o += \$(conn_flags)
CFLAGS_wmt_build_in_adapter.o += \$(conn_flags)
CFLAGS_adapter.o += \$(conn_flags)
CFLAGS_core.o += \$(conn_flags)
CFLAGS_wifi_cooling.o += -I$conn/power_throttling
ccflags-y += -I$th -I$kernel/drivers/thermal -I$m/include -I$m/include/mt-plat -I$PWD/drivers/leds
ccflags-y += -I$PWD/drivers/gpu/mediatek/gpufreq/v2/include -I$PWD/drivers/gpu/mediatek/gpueb/include
ccflags-y += -DCONFIG_DEVICE_MODULES_MTK_THERMAL=1 -DCONFIG_MTK_GPUFREQ_V2=1 -DCONFIG_DRM_MEDIATEK_V2=1
ccflags-y += -I$m/sda -I$m/sda/include -I$m/aee/aed -I$m/aee/mrdump -I$m/power_throttling
ccflags-y += -I$kernel/kernel -I$kernel/drivers/clocksource -I$PWD/drivers/clocksource
ccflags-y += -I$PWD/drivers/gpu/drm/mediatek/mediatek_v2 -I$m/mtprintk -I$m/pidmap
ccflags-y += -DCONFIG_MTK_SDA=1 -DCONFIG_MTK_PRINTK_UART_CONSOLE=1
# Additional reference selection in this scratch Kbuild only.
ccflags-y += -DCONFIG_PMIC_LVSYS_NOTIFY_MODULE=1
CFLAGS_mtk_low_battery_throttling.o += -DCONFIG_MTK_LOW_BATTERY_POWER_THROTTLING_MODULE=1
CFLAGS_mtk_bp_thl.o += -DCONFIG_MTK_BATTERY_PERCENT_THROTTLING_MODULE=1
CFLAGS_mtk-dvfsrc-start.o += -DCONFIG_MTK_DVFSRC_MODULE=1
obj-m := ${mods[*]/%/.o}
EOF
for key in MTK_SDA MTK_PRINTK_UART_CONSOLE; do
    grep -qx "CONFIG_$key=y" arch/arm64/configs/mgk_64_k612_defconfig
done
for key in LEDS_MTK_DISP LEDS_MTK_PWM LEDS_REGULATOR_VIBRATOR DEVICE_MODULES_MTK_TIMER \
    MTK_VMM_SPM MTK_PID_MAP MTK_PRINTK MTK_CACHE_PARITY_CHECK MTK_BUS_PARITY_CHECK \
    MTK_DBGTOP MTK_LAST_BUS MTK_BATTERY_OC_POWER_THROTTLING MTK_AEE_FEATURE MTK_AEE_AED MTK_AEE_IPANIC \
    MTK_CMDQ_MBOX_EXT MTK_THERMAL_INTERFACE MTK_SOC_THERMAL_LVTS MTK_VTSKIN_THERMAL MTK_BACKLIGHT_THERMAL MTK_DRAMC MTK_DVFSRC_HELPER MTK_TINYSYS_GPUEB_SUPPORT LEDS_MTK DEVICE_MODULES_DRM_MEDIATEK; do
    grep -qx "CONFIG_$key=m" arch/arm64/configs/mgk_64_k612_defconfig
    echo "ccflags-y += -DCONFIG_${key}_MODULE=1" >> "$out/Kbuild"
done
providers=("$MALACHITE_EXPORTS"/{gpu,early,cmdq,ged,supply,dvfsrc,power,panel,drm,xm-tcpc}.symvers)
make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$out" KBUILD_EXTRA_SYMBOLS="${providers[*]}" modules
for mod in "${mods[@]}"; do
    ko="$out/$mod.ko"
    llvm-readelf -h "$ko" | grep AArch64
    llvm-readelf -SW "$ko" | grep __versions
    test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
    echo "$mod.ko depends on $(modinfo -F depends "$ko")"
done
modprobe --show-modversions "$out/connadp.ko" | grep -w register_low_battery_notify
modprobe --show-modversions "$out/wifi_cooling.ko" | grep -w conn_pwr_set_thermal_level
for binding in wifi_cooling:mediatek,wifi-level-cooler thermal-generic-adc:generic-adc-thermal nvmem-mt635x-efuse:mediatek,mt6363-efuse \
    mtk_low_battery_throttling:mediatek,low_battery_throttling mtk_bp_thl:mediatek,mtk-bp-thl \
    mtk-pm-domain-disable-unused:mediatek,scpsys-disable-unused; do
    strings "$out/${binding%:*}.ko" | grep -Fx "${binding#*:}"
done
modprobe --show-modversions "$out/mtk-dvfsrc-start.ko" | grep -w mtk_dvfsrc_send_request
strings "$out/soc_temp_lvts.ko" | grep -Fx mediatek,mt6878-lvts
strings "$out/vtskin_temp.ko" | grep -Fx mediatek,mt6878-virtual-tskin
strings "$out/mtk-vmm-spm.ko" | grep -Fx mediatek,vmm_spm_mt6878
strings "$out/leds-mtk-disp.ko" | grep -Fx mediatek,disp-leds
strings "$out/leds-mtk-pwm.ko" | grep -Fx mediatek,pwm-leds
awk '$2 == "xm_cold_throttle" {print}' "$out/Module.symvers" > "$MALACHITE_EXPORTS/xm-cold.symvers"
test -s "$MALACHITE_EXPORTS/xm-cold.symvers"
awk '$3 ~ /\/(pmic_lvsys_notify)$/ {print}' "$out/Module.symvers" > "$MALACHITE_EXPORTS/xm-lvsys.symvers"
python3 tools/malachite/drm/audit.py collect "$out"
awk '$3 ~ /\/connadp$/ {print}' "$out/Module.symvers" > "$MALACHITE_EXPORTS/connadp.symvers"
test -s "$MALACHITE_EXPORTS/connadp.symvers"
cp "$out/Module.symvers" "$MALACHITE_EXPORTS/thermal.symvers"
