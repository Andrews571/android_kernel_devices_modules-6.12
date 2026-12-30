#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
kernel=$(realpath "$1")
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
fetch_source() {
    local dir=$1 repo=$2 rev=$3
    shift 3
    git init -q "$dir"
    git -C "$dir" fetch -q --depth=1 "https://github.com/$repo.git" "$rev"
    git -C "$dir" checkout -q FETCH_HEAD -- "$@"
    test "$(git -C "$dir" rev-parse FETCH_HEAD)" = "$rev"
}
fetch_source "$tmp/x" yamaizano/MewType-kernel_device_modules-EX6.12 1790233566c0179245afbf10a513e777691e3147 \
    drivers/misc/xiaomi/{miev,sla} drivers/staging/binder_prio include/miev &
pid=$!
fetch_source "$tmp/z" Project-Hikari-Liella/MTK_kernel_device_modules-50da8b3c19a331c676dcaa1334fa3b49e4b1a531 430688007431c0c69a3c5782c1766b3aee66c8cd \
    drivers/block/zram/{internal.h,smart_cache.c,mctrl.h,mctrl.c}
wait "$pid"
x=$tmp/x/drivers/misc/xiaomi
cp -r "$tmp/x/drivers/staging/binder_prio" "$x/"
sed -i 's|<../../../../kernel-6.12/|<|g' "$x/binder_prio/binder_prio.c"
sed -i 's|^#define TRACE_INCLUDE_PATH .*|#define TRACE_INCLUDE_PATH .|' "$x/binder_prio/binder_prio_trace.h"
cp -r "$tmp/z/drivers/block/zram" "$x/sc"
cp tools/malachite/smart-cache.c "$x/sc/"
# XRing's optional zgroup statistics do not exist on the Android GKI zram.
# Report the actual cache level and limit instead of fabricating compression stats.
python3 - "$x/sc" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1]) / "mctrl.c"
s = p.read_text().replace('#include "zgroup.h"', '#include <linux/seq_file.h>')
a = s.index('static int mctrl_stat_show')
b = s.index('static struct cftype mctrl_files', a)
s = s[:a] + """static int mctrl_stat_show(struct seq_file *m, void *v)
{
	struct memcg_ctrl *ctrl = MEMCG_OEM_DATA(mem_cgroup_from_seq(m));

	if (!ctrl)
		return -ENODEV;
	seq_printf(m, "level: %u\\nmax: %lu\\n", READ_ONCE(ctrl->level),
		   READ_ONCE(ctrl->max));
	return 0;
}

""" + s[b:]
p.write_text(s)
p = p.with_name('smart_cache.c')
p.write_text(p.read_text().replace('f.file', 'fd_file(f)'))
PY
python3 tools/malachite/adapt-cache.py "$x/sc"
lpm=$PWD/drivers/misc/mediatek/lpm
cp -r "$lpm/governors/MHSP" "$x/gov"
python3 tools/malachite/supplement-lifecycle.py "$x"
cat > "$x/Kbuild" <<EOF
ccflags-y += -I$kernel -I$kernel/kernel -I$tmp/x/include -I$x/binder_prio -I$x/gov
ccflags-y += -I$lpm -I$lpm/inc -I$lpm/mtk_lpm_fs -I$lpm/modules/include
ccflags-y += -DCONFIG_MIEV_MODULE=1 -DCONFIG_MTK_CPU_IDLE_IPI_SUPPORT=1 -DCONFIG_XRING_SMART_CACHE=1
obj-m := miev.o sc.o binder_prio.o sla.o lpm-gov-MHSP.o
miev-y := miev/midevice.o miev/mievent.o
sc-y := sc/mctrl.o sc/smart_cache.o sc/smart-cache.o
binder_prio-y := binder_prio/binder_prio.o
sla-y := sla/sla.o
lpm-gov-MHSP-y := gov/lpm-mhsp.o gov/lpm_gov_dbg_fs.o
EOF
extra=()
if [[ ${2:-} == --strict ]]; then
    cp "$MALACHITE_EXPORTS/charger_class.h" "$x/"
    cp tools/malachite/xm_chg_dfs.c "$x/"
    echo 'obj-m += xm_chg_dfs.o' >> "$x/Kbuild"
    extra+=("KBUILD_EXTRA_SYMBOLS=$MALACHITE_EXPORTS/xm-policy.symvers")
fi
make -C "$kernel" "${extra[@]}" M="$x" ARCH=arm64 LLVM=1 -k -j3 modules
for m in miev sc binder_prio sla lpm-gov-MHSP; do
    modinfo "$x/$m.ko" | grep -E '^(name|depends|vermagic):'
    test "$(modinfo -F vermagic "$x/$m.ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
done

if [[ ${2:-} == --strict ]]; then
    modinfo -F alias "$x/xm_chg_dfs.ko" | grep -F 'xiaomi,xm-chg-dfs'
    # The reconstructed SLA network collector retains unsafe stock behavior.
    # Never include it in the test inventory.
    mkdir "$tmp/selected"
    cp "$x"/{Module.symvers,sc.ko,miev.ko,xm_chg_dfs.ko,binder_prio.ko,lpm-gov-MHSP.ko} "$tmp/selected/"
    MALACHITE_EXPORTS="$MALACHITE_EXPORTS/xiaomi" python3 tools/malachite/drm/audit.py collect "$tmp/selected"
fi
