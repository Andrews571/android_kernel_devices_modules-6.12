# SPDX-License-Identifier: GPL-2.0
"""Static O16U board checks. Nothing is selected for a live panel."""
from pathlib import Path
import re
import struct

PANELS = ("42_02_0a", "36_02_0b", "44_0f_0c", "42_02_0d", "virtual_default")
OTHER = (
    "panel-alpha-jdi-nt36672e-cphy-vdo",
    "panel-alpha-jdi-nt36672e-vdo-120hz",
    "panel-alpha-jdi-nt36672e-vdo-120hz-hfp",
    "panel-alpha-jdi-nt36672e-vdo-120hz-threshold",
    "panel-alpha-jdi-nt36672e-vdo-144hz",
    "panel-alpha-jdi-nt36672e-vdo-60hz",
    "panel-nt37701a-cmd",
    "panel-nt37801-cmd-120hz",
    "panel-nt37801-cmd-spr",
    "panel-samsung-ana6705-cmd",
    "panel-truly-nt35595-cmd",
    "panel-truly-td4330-cmd",
)


def check(tree, active_nodes):
    handles = {v:p for (p,k),v in tree.items() if k == "phandle"}
    result = []
    for i, variant in enumerate(PANELS):
        name = f"o16u_{variant}_dsc_vdo,lcm"
        node, = active_nodes(tree, [name])[name]
        parent = node.rsplit("/", 1)[0]
        if tree[node, "reg"] != struct.pack(">I", i):
            raise ValueError(f"panel address mismatch {name}")
        ep = node + "/port/endpoint"
        link = parent + "/ports/port/endpoint" + (str(i+1) if i else "")
        for a,b in ((ep,link), (link,ep)):
            if handles.get(tree[a,"remote-endpoint"]) != b:
                raise ValueError(f"broken display graph {a}")
        wiring = []
        for key, gpio in (("reset-gpios",90), ("dvdd-gpios",184)):
            data = tree[node,key]
            if data[4:] != struct.pack(">II",gpio,0):
                raise ValueError(f"unexpected {key} on {name}")
            wiring.append(handles[data[:4]])
        for key in ("amoled-vci-supply","amoled-vio18-supply"):
            wiring.append(handles[tree[node,key]])
        if wiring[0] != wiring[1] or wiring[2] == wiring[3]:
            raise ValueError(f"panel provider mismatch {name}")
        result.append((parent, *wiring))
    if len(set(result)) != 1:
        raise ValueError("O16U panel resources diverged")
    return result[0]


def verify(old, board, reference, active_nodes):
    if check(old, active_nodes) != check(board, active_nodes):
        raise ValueError("changed O16U suppliers")
    for variant in PANELS:
        name = f"o16u_{variant}_dsc_vdo,lcm"
        node, = active_nodes(board, [name])[name]
        for path, key in ((node, "reg"), (node, "reset-gpios"), (node, "dvdd-gpios"),
                          (node + "/port/endpoint", "remote-endpoint"),
                          (node, "amoled-vci-supply")):
            bad = dict(board)
            bad[path,key] = board[node, "amoled-vio18-supply"] if key.endswith("supply") else b"\xff"*4
            try:
                check(bad, active_nodes)
            except ValueError:
                continue
            raise AssertionError((path,key))
    for profile in ("standard","ISE"):
        for mode in ("vendor_ramdisk","recovery"):
            path = Path(__file__).with_name("candidates") / profile / ("modules.load."+mode)
            actual = [n for n in path.read_text().splitlines() if n.startswith("panel-o16u-")]
            expected = ["panel-o16u-"+v.replace("_","-")+"-dsc-vdo.ko" for v in PANELS]
            if actual != expected:
                raise ValueError(path)
    print("Verified five O16U routes, four load lists and 25 rejection cases")
    if reference is None:
        return
    for driver in OTHER:
        source = (reference / "drivers/gpu/drm/panel" / (driver+".c")).read_text()
        matches = set(re.findall(r'\.compatible\s*=\s*"([^"]+)"', source))
        if not matches or matches == {"mediatek,I2C_LCD_BIAS"}:
            raise ValueError(driver)
        for tree in (old, board):
            hits = active_nodes(tree, matches)
            if any(hits.values()):
                raise ValueError(f"review {driver} binding {hits}")
    print("Verified no active OF match for 12 legacy panel sources on either merged board")
