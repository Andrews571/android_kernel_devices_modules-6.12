#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Bind the two unsigned layout tests to their exact module and DT readbacks."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def require(condition, label):
    if not condition:
        raise ValueError(label)


def check_route(send, recv, memory):
    for data, width, target in ((send, 3, [50, 0, 10]),
                                (recv, 7, [51, 2, 10, 0, 0, 0, 0]),
                                (memory, 3, [20, 32768, 0])):
        require(len(data) % width == 0, "SCP cell count")
        rows = [data[i:i+width] for i in range(0, len(data), width)]
        require([row for row in rows if row[0] == target[0]] == [target],
                f"SCP resource mismatch {target}")


def board(tree):
    def prop(node, name, kind="s"):
        return subprocess.check_output(
            ["fdtget", "-t", kind, tree, node, name], text=True).strip()

    require(prop("/odm/thermal-message", "board-sensor") == "VIRTUAL-SENSOR",
            "thermal board label")
    require(prop("/thermal-zones/soc_max", "thermal-sensors", "u"), "thermal class anchor")
    scp = "/scp@1c400000"
    require(prop(scp, "status") == "okay", "SCP disabled")
    require(prop(scp, "#recv-cells-mode", "u") == "1", "SCP receive format")
    props = subprocess.check_output(["fdtget", "-p", tree, "/"], text=True).splitlines()
    require("xiaomi,elliptic-scp-verified" not in props, "unreviewed firmware opt-in")
    route = [list(map(int, prop(scp, key, "u").split()))
             for key in ("send-table", "recv-table", "scp-mem-tbl")]
    check_route(*route)
    for index, (width, key) in enumerate(((3, 50), (7, 51), (3, 20))):
        for duplicate in (False, True):
            trial = [row.copy() for row in route]
            data = trial[index]
            pos = next(i for i in range(0, len(data), width) if data[i] == key)
            if duplicate:
                data.extend(data[pos:pos+width])
            else:
                data[pos+1] ^= 1
            try:
                check_route(*trial)
            except ValueError:
                continue
            raise ValueError("accepted invalid SCP resource")


def inspect(root, scratch, profile):
    work = root / ("test-" + profile)
    plan = work / "partition-plan"
    meta = json.loads((plan / "manifest.json").read_text())
    require(meta["profile"] == profile and meta["flashable"] is False, "wrong profile")
    require(set(meta["unresolved"]["vendor"]) ==
            {"elliptic_ultrasound", "mi_thermal_interface", "fpsgo", "migt"},
            "review pending vendor roles")
    tree = scratch / profile / "merged.dtb"
    board(tree)
    ramdisk = work / "roundtrip/lib/modules"
    vendor = plan / "readback/lib/modules"
    for part, folder in (("vendor_ramdisk", ramdisk), ("vendor_dlkm", vendor)):
        expected = {Path(k).name: v for k, v in meta["sha256"].items()
                    if k.startswith(part + "/")}
        actual = {p.name: digest(p) for p in folder.glob("*.ko")}
        require(expected and actual == expected, f"{profile} {part} content")
    for label, folder, file in (("vendor_ramdisk", ramdisk, "modules.load"),
                                ("recovery", ramdisk, "modules.load.recovery"),
                                ("vendor", vendor, "modules.load")):
        saved = Path(__file__).parent / "candidates" / profile / ("modules.load." + label)
        require((folder / file).read_bytes() == saved.read_bytes(), f"{profile} {label} order")
    image = scratch / (profile + ".img")
    fragment = work / "modules.cpio.lz4"
    require(digest(fragment) == digest(scratch / profile / "vendor_ramdisk00"),
            "extracted module fragment")
    return dict(profile=profile, flashable=False, dtbo=digest(scratch / "dtbo.img"),
                board=digest(tree), vendor_boot=digest(image), fragment=digest(fragment),
                vendor_dlkm=digest(plan / "vendor_dlkm.img"),
                vendor_content={p.name: digest(p) for p in vendor.glob("*.ko")},
                host=digest(ramdisk / "ufs-mediatek-mod.ko"),
                manifest=digest(plan / "manifest.json"))


def check_pair(a, b):
    require((a["profile"], b["profile"]) == ("standard", "ISE"), "profiles")
    for key in ("dtbo", "board", "vendor_content"):
        require(a[key] == b[key], "unexpected variation in " + key)
    for key in ("vendor_boot", "fragment", "host", "manifest"):
        require(a[key] != b[key], "storage profile reused " + key)


if __name__ == "__main__":
    root = Path(os.environ["MALACHITE_EXPORTS"])
    a, b = [inspect(root, Path(sys.argv[1]), name) for name in ("standard", "ISE")]
    check_pair(a, b)
    for key in ("dtbo", "board", "vendor_content", "vendor_boot", "fragment", "host", "manifest"):
        trial = dict(b)
        trial[key] = None if a[key] == b[key] else a[key]
        try:
            check_pair(a, trial)
        except ValueError:
            continue
        raise ValueError("accepted mixed image set " + key)
    for record in (a, b):
        del record["vendor_content"]
        print("Validated unsigned layout", json.dumps(record, sort_keys=True))
    print("Rejected 7 mixed image records and 6 SCP routing errors per board")
