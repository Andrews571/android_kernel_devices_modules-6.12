#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Isolated MT6375 build only. No target configuration or charging limits are changed.
set -euo pipefail
kernel=$(realpath "$1")
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
m=$PWD/drivers/misc/mediatek
tc=$m/typec/tcpc
b=$PWD/drivers/power/supply
th=$PWD/drivers/thermal/mediatek
cfg=arch/arm64/configs/mgk_64_k612_defconfig
tc_units=(rt-regmap tcpci tcpci_alert tcpci_core tcpci_timer tcpci_typec tcpm pd_core pd_dpm_alt_mode_dp pd_dpm_core pd_dpm_pdo_select pd_dpm_reaction pd_policy_engine pd_policy_engine_com pd_policy_engine_dbg pd_policy_engine_dfp pd_policy_engine_dr pd_policy_engine_drs pd_policy_engine_prs pd_policy_engine_snk pd_policy_engine_src pd_policy_engine_ufp pd_policy_engine_vcs pd_process_evt pd_process_evt_com pd_process_evt_dbg pd_process_evt_drs pd_process_evt_prs pd_process_evt_snk pd_process_evt_src pd_process_evt_tcp pd_process_evt_vcs pd_process_evt_vdm tcpci_event pd_dpm_mmi_adapter)
gauge=(mtk_battery mtk_battery_algo mtk_battery_coulomb_service mtk_battery_daemon mtk_battery_interface mt6375-gauge)
framework=(mtk_adapter_switch mtk_basic_charger mtk_charger mtk_charger_intf mtk_pulse_charger)
for unit in "${tc_units[@]}" pd_dbg_info tcpc_mt6375 tcpci_late_sync rt_pd_manager; do
    cp "$tc/$unit.c" "$out/"
done
# Mirror the single-port MT6878 policy-engine state for the Xiaomi MT6375
# BC1.2 worker. Never infer a PD contract from USB data capability.
python3 - "$out/pd_policy_engine.c" <<'PY'
from pathlib import Path
import sys
path = Path(sys.argv[1])
s = path.read_text()
entry = 'static inline void pd_pe_state_change('
transition = 'if (new_state < PE_IDLE1 && new_state != PE_ERROR_RECOVERY)'
if s.count(entry) != 1 or s.count(transition) != 1:
    raise ValueError("PD state transition changed")
s = s.replace(entry, '''static int xm_pd_ready;
int get_pd_usb_connected(void);
int get_pd_usb_connected(void)
{
	return READ_ONCE(xm_pd_ready);
}
EXPORT_SYMBOL_GPL(get_pd_usb_connected);

'''+entry)
s = s.replace(transition, '''if (new_state >= PE_IDLE1)
		WRITE_ONCE(xm_pd_ready, 0);
	else if (new_state == PE_SNK_READY)
		WRITE_ONCE(xm_pd_ready, 1);
#if CONFIG_USB_PD_PE_SOURCE
	else if (new_state == PE_SRC_READY)
		WRITE_ONCE(xm_pd_ready, 2);
#endif

	'''+transition)
path.write_text(s)
PY
for unit in "${gauge[@]}" "${framework[@]}" adapter_class charger_class mtk_charger_algorithm_class mtk_chg_type_det mtk_pd_adapter mtk_pd mtk_pd_hal mt6375-charger mtk-battery-manager; do
    cp "$b/$unit.c" "$out/"
done
cp "$m"/monitor_hang/{hang_detect,hang_unwind}.c "$b/moto_chg_tcmd.c" "$out/"
cp "$m/power_throttling/pmic_lbat_service.c" "$th"/{board_temp,pmic_temp,charger_cooling}.c "$out/"
cp "$m/extcon/extcon-mtk-usb.c" drivers/phy/mediatek/phy-mtk-xsphy.c "$out/"
cp drivers/usb/mtu3/mtu3_{core,dr,gadget_ep0,gadget,plat,host,qmu,trace,debugfs}.c "$out/"
# Mirror usb_xhci/BUILD.bazel without pulling in USB audio offload.
xhci=$m/usb/usb_xhci
xhci_units=(xhci xhci-mem xhci-ext-caps xhci-ring xhci-hub xhci-dbg xhci-trace xhci-mtk xhci-mtk-sch quirks xhci-sideband)
for unit in "${xhci_units[@]}" xhci-debugfs; do
    cp "$xhci/$unit.c" "$out/"
