#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Audit offline image and recovery safeguards without building or emitting images."""
from pathlib import Path
import re
import sys

base = Path(__file__).resolve().parent
paths = {
    "plan": base / "partition-plan.py",
    "first_stage": base / "first-stage.py",
    "boot": base / "test-boot.sh",
    "system": base / "system-dlkm.py",
}
missing = [str(p) for p in paths.values() if not p.is_file()]
if missing:
    raise SystemExit("missing image audit inputs: " + ", ".join(missing))
src = {k: p.read_text() for k, p in paths.items()}

def must(name, text, needle):
    if needle not in text:
        raise AssertionError(name + ": " + needle)

plan = src["plan"]
must("explicit non-flash manifest", plan, "flashable=False")
must("vendor EROFS creation", plan, "mkfs.erofs")
must("vendor EROFS readback", plan, 'subprocess.run(["fsck.erofs","--extract="+str(unpacked),image],check=True)')
must("depmod cross-check", plan, 'subprocess.run(["depmod", "-b", base, version], check=True)')
must("normal-boot residency boundary", plan, "resident = early | system")
must("recovery has its own order", plan, 'orders["recovery"]')
must("load order validation", plan, "validate(boot, graph)")
must("conflicting copy rejection", plan, "conflicting normal boot copies")
must("unresolved dependencies retained", plan, "unresolved=missing")
must("build-only modules retained", plan, "excluded=held")
must("system ownership check", plan, 'system_dlkm"] != {"zram", "zsmalloc", "rfkill", "libarc4", "bluetooth"}')

first = src["first_stage"]
must("name-only input validation", first, "Invalid load list")
must("topological dependency closure", first, "TopologicalSorter(graph)")
must("later-provider reporting", first, "Direct providers listed later")
must("standard and ISE comparison", first, 'for label, graph in (("ISE", full), ("standard", standard))')

boot = src["boot"]
must("boot v4 check", boot, "ANDROID!\x00")
must("4K page check", boot, "--pagesize 4096")
must("temporary output marker", boot, "XM_TEST_OUTPUT")
if re.search(r"(^|[[:space:]])(fastboot|adb)[[:space:]]", boot, re.M):
    raise AssertionError("device command in offline boot test")

system = src["system"]
must("system depmod readback", system, "depmod")
must("system EROFS readback", system, "fsck.erofs")
must("system image is unsigned", system, "unsigned")
print("offline image/recovery audit: 20 safeguards OK")
