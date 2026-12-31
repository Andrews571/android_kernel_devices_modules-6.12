# SPDX-License-Identifier: GPL-2.0-only
"""Offline consistency checks for Malachite fixtures, never a trust or boot verdict."""
from hashlib import sha256
from pathlib import Path
import struct


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def aligned(size, page=4096):
    return (size + page - 1) // page * page


def check_boot(data, name):
    magic, kernel, ramdisk, _, header = struct.unpack_from("<8s4I", data)
    require(magic == b"ANDROID!" and header == 1584 and
            struct.unpack_from("<I", data, 40)[0] == 4, "boot v4 header")
    require(name in ("boot", "init_boot") and
            ((kernel > 0 and ramdisk == 0) if name == "boot" else
             (kernel == 0 and ramdisk > 0)), "kernel/ramdisk ownership")
    sig, = struct.unpack_from("<I", data, 1580)
    require(len(data) == 4096 + sum(map(aligned, (kernel, ramdisk, sig))), "boot v4 extent")


def hash_descriptors(meta):
    require(len(meta) >= 256 and meta[:4] == b"AVB0", "vbmeta header")
    auth, aux = struct.unpack_from(">QQ", meta, 12)
    start, length = struct.unpack_from(">QQ", meta, 96)
    require(start + length <= aux and 256 + auth + aux <= len(meta), "auxiliary extent")
    pos = 256 + auth + start
    end = pos + length
    result = {}
    while pos < end:
        require(end - pos >= 16, "descriptor header")
        tag, size = struct.unpack_from(">QQ", meta, pos)
        pos += 16
        require(size % 8 == 0 and size <= end - pos, "descriptor extent")
        d = meta[pos:pos+size]
        pos += size
        if tag != 2:
            continue
        require(size >= 116 and d[8:40].rstrip(b"\0") == b"sha256", "expected SHA256")
        n, s, h = struct.unpack_from(">III", d, 40)
        require(n and h == 32 and aligned(116+n+s+h, 8) == size, "hash fields")
        key = d[116:116+n].decode("ascii")
        require(key not in result, "duplicate hash descriptor")
        result[key] = (int.from_bytes(d[:8], "big"), d[116+n:116+n+s], d[116+n+s:116+n+s+h])
    return result


def payload(image, name, parent=None):
    """Check embedded hash and optional direct parent hash. No key authentication."""
    require(len(image) >= 64, "short image")
    magic, major, _, original, pos, size = struct.unpack_from(">4sIIQQQ", image, len(image)-64)
    require(magic == b"AVBf" and major == 1 and 0 < original <= pos and
            pos + size <= len(image)-64, "footer extent")
    data = image[:original]
    for source in [image[pos:pos+size]] + ([] if parent is None else [parent]):
        entries = hash_descriptors(source)
        require(name in entries, "missing hash for " + name)
        declared, salt, digest = entries[name]
        require(declared == original, f"{name}: descriptor {declared} != footer {original}")
        require(sha256(salt + data).digest() == digest, name + " hash mismatch")
    if name in ("boot", "init_boot"):
        check_boot(data, name)
    return data


def split_vendor(data):
    magic, version, page, _, _, size = struct.unpack_from("<8s5I", data)
    header, dt, _, total, count, stride, config = struct.unpack_from("<IIQ4I", data, 2096)
    require((magic, version, page, header, total, count, stride) ==
            (b"VNDRBOOT", 4, 4096, 2128, 216, 2, 108), "expected platform + recovery")
    dtpos = page + aligned(size)
    table = dtpos + aligned(dt)
    require(dt and table + page + aligned(config) == len(data), "vendor v4 extent")
    parts = []
    cursor = 0
    for index, role in enumerate((1, 2)):
        length, offset, kind = struct.unpack_from("<III", data, table + index*stride)
        require(kind == role and length and offset == cursor and offset+length <= size,
                "fragment order or extent")
        parts.append(data[page+offset:page+offset+length])
        cursor += length
    require(cursor == size, "unclaimed ramdisk bytes")
    return data[:page], *parts, data[dtpos:table], data[table:]


def repack(original, platform):
    head, _, rescue, dt, tail = split_vendor(original)
    head, tail = bytearray(head), bytearray(tail)
    size = len(platform) + len(rescue)
    struct.pack_into("<I", head, 24, size)
    struct.pack_into("<I", tail, 0, len(platform))
    struct.pack_into("<I", tail, 112, len(platform))
    rebuilt = bytes(head) + platform + rescue + bytes(aligned(size)-size) + dt + bytes(tail)
    require(len(rebuilt) <= (64 << 20) - 69632, "vendor_boot test budget")
    require(split_vendor(rebuilt)[1:4] == (platform, rescue, dt), "fragment readback")
    return rebuilt


def key(name):
    require(name.endswith(".ko") and Path(name).name == name, "invalid module filename")
    return name[:-3].replace("-", "_")


def replay(files, manifest):
    require(manifest["flashable"] is False, "test manifests only")
    expected = {Path(k).name: v for k,v in manifest["sha256"].items()
                if k.startswith("vendor_ramdisk/")}
    actual = {n: sha256(b).hexdigest() for n,b in files.items() if n.endswith(".ko")}
    require(actual and actual == expected, "wrong module bytes or profile")
    deps = {}
    for row in files["modules.dep"].decode().splitlines():
        filename, values = row.split(":", 1)
        require(filename in actual and filename not in deps, "invalid depmod entry")
        deps[filename] = set(values.split())
    require(deps.keys() == actual.keys(), "incomplete depmod inventory")
    union = set()
    for context, suffix in (("vendor_ramdisk", ""), ("recovery", ".recovery")):
        order = files["modules.load"+suffix].decode().splitlines()
        require(order and list(map(key, order)) == manifest["load"][context], "order " + context)
        seen = set()
        for n in order:
            require(n in deps and n not in seen and deps[n] <= seen, context + " provider " + n)
            seen.add(n)
        union.update(seen)
    require(union == actual.keys(), "orphan modules")
