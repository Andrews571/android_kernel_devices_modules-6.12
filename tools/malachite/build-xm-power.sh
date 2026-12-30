#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Isolated build checks only. Never load or mix these two charger class ABIs.
set -euo pipefail
kernel=$(realpath "$1")
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
rev=034b70b1cbe1bb56f134bcb9d462daaec89aec7b
git init -q "$work"
git -C "$work" remote add origin https://github.com/mt6878-devs/android_kernel_device_modules.git
git -C "$work" fetch -q --depth=1 --filter=blob:none origin "$rev"
git -C "$work" checkout -q "$rev" -- drivers/power/supply \
    drivers/misc/mediatek/power_throttling include/linux/hardware_info.h drivers/gpu/drm/mediatek/mediatek_v2/mi_disp/mi_disp_notifier.h
git -C "$work" apply --whitespace=error "$PWD/tools/malachite/xiaomi-power.patch"
b="$work/drivers/power/supply"
if [[ ${2:-} == --strict ]]; then
    python3 tools/malachite/test-charge.py
    python3 tools/malachite/charge-diagnostics.py "$b"
fi
m="$PWD/drivers/misc/mediatek"
tc="$m/typec/tcpc"
ln -s "$m/typec" "$work/drivers/misc/mediatek/typec"
# Keep the charging thresholds in the donor and route requests through
# the native, locked 6.12 low battery provider. Do not register a second driver.
sed -i '/^#include "xm-lbat\/mtk_low_battery_throttling.h"/c extern int xm_cold_throttle(unsigned int level);
    /^static void handle_smart_chg_functype(/,/^}/ {
        /int temp = 0;/d
        /exec_throttle_level_get/d
        s/ < 100 && temp > 1/ < 100/
        s/exec_throttle(1);/if (xm_cold_throttle(1))\n\t\t\t\t\tbm_err("cold charge request deferred");/
        /smart_chg extreme_cold ,must use PT lv1/d
        s/exec_throttle(3);/if (xm_cold_throttle(3))\n\t\t\t\t\tbm_err("cold discharge request deferred");/
    }' "$b/mtk_battery.c"
test "$(grep -c 'if (xm_cold_throttle(' "$b/mtk_battery.c")" = 2
python3 tools/malachite/test-xm-power.py "$b/pd_single_cp_manager.c"
# Rebuild every direct generic charger-class consumer against the Xiaomi ABI.
for unit in mtk_pe mtk_pe2 mtk_pe4 mtk_pe4_5 mtk_pd mtk_chg_type_det mt6375-charger; do
    grep -Eq '^static int [a-zA-Z0-9_]+_remove\(struct platform_device' "$b/$unit.c"
    sed -i -E '/^static int [a-zA-Z0-9_]+_remove\(struct platform_device/,/^}/ { s/^static int/static void/; s/return 0;/return;/; }' "$b/$unit.c"
done
# USB type lists became bitmasks. Retain all four advertised source types.
sed -i '/^static enum power_supply_usb_type mt6375_chg_psy_usb_types\[\] = {/,/^};/d
s/\.usb_types = mt6375_chg_psy_usb_types,/.usb_types = BIT(POWER_SUPPLY_USB_TYPE_UNKNOWN) | BIT(POWER_SUPPLY_USB_TYPE_SDP) | BIT(POWER_SUPPLY_USB_TYPE_CDP) | BIT(POWER_SUPPLY_USB_TYPE_DCP),/
/\.num_usb_types = ARRAY_SIZE(mt6375_chg_psy_usb_types),/d' "$b/mt6375-charger.c"
audit="$PWD/tools/malachite/drm/audit.py"
cat > "$b/Kbuild" <<EOF
LINUXINCLUDE := -I$work/include -I$PWD/include -I$PWD/include/uapi \$(LINUXINCLUDE)
ccflags-y += -I$tc -I$tc/inc -I$m/include -I$m/include/mt-plat -I$m/power_throttling -I$b
ccflags-y += -I$kernel/drivers/scsi -I$PWD/drivers/mfd -I$m/usb/usb20
ccflags-y += -DCONFIG_MTK_AEE_FEATURE_MODULE=1 -DCONFIG_MTK_AEE_IPANIC_MODULE=1
ccflags-y += -DCONFIG_MTK_LOW_BATTERY_POWER_THROTTLING_MODULE=1
ccflags-y += -DCONFIG_MTK_CHARGER_MODULE=1 -DCONFIG_GAUGE_MT6375_MODULE=1
ccflags-y += -DCONFIG_TCPC_CLASS_MODULE=1 -DCONFIG_USB_POWER_DELIVERY_MODULE=1 -DCONFIG_XM_SINGLE_PD_MANAGER_MODULE=1
obj-m += mtk_pep.o mtk_pep20.o mtk_pep40.o mtk_pep45.o mtk_pd_charging.o mtk_chg_type_det.o mt6375-charger.o
mtk_pep-y := mtk_pe.o mtk_pe_hal.o
mtk_pep20-y := mtk_pe2.o mtk_pe2_hal.o
mtk_pep40-y := mtk_pe4.o mtk_pe4_hal.o
mtk_pep45-y := mtk_pe4_5.o mtk_pe4_5_hal.o
mtk_pd_charging-y := mtk_pd.o mtk_pd_hal.o
obj-m += sc8541_charger.o bq25960_charger.o
obj-m += pd_single_cp_manager.o charger_class.o adapter_class.o mtk_charger_algorithm_class.o
obj-m += mtk_charger_framework.o mt6375-battery.o mtk_pd_adapter.o
mtk_charger_framework-y := mtk_charger.o mtk_charger_intf.o mtk_basic_charger.o mtk_pulse_charger.o pmic_voter.o step_jeita_charge.o charger_partition.o
mt6375-battery-y := mtk_battery_coulomb_service.o mtk_battery.o mtk_battery_algo.o mt6375-gauge.o mtk_battery_daemon.o
EOF
objects=(mtk_pep.o mtk_pep20.o mtk_pep40.o mtk_pep45.o mtk_pd_charging.o mtk_chg_type_det.o mt6375-charger.o sc8541_charger.o bq25960_charger.o pd_single_cp_manager.o charger_class.o adapter_class.o mtk_charger_algorithm_class.o mtk_charger_framework.o mt6375-battery.o mtk_pd_adapter.o)
make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$b" "${objects[@]}"
cd "$b"
for obj in "${objects[@]}"; do
    llvm-readelf -h "$obj" | grep AArch64
