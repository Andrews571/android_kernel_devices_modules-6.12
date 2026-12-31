#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Test only. Proprietary inputs and output remain on this ephemeral runner.
set -euo pipefail
kernel=$(realpath "$1")
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
project=$PWD
mkdir "$tmp/provider" "$tmp/check"
bash tools/malachite/build-v8.sh "$kernel" "$tmp/provider"
rev=9fe8054b021c59e1abfc9c8ca52a9e6c19156749
grep -qx CONFIG_CFI_CLANG=y "$kernel/.config"
grep -qx '# CONFIG_CFI_ICALL_NORMALIZE_INTEGERS is not set' "$kernel/.config"
for cfg in MTK_FPSGO_V8 MTK_POWER_RL_V2; do
    grep -qx "CONFIG_$cfg=m" arch/arm64/configs/mgk_64_k612_defconfig
done
git init -q "$tmp"
git -C "$tmp" remote add origin https://github.com/MiCode/MTK_kernel_modules.git
git -C "$tmp" fetch -q --depth=1 --filter=blob:none origin "$rev"
git -C "$tmp" checkout -q FETCH_HEAD -- fpsgo_cus/src
src="$tmp/fpsgo_cus/src"
out="$tmp/test"
mkdir "$out"
cp "$src"/{fpsgo_main.c,fpsgo_ko.h} "$out/"
cd "$src"
sha256sum -c <<'SUM'
0117bd5f94a4d877ccbaf3926fc836cc9235815d2fd0874f1511d30f07aec499  power_rl_k612_no_ini.o
b59d0f4540291f0a3584d687239db093cdd32d024b42d7a0c874a5140bf76c70  xgf_v8_ko_k612_no_ini.o
b9357cbca5c3e7bebe15316aed3c76e05d8e168f26e9546d4ca9f215566ca28f  fpsgo_main.c
SUM
for obj in power_rl_k612_no_ini.o xgf_v8_ko_k612_no_ini.o; do
    cp "$obj" "$out/$obj"_shipped
    llvm-readelf -h "$obj" | grep AArch64
    llvm-nm "$obj" | grep -E 'kcfi_typeid|__cfi_' | head -10 || :
    pahole -F dwarf -s "$obj" > "$tmp/$obj.sizes"
    grep -Ei 'xgf|fpsgo|fstb|render_info|fbt|quota|^task_struct ' "$tmp/$obj.sizes" || :
done
cd "$out"
cat > Kbuild <<'EOF'
# Use if_changed for both pinned inputs so modpost can read real copy
# commands. The generic _shipped rule does not record a .cmd file.
targets += xgf_v8_ko_k612_no_ini.o power_rl_k612_no_ini.o
$(obj)/xgf_v8_ko_k612_no_ini.o: $(src)/xgf_v8_ko_k612_no_ini.o_shipped FORCE
	$(call if_changed,copy)
$(obj)/power_rl_k612_no_ini.o: $(src)/power_rl_k612_no_ini.o_shipped FORCE
	$(call if_changed,copy)
obj-m := fpsgo.o
fpsgo-y := fpsgo_main.o xgf_v8_ko_k612_no_ini.o power_rl_k612_no_ini.o
ccflags-y += -DCONFIG_MTK_FPSGO_V8_MODULE=1 -DCONFIG_MTK_POWER_RL_V2_MODULE=1
EOF
awk '$3 ~ /\/mtk_fpsgo$/ { print }' "$tmp/provider/Module.symvers" > "$tmp/fps.symvers"
test -s "$tmp/fps.symvers"
make -C "$kernel" ARCH=arm64 LLVM=1 M="$out" KBUILD_EXTRA_SYMBOLS="$tmp/fps.symvers" modules
modinfo fpsgo.ko | grep -E '^(name|depends|license|vermagic):'
test "$(modinfo -F depends fpsgo.ko)" = mtk_fpsgo
test "$(modinfo -F vermagic fpsgo.ko | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
modprobe --show-modversions ./fpsgo.ko > "$tmp/versions"
python3 - "$tmp" "$kernel" <<'PY'
import sys
from pathlib import Path
t,k=map(Path,sys.argv[1:])
def crcs(path):
    return {r[1]:int(r[0],16) for r in map(str.split,path.read_text().splitlines())}
ack=crcs(k/'Module.symvers')
mtk=crcs(t/'fps.symvers')
imports=crcs(t/'versions')
assert {'xgf_est_runtime_fp','fbt_power_rl_fp','notify_xgf_ko_ready'} <= imports.keys()
assert {'xgf_do_div','fstb_delete_render_info_fp'}.isdisjoint(imports)
assert imports.items() <= (ack|mtk).items()
print('MiCode FPSGO verified imports',len(imports),'MTK',len(imports.keys() & mtk.keys()))
PY
stat -c 'FPSGO bytes %s' fpsgo.ko

cd "$project"
MALACHITE_EXPORTS="$tmp/check" python3 tools/malachite/drm/audit.py collect "$tmp/provider" "$out"
if [[ -n ${2:-} ]]; then
    cp -r "$2"/{binaries,evidence} "$tmp/check/"
fi
python3 tools/malachite/layout-v8.py "$kernel" "$tmp/check"
