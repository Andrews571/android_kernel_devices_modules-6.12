#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Offline packaging preflight. No image is written and no module is loaded."""
import argparse
import hashlib
from pathlib import Path
import re
import struct
import subprocess

ACK = {
    ".config": "3b8b5e1b0af92abfe35697a694c4b6665c9a265a20ed274d3712079419f600e8",
    "Module.symvers": "e16dc14737aa8fef5384e0b218df0585ae409849c0483e094c538bd488c9fb78",
}
REFERENCE = """adapter_class auth_battery battery_auth_class bq25960_charger
charger_class ds28e30_verify hardware_info i2c-mt65xx mcDrvModule-ffa mitee
mtk_charger_framework pd_single_cp_manager rpmb-mtk sc8541_charger slg_verify
spi-mt65xx stick_verify xhci-mtk-hcd-v2""".split()


def inspect(path):
    data = path.read_bytes()
    if data[:6] != b"\x7fELF\x02\x01" or struct.unpack_from("<H", data, 18)[0] != 183:
        raise ValueError(f"{path}: expected little-endian ELF64 AArch64")
    headers = subprocess.check_output(["readelf", "-SW", path], text=True)

    def section(name):
        pattern = r"\]\s+" + re.escape(name) + r"\s+PROGBITS\s+\w+\s+(\w+)\s+(\w+)"
        match = re.search(pattern, headers)
        if not match:
            raise ValueError(f"{path}: missing {name}")
        off, size = (int(x, 16) for x in match.groups())
        if not size or off + size > len(data):
            raise ValueError(f"{path}: invalid {name}")
        return data[off:off+size]

    info = dict(x.split("=", 1) for x in section(".modinfo").decode().split("\0") if "=" in x)
    if info["vermagic"].split()[0] != "6.1.115-android14-11-g15551c4b2ca8":
        raise ValueError(f"{path}: wrong FMIUI baseline")
    versions = {key.split(b"\0")[0].decode(): crc for crc, key in
                struct.iter_unpack("<Q56s", section("__versions"))}
    return info, versions


def check_config(ack, device):
    for name, expected in ACK.items():
        if hashlib.sha256((ack / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"unreviewed ACK metadata: {name}")
    config = set((ack / ".config").read_text().splitlines())
    required = """ARM64_4K_PAGES BLK_DEV_INITRD RD_LZ4 EXT4_FS EROFS_FS EROFS_FS_ZIP
        F2FS_FS F2FS_FS_COMPRESSION F2FS_FS_LZ4 BLK_DEV_DM DM_VERITY DM_DEFAULT_KEY
        DM_USER DM_SNAPSHOT SCSI_UFSHCD SCSI_UFSHCD_PLATFORM SCSI_UFS_CRYPTO
        BLK_INLINE_ENCRYPTION FS_ENCRYPTION FS_ENCRYPTION_INLINE_CRYPT FS_VERITY
        CRYPTO_HCTR2 MODVERSIONS BOOT_CONFIG ANDROID_BINDER_IPC ANDROID_BINDERFS
        SECURITY_SELINUX EXT4_FS_SECURITY F2FS_FS_SECURITY EROFS_FS_SECURITY
        DM_VERITY_FEC SCSI BLK_DEV_SD CRYPTO_AES CRYPTO_XTS PSTORE PSTORE_RAM""".split()
    missing = [k for k in required if f"CONFIG_{k}=y" not in config]
    if missing:
        raise ValueError(f"missing built-ins {missing}")
    board = (device / "BoardConfig.mk").read_text()
    for key, value in {"BOARD_BOOT_HEADER_VERSION": "4", "BOARD_KERNEL_PAGESIZE": "4096",
                       "BOARD_KERNEL_IMAGE_NAME": "Image.lz4"}.items():
        if not re.search(rf"^{key}\s*:=\s*{re.escape(value)}[ \t]*$", board, re.M):
            raise ValueError(f"review {key}")
    mounts = {}
    for line in (device / "init/fstab.mt6878").read_text().splitlines():
        row = line.partition("#")[0].split()
        if len(row) >= 5 and "first_stage_mount" in row[4].split(","):
            mounts[row[1]] = row[2]
    expected = {"/" + k: "erofs" for k in ("vendor", "odm", "vendor_dlkm", "odm_dlkm", "system_dlkm")}
    expected.update({"/" + k: "ext4" for k in ("system", "system_ext", "product")})
    expected.update({"/metadata": "f2fs", "/boot": "emmc", "/vbmeta_vendor": "emmc",
                     "/vbmeta_system": "emmc"})
    if mounts != expected:
        raise ValueError("review first-stage fstab")
    print(len(required), "built-ins verified. First-stage entries:", mounts)
    print("GKI modules requiring matching builds:", *sorted(
        k for k in config if k in ("CONFIG_ZRAM=m", "CONFIG_ZSMALLOC=m")))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for arg in ("ack", "device", "stock"):
        ap.add_argument(arg, type=Path)
    args = ap.parse_args()
    check_config(args.ack, args.device)
    ack = {name: int(crc, 16) for crc, name, *_ in
           map(str.split, (args.ack / "Module.symvers").read_text().splitlines())}
    listed = set((args.stock / "modules.load.vendor_ramdisk").read_text().splitlines())
    total = mismatch = absent = 0
    for name in REFERENCE:
        if name + ".ko" not in listed:
            raise ValueError(f"{name}: absent from reference load list")
        info, symbols = inspect(args.stock / "vendor_ramdisk" / (name + ".ko"))
        changed = {s for s in symbols if s in ack and ack[s] != symbols[s]}
        external = symbols.keys() - ack.keys()
        print(name, len(symbols), "CRC differences", len(changed),
              "outside ACK", len(external), "depends", info.get("depends", ""))
        if name in ("pd_single_cp_manager", "auth_battery"):
            print("Review:", *sorted(external))
        total += len(symbols)
        mismatch += len(changed)
        absent += len(external)
    print("Reference import occurrences:", total, "CRC differences:", mismatch,
          "outside ACK:", absent, "matching:", total - mismatch - absent)
    print("Diagnostic only. Vendor exports are outside the ACK table. No flash authorization.")


if __name__ == "__main__":
    main()