done
llvm-nm -j -u pd_single_cp_manager.o | sort -u > imports
llvm-nm -j --defined-only adapter_class.o charger_class.o mtk_charger_framework.o | sort -u > providers
for api in adapter_dev_set_cap_xm charger_dev_cp_set_en_fail_status night_charging_get_flag smart_soclmt_get_flag usb_get_property vote; do
    grep -Fx "$api" imports
    grep -Fx "$api" providers
done
echo "Xiaomi power providers outside ACK"
llvm-nm -j -u "${objects[@]}" | sort -u > all-imports
{ llvm-nm -j --defined-only "${objects[@]}"; awk '{ print $2 }' "$kernel/Module.symvers"; } | sort -u > all-providers
comm -23 all-imports all-providers
if [[ ${2:-} == --strict ]]; then
    providers=("$MALACHITE_EXPORTS"/{xm-auth,xm-tcpc,xm-lvsys,xm-cold,drm}.symvers)
    for file in "${providers[@]}"; do test -s "$file"; done
    make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$b" KBUILD_EXTRA_SYMBOLS="${providers[*]}" modules
    for obj in "${objects[@]}"; do
        ko="${obj%.o}.ko"
        llvm-readelf -h "$ko" | grep AArch64
        test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
        echo "$ko depends on $(modinfo -F depends "$ko")"
    done
    python3 - "$kernel/Module.symvers" "${providers[@]}" Module.symvers <<'PY'
from graphlib import TopologicalSorter
from pathlib import Path
from subprocess import check_output
import sys

symbols = {}
for table in sys.argv[1:]:
    for row in Path(table).read_text().splitlines():
        crc, name, owner, *_ = row.split()
        if name in symbols:
            raise ValueError(f"duplicate export {name}")
        symbols[name] = (int(crc, 16), Path(owner).name.replace("-", "_"))
graph = {}
checked = 0
for ko in Path(".").glob("*.ko"):
    deps = set()
    rows = check_output(["modprobe", "--show-modversions", str(ko.resolve())], text=True)
    if not rows.strip():
        raise ValueError(ko)
    for row in rows.splitlines():
        crc, name = row.split()
        expected, owner = symbols[name]
        if int(crc, 16) != expected:
            raise ValueError((ko, name))
        if owner != "vmlinux":
            deps.add(owner)
        checked += 1
    graph[ko.stem.replace("-", "_")] = deps
for client in ("pd_single_cp_manager", "sc8541_charger", "bq25960_charger"):
    if "charger_class" not in graph[client]:
        raise ValueError((client, graph[client]))
if len(graph) != 16:
    raise ValueError(graph)
print("Isolated Xiaomi dependency order", list(TopologicalSorter(graph).static_order()))
print("Verified Xiaomi imports", checked)
PY
    mkdir -p "$MALACHITE_EXPORTS/xiaomi"
    MALACHITE_EXPORTS="$MALACHITE_EXPORTS/xiaomi" python3 "$audit" collect "$b"
    cp Module.symvers "$MALACHITE_EXPORTS/xm-policy.symvers"
    cp charger_class.h "$MALACHITE_EXPORTS/charger_class.h"
fi
