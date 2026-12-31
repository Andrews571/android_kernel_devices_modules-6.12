# SPDX-License-Identifier: GPL-2.0-only
"""Private, in-memory OxygenOS layout rehearsal. Only JSON leaves the process."""
from hashlib import sha256
import json
from pathlib import Path
import stat
import subprocess
import sys

from image_set import aligned, check_boot, key, payload, repack, replay, require, split_vendor


def lz4(data, decode=True):
    return subprocess.run(["lz4", "-dc" if decode else "-lc"], input=data,
                          stdout=subprocess.PIPE, check=True).stdout


def newc(data):
    """Read Android newc records without following links or writing paths."""
    pos = 0
    entries = {}
    while True:
        require(data[pos:pos+6] == b"070701" and pos+110 <= len(data), "newc header")
        h = [int(data[i:i+8], 16) for i in range(pos+6, pos+110, 8)]
        end = pos+110+h[11]
        start = aligned(end, 4)
        limit = aligned(start+h[6], 4)
        require(h[11] > 1 and limit <= len(data) and data[end-1] == 0, "newc extent")
        name = data[pos+110:end-1].decode()
        require(name not in entries and "\0" not in name and
                not {"", ".", ".."}.intersection(name.split("/")), "invalid path")
        entries[name] = (data[pos:limit], data[start:start+h[6]], h)
        pos = limit
        if name == "TRAILER!!!":
            require(not h[6] and not data[pos:].strip(b"\0"), "unexpected extra archive")
            return entries


PREFIX = "lib/modules/"


def modules(entries):
    for name in ("lib", "lib/modules"):
        require(stat.S_ISDIR(entries[name][2][1]), "module directory")
    result = {}
    for path, (_, data, h) in entries.items():
        if path.startswith(PREFIX):
            name = path[len(PREFIX):]
            require(stat.S_ISREG(h[1]) and "/" not in name, "non-flat module tree")
            result[name] = data
    return result


def replace(base, source):
    # The staging tree uses host hardlinks. Issue independent inode numbers
    # and link counts for these regular files in the merged archive.
    ino = max(v[2][0] for v in base.values())
    output = bytearray()
    for path, (raw, _, _) in base.items():
        if path.startswith(PREFIX):
            continue
        output.extend(raw)
        if path == "lib/modules":
            for name in sorted(source):
                if name.startswith(PREFIX):
                    ino += 1
                    record = bytearray(source[name][0])
                    record[6:14] = f"{ino:08x}".encode()
                    record[38:46] = b"00000001"
                    output.extend(record)
    output.extend(bytes(-len(output) % 512))
    return bytes(output)


def simulate(rom, ack, xm, inspect_fixture=None):
    parent = (rom/"vbmeta.img").read_bytes()
    for name in ("dtbo", "init_boot"):
        payload((rom/(name+".img")).read_bytes(), name, parent)
    original = payload((rom/"vendor_boot.img").read_bytes(), "vendor_boot", parent)
    _, platform, recovery, _, _ = split_vendor(original)
    base = newc(lz4(platform))
    rescue = newc(lz4(recovery))
    require(not any(k.startswith(PREFIX) or k in ("lib", "lib/modules")
                    for k in rescue), "recovery shadows platform modules")
    reference = modules(base)
    boot = (ack/"boot-v4.unsigned.test").read_bytes()
    check_boot(boot, "boot")
    require(len(boot) <= (64 << 20)-69632, "boot budget")
    report = dict(flashable=False, boot_bytes=len(boot), profiles={},
                  recovery_sha256=sha256(recovery).hexdigest())
    try:
        payload((rom/"boot.img").read_bytes(), "boot")
    except ValueError as error:
        report["reference_boot_error"] = str(error)
    for profile in ("standard", "ISE"):
        work = xm/("test-"+profile)
        meta = json.loads((work/"partition-plan/manifest.json").read_text())
        require(meta["profile"] == profile, "profile")
        staged = newc(lz4((work/"modules.cpio.lz4").read_bytes()))
        files = modules(staged)
        replay(files, meta)
        fixture = repack(original, lz4(replace(base, staged), False))
        restored = newc(lz4(split_vendor(fixture)[1]))
        def keep(entries):
            return {k:v[0] for k,v in entries.items() if not k.startswith(PREFIX)}
        require(keep(base) == keep(restored) and modules(restored) == files, "readback")
        replay(modules(restored), meta)
        row = dict(vendor_boot_bytes=len(fixture), sha256=sha256(fixture).hexdigest())
        for context, suffix in (("vendor_ramdisk", ""), ("recovery", ".recovery")):
            requested = list(map(key, reference["modules.load"+suffix].decode().splitlines()))
            order = meta["load"][context]
            row[context] = dict(unique=len(set(requested)), duplicates=len(requested)-len(set(requested)),
                                loaded=len(order), missing=sorted(set(requested)-set(order)))
        report["profiles"][profile] = row
        if inspect_fixture:
            inspect_fixture(profile, work, fixture)
    require(len({v["sha256"] for v in report["profiles"].values()}) == 2, "profile reuse")
    return report


if __name__ == "__main__":
    print(json.dumps(simulate(*map(Path, sys.argv[1:])), indent=2))
