# SPDX-License-Identifier: GPL-2.0-only
"""Temporary partial AVB chain. Requires avbtool.py, Android fec, openssl and lz4."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from replay_vendor import simulate, require
from reference_set import AVBTOOL

# Planning ceilings only. Confirm logical extents against matching super metadata.
LIMITS = dict(boot=67108864, vendor_boot=67108864, system_dlkm=7241728, vendor_dlkm=18087936)


def lab(rom, ack, xm, tool, reports=None, odm=None):
    tool = tool.resolve(strict=True)
    require(hashlib.sha256(tool.read_bytes()).hexdigest() == AVBTOOL, "unreviewed avbtool")
    with TemporaryDirectory() as tmp:
        root = Path(tmp)

        def avb(*args, reject=False):
            proc = subprocess.run([sys.executable, tool, *map(str, args)], cwd=root,
                                  text=True, capture_output=True)
            if reject:
                require(proc.returncode != 0 and "Error verifying descriptor" in proc.stderr,
                        "expected descriptor rejection: " + proc.stderr)
            elif proc.returncode:
                raise RuntimeError(proc.stderr)
            return proc.stdout.strip()

        subprocess.run(["openssl", "genrsa", "-out", "temp.pem", "2048"], cwd=root, check=True)
        signer = ["--algorithm", "SHA256_RSA2048", "--key", "temp.pem"]
        avb("extract_public_key", "--key", "temp.pem", "--output", "temp.pub")
        for name in ("dtbo.img", "init_boot.img"):
            shutil.copyfile(rom/name, root/name)
        margins = {}

        def sign(name):
            image = name+".img"
            opts = ["add_hashtree_footer" if name.endswith("_dlkm") else "add_hash_footer",
                    "--partition_size", LIMITS[name], "--hash_algorithm", "sha256"]
            limit = int(avb(*opts, "--calc_max_image_size"))
            margins[name] = limit - (root/image).stat().st_size
            require(margins[name] >= 0, name + " exceeds lab budget")
            avb(*opts, "--image", image, "--partition_name", name, *signer)
            require((root/image).stat().st_size == LIMITS[name], "padded extent")
            avb("verify_image", "--image", image, "--key", "temp.pem")

        shutil.copyfile(ack/"boot-v4.unsigned.test", root/"boot.img")
        shutil.copyfile(ack/"system_dlkm.lz4.test", root/"system_dlkm.img")
        sign("boot")
        sign("system_dlkm")
        included = ["init_boot", "dtbo", "vendor_boot", "system_dlkm", "vendor_dlkm"]
        tests = list(LIMITS) + ["init_boot", "dtbo"]
        odm_bytes = None
        if odm is not None:
            # Measure a standalone ODM image without claiming any physical capacity.
            require(reports is not None and odm.is_file(), "DPC1 ODM input")
            data = odm.read_bytes()
            require(data[1024:1028] == b"\xe2\xe1\xf5\xe0" and data[1036] == 12 and
                    int.from_bytes(data[1060:1064], "little")*4096 == len(data),
                    "expected a complete mapped ODM EROFS")
            image = root/"odm_dlkm.img"
            image.write_bytes(data)
            avb("add_hashtree_footer", "--image", image, "--partition_name", "odm_dlkm",
                "--hash_algorithm", "sha256", *signer)
            avb("verify_image", "--image", image, "--key", "temp.pem")
            odm_bytes = image.stat().st_size
            included.append("odm_dlkm")
            tests.append("odm_dlkm")
        results = {}
        verify = ["verify_image", "--image", "vbmeta.img", "--key", "temp.pem",
                  "--follow_chain_partitions", "--expected_chain_partition", "boot:3:temp.pub"]
        previous = root/"previous.test"
        vendor = root/"vendor_boot.img"

        def evaluate(profile, work, fixture):
            vendor.write_bytes(fixture)
            shutil.copyfile(work/"partition-plan/vendor_dlkm.lz4.img", root/"vendor_dlkm.img")
            sign("vendor_boot")
            sign("vendor_dlkm")
            args = ["make_vbmeta_image", "--output", "vbmeta.img",
                    "--chain_partition", "boot:3:temp.pub", *signer]
            for name in included:
                args.extend(["--include_descriptors_from_image", name+".img"])
            avb(*args)
            avb(*verify)
            if previous.exists():
                vendor.rename(root/"current.test")
                previous.rename(vendor)
                avb(*verify, reject=True)
                vendor.unlink()
                (root/"current.test").rename(vendor)
                avb(*verify)
            else:
                shutil.copyfile(vendor, previous)
            for name in tests:
                with (root/(name+".img")).open("r+b") as stream:
                    stream.seek(4096)
                    byte = stream.read(1)
                    stream.seek(4096)
                    stream.write(bytes([byte[0]^1]))
                    stream.flush()
                    avb(*verify, reject=True)
                    stream.seek(4096)
                    stream.write(byte)
            avb(*verify)
            results[profile] = dict(headroom=dict(margins), mutations_rejected=len(tests),
                                    vbmeta_bytes=(root/"vbmeta.img").stat().st_size)

        report = simulate(rom, ack, xm, evaluate, reports)
        report.update(odm_signed_bytes=odm_bytes, odm_capacity_confirmed=False,
                      tested_partitions=tests)
        report.update(partial_chain=results, mixed_profile_rejected=True,
                      avbtool_sha256=hashlib.sha256(tool.read_bytes()).hexdigest())
        return report


if __name__ == "__main__":
    print(json.dumps(lab(*map(Path, sys.argv[1:])), indent=2))
