# SPDX-License-Identifier: GPL-2.0
"""Check modem resources without starting a modem or touching hardware."""
from struct import pack


def cells(*values):
    return pack(">" + "I" * len(values), *values)


def inspect(tree, active_nodes, vin5):
    ids = ["mediatek," + name for name in (
        "mddriver", "ccci_ccif", "dpmaif", "md_auxadc",
        "dpmaif-resv-cache-mem", "dpmaif-resv-nocache-mem")]
    nodes = active_nodes(tree, ids)
    if any(len(nodes[k]) != 1 for k in ids):
        raise ValueError(f"unexpected live modem nodes {nodes}")
    md, ccif, dma, adc, cache, uncached = [nodes[k][0] for k in ids]
    handles = {v: p for (p, k), v in tree.items() if k == "phandle"}
    checks = {}

    def expect(path, prop, value):
        if tree.get((path, prop)) != value:
            raise ValueError(f"modem resource mismatch {path} {prop}")
        checks[path, prop] = value

    def link(path, prop, compat, tail=b""):
        value = tree.get((path, prop), b"")
        provider = handles.get(value[:4])
        if provider not in active_nodes(tree, [compat])[compat]:
            raise ValueError(f"invalid provider {path} {prop}")
        expect(path, prop, value[:4] + tail)
        return value[:4]

    for path, prop, value in (
        (md, "mdhif-type", 6), (md, "ap-plat-info", 6878), (md, "md-generation", 6299),
        (ccif, "sram-size", 512), (ccif, "ccif-hw-reset-ver", 1),
        (ccif, "ccif-hw-reset-bit", 26), (dma, "dpmaif-ver", 3),
        (dma, "dpmaif-cap", 4), (dma, "plat-info", 6878)):
        expect(path, "mediatek," + prop, cells(value))
    expect(md, "reg", cells(0, 0xd180000, 0, 0x2000))
    for path, bases in [(ccif, (0x10209000, 0x1020a000)),
                        (dma, (0x10014000, 0x1022d000, 0x1022c000, 0x1022e000))]:
        expect(path, "reg", b"".join(cells(0, base, 0, 4096) for base in bases))
    for path, irqs in [(md, (491, 228, 229)), (ccif, (228, 229)), (dma, (238, 259))]:
        expect(path, "interrupts", b"".join(cells(0, irq, 4, 0) for irq in irqs))
    infra = link(md, "ccci-infracfg", "mediatek,mt6878-infra_ao_reg")
    link(md, "ccci-topckgen", "mediatek,mt6878-topckgen")
    expect(dma, "dpmaif-infracfg", infra)
    for path, clocks in ((ccif, (3, 4, 1, 2, 11, 7)), (dma, (10, 5, 12))):
        expect(path, "clocks", b"".join(infra + cells(i) for i in clocks))
    for rail, regulator, uv in (("vmodem", "vbuck2", 800000),
                                ("vsram", "vsram_modem", 800000),
                                ("vdigrf", "vbuck1", 700000)):
        prop = "md-" + rail
        supply = tree.get((md, prop + "-supply"))
        provider = handles.get(supply)
        if not provider:
            raise ValueError(f"missing supply {prop}")
        expect(provider, "regulator-name", ("mt6363_" + regulator).encode() + b"\0")
        expect(md, prop + "-supply", supply)
        expect(md, prop, cells(uv, uv))
    # The VIN5 index moved between the 6.1 and 6.12 PMIC bindings.
    pmic = link(adc, "io-channels", "mediatek,mt6363-auxadc", cells(0x300 | vin5))
    channel = handles[pmic] + "/vin5-open"
    expect(channel, "channel", cells(vin5))
    expect(channel, "pures", cells(3))
    expect(adc, "io-channel-names", b"md-channel\0")
    for path, size in ((cache, 0x190000), (uncached, 0x50000)):
        expect(path, "size", cells(0, size))
        expect(path, "alignment", cells(0, 4096))
        expect(path, "alloc-ranges", cells(0, 0x40000000, 0, 0xf0000000))
    expect(uncached, "no-map", b"")
    if (cache, "no-map") in tree:
        raise ValueError("cached DPMAIF pool cannot be no-map")
    return checks


def verify(reference, candidate, active_nodes):
    inspect(reference, active_nodes, 0x17)
    checks = inspect(candidate, active_nodes, 0x1b)
    altered = candidate.copy()
    for key, original in checks.items():
        del altered[key]
        try:
            inspect(altered, active_nodes, 0x1b)
        except ValueError:
            pass
        else:
            raise AssertionError(f"missing property accepted {key}")
        altered[key] = original
    print("Verified modem, CCIF, DPMAIF, supplies and AUXADC on both trees.",
          len(checks), "missing properties rejected individually.")