done
# First-stage buses, RTC, boot diagnostics and vendor charging algorithms.
cp drivers/i2c/busses/i2c-mt65xx.c drivers/spi/spi-mt65xx.c drivers/pwm/pwm-mtk-disp.c "$out/"
cp drivers/watchdog/mtk_wdt.c drivers/char/hw_random/sec-rng.c drivers/nvmem/mtk-devinfo.c "$out/"
cp drivers/mfd/mt6685-{core,audclk}.c drivers/rtc/rtc-mt6685.c "$out/"
cp "$m"/{mtprof/bootprof_main,log_store/log_store,usb/usb_meta/usb_meta}.c "$out/"
cp "$b"/mtk_pe{,2,4,4_5}{,_hal}.c "$out/"
mods=(i2c-mt65xx spi-mt65xx pwm-mtk-disp mtk_wdt sec-rng nvmem_mtk-devinfo mt6685-core mt6685-audclk rtc-mt6685 bootprof log_store usb_meta mtk_pep mtk_pep20 mtk_pep40 mtk_pep45 xhci-mtk-hcd-v2 phy-mtk-xsphy extcon-mtk-usb mtu3 monitor_hang moto_chg_tcmd adapter_class charger_class mtk_charger_algorithm_class mtk_charger_framework mtk_chg_type_det mtk_pd_adapter mtk_pd_charging mt6375-charger mt6375-battery mtk_battery_manager pmic_lbat_service pd_dbg_info tcpc_class tcpc_mt6375 tcpci_late_sync rt_pd_manager board_temp pmic_temp charger_cooling)
cat > "$out/Kbuild" <<EOF
LINUXINCLUDE := -I$PWD/include -I$PWD/include/uapi \$(LINUXINCLUDE)
ccflags-y += -I$m/include -I$m/include/mt-plat -I$m/power_throttling -I$m/usb/usb20
ccflags-y += -I$tc -I$tc/inc -I$b -I$b/ufcs -I$PWD/drivers/mfd -I$th -I$kernel/drivers/thermal
ccflags-y += -DCONFIG_RT_REGMAP=1 -DCONFIG_DEVICE_MODULES_MTK_THERMAL=1
obj-m := ${mods[*]/%/.o}
ccflags-y += -I$m/monitor_hang -I$m/aee -I$m/aee/aed -I$m/aee/mrdump -I$kernel/kernel
ccflags-y += -DCONFIG_MTK_HANG_DETECT_DB=1
monitor_hang-y := hang_detect.o hang_unwind.o
ccflags-y += -I$m/extcon -I$PWD/drivers/phy/mediatek -I$PWD/drivers/usb/mtu3
ccflags-y += -I$kernel/drivers/usb/gadget/function -I$kernel/drivers/usb/typec
ccflags-y += -DCONFIG_DEVICE_MODULES_USB_MTU3_DUAL_ROLE=1
xhci-mtk-hcd-v2-y := ${xhci_units[*]/%/.o}
xhci-mtk-hcd-v2-\$(CONFIG_DEBUG_FS) += xhci-debugfs.o
nvmem_mtk-devinfo-y := mtk-devinfo.o
bootprof-y := bootprof_main.o
CFLAGS_i2c-mt65xx.o += -I$kernel/drivers/i2c/busses
CFLAGS_log_store.o += -I$m/log_store -DCONFIG_MTK_DRAM_LOG_STORE_SIZE=0x100
mtk_pep-y := mtk_pe.o mtk_pe_hal.o
mtk_pep20-y := mtk_pe2.o mtk_pe2_hal.o
mtk_pep40-y := mtk_pe4.o mtk_pe4_hal.o
mtk_pep45-y := mtk_pe4_5.o mtk_pe4_5_hal.o
mtu3-y := mtu3_core.o mtu3_dr.o mtu3_gadget_ep0.o mtu3_gadget.o mtu3_plat.o mtu3_host.o mtu3_qmu.o
mtu3-\$(CONFIG_TRACING) += mtu3_trace.o
mtu3-\$(CONFIG_DEBUG_FS) += mtu3_debugfs.o
tcpc_class-y := ${tc_units[*]/%/.o}
mt6375-battery-y := ${gauge[*]/%/.o}
mtk_charger_framework-y := ${framework[*]/%/.o}
mtk_pd_charging-y := mtk_pd.o mtk_pd_hal.o
mtk_battery_manager-y := mtk-battery-manager.o mtk_battery_interface.o
EOF
for unit in "${xhci_units[@]}" xhci-debugfs; do
    echo "CFLAGS_$unit.o += -I$xhci -I$m/usb/usb_offload -I$kernel/sound/usb" >> "$out/Kbuild"
