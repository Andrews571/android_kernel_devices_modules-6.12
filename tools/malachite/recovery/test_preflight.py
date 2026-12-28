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
                run.return_value.stdout = b"slots=2\r\nro.serialno=redacted\ncurrent=0\nro.malachite.source.device=owner/private@abcd123-dirty\n"
                data = p.inventory(adb)
                args, kwargs = run.call_args
                self.assertEqual(args[0][1:], ["-d", "shell", "sh"])
                self.assertNotIn("ro.serialno", data)
                self.assertEqual(data["current"], "0")
                self.assertIsNone(data["active"])
                self.assertEqual(data["ro.malachite.source.device"], "abcd123-dirty")
                script = kwargs["input"]
            subprocess.run(["sh", "-n"], input=script, check=True)
            for cmd in p.QUERIES.values():
                self.assertRegex(cmd, r"^(getprop [a-z._]+|uname -r|getconf PAGESIZE|bootctl (get-[a-z-]+|is-slot-[a-z-]+ [01]))$")
            simulated = b"bootctl() { echo 0; return 70; }\ngetprop() { echo unavailable; }\n"
            output = subprocess.check_output(["sh"], input=simulated + script)
            self.assertIn(b"slot0.bootable=0", output)
            self.assertNotIn(b"current=", output)

    def test_review(self):
        data = dict.fromkeys(set(p.QUERIES) - set(p.OPTIONAL), "1")
        data.update({"ro.product.device": "malachite", "ro.product.vendor.device": "malachite",
                     "ro.board.platform": "mt6878", "ro.boot.slot_suffix": "_b",
                     "ro.boot.flash.locked": "0", "ro.boot.verifiedbootstate": "orange",
                     "ro.virtual_ab.enabled": "true", "slots": "2", "pages": "4096", "merge": "none"})
        self.assertEqual(p.review(data), [])
        for key, value in (("merge", "merging"), ("merge", "snapshotted"), ("active", "0"),
                           ("ro.boot.slot_suffix", "_a"), ("slot0.marked-successful", "0"),
                           ("ro.boot.flash.locked", "1"), ("ro.product.device", "other"), ("ro.product.bootimage.device", "other")):
            self.assertTrue(p.review({**data, key: value}))
        for key in data:
            self.assertTrue(p.review({**data, key: None}))

    def test_ota(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ota.zip"
            prefix = struct.pack(">4sQQI", b"CrAU", 2, 8, 4) + b"manifest"
            body = prefix + b"test" + bytes(1048600)
            def b64(data):
                return p.base64.b64encode(p.hashlib.sha256(data).digest()).decode()

            def package(extra="", device="malachite", data=body, bad=False):
                with p.zipfile.ZipFile(path, "w") as archive:
                    archive.writestr("META-INF/com/android/metadata",
                                     f"ota-type=AB\npre-device={device}\npost-build-incremental=demo\n{extra}")
                    archive.writestr("payload_properties.txt",
                                     f"FILE_HASH={b64(body)}\nFILE_SIZE={len(body)}\n"
                                     f"METADATA_HASH={b64(body if bad else prefix)}\nMETADATA_SIZE={len(prefix)}\n")
                    archive.writestr("payload.bin", data)
                return p.hashlib.sha256(path.read_bytes()).hexdigest()

            digest = package()
            self.assertFalse(p.inspect_ota(path, digest)[1])
            self.assertTrue(p.inspect_ota(path)[1])
            with self.assertRaises(ValueError):
                p.inspect_ota(path, "0" * 64)
            for case in (dict(extra="pre-build-incremental=older"), dict(extra="ota-wipe=yes"),
                         dict(extra="ota-downgrade=yes"), dict(device="other"), dict(bad=True),
                         dict(data=body[:-1]), dict(data=body[:-1] + b"x"), dict(extra="ota-type=AB")):
                with self.assertRaises(ValueError):
                    p.inspect_ota(path, package(**case))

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
