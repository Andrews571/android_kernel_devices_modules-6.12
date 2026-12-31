#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Read ELF metadata only. Do not install or load any reference modules.
set -euo pipefail
url=https://raw.githubusercontent.com/FMIUI/android_device_xiaomi_malachite-kernel/f999ba382c37626a336fe054672f3f048924ba38
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT

fetch_reference() {
    if ! curl -fsSL --retry 2 --connect-timeout 15 --max-time 60 "$url/$1" -o "$2"; then
        # Fall back to the GitHub contents API at the exact same revision.
        curl -fsSL --retry 3 --connect-timeout 15 --max-time 60 \
            -H 'Accept: application/vnd.github.raw+json' \
            "https://api.github.com/repos/FMIUI/android_device_xiaomi_malachite-kernel/contents/$1?ref=${url##*/}" -o "$2"
    fi
}
fetch_reference modules.load.vendor_ramdisk "$dir/list"
for name in ufs-mediatek-mod rpmb-mtk rpmb mitee mtk-mmc mcDrvModule-ffa ffa_v10; do
    grep -Fx "$name.ko" "$dir/list"
    ko="$dir/$name.ko"
    fetch_reference "vendor_ramdisk/$name.ko" "$ko"
    llvm-readelf -h "$ko" | grep AArch64
    release=$(modinfo -F vermagic "$ko" | cut -d' ' -f1)
    echo "FMIUI $name $release depends on $(modinfo -F depends "$ko")"
    test "$release" = 6.1.115-android14-11-g15551c4b2ca8
    modprobe --show-modversions "$ko" > "$dir/$name.imports"
    test -s "$dir/$name.imports"
    awk '$2 ~ /^(ise_|mtk_ise_|rpmb_|ufs_mtk_|mc_open_|mitee_|mmc_rpmb_)/ {print "Interface", $2}' "$dir/$name.imports"
done
# Check the actual UFS interface even if the provider name differs.
modprobe --show-exports "$dir/ufs-mediatek-mod.ko" > "$dir/exports"
awk '$2 == "ufs_mtk_rpmb_get_raw_dev" {print "UFS export", $0}' "$dir/exports"
awk '$2 == "ufs_mtk_rpmb_get_raw_dev" {print "RPMB import", $0}' "$dir/rpmb-mtk.imports"
crc=$(awk '$2 == "ufs_mtk_rpmb_get_raw_dev" {print $1}' "$dir/exports")
test -n "$crc"
test "$crc" = "$(awk '$2 == "ufs_mtk_rpmb_get_raw_dev" {print $1}' "$dir/rpmb-mtk.imports")"
deps=$(modinfo -F depends "$dir/ufs-mediatek-mod.ko" | tr ',' '\n' | tr '-' '_' | LC_ALL=C sort | paste -sd,)
test "$deps" = blocktag,irq_dbg,rpmb,ufs_mediatek_dbg

# The reference-only ELF check above can also run when an earlier build failed.
if [[ ! -e "$MALACHITE_EXPORTS/profiles-verified" ]]; then
    echo "Skipping load-list comparison because the full graph was not verified."
    exit 0
fi
python3 - "$dir/mitee.ko" "$MALACHITE_EXPORTS/binaries/mitee.ko" <<'PY'
import pathlib
import subprocess
import sys
import uuid

identity = uuid.UUID("06bb3aea-7b38-4dad-a70f-f59986572611").bytes
for path, bus in zip(sys.argv[1:], ("ffa_v10", "ffa_v11"), strict=True):
    data = pathlib.Path(path).read_bytes()
    if data.count(identity) != 1 or b"xiaomi,mitee\0" not in data:
        raise ValueError(f"MiTEE endpoint mismatch in {path}")
    deps = subprocess.check_output(["modinfo", "-F", "depends", path], text=True).strip()
    if deps != bus:
        raise ValueError((path, deps))
    versions = subprocess.check_output(["modprobe", "--show-modversions", path], text=True)
    for sym in ("ffa_driver_register", "ffa_driver_unregister"):
        if sym not in {line.split()[1] for line in versions.splitlines()}:
            raise ValueError((path, sym))
print("Verified MiTEE endpoint and registration imports across both bus versions")
PY
fetch_reference modules.load.recovery "$dir/recovery"
python3 tools/malachite/first-stage.py "$dir/list" "$dir/recovery"

python3 tools/malachite/stage-ramdisk.py "$dir/list" "$dir/recovery" "${1:-/tmp/k}"

fetch_reference dtbo.img "$dir/dtbo.img"
bash tools/malachite/test-vendor-boot.sh "${1:-/tmp/k}" "$dir"

fetch_reference modules.load.system "$dir/system"
fetch_reference modules.load.vendor "$dir/vendor"
python3 tools/malachite/partition-plan.py "$dir/list" "$dir/recovery" "$dir/system" "$dir/vendor"
python3 tools/malachite/check-image-pair.py "$dir"
if [[ -f "$MALACHITE_EXPORTS/xiaomi/evidence/snd_soc_mt6878_afe.json" ]]; then
    python3 tools/malachite/stage-xiaomi.py "${1:-/tmp/k}" "$dir/list" "$dir/recovery" "$dir/system" "$dir/vendor"
    # Repeat the v4 round trip with the actual Xiaomi fragments. Never
    # pair the generic vendor_boot fixture with the Xiaomi vendor image.
    mkdir "$dir/xm"
    cp "$dir/dtbo.img" "$dir/xm/"
    MALACHITE_EXPORTS="$MALACHITE_EXPORTS/xiaomi" bash tools/malachite/test-vendor-boot.sh "${1:-/tmp/k}" "$dir/xm"
    cmp "$dir/merged.dtb" "$dir/xm/merged.dtb"
    for profile in standard ISE; do
        cp "$dir/xm/$profile.img" "$MALACHITE_EXPORTS/xiaomi/test-$profile/vendor_boot.unsigned.test"
    done
fi
