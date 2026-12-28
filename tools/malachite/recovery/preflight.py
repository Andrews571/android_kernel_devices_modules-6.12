#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Read-only Malachite preflight. No restore, boot or flash functionality."""
import argparse
import base64
import zipfile
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import sys

PROPS = ("ro.product.device", "ro.product.vendor.device", "ro.board.platform",
         "ro.build.version.incremental", "ro.vendor.build.version.incremental",
         "ro.build.version.security_patch", "ro.boot.slot_suffix", "ro.boot.flash.locked",
         "ro.boot.verifiedbootstate", "ro.virtual_ab.enabled", "sys.boot_completed")
OPTIONAL = ("ro.product.system.device", "ro.product.bootimage.device",
            "ro.product.odm.device", "ro.boot.hardware", "ro.vendor.build.security_patch",
            "ro.malachite.source.device", "ro.malachite.source.kernel", "ro.malachite.source.vendor")
QUERIES = {p: "getprop " + p for p in PROPS + OPTIONAL}
QUERIES.update(kernel="uname -r", pages="getconf PAGESIZE",
               slots="bootctl get-number-slots", current="bootctl get-current-slot",
               active="bootctl get-active-boot-slot",
               merge="bootctl get-snapshot-merge-status")
for slot in (0, 1):
    for prop in ("bootable", "marked-successful"):
        QUERIES[f"slot{slot}.{prop}"] = f"bootctl is-slot-{prop} {slot}"
DYNAMIC = "system system_ext product vendor odm system_dlkm vendor_dlkm odm_dlkm".split()
FIXED = "boot init_boot vendor_boot dtbo vbmeta vbmeta_system vbmeta_vendor".split()


def inventory(adb):
    # One USB transport, one shell. No serial selection, user-supplied shell commands or logs.
    script = ""
    for key, cmd in QUERIES.items():
        # Some bootctl versions return nonzero for a valid false result.
        script += f"v=$({cmd} 2>/dev/null); rc=$?; "
        script += 'if [ "$rc" = 0 ]'
        if cmd.startswith("bootctl is-slot-"):
            script += ' || [ "$v" = 0 ]'
        script += f"; then printf '{key}=%s\\n' \"$v\"; fi\n"
    if adb.name.lower() not in ("adb", "adb.exe"):
        raise ValueError("expected Platform Tools adb")
    result = subprocess.run([str(adb.resolve(strict=True)), "-d", "shell", "sh"],
                            input=(script + "exit 0\n").encode(), stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, timeout=35, check=True)
    data = {}
    for line in result.stdout.decode("ascii", errors="replace").splitlines():
        key, _, value = line.partition("=")
        if key.startswith("ro.malachite.source."):
            # Return the revision only, never a private remote URL.
            match = re.fullmatch(r"[^@]+@([a-f0-9]{7,40}(?:-dirty)?(?:-unpublished)?)", value)
            if not match:
                continue
            value = match[1]
        if key in QUERIES and re.fullmatch(r"[A-Za-z0-9._+-]{1,128}", value):
            if key in data:
                raise ValueError("duplicate property")
            data[key] = value
    if not data:
        raise ValueError("empty inventory")
    return {key: data.get(key) for key in QUERIES}


def review(data):
    reasons = []
    for key, expected in (("ro.product.device", "malachite"),
                          ("ro.product.vendor.device", "malachite"),
                          ("ro.board.platform", "mt6878"), ("sys.boot_completed", "1"),
                          ("pages", "4096"), ("slots", "2"), ("merge", "none"),
                          ("ro.boot.flash.locked", "0")):
        if (data.get(key) or "").lower() != expected:
            reasons.append(key)
    if data.get("ro.boot.verifiedbootstate") != "orange":
        reasons.append("ro.boot.verifiedbootstate")
    if data.get("ro.virtual_ab.enabled") not in ("true", "false"):
        reasons.append("ro.virtual_ab.enabled")
    for key in ("ro.product.odm.device", "ro.product.bootimage.device"):
        if data.get(key) and data[key] != "malachite":
            reasons.append(key)
    current = data.get("current")
    if current not in ("0", "1"):
        reasons.append("current")
    else:
        if data.get("ro.boot.slot_suffix") != ("_a", "_b")[int(current)]:
            reasons.append("slot_suffix")
        if data.get("active") != current:
            reasons.append("active")
    for slot in (0, 1):
        for field in ("bootable", "marked-successful"):
            key = f"slot{slot}.{field}"
            if data.get(key) not in ("1", "yes", "true"):
                reasons.append(key)
    return sorted(set(reasons) | {k for k in QUERIES if k not in OPTIONAL and not data.get(k)})


