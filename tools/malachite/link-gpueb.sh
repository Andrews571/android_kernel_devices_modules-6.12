#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Requires a fully prepared ACK tree and its unmodified Module.symvers.
set -euo pipefail
kernel=$(realpath "$1")
test -s "$kernel/Module.symvers"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp -R tools/malachite/mt6878-gpu/. "$work/"
cp drivers/soc/mediatek/{mtk-mbox,mtk_tinysys_ipi}.c drivers/rpmsg/mtk_rpmsg_mbox.c "$work/"
cat >> "$work/Kbuild" <<'EOF'
# Restrict this build to the transport graph. The DVFS pair needs PBM, AEE and GPU utility.
obj-m := mtk-mbox.o mtk_rpmsg_mbox.o mtk_tinysys_ipi.o gpueb.o
ccflags-y += -I$(srctree)/drivers/rpmsg -DCONFIG_MTK_IPI_MODULE=1 -DCONFIG_MTK_MBOX_MODULE=1 -DCONFIG_RPMSG_MTK_MODULE=1 -DCONFIG_MTK_TINYSYS_GPUEB_SUPPORT_MODULE=1
EOF
# Record remaining DVFS providers in the log before linking the transport.
git grep -nE 'EXPORT_SYMBOL(_GPL)?\((mtk_get_gpu_(cur_freq|cur_oppidx|limit_index|limiter)_fp|register_pbm_gpu_notify|aee_rr_rec_gpu_dvfs_[[:alnum:]_]+)\)' -- drivers || true
make -C "$kernel" ARCH=arm64 LLVM=1 -j2 M="$work" DEVICE_MODULES_PATH="$PWD" modules
for name in mtk-mbox mtk_rpmsg_mbox mtk_tinysys_ipi gpueb; do
    ko=$work/$name.ko
    modinfo "$ko" | grep -E '^(name|depends|vermagic|alias):'
    llvm-readelf -SW "$ko" | grep __versions
    test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
done
grep -w mt6878_gpueb_ready "$work/Module.symvers"
