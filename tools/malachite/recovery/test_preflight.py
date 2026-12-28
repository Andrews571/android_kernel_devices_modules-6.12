# SPDX-License-Identifier: GPL-2.0
"""Host tests. No USB device, privileged commands or external downloads."""
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import preflight as p


class Tests(unittest.TestCase):
    def test_transport(self):
        with tempfile.TemporaryDirectory() as tmp:
            adb = Path(tmp) / "adb"
            adb.touch()
            with patch("preflight.subprocess.run") as run:
                run.return_value.stdout = b"slots=2\r\nro.serialno=redacted\ncurrent=0\n"
                data = p.inventory(adb)
                args, kwargs = run.call_args
                self.assertEqual(args[0][1:], ["-d", "shell", "sh"])
                self.assertNotIn("ro.serialno", data)
                self.assertEqual(data["current"], "0")
                self.assertIsNone(data["active"])
                script = kwargs["input"]
            subprocess.run(["sh", "-n"], input=script, check=True)
            for cmd in p.QUERIES.values():
                self.assertRegex(cmd, r"^(getprop [a-z._]+|uname -r|getconf PAGESIZE|bootctl (get-[a-z-]+|is-slot-[a-z-]+ [01]))$")
            simulated = b"bootctl() { echo 0; return 70; }\ngetprop() { echo unavailable; }\n"
            output = subprocess.check_output(["sh"], input=simulated + script)
            self.assertIn(b"slot0.bootable=0", output)
            self.assertNotIn(b"current=", output)

    def test_review(self):
        data = dict.fromkeys(p.QUERIES, "1")
        data.update({"ro.product.device": "malachite", "ro.product.vendor.device": "malachite",
                     "ro.board.platform": "mt6878", "ro.boot.slot_suffix": "_b",
                     "ro.boot.flash.locked": "0", "ro.boot.verifiedbootstate": "orange",
                     "ro.virtual_ab.enabled": "true", "slots": "2", "pages": "4096", "merge": "none"})
        self.assertEqual(p.review(data), [])
        for key, value in (("merge", "merging"), ("merge", "snapshotted"), ("active", "0"),
                           ("ro.boot.slot_suffix", "_a"), ("slot0.marked-successful", "0"),
                           ("ro.boot.flash.locked", "1"), ("ro.product.device", "other")):
            self.assertTrue(p.review({**data, key: value}))
        for key in data:
            self.assertTrue(p.review({**data, key: None}))

    def test_images(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.assertEqual(len(p.inspect_images(folder)), 15)
            for name in p.FIXED + p.DYNAMIC + ["super"]:
                with self.assertRaises(ValueError):
                    p.header(name, bytes(8192), 8192)
            raw = bytearray(8192)
            raw[:8] = b"ANDROID!"
            struct.pack_into("<I", raw, 8, 4096)
            struct.pack_into("<I", raw, 20, 1584)
            struct.pack_into("<I", raw, 40, 4)
            (folder / "boot.img").write_bytes(raw)
            self.assertEqual(p.inspect_images(folder)["boot"]["bytes"], 8192)
            with self.assertRaises(ValueError):
                p.header("init_boot", raw, len(raw))
            with self.assertRaises(ValueError):
                p.header("boot", raw, 4096)
            raw[:8] = b"VNDRBOOT"
            for offset, value in ((8, 4), (12, 4096), (24, 8192), (2096, 2128), (2100, 8192)):
                struct.pack_into("<I", raw, offset, value)
            with self.assertRaises(ValueError):
                p.header("vendor_boot", raw, len(raw))
            self.assertEqual(p.header("vendor_boot", raw, 20480), "header only")


if __name__ == "__main__":
    unittest.main()
