# SPDX-License-Identifier: GPL-2.0-only
"""Compare private ROM payloads, mapped DLKM dumps and a verified backup summary."""
import hashlib
import json
from pathlib import Path
import runpy
import struct
import sys

from image_set import payload, require

AVBTOOL = "aa080bb3dd613cbbcaea410a8cff62225811fc79a4af05613a63ec3acec7ab92"


def mapped(avb, desc, path):
    require(desc.data_block_size == desc.hash_block_size == 4096 and
            desc.hash_algorithm == "sha256" and len(desc.root_digest) == 32 and
            desc.dm_verity_version == 1, "expected dm-verity v1 SHA256, 4 KiB")
    size = path.stat().st_size
    require(0 < desc.image_size <= size and desc.image_size % 4096 == 0, "missing data blocks")
    offsets, length = avb["calc_hash_level_offsets"](desc.image_size, 4096, 32)
    require(length == desc.tree_size and desc.tree_offset >= desc.image_size, "tree geometry")
    root, _ = avb["generate_hash_tree"](avb["ImageHandler"](str(path), read_only=True),
                                        desc.image_size, 4096, "sha256", desc.salt, 0, offsets, length)
    with path.open("rb") as src:
        src.seek(1024)
        sb = src.read(128)
    require(sb[:4] == b"\xe2\xe1\xf5\xe0" and sb[12] == 12, "expected EROFS 4 KiB")
    blocks, = struct.unpack_from("<I", sb, 36)
    return dict(root_matches=root == desc.root_digest, mapped_bytes=size,
                erofs_bytes=blocks*4096, declared_bytes=desc.image_size,
                metadata_end=max(desc.tree_offset+length, desc.fec_offset+desc.fec_size))


def padded_match(data, saved):
    require(0 < len(data) <= saved["bytes"] <= 8 << 20, "unexpected vbmeta extent")
    return hashlib.sha256(data.ljust(saved["bytes"], b"\0")).hexdigest() == saved["sha256"]


def metadata(avb, path):
    image = avb["ImageHandler"](str(path), read_only=True)
    footer, header, descriptors, _ = avb["Avb"]()._parse_image(image)
    image.seek(footer.vbmeta_offset if footer else 0)
    start = header.SIZE + header.authentication_data_block_size
    blob = image.read(start + header.auxiliary_data_block_size)
    key_start = start + header.public_key_offset
    key = blob[key_start:key_start + header.public_key_size]
    # An embedded key can establish consistency, never the device trust anchor.
    valid = bool(header.algorithm_type and key and avb["verify_vbmeta_signature"](header, blob))
    return dict(signature_valid=valid, flags=header.flags), key, descriptors


def inspect_chain(avb, rom):
    root, _, descriptors = metadata(avb, rom/"vbmeta.img")
    chain = {"vbmeta": root}
    for name in ("boot", "vbmeta_system", "vbmeta_vendor"):
        links = [d for d in descriptors if isinstance(d, avb["AvbChainPartitionDescriptor"])
                 and d.partition_name == name]
        require(len(links) == 1, "chain entry "+name)
        row, key, _ = metadata(avb, rom/(name+".img"))
        row.update(parent_key_matches=bool(key and key == links[0].public_key),
                   rollback_location=links[0].rollback_index_location)
        chain[name] = row
    return chain, descriptors


def consistent(result):
    return (all(row["signature_valid"] and row["flags"] == 0
                and row.get("parent_key_matches", True) for row in result["metadata"].values())
            and all((row["same_backup"] or row.get("same_after_zero_padding", False))
                    and row.get("root_matches", True) and row.get("payload_hash_consistent", True)
                    for row in result["partitions"].values()))


def audit(rom, backup, tool):
    require(hashlib.sha256(tool.read_bytes()).hexdigest() == AVBTOOL, "unreviewed avbtool")
    avb = runpy.run_path(str(tool))
    summary = json.loads(backup.read_text())
    require(summary["copias_verificadas"] is True and summary["slot"] in ("_a", "_b"), "backup")
    vb = rom/"vbmeta.img"
    parent = vb.read_bytes()
    chain, descriptors = inspect_chain(avb, rom)
    rows = {}
    for name in ("boot", "init_boot", "dtbo", "vendor_boot", "vbmeta",
                 "system_dlkm", "vendor_dlkm", "odm_dlkm"):
        logical = name.endswith("_dlkm")
        path = rom/(name + (summary["slot"] if logical else "") + ".img")
        data = path.read_bytes()
        saved = summary["particoes"][name]
        row = dict(same_backup=len(data) == saved["bytes"] and
                   hashlib.sha256(data).hexdigest() == saved["sha256"])
        if logical:
            matches = [d for d in descriptors if isinstance(d, avb["AvbHashtreeDescriptor"])
                       and d.partition_name == name]
            require(len(matches) == 1, "expected one hashtree for " + name)
            row.update(mapped(avb, matches[0], path))
        elif name == "vbmeta":
            row["same_after_zero_padding"] = padded_match(data, saved)
            row["prefix_matches"] = (len(data) == 8192 and
                                          hashlib.sha256(data).hexdigest() == summary["vbmeta_sha256_8192"])
        else:
            try:
                payload(data, name, None if name == "boot" else parent)
                row["payload_hash_consistent"] = True
            except (ValueError, struct.error) as exc:
                row.update(payload_hash_consistent=False, error=str(exc))
        rows[name] = row
    return dict(flashable=False, partitions=rows, metadata=chain)


if __name__ == "__main__":
    result = audit(*map(Path, sys.argv[1:]))
    print(json.dumps(result, indent=2))
    if not consistent(result):
        sys.exit(1)
