#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Run negative packaging tests in temporary copies of the pinned reference."""
from pathlib import Path
import runpy
import shutil
import sys
import tempfile


def main(ack, stock):
    check = runpy.run_path(str(Path(__file__).with_name("check-packaging.py")))["check_memory"]
    check(stock, ack, reference=True)
    cases = {"old release": "expected 6.12.", "duplicate": "exactly one",
             "order": "after ZRAM", "missing": "exactly one",
             "mixed": "expected 6.1.166", "truncated": "AArch64", "architecture": "AArch64"}
    for case, expected in cases.items():
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for folder in ("vendor_ramdisk", "system_dlkm"):
                (root / folder).mkdir()
                for name in ("zram.ko", "zsmalloc.ko"):
                    shutil.copyfile(stock / folder / name, root / folder / name)
            for label in ("vendor_ramdisk", "system", "recovery"):
                src = stock / ("modules.load." + label)
                shutil.copyfile(src, root / src.name)
            path = root / "modules.load.recovery"
            lines = path.read_text().splitlines()
            ko = root / "system_dlkm/zram.ko"
            if case == "duplicate":
                lines.append("zram.ko")
            elif case == "order":
                i, j = lines.index("zram.ko"), lines.index("zsmalloc.ko")
                lines[i], lines[j] = lines[j], lines[i]
            elif case == "missing":
                lines.remove("zram.ko")
            elif case == "mixed":
                shutil.copyfile(root / "vendor_ramdisk/zram.ko", ko)
            elif case == "truncated":
                ko.write_bytes(b"")
            elif case == "architecture":
                data = bytearray(ko.read_bytes())
                data[18:20] = (62).to_bytes(2, "little")
                ko.write_bytes(data)
            path.write_text("\n".join(lines) + "\n")
            try:
                check(root, ack, reference=case != "old release")
            except ValueError as exc:
                if expected not in str(exc):
                    raise
                print("Rejected", case)
            else:
                raise AssertionError(f"unexpected acceptance: {case}")
    print(f"Memory packaging negative tests: {len(cases)}/{len(cases)} (100%)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Usage: test-memory-packaging.py ACK_METADATA FMIUI_PREBUILTS")
    main(Path(sys.argv[1]), Path(sys.argv[2]))
