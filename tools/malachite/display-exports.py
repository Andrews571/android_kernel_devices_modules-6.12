# SPDX-License-Identifier: GPL-2.0-only
"""Read the actual 6.12 providers from a verified ramdisk for isolated modpost."""
import json
from pathlib import Path
import re
import struct
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent/"recovery"))
from replay_vendor import lz4, modules, newc, replay, require
from image_set import key


def exports(path, expected):
    data = path.read_bytes()
    require(data[:6] == b"\x7fELF\x02\x01" and struct.unpack_from("<H", data, 18)[0] == 183, "ELF")
    sections = {}
    lines = subprocess.check_output(["readelf","-SW",path], text=True)
    for m in re.finditer(r"\[\s*(\d+)\]\s+(\S+)\s+PROGBITS\s+\w+\s+(\w+)\s+(\w+)", lines):
        i, name, off, length = m.groups()
        pos, size = int(off,16), int(length,16)
        sections[i] = (name, data[pos:pos+size])
    symbols = {}
    for line in subprocess.check_output(["readelf","-Ws",path], text=True).splitlines():
        fields = line.split()
        if len(fields) == 8 and fields[7].startswith(("__crc_", "__ksymtab_", "__kstrtabns_")):
            symbols[fields[7]] = fields[6], int(fields[1],16)
    require({s[6:] for s in symbols if s.startswith("__crc_")} == expected.keys(), path.name)
    for sym, crc in expected.items():
        section = sections[symbols["__ksymtab_"+sym][0]][0]
        kind = {"__ksymtab":"EXPORT_SYMBOL", "__ksymtab_gpl":"EXPORT_SYMBOL_GPL"}[section]
        idx, pos = symbols["__crc_"+sym]
        tab, raw = sections[idx]
        require(tab == section.replace("ksymtab","kcrctab") and
                struct.unpack_from("<I",raw,pos)[0] == crc, ("CRC", sym))
        idx, pos = symbols["__kstrtabns_"+sym]
        tab, raw = sections[idx]
        require(tab == "__ksymtab_strings" and pos < len(raw), ("namespace", sym))
        namespace = raw[pos:raw.index(0,pos)].decode("ascii")
        yield f"0x{crc:08x}\t{sym}\t{path.stem}\t{kind}\t{namespace}\n"


def prepare(xm, scratch):
    selected = set(("mtk_mmdvfs_debug_v3 mtk_mmdvfs_v3 mtk_tinysys_ipi mtk_icc_core "
                    "aee_aed clk_common mediatek_drm mmprofile mtk_cmdq_drv_ext mtk_mml "
                    "mtk_smi_dbg vcp_status iommu_debug system_heap").split())
    common = {}
    for profile in ("standard", "ISE"):
        work = xm/("test-"+profile)
        manifest = json.loads((work/"partition-plan/manifest.json").read_text())
        require(manifest["profile"] == profile, "profile")
        files = modules(newc(lz4((work/"modules.cpio.lz4").read_bytes())))
        replay(files, manifest)
        subset = {n:b for n,b in files.items() if n.endswith(".ko") and key(n) in selected}
        require(len(subset) == len(selected) and (not common or common == subset), "provider mismatch")
        common = subset
    rows = []
    for name, data in sorted(common.items()):
        path = scratch/name
        path.write_bytes(data)
        evidence = json.loads((xm/"evidence"/(key(name)+".json")).read_text())
        rows.extend(exports(path, evidence["exports"]))
    require(len({row.split()[1] for row in rows}) == len(rows), "duplicate export")
    (scratch/"display.symvers").write_text("".join(rows))
    print("Display providers", len(common), "confirmed exports", len(rows))


def linked(xm, scratch, external, ack):
    import runpy
    stage = runpy.run_path(str(Path(__file__).with_name("stage-ramdisk.py")))
    table = {}
    for path in (ack, external, scratch/"Module.symvers"):
        for line in path.read_text().splitlines():
            crc, sym, owner, *_ = line.split()
            require(sym not in table, ("duplicate symbol", sym))
            table[sym] = (int(crc,16), Path(owner).name.replace("-", "_"))
    new = {}
    for path in scratch.glob("*.ko"):
        name = key(path.name)
        info, versions = stage["preflight"]["inspect"](path, stage["RELEASE"])
        deps = {n.replace("-", "_") for n in info.get("depends","").split(",") if n}
        providers = set()
        for sym, crc in versions.items():
            expected, owner = table[sym]
            require(expected == crc, (name, sym))
            if owner not in ("vmlinux", name):
                providers.add(owner)
        require(versions and deps == providers, (name, deps ^ providers))
        new[name] = deps
        print("DISPLAY_LINK", name, len(versions), *sorted(deps))
    require(set(new) == {"mtk_dpc_v2","mtk_vdisp_v2","cmdq_helper_inf","mdp_drv_mt6878"}, "display inventory")
    for profile in ("standard","ISE"):
        work = xm/("test-"+profile)
        manifest = json.loads((work/"partition-plan/manifest.json").read_text())
        files = modules(newc(lz4((work/"modules.cpio.lz4").read_bytes())))
        graph = {}
        for line in files["modules.dep"].decode().splitlines():
            name, deps = line.split(":",1)
            graph[key(name)] = set(map(key,deps.split()))
        require(not graph.keys() & new.keys(), "already present")
        graph.update(new)
        for label in ("vendor_ramdisk","recovery"):
            before = manifest["load"][label]
            order, missing = stage["plan"](before + ["mtk_dpc_v2"], graph)
            stage["validate"](order, graph)
            require(not missing and set(new) <= set(order) and set(before) <= set(order), label)
            require(("mediatek_cpufreq_hw" in order) == (label == "vendor_ramdisk"), "CPUFreq")
            print("DISPLAY_TRIAL", profile, label, len(order), *[n for n in order if n not in before])


if __name__ == "__main__":
    (prepare if len(sys.argv) == 3 else linked)(*map(Path, sys.argv[1:]))
