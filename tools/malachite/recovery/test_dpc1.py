# SPDX-License-Identifier: GPL-2.0-only
"""Synthetic input tests only. Never consume local ROM or signing data on CI."""
import copy
import unittest
from unittest.mock import patch

from test_image_set import record, reference
from replay_vendor import bind_dpc1, generic_ramdisk, newc
from reference_set import consistent


class DpcReplay(unittest.TestCase):
    def setUp(self):
        self.ids = {key: key*2 for key in ("fragment","vendor_dlkm","boot","system_dlkm")}
        seq = ["ffa_v11","mdp","mtk_dpc","cpq","mi_memory"]
        self.ci = dict(profile="standard", flashable=False, baseline="JOINT",
                       load={"vendor_ramdisk":seq, "recovery":seq.copy()},
                       pending_vendor=[], dpc={"dependencies":["mdp"]}, **self.ids)

    def manifest(self):
        return dict({k:v for k,v in self.ci.items() if k not in ("boot","system_dlkm")},
                    variant="DPC1-JOINT", sha256={})

    def test_wrong_build_or_profile(self):
        meta = self.manifest()
        bind_dpc1(meta,self.ci,"standard",self.ids)
        for name in self.ids:
            with self.subTest(name=name), self.assertRaises(ValueError):
                bind_dpc1(meta,self.ci,"standard",dict(self.ids,**{name:"different"}))
        with self.assertRaises(ValueError):
            bind_dpc1(meta,self.ci,"ISE",self.ids)
        with self.assertRaises(ValueError):
            bind_dpc1(dict(meta,variant="STORAGE-JOINT"),self.ci,"standard",self.ids)
        with self.assertRaises(ValueError):
            bind_dpc1(dict(meta,flashable=True),self.ci,"standard",self.ids)

    def test_exclusive_driver_and_order(self):
        for role in self.ci["load"]:
            for name in ("mtk_vdisp_v2","mtk_dpc_v2","ffa_v10","mdp","mi_memory"):
                with self.subTest(role=role,name=name), self.assertRaises(ValueError):
                    ci = copy.deepcopy(self.ci)
                    seq = ci["load"][role]
                    if name in seq:
                        seq.remove(name)
                    if name != "mi_memory":
                        seq.append(name)
                    bind_dpc1(dict(self.manifest(),load=ci["load"]),ci,"standard",self.ids)

    def test_dev_duplication_scoped_to_generic_ramdisk(self):
        dev = record("dev",mode=0o40755)
        end = record("TRAILER!!!")
        self.assertIn("dev",newc(dev+dev+end,init_archive=True))
        with self.assertRaises(ValueError):
            newc(dev+dev+end)
        for extra in (record("dev",mode=0o40700), record("dev",b"not empty"),
                      record("init")*2, record("lib",mode=0o40755)*2):
            with self.assertRaises(ValueError):
                newc(dev+extra+end,init_archive=True)

    def test_generic_overlay(self):
        import struct
        raw = reference()[:8192]
        struct.pack_into("<II",raw,8,0,1)
        init = record("init",b"binary",0o100750)
        end = record("TRAILER!!!")
        with patch("replay_vendor.lz4",return_value=init+end):
            self.assertIn("init",generic_ramdisk(raw))
        for contents in (record("init",b"data"),init+record("lib"),
                         init+record("lib/modules/modules.load"),end):
            with patch("replay_vendor.lz4",return_value=contents+end), self.assertRaises(ValueError):
                generic_ramdisk(raw)

    def test_signature_and_payload_are_independent(self):
        valid = dict(signature_valid=True,flags=0,parent_key_matches=True)
        row = dict(same_backup=True,root_matches=True,payload_hash_consistent=True)
        def ok(a,b):
            return consistent(dict(metadata={"boot":a},partitions={"boot":b}))
        self.assertTrue(ok(valid,row))
        for key in valid:
            self.assertFalse(ok(dict(valid,**{key:2 if key=="flags" else False}),row))
        for key in row:
            self.assertFalse(ok(valid,dict(row,**{key:False})))

    def test_kernel_and_module_release(self):
        from replay_vendor import verify_release
        kernel = bytearray(128)
        kernel[56:60] = b"ARM\x64"
        kernel.extend(b"Linux version 6.12-test (builder) ")
        elf = b"\x7fELF\x02\x01"+bytes(12)+b"\xb7\x00\0vermagic=6.12-test SMP\0"
        boot = reference()[:8192]
        with patch("replay_vendor.lz4", return_value=kernel):
            self.assertEqual(verify_release(boot, {"dpc.ko":elf}, "6.12-test"), 1)
            for wrong in (elf.replace(b"6.12-test",b"6.12-test2"),elf.replace(b"\xb7",b"\x3e")):
                with self.assertRaises(ValueError):
                    verify_release(boot, {"dpc.ko":wrong}, "6.12-test")
            with self.assertRaises(ValueError):
                verify_release(boot, {"dpc.ko":elf}, "6.12")
