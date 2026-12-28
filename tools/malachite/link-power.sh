#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Build the three post-load clients of MT6878 DVFSRC and the MT6363 board drivers.
set -euo pipefail
kernel=$(realpath "$1")
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
cfg=arch/arm64/configs/mgk_64_k612_defconfig
sources=(
    drivers/misc/mediatek/subpmic/extdev_io_class.c
    drivers/regulator/rt5133-regulator.c
    drivers/regulator/rt6160-regulator.c
    drivers/mfd/mt6375.c
    drivers/iio/adc/mt6375-adc.c
    drivers/iio/adc/mt6375-auxadc.c
    drivers/mfd/mt6338-core.c
    drivers/regulator/mtk-dvfsrc-regulator.c
    drivers/devfreq/mtk-dvfsrc-devfreq.c
    drivers/interconnect/mediatek/mtk-emi.c
    drivers/pinctrl/mediatek/pinctrl-mt6363.c
    drivers/input/keyboard/mtk-pmic-keys.c
    drivers/iio/adc/mtk-spmi-pmic-adc.c
)
m=$PWD/drivers/misc/mediatek
cp "$m/mmdvfs"/mtk-mmdvfs-{debug,ftrace}.c "$out/"
# Match the vendor BUILD.bazel selection. MET_MT6873 selects MET in Kconfig.
units=(dvfsrc-{helper,debug-v3,sysfs,debug-v2,met,met-v6873,met-v6983,mb,debugfs,vsmr}.c)
for unit in "${units[@]}"; do
    cp "$m/dvfsrc/$unit" "$out/"
done
# GKI supplies the IIO core, while the MGK config requests triggered buffers.
# Build both providers from this exact ACK checkout in the external test.
grep -qx CONFIG_IIO_TRIGGER=y "$kernel/.config"
grep -qx CONFIG_IIO_BUFFER=y "$kernel/.config"
cp "$kernel"/drivers/iio/buffer/{industrialio-triggered-buffer,kfifo_buf}.c "$out/"
cp "${sources[@]}" "$out/"
files=("${sources[@]##*/}")
cat > "$out/Kbuild" <<EOF
LINUXINCLUDE := -I$PWD/include -I$PWD/include/uapi \$(LINUXINCLUDE)
ccflags-y += -I$PWD/drivers/regulator -I$kernel/drivers/regulator -I$kernel/drivers/interconnect
ccflags-y += -I$PWD/drivers/pinctrl/mediatek -I$kernel/drivers/pinctrl -I$kernel/drivers/pinctrl/mediatek
ccflags-y += -I$PWD/drivers/misc/mediatek/include -I$PWD/drivers/misc/mediatek/include/mt-plat
ccflags-y += -I$m/dvfsrc -I$m/mmdvfs -I$m/sspm -I$m/sspm/v3
ccflags-y += -DCONFIG_MTK_DVFSRC_MET_MODULE=1 -DCONFIG_IIO_KFIFO_BUF_MODULE=1
obj-m := industrialio-triggered-buffer.o kfifo_buf.o ${files[*]/%.c/.o} mtk-dvfsrc-helper.o mtk-mmdvfs-debug.o mtk-mmdvfs-ftrace.o
mtk-dvfsrc-helper-y := ${units[*]/%.c/.o}
EOF
for key in IIO_TRIGGERED_BUFFER REGULATOR_RT5133 DEVICE_MODULES_REGULATOR_RT6160 MFD_MT6375 MFD_MT6338 MEDIATEK_MT6375_ADC MEDIATEK_MT6375_AUXADC MTK_DVFSRC_HELPER MTK_DVFSRC_MET_MT6873 MTK_DVFSRC_MB MTK_DVFSRC_DEBUGFS MTK_DVFSRC_VSMR MTK_DRAMC MTK_AEE_FEATURE MTK_DVFSRC DEVICE_MODULES_REGULATOR_MTK_DVFSRC MTK_DVFSRC_DEVFREQ INTERCONNECT_MTK_EMI PINCTRL_MT6363 DEVICE_MODULES_KEYBOARD_MTK_PMIC MEDIATEK_SPMI_PMIC_ADC; do
    grep -qx "CONFIG_$key=m" "$cfg"
    echo "ccflags-y += -DCONFIG_${key}_MODULE=1" >> "$out/Kbuild"
done
providers=("$MALACHITE_EXPORTS"/{gpu,early,cmdq,ged,supply,dvfsrc}.symvers)
make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$out" KBUILD_EXTRA_SYMBOLS="${providers[*]}" modules
for ko in "$out"/*.ko; do
    llvm-readelf -h "$ko" | grep AArch64
    llvm-readelf -SW "$ko" | grep __versions
    test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
    echo "$(basename "$ko") depends on $(modinfo -F depends "$ko")"
done
for name in mtk-dvfsrc-regulator mtk-dvfsrc-devfreq mtk-emi; do
    grep -Fx "post: $name" "$MALACHITE_EXPORTS/dvfsrc.softdep"
    test -s "$out/$name.ko"
done
for name in mtk-dvfsrc-regulator mtk-emi; do
    modinfo -F alias "$out/$name.ko" | grep -F 'mediatek,mt6878-dvfsrc'
done
modinfo -F alias "$out/mtk-pmic-keys.ko" | grep -F 'mediatek,mt6363-keys'
modinfo -F alias "$out/mtk-spmi-pmic-adc.ko" | grep -F 'mediatek,mt6363-auxadc'
strings "$out/pinctrl-mt6363.ko" | grep -Fx 'mediatek,mt6363-pinctrl'
strings "$out/mtk-dvfsrc-helper.ko" | grep -Fx 'mediatek,mt6878-dvfsrc'
modinfo -F alias "$out/rt5133-regulator.ko" | grep -F 'richtek,rt5133'
modinfo -F alias "$out/rt6160-regulator.ko" | grep -F 'richtek,rt6160'
modinfo -F alias "$out/mt6375.ko" | grep -F 'mediatek,mt6375'
modinfo -F alias "$out/mt6375-adc.ko" | grep -F 'mediatek,mt6375-adc'
modinfo -F alias "$out/mt6375-auxadc.ko" | grep -F 'mediatek,mt6375-auxadc'
modinfo -F alias "$out/mt6338-core.ko" | grep -F 'mediatek,mt6338_pmic'
python3 tools/malachite/drm/audit.py collect "$out"
cp "$out/Module.symvers" "$MALACHITE_EXPORTS/power.symvers"

bash tools/malachite/mmqos.sh "$kernel" --link
