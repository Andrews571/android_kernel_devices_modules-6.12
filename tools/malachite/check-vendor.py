#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Read-only vendor compatibility checks. Never start vendor executables."""
import hashlib
from pathlib import Path
import struct
import subprocess
import sys
import xml.etree.ElementTree as ET

SERVICES = {
    "vendor.gatekeeper_mitee": "hw/android.hardware.gatekeeper-service.mitee",
    "vendor.identity-mitee": "hw/android.hardware.identity-service.mitee@5.0",
    "vendor.keymint-mitee": "hw/android.hardware.security.keymint@3.0-service.mitee",
    "tee-supplicant": "tee-supplicant",
}
HALS = {
    "gatekeeper": (1, {"IGatekeeper/default"}),
    "identity": (5, {"IIdentityCredentialStore/default"}),
    "security.keymint": (3, {"IKeyMintDevice/default", "IRemotelyProvisionedComponent/default"}),
    "security.secureclock": (1, {"ISecureClock/default"}),
    "security.sharedsecret": (1, {"ISharedSecret/default"}),
}


def check_tee(vendor):
    init = vendor / "etc/init"
    lines = [line.split() for rc in init.glob("*.rc") for line in rc.read_text().splitlines()]
    for svc, exe in SERVICES.items():
        target = "/vendor/bin/" + exe
        if [l[2] for l in lines if l[:2] == ["service", svc]] != [target]:
            raise ValueError(f"wrong or duplicate init service: {svc}")
    for cmd in ("enable vendor.keymint-mitee", "start tee-supplicant",
                "setprop ro.hardware.gatekeeper mitee", "chmod 0660 /dev/tee0",
                "chmod 0660 /dev/teepriv0", "chmod 0660 /dev/rpmb0"):
        if cmd.split() not in lines:
            raise ValueError(f"missing init directive: {cmd}")
    declared = {}
    for path in (vendor / "etc/vintf/manifest").glob("*.mitee.xml"):
        for hal in ET.parse(path).findall("hal"):
            name = hal.findtext("name").removeprefix("android.hardware.")
            version = int(hal.findtext("version", "1"))
            if hal.get("format") != "aidl" or name not in HALS or HALS[name][0] != version:
                raise ValueError(f"unexpected HAL {name} v{version}")
            items = [n.text for n in hal.findall("fqname")]
            items.extend(i.findtext("name") + "/" + i.findtext("instance")
                         for i in hal.findall("interface"))
            declared.setdefault(name, []).extend(items)
    if {k: sorted(v) for k, v in declared.items()} != {k: sorted(v) for k, (_, v) in HALS.items()}:
        raise ValueError("incomplete or duplicate MiTEE AIDL instances")
    client = vendor / "lib64/libteecli.so"
    for path in [client, *(vendor / "bin" / f for f in SERVICES.values())]:
        blob = path.read_bytes()
        if blob[:6] != b"\x7fELF\x02\x01" or struct.unpack_from("<H", blob, 18)[0] != 183:
            raise ValueError(f"wrong ELF architecture: {path}")
        if path != client:
            dynamic = subprocess.check_output(["readelf", "-d", path], text=True)
            if not any("(NEEDED)" in l and "[libteecli.so]" in l for l in dynamic.splitlines()):
                raise ValueError(f"unexpected TEE client: {path}")
    if (b"/dev/tee%zu" not in client.read_bytes() or
            b"/dev/teepriv%zu" not in (vendor / "bin/tee-supplicant").read_bytes()):
        raise ValueError("changed user or privileged TEE node names")
    print("MiTEE verified: 4 init services, 6 AIDL instances and 5 ARM64 ELFs")


def check_csf(blob):
    # r44p1 mali_kbase_csf_firmware.c and mali_kbase_mem.h, 4K ACK.
    if len(blob) < 20 or struct.unpack_from("<IBB", blob) != (0xc3f13a6e, 3, 0):
        raise ValueError("expected CSF 0.3")
    end, = struct.unpack_from("<I", blob, 16)
    if not 20 < end <= len(blob):
        raise ValueError("bad CSF directory")
    pos, count, shared, ranges = 20, 0, 0, []
    while pos < end:
        if end - pos < 4:
            raise ValueError("short entry")
        header, = struct.unpack_from("<I", blob, pos)
        size, kind = (header >> 8) & 255, header & 255
        if size < 4 or size % 4 or size > end - pos:
            raise ValueError("bad CSF entry length")
        if kind not in {0, 1, 3, 4, 6, 7, 9} and not (header >> 31):
            raise ValueError("unsupported mandatory entry")
        if kind == 0:
            if size < 28:
                raise ValueError("short memory interface")
            flags, start, stop, first, last = struct.unpack_from("<5I", blob, pos+4)
            if (start >= stop or (start | stop) & 4095 or
                    not 0 <= first <= last <= len(blob) or last-first > stop-start or
                    any(start < b and a < stop for a, b in ranges)):
                raise ValueError("invalid CSF mapping")
            ranges.append((start, stop))
            if start == 0x04000000 and flags & (1 << 30):
                shared += 1
        pos += size
        count += 1
    if shared != 1:
        raise ValueError("missing shared CSF interface")
    return count, len(ranges)


def main(root):
    check_tee(root)
    fw = (root / "firmware/mali_csffw.bin").read_bytes()
    if hashlib.sha256(fw).hexdigest() != "3bbb5e9568ad65911a820e57034a77dde48f5b3ddf8711f3cd9ac336dcba2975":
        raise ValueError("unreviewed CSF firmware")
    if check_csf(fw) != (26, 8):
        raise ValueError("unexpected CSF layout")
    for offset, value in [(0, 0), (4, 4), (16, 0xffffffff), (20, 0), (40, 0xffffffff),
                          (248, 0x8000001b), (252, 0x5000000)]:
        bad = bytearray(fw)
        struct.pack_into("<I", bad, offset, value)
        try:
            check_csf(bad)
        except ValueError:
            continue
        raise AssertionError(f"bad CSF field accepted at {offset}")
    print("Mali r44p1 CSF 0.3: 26 entries, 8 mappings, 7 rejection tests passed")


def check_request(path):
    src = path.read_text()
    default = 'static char default_fw_name[MALI_MAX_DEFAULT_FIRMWARE_NAME_LEN] = "mali_csffw.bin";'
    if src.count(default) != 1:
        raise ValueError("review Kbase default firmware")
    start = src.index("const char *fw_name = default_fw_name;")
    end = src.index("request_firmware(&firmware, fw_name, kbdev->dev)", start)
    selector = src[start:end]
    if selector.count('of_property_read_string(kbdev->dev->of_node, "firmware-name", &fw_name)') != 1:
        raise ValueError("review Kbase DT selector")
    if selector.count("fw_name =") != 1 or selector.count("&fw_name") != 1:
        raise ValueError("review Kbase firmware overrides")
    print("Verified Kbase r44p1 request path and default mali_csffw.bin")


if __name__ == "__main__":
    if len(sys.argv) == 3:
        check_request(Path(sys.argv[2]))
    main(Path(sys.argv[1]))
