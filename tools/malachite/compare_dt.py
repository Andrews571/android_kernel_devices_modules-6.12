#!/usr/bin/python3
"""Compare base and overlaid boards using the single-entry FMIUI reference images."""
import collections
import pathlib
import struct
import subprocess
import sys

import libfdt

root = pathlib.Path(sys.argv[1])


def extract(src, dst):
    data = (root / src).read_bytes()
    magic, total, header, size, count, start, page, version = struct.unpack_from(">8I", data)
    if (magic, header, size, count, version) != (0xd7b7ab1e, 32, 32, 1, 0):
        raise ValueError(f"unexpected Android DT table in {src}")
    length, offset = struct.unpack_from(">II", data, start)
    if not (header <= start and start + size <= offset < offset + length <= total <= len(data)):
        raise ValueError("invalid DT entry bounds")
    blob = data[offset:offset+length]
    if libfdt.Fdt(blob).totalsize() != length:
        raise ValueError("unexpected FDT size")
    (root / dst).write_bytes(blob)


def read(name):
    tree = libfdt.Fdt((root / name).read_bytes())
    result = {}
    end = (libfdt.NOTFOUND,)

    def walk(node, path):
        p = tree.first_property_offset(node, quiet=end)
        while p >= 0:
            value = tree.get_property_by_offset(p)
            result[path, value.name] = bytes(value)
            p = tree.next_property_offset(p, quiet=end)
        child = tree.first_subnode(node, quiet=end)
        while child >= 0:
            walk(child, path.rstrip("/") + "/" + tree.get_name(child))
            child = tree.next_subnode(child, quiet=end)

    walk(0, "/")
    return result


def compare(left, right):
    old, new = read(left), read(right)
    def compatible(table):
        return {x for (_, key), v in table.items() if key == "compatible"
                for x in v.rstrip(b"\0").split(b"\0")}
    delta = sorted(k for k in old.keys() | new.keys() if old.get(k) != new.get(k))
    print(left, right, "compatible counts", len(compatible(old)), len(compatible(new)))
    print("Missing compatibles", sorted(compatible(old) - compatible(new)))
    print("Reference-only, port-only, total differing properties",
          len(old.keys()-new.keys()), len(new.keys()-old.keys()), len(delta))
    print("Property histogram", collections.Counter(k for _, k in delta).most_common(20))
    print("Changed symbols", sum(p == "/__symbols__" for p, _ in delta))
    for p, k in delta[:20]:
        print("DIFF", p, k)
    if compatible(old) - compatible(new):
        raise ValueError("reference compatibles missing")
    return new


extract("base.img", "old.dtb")
extract("dtbo.img", "board.dtbo")
for stem in ("old", "new"):
    subprocess.run(["fdtoverlay", "-i", root / (stem+".dtb"), "-o",
                    root / (stem+"-board.dtb"), root / "board.dtbo"], check=True)
compare("old.dtb", "new.dtb")
board = compare("old-board.dtb", "new-board.dtb")
for (node, key), value in board.items():
    if key == "compatible" and any(part in value for part in
          (b"ufshci", b"mt6878-uarthub", b"vmm_spm_mt6878", b"mt6878-mdpm",
           b"mt6878-cm_mgr", b"mt6878-oc-debug", b"mt6878-mml\0")):
        print("BOARD", node, value, board.get((node, "status"), b"okay"),
              "bypass_vccqx", (node, "mediatek,ufs-bypass-vccqx-lpm") in board)
