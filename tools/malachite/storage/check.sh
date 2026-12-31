#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
k=$(realpath "$1")
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
here=$(dirname "$0")
python3 "$here/test-host.py"
cp "$here"/{cpq.c,mi_memory.c,mi_format.h} "$out/"
cat > "$out/Kbuild" <<END
ccflags-y += -I$k/block -I$k/drivers/ufs/core
obj-m := cpq.o mi_memory.o
END
make -C "$k" ARCH=arm64 LLVM=1 -j3 -k M="$out" modules
python3 "$here/verify.py" "$k" "$out" "$2"
if [[ $# == 3 && $3 == --stage ]]; then
    cp "$out"/{cpq,mi_memory}.ko "$(dirname "$2")/"
elif [[ $# == 5 ]]; then
    python3 "$here/ramdisk.py" "$k" "$3" "$2" "$4" "$5" "$out"
fi
