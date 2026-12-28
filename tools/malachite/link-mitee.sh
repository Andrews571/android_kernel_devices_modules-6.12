#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Build Xiaomi's MT6878 MiTEE sources against the same FF-A bus as MobiCore.
set -euo pipefail
kernel=$(realpath "$1")
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
rev=034b70b1cbe1bb56f134bcb9d462daaec89aec7b
git init -q "$work"
git -C "$work" remote add origin https://github.com/mt6878-devs/android_kernel_device_modules.git
git -C "$work" fetch -q --depth=1 --filter=blob:none origin "$rev"
git -C "$work" checkout -q "$rev" -- drivers/tee/mitee
out="$work/drivers/tee/mitee"
git -C "$work" apply --check "$PWD/tools/malachite/mitee-6.12.patch"
git -C "$work" apply "$PWD/tools/malachite/mitee-6.12.patch"
python3 tools/malachite/test-mitee.py "$out/ffa_abi.c"
cat > "$out/Kbuild" <<EOF
ccflags-y += -I$out/tee -I$PWD/drivers/misc/mediatek/trusted_mem
ccflags-y += -DCONFIG_MITEE_SUPPORT_MODULE=1 -DCONFIG_ARM_FFA_TRANSPORT_MODULE=1
ccflags-y += -DCONFIG_OPTEE_SHM_NUM_PRIV_PAGES=1
include $out/Makefile
EOF
make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$out" KBUILD_EXTRA_SYMBOLS="$MALACHITE_EXPORTS/ffa.symvers" modules
ko="$out/mitee.ko"
llvm-readelf -h "$ko" | grep AArch64
llvm-readelf -SW "$ko" | grep __versions
test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
echo "MiTEE depends on $(modinfo -F depends "$ko")"
python3 tools/malachite/drm/audit.py collect "$out"

bash tools/malachite/link-battery.sh "$kernel" "$work" "$rev"