done
grep -qx 'CONFIG_MTK_DRAM_LOG_STORE_SIZE=0x100' "$cfg"
for key in DEVICE_MODULES_I2C_MT65XX DEVICE_MODULES_SPI_MT65XX DEVICE_MODULES_PWM_MTK_DISP \
    DEVICE_MODULES_MEDIATEK_WATCHDOG HW_RANDOM_SECURE MTK_DEVINFO MFD_MT6685 MT6685_AUDCLK \
    RTC_DRV_MT6685 MTPROF MTK_DRAM_LOG_STORE MTK_USB_META MTK_PUMP_EXPRESS_PLUS_SUPPORT \
    MTK_PUMP_EXPRESS_PLUS_20_SUPPORT MTK_PUMP_EXPRESS_40_SUPPORT MTK_PUMP_EXPRESS_45_SUPPORT \
    DEVICE_MODULES_USB_XHCI_MTK EXTCON_MTK_USB DEVICE_MODULES_PHY_MTK_XSPHY DEVICE_MODULES_USB_MTU3 MTK_HANG_DETECT MTK_AEE_IPANIC MTK_CHARGER MTK_CHARGER_TYPE_DETECT GAUGE_MT6375 CHARGER_MT6375 TCPC_MT6375 TCPC_CLASS USB_POWER_DELIVERY MTK_TYPEC_WATER_DETECT MTK_AEE_FEATURE MTK_BOARD_THERMAL MTK_PMIC_THERMAL MTK_CHARGER_THERMAL; do
    grep -qx "CONFIG_$key=m" "$cfg"
    echo "ccflags-y += -DCONFIG_${key}_MODULE=1" >> "$out/Kbuild"
done
providers=("$MALACHITE_EXPORTS"/{gpu,early,cmdq,ged,supply,dvfsrc}.symvers)
make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$out" KBUILD_EXTRA_SYMBOLS="${providers[*]}" modules
for name in "${mods[@]}"; do
    ko="$out/$name.ko"
    llvm-readelf -h "$ko" | grep AArch64
    llvm-readelf -SW "$ko" | grep __versions
    test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
    echo "$name.ko depends on $(modinfo -F depends "$ko")"
done
# A successful modpost must not hide missing board match tables.
modinfo -F alias "$out/xhci-mtk-hcd-v2.ko" | grep -E 'Cmediatek,mtk-xhci(C?\*)?$'
for binding in phy-mtk-xsphy:xsphy extcon-mtk-usb:extcon-usb mtu3:mtu3 mt6375-charger:mt6375-chg mt6375-battery:mt6375-gauge tcpc_mt6375:mt6375-tcpc pmic_lbat_service:mt6375-lbat-service charger_cooling:mt6375-charger-cooler pmic_temp:mt6363-pmic-temp pmic_temp:mt6369-pmic-temp board_temp:mt6685-tia-ntc; do
    strings "$out/${binding%:*}.ko" | grep -F "mediatek,${binding#*:}"
done
awk '$3 ~ /\/charger_class$/ {print}' "$out/Module.symvers" > "$MALACHITE_EXPORTS/charger-class.symvers"
test -s "$MALACHITE_EXPORTS/charger-class.symvers"
awk '$3 ~ /\/(tcpc_class|pmic_lbat_service)$/ {print}' "$out/Module.symvers" > "$MALACHITE_EXPORTS/xm-tcpc.symvers"
python3 tools/malachite/drm/audit.py collect "$out"
awk '$3 ~ /\/(xhci-mtk-hcd-v2|mtu3)$/ {print}' "$out/Module.symvers" > "$MALACHITE_EXPORTS/usb-host.symvers"
test -s "$MALACHITE_EXPORTS/usb-host.symvers"
awk '$3 ~ /\/spi-mt65xx$/ {print}' "$out/Module.symvers" > "$MALACHITE_EXPORTS/spi.symvers"
for sym in mt_spi_disable_master_clk mt_spi_enable_master_clk; do
    grep -w "$sym" "$MALACHITE_EXPORTS/spi.symvers"
done
cp "$out/Module.symvers" "$MALACHITE_EXPORTS/charging.symvers"
