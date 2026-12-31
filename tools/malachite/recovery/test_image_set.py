# SPDX-License-Identifier: GPL-2.0-only
import hashlib
import struct
import unittest

from image_set import check_boot, payload, repack, replay, split_vendor
from replay_vendor import modules, newc, replace


def record(name, data=b"", mode=0o100644):
    fields = [7, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(name)+1, 0]
    raw = b"070701" + b"".join(b"%08x" % n for n in fields) + name.encode() + b"\0"
    return raw + bytes(-len(raw) % 4) + data + bytes(-len(data) % 4)


def reference():
    data = bytearray(8192)
    struct.pack_into("<8s4I", data, 0, b"ANDROID!", 1, 0, 0, 1584)
    struct.pack_into("<I", data, 40, 4)
    meta = bytearray(256+16+152)
    meta[:4] = b"AVB0"
    struct.pack_into(">Q", meta, 20, 168)
    struct.pack_into(">Q", meta, 104, 168)
    struct.pack_into(">QQQ32sIII", meta, 256, 2, 152, len(data), b"sha256", 4, 0, 32)
    meta[-36:] = b"boot" + hashlib.sha256(data).digest()
    footer = struct.pack(">4sIIQQQ28x", b"AVBf", 1, 0, len(data), len(data), len(meta))
    return data + meta + footer


class Layout(unittest.TestCase):
    def test_hash_and_size(self):
        img = reference()
        self.assertEqual(payload(img, "boot", img[8192:]), img[:8192])
        for offset in (4096, 8192+272+6, 8192+104+6, -45, -29):
            bad = img.copy()
            bad[offset] ^= 1
            with self.assertRaises(ValueError):
                payload(bad, "boot")
        parent = img[8192:]
        parent[276] ^= 1
        with self.assertRaises(ValueError):
            payload(img, "boot", parent)
        with self.assertRaises(ValueError):
            check_boot(img[:8192], "init_boot")

    def test_two_fragments(self):
        data = bytearray(4*4096)
        struct.pack_into("<8s5I", data, 0, b"VNDRBOOT", 4, 4096, 0, 0, 6)
        struct.pack_into("<IIQ4I", data, 2096, 2128, 7, 0, 216, 2, 108, 0)
        data[4096:4102] = b"abcREC"
        data[8192:8199] = b"DT-test"
        table = 3*4096
        struct.pack_into("<III", data, table, 3, 0, 1)
        struct.pack_into("<III", data, table+108, 3, 3, 2)
        out = repack(data, b"x"*5000)
        self.assertEqual(split_vendor(out)[2:4], (b"REC", data[8192:table]))
        for offset in (24, 2112, 2116, table+4, table+112, table+116):
            bad = data.copy()
            bad[offset] ^= 1
            with self.assertRaises(ValueError):
                split_vendor(bad)

    def test_newc(self):
        prefix = record("lib", mode=0o40755) + record("lib/modules", mode=0o40755)
        tail = record("TRAILER!!!")
        base = newc(prefix+record("lib/modules/old.ko", b"old")+record("init", b"ok")+tail)
        src = newc(prefix+record("lib/modules/new.ko", b"new")+tail)
        out = newc(replace(base, src))
        self.assertEqual(out["init"], base["init"])
        self.assertEqual(modules(out), {"new.ko": b"new"})
        for bad in (prefix+prefix+tail, record("../escape")+tail, tail+b"extra", prefix[:-1]):
            with self.assertRaises(ValueError):
                newc(bad)

    def test_no_resident_recovery_providers(self):
        files = {"a.ko": b"a", "b.ko": b"b", "modules.dep": b"a.ko:\nb.ko: a.ko\n",
                 "modules.load": b"a.ko\n", "modules.load.recovery": b"a.ko\nb.ko\n"}
        meta = dict(flashable=False, load=dict(vendor_ramdisk=["a"], recovery=["a","b"]),
                    sha256={"vendor_ramdisk/lib/modules/"+n:hashlib.sha256(files[n]).hexdigest()
                            for n in ("a.ko","b.ko")})
        replay(files, meta)
        with self.assertRaises(ValueError):
            replay({**files, "a.ko":b"other"}, meta)
        files["modules.load.recovery"] = b"b.ko\n"
        meta["load"]["recovery"] = ["b"]
        with self.assertRaises(ValueError):
            replay(files, meta)

    def test_padded_metadata(self):
        from reference_set import padded_match
        saved = dict(bytes=8192, sha256=hashlib.sha256(b"AVB0"+bytes(8188)).hexdigest())
        self.assertTrue(padded_match(b"AVB0", saved))
        self.assertFalse(padded_match(b"AVB0x", saved))
        with self.assertRaises(ValueError):
            padded_match(bytes(8193), saved)

    def test_partition_walk(self):
        from pathlib import Path
        import runpy
        walk = runpy.run_path(str(Path(__file__).resolve().parents[1]/"consolidate.py"))["walk"]
        graph = {"a":set(), "b":{"a"}, "c":{"b"}}
        self.assertEqual(walk(["c"], graph, {"a", "b"}), set(graph))
        for order in (["a","c"], ["a","b","a"], ["c","b","a"]):
            with self.assertRaises(ValueError):
                walk(order, graph)

    def test_single_dlkm_replacement(self):
        from pathlib import Path
        import runpy
        swap = runpy.run_path(str(Path(__file__).resolve().parents[1]/"display-layout.py"))["with_fragment"]
        raw = bytearray(5*4096)
        struct.pack_into("<8s5I", raw, 0, b"VNDRBOOT", 4, 4096, 0, 0, 3)
        struct.pack_into("<IIQ4I", raw, 2096, 2128, 2, 0, 108, 1, 108, 3)
        raw[4096:4099] = b"old"
        raw[8192:8194] = b"dt"
        raw[16384:16387] = b"cfg"
        struct.pack_into("<III32s", raw, 12288, 3, 0, 3, b"modules")
        large = b"m"*8200
        new = swap(raw, b"old", large)
        self.assertEqual(swap(new, large, b"old"), raw)
        with self.assertRaises(ValueError):
            swap(raw, b"bad", large)
        raw[12296] = 2
        with self.assertRaises(ValueError):
            swap(raw, b"old", large)