def header(name, raw, size):
    if size < 4096 or len(raw) < 4096:
        raise ValueError(name + " truncated")
    def u32(off):
        return struct.unpack_from("<I", raw, off)[0]
    if name in ("boot", "init_boot"):
        limit = (64 if name == "boot" else 8) << 20
        if raw[:8] != b"ANDROID!" or u32(40) != 4 or size > limit or u32(20) != 1584:
            raise ValueError(name + " unexpected Android v4 header or size")
        if (name == "boot") != bool(u32(8)) or (name == "init_boot" and not u32(12)):
            raise ValueError(name + " unexpected kernel or ramdisk")
        if 4096 + sum((u32(i) + 4095) // 4096 * 4096 for i in (8, 12)) + u32(1580) > size:
            raise ValueError(name + " payload exceeds image")
    elif name == "vendor_boot":
        if raw[:8] != b"VNDRBOOT" or u32(8) != 4 or u32(12) != 4096 or size > 64 << 20:
            raise ValueError("vendor_boot v4 header or size")
        if u32(2096) != 2128 or not u32(24) or not u32(2100):
            raise ValueError("missing vendor ramdisk or DTB")
        if 4096 + sum((u32(i) + 4095) // 4096 * 4096 for i in (24, 2100, 2112, 2124)) > size:
            raise ValueError("vendor_boot payload exceeds image")
    elif name == "dtbo":
        magic, total, hdr, entry, count, start = struct.unpack_from(">6I", raw)
        if magic != 0xd7b7ab1e or hdr != 32 or entry < 32 or not count or not hdr <= start < start + count*entry <= total <= size:
            raise ValueError("DT table")
    elif name.startswith("vbmeta"):
        auth, aux = struct.unpack_from(">QQ", raw, 12)
        if raw[:4] != b"AVB0" or not auth or not aux or 256 + auth + aux > size:
            raise ValueError(name + " missing or truncated AVB metadata")
    elif u32(0) == 0xed26ff3a:
        if u32(12) != 4096 or not u32(16) or not u32(20):
            raise ValueError(name + " sparse header")
        return "sparse container only"
    elif name == "super":
        if len(raw) < 4100 or u32(4096) != 0x616c4467:
            raise ValueError("super geometry")
        return "super container only"
    elif u32(1024) != 0xe0f5e1e2 and raw[1080:1082] != b"\x53\xef":
        raise ValueError(name + " unknown filesystem")
    return "header only"


def inspect_images(folder):
    names = FIXED + (["super"] if (folder / "super.img").is_file() else DYNAMIC)
    report = {}
    for name in names:
        path = folder / (name + ".img")
        if not path.is_file() or path.is_symlink():
            report[name] = "missing or not a regular local image"
            continue
        size = path.stat().st_size
        with path.open("rb") as f:
            try:
                kind = header(name, f.read(8192), size)
            except ValueError as error:
                report[name] = str(error)
                continue
            f.seek(0)
            digest = hashlib.sha256()
            for block in iter(lambda: f.read(1024 * 1024), b""):
                digest.update(block)
        report[name] = dict(check=kind, bytes=size, sha256=digest.hexdigest())
    return report


def read_fields(archive, name):
    entry = archive.getinfo(name)
    if entry.file_size > 128 * 1024:
        raise ValueError("oversized metadata")
    fields = {}
    for line in archive.read(entry).decode("utf-8").splitlines():
        if not line.strip():
            continue
        key, sep, value = line.partition("=")
        if not sep or not key or key in fields:
            raise ValueError("ambiguous metadata")
        fields[key] = value
    return fields


def inspect_ota(path, expected=None):
    # Only an independent release digest can identify the downloaded ZIP.
    # Internal hashes check consistency, not authenticity or installation safety.
    if not path.is_file() or path.is_symlink():
        raise ValueError("expected local ZIP")
    issues = []
    with path.open("rb") as stream:
        digest = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
        actual = digest.hexdigest()
        if expected is None:
            issues.append("no independent SHA-256 supplied")
        elif actual != expected.lower():
            raise ValueError("ZIP digest mismatch")
        stream.seek(0)
        with zipfile.ZipFile(stream) as archive:
            files = archive.namelist()
            if len(set(files)) != len(files):
                raise ValueError("duplicate ZIP entries")
            meta = read_fields(archive, "META-INF/com/android/metadata")
            props = read_fields(archive, "payload_properties.txt")
            if meta.get("ota-type") != "AB" or "malachite" not in meta.get("pre-device", "").split("|"):
                raise ValueError("not a Malachite A/B OTA")
            if any(k in meta for k in ("pre-build", "pre-build-incremental", "ota-downgrade",
                                       "ota-wipe", "ota-retrofit-dynamic-partitions", "spl-downgrade")):
                raise ValueError("restricted or destructive OTA metadata")
            version = meta.get("post-build-incremental", "")
            if not re.fullmatch(r"[A-Za-z0-9._+-]{1,128}", version):
                raise ValueError("review OTA build identity")
            info = archive.getinfo("payload.bin")
            if not 24 < info.file_size <= (16 << 30) or info.file_size != int(props["FILE_SIZE"]):
                raise ValueError("payload size")
            with archive.open(info) as src:
                first = src.read(24)
                magic, major, length, sig = struct.unpack(">4sQQI", first)
                if magic != b"CrAU" or major != 2 or not length or 24 + length + sig >= info.file_size:
                    raise ValueError("payload header")
                if int(props["METADATA_SIZE"]) != 24 + length:
                    raise ValueError("metadata size")
                partial = hashlib.sha256(first)
                full = hashlib.sha256(first)
                remaining = length
                for chunk in iter(lambda: src.read(1024 * 1024), b""):
                    full.update(chunk)
                    if remaining:
                        partial.update(chunk[:remaining])
                        remaining -= min(remaining, len(chunk))
                for h, field in ((full, "FILE_HASH"), (partial, "METADATA_HASH")):
                    if base64.b64encode(h.digest()).decode() != props[field]:
                        raise ValueError("payload checksum")
    return {"zip_sha256": actual, "incremental": version, "payload_bytes": info.file_size,
            "installed_build_compared": False, "signature_verified": False}, issues


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--adb", type=Path, help="trusted local platform-tools adb executable")
    group.add_argument("--images", type=Path, help="extracted current ROM images, offline")
    group.add_argument("--ota", type=Path, help="offline A/B OTA ZIP inventory")
    parser.add_argument("--sha256", help="independent SHA-256 of the entire OTA ZIP")
    args = parser.parse_args()
    if args.sha256 and (not args.ota or not re.fullmatch(r"[a-fA-F0-9]{64}", args.sha256)):
        parser.error("--sha256 requires --ota and a 64-digit hex digest")
    result = {"flash_allowed": False, "recovery_verified": False}
    try:
        if args.adb:
            data = inventory(args.adb)
            result.update(device=data, review=review(data))
        elif args.ota:
            result["ota"], result["review"] = inspect_ota(args.ota, args.sha256)
        else:
            images = inspect_images(args.images)
            result.update(images=images, review=[n for n, v in images.items() if isinstance(v, str)])
    except (ValueError, KeyError, zipfile.BadZipFile, RuntimeError, struct.error):
        print("Incomplete or mismatched input. Stop and review the package or inventory.", file=sys.stderr)
        return 2
    except (OSError, subprocess.SubprocessError):
        print("Preflight incomplete. Check local paths, USB authorization and transport.", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 1 if result["review"] else 0


if __name__ == "__main__":
    sys.exit(main())
