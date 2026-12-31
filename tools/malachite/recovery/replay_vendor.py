# SPDX-License-Identifier: GPL-2.0-only
"""Private, in-memory OxygenOS layout rehearsal. Only JSON leaves the process."""
from hashlib import sha256
import json
import re
from pathlib import Path
import stat
import subprocess
import sys

from image_set import aligned, check_boot, key, payload, repack, replay, require, split_vendor


def lz4(data, decode=True):
    return subprocess.run(["lz4", "-dc" if decode else "-lc"], input=data,
                          stdout=subprocess.PIPE, check=True).stdout


def newc(data, *, init_archive=False):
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
        # Android's generic ramdisk can list dev twice with distinct inode IDs.
        # Only tolerate identical empty directory metadata in this read-only view.
        if init_archive and name == "dev" and name in entries:
            require(stat.S_ISDIR(h[1]) and not h[6] and entries[name][2][1:] == h[1:],
                    "conflicting dev directory")
        else:
            require(name not in entries, "duplicate archive entry")
        require("\0" not in name and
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


def generic_ramdisk(data):
    check_boot(data, "init_boot")
    size = int.from_bytes(data[12:16], "little")
    entries = newc(lz4(data[4096:4096+size]), init_archive=True)
    require("init" in entries and stat.S_ISREG(entries["init"][2][1])
            and entries["init"][2][1] & 0o111 and entries["init"][1], "generic init")
    require(not any(k == "lib" or k == "lib/modules" or k.startswith(PREFIX)
                    for k in entries), "generic ramdisk shadows modules")
    return entries


def verify_release(boot, files, release):
    check_boot(boot, "boot")
    size = int.from_bytes(boot[8:12], "little")
    image = lz4(boot[4096:4096+size])
    require(image[56:60] == b"ARM\x64", "not an ARM64 Image")
    versions = set(re.findall(rb"Linux version ([^ \x00\n]+) ", image))
    require(versions == {release.encode("ascii")}, "ACK release mismatch")
    tag = b"\0vermagic="+release.encode("ascii")+b" "
    count = 0
    for name, data in files.items():
        if name.endswith(".ko"):
            require(data[:6] == b"\x7fELF\x02\x01" and data[18:20] == b"\xb7\x00"
                    and tag in data, "module release or architecture "+name)
            count += 1
    require(count > 0, "missing first-stage modules")
    return count


def bind_dpc1(meta, record, profile, digests):
    require(meta["variant"] == "DPC1-JOINT" and record["profile"] == profile
            and record["flashable"] is False and record["baseline"] == "JOINT",
            "wrong DPC1 profile")
    require({k:v for k,v in meta.items() if k not in ("sha256","variant")} ==
            {k:v for k,v in record.items() if k not in ("boot","system_dlkm")},
            "different CI report")
    require(set(digests) == {"boot","system_dlkm","vendor_dlkm","fragment"} and
            all(record[k] == v for k,v in digests.items()), "CI payload mismatch")
    require(not record["pending_vendor"], "pending vendor dependencies")
    for role in ("vendor_ramdisk","recovery"):
        seq = record["load"][role]
        require({"mtk_dpc","ffa_v11","cpq","mi_memory"} <= set(seq) and
                not {"mtk_dpc_v2","mtk_vdisp_v2","ffa_v10"}.intersection(seq) and
                set(record["dpc"]["dependencies"]) <= set(seq[:seq.index("mtk_dpc")]),
                "DPC1 provider order")


def simulate(rom, ack, xm, inspect_fixture=None, reports=None):
    parent = (rom/"vbmeta.img").read_bytes()
    for name in ("dtbo", "init_boot"):
        data = payload((rom/(name+".img")).read_bytes(), name, parent)
        if name == "init_boot" and reports is not None:
            generic_ramdisk(data)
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
        fragment = (work/"modules.cpio.lz4").read_bytes()
        if reports is not None:
            ci = json.loads((reports/"DPC1-JOINT"/(profile+".json")).read_text())
            bind_dpc1(meta, ci, profile, {
                "boot": sha256(boot).hexdigest(),
                "system_dlkm": sha256((ack/"system_dlkm.lz4.test").read_bytes()).hexdigest(),
                "vendor_dlkm": sha256((work/"partition-plan/vendor_dlkm.lz4.img").read_bytes()).hexdigest(),
                "fragment": sha256(fragment).hexdigest()})
        else:
            require("variant" not in meta, "provide the matching combined reports")
        staged = newc(lz4(fragment))
        files = modules(staged)
        replay(files, meta)
        fixture = repack(original, lz4(replace(base, staged), False))
        _, rebuilt, rescue_copy, dt_copy, tail = split_vendor(fixture)
        require(rescue_copy == recovery and dt_copy == split_vendor(original)[3]
                and tail[116:] == split_vendor(original)[4][116:], "recovery or DT changed")
        restored = newc(lz4(rebuilt))
        def keep(entries):
            return {k:v[0] for k,v in entries.items() if not k.startswith(PREFIX)}
        require(keep(base) == keep(restored) and modules(restored) == files, "readback")
        replay(modules(restored), meta)
        row = dict(vendor_boot_bytes=len(fixture), sha256=sha256(fixture).hexdigest())
        if reports is not None:
            row["release"] = ci["dpc"]["release"]
            row["release_checked"] = verify_release(boot, files, row["release"])
        for context, suffix in (("vendor_ramdisk", ""), ("recovery", ".recovery")):
            requested = list(map(key, reference["modules.load"+suffix].decode().splitlines()))
            order = meta["load"][context]
            row[context] = dict(unique=len(set(requested)), duplicates=len(requested)-len(set(requested)),
                                loaded=len(order), missing=sorted(set(requested)-set(order)))
        report["profiles"][profile] = row
        if inspect_fixture:
            inspect_fixture(profile, work, fixture)
    require(len({v["sha256"] for v in report["profiles"].values()}) == 2, "profile reuse")
    if reports is not None:
        report.update(variant="DPC1-JOINT", generic_init_checked=True,
                      recovery_preserved=True, dt_preserved=True)
    return report


if __name__ == "__main__":
    print(json.dumps(simulate(*map(Path, sys.argv[1:])), indent=2))
