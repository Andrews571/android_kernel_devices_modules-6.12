#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Isolated MT6878 first-stage link check against the pinned ACK exports.
set -euo pipefail
python3 tools/malachite/test-clock-probes.py
kernel=$(realpath "$1")
test -s "$kernel/Module.symvers"
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
clocks=(clk-mt6878{,-adsp,-bus,-cam,-ccu,-img,-mdpsys,-mmsys,-peri,-vcodec,-vlp})
extras=(clk-bringup clk-disable-unused clk-fmeter-mt6878 clk-chk-mt6878 pd-chk-mt6878 clk-dbg-mt6878 mtk_dcm mt6878_dcm mtk-socinfo mtk-scpsys-bringup clkbuf mtk-pwm mtk_irtx_pwm)
m=$PWD/drivers/misc/mediatek
buffers=(clkbuf-ctrl clkbuf-pmic srclken clkbuf-pmif platform-hdlr clkbuf-debug dcxo-6357 dcxo-6358 dcxo-6358-tb dcxo-6359p dcxo-6366 dcxo-6366-tb dcxo-6685 dcxo-6685-tb dcxo-6687 pmif-data-v1 src-data-v1 src-data-v2 src-data-v3)
for unit in "${buffers[@]}"; do cp "$m/clkbuf/src/$unit.c" "$out/"; done
cp "$m"/{irtx/mtk_irtx_pwm,pwm/mtk_pwm,pwm/pwm_v2/mtk_pwm_hal}.c "$out/"
cp drivers/soc/mediatek/mtk-scpsys-bringup.c "$out/"
dcm=$PWD/drivers/misc/mediatek/dcm
cp "$dcm"/{mtk_dcm,mt6878_dcm_internal,mt6878_dcm_autogen}.c "$out/"
cp drivers/soc/mediatek/mtk-socinfo.c "$out/"
for unit in clk-bringup clk-disable-unused clk-fmeter-mt6878 clkchk-mt6878 mtk-pd-chk-mt6878 clkdbg-mt6878 clkdbg clk-fmeter clkchk mtk-pd-chk clk-mtk clk-gate clk-mux clk-pll "${clocks[@]}"; do
    cp "drivers/clk/mediatek/$unit.c" "$out/"
done
cp drivers/soc/mediatek/mtk-scpsys{,-mt6878}.c "$out/"
cp drivers/pinctrl/mediatek/{pinctrl-mt6878,pinctrl-paris,pinctrl-mtk-common-v2,pinctrl-mtk-common-v2_debug,mtk-eint}.c "$out/"
cat > "$out/Kbuild" <<EOF
LINUXINCLUDE := -I$PWD/include -I$PWD/include/uapi \$(LINUXINCLUDE)
ccflags-y += -I$PWD/drivers/soc/mediatek -I$PWD/drivers/clk/mediatek -I$PWD/drivers/pinctrl/mediatek -I$kernel/drivers/pinctrl -I$kernel/drivers/pinctrl/mediatek
ccflags-y += -I$PWD/drivers/misc/mediatek/include -DCONFIG_DEVICE_MODULES_EINT_MTK_MODULE=1
ccflags-y += -DCONFIG_DEVICE_MODULES_PINCTRL_MTK_V2_MODULE=1 -DCONFIG_DEVICE_MODULES_PINCTRL_MTK_PARIS_MODULE=1 -DCONFIG_DEVICE_MODULES_COMMON_CLK_MEDIATEK_MODULE=1
obj-m := mtk-scpsys.o mtk-scpsys-mt6878.o pinctrl-mt6878.o pinctrl-mtk-v2.o pinctrl-mtk-common-v2_debug.o clk-common.o ${clocks[*]/%/.o}
pinctrl-mtk-v2-y := mtk-eint.o pinctrl-mtk-common-v2.o pinctrl-paris.o
ccflags-y += -I$dcm/include -I$m/clkbuf/src -I$PWD/drivers/mfd -I$m/pwm/pwm_v2/include
ccflags-y += -DMTK_PWM_TEST_ENABLED=0 -DMTK_IRTX_PWM_TEST_ENABLED=0
clkbuf-y := ${buffers[*]/%/.o}
mtk-pwm-y := mtk_pwm.o mtk_pwm_hal.o
obj-m += ${extras[*]/%/.o}
clk-chk-mt6878-y := clkchk-mt6878.o
pd-chk-mt6878-y := mtk-pd-chk-mt6878.o
clk-dbg-mt6878-y := clkdbg-mt6878.o
mt6878_dcm-y := mt6878_dcm_internal.o mt6878_dcm_autogen.o
clk-common-y := clkdbg.o clk-fmeter.o clkchk.o mtk-pd-chk.o clk-mtk.o clk-gate.o clk-mux.o clk-pll.o
EOF
make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$out" modules
for name in mtk-scpsys mtk-scpsys-mt6878 pinctrl-mt6878 pinctrl-mtk-v2 pinctrl-mtk-common-v2_debug clk-common "${clocks[@]}" "${extras[@]}"; do
    ko=$out/$name.ko
    llvm-readelf -h "$ko" | grep AArch64
    llvm-readelf -SW "$ko" | grep __versions
    test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
    echo "$name depends on $(modinfo -F depends "$ko")"
done
check_dep() {
    modinfo -F depends "$out/$1.ko" | tr ',' '\n' | tr '-' '_' | grep -Fx "$2"
}
check_dep mtk_irtx_pwm mtk_pwm
for pair in clkbuf:mt6878-clkbuf mtk-pwm:pwm mtk_irtx_pwm:irtx-pwm mtk-scpsys-bringup:scpsys-post-ao; do
    strings "$out/${pair%:*}.ko" | grep -Fx "mediatek,${pair#*:}"
done
check_dep mt6878_dcm mtk_dcm
check_dep clk-fmeter-mt6878 clk_common
check_dep pd-chk-mt6878 clk_chk_mt6878
for pair in mt6878_dcm:mt6878-dcm clk-chk-mt6878:mt6878-clkchk pd-chk-mt6878:mt6878-pdchk; do
    strings "$out/${pair%:*}.ko" | grep -F "mediatek,${pair#*:}"
done
check_dep mtk-scpsys-mt6878 mtk_scpsys
check_dep mtk-scpsys clk_common
strings "$out/mtk-scpsys-mt6878.ko" | grep -F 'mediatek,mt6878-scpsys'
check_dep pinctrl-mt6878 pinctrl_mtk_v2
for name in "${clocks[@]}"; do check_dep "$name" clk_common; done
if [[ -n ${MALACHITE_EXPORTS:-} ]]; then
    cp "$out/Module.symvers" "$MALACHITE_EXPORTS/early.symvers"
fi

if [[ -n ${MALACHITE_EXPORTS:-} ]]; then
    python3 tools/malachite/drm/audit.py collect "$out"
    bash tools/malachite/link-ack-boot.sh "$kernel"
fi
