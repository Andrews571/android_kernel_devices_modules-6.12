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
    # A different phandle may still point to the exact same node. This is
    # heuristic for mixed cells. Always retain the raw count above.
    def targets(t):
        return {v: p for (p, k), v in t.items() if k == "phandle"}

    a, b = targets(old), targets(new)
    def likely_renumber(key):
        x, y = old.get(key), new.get(key)
        if not x or not y or len(x) != len(y) or len(x) % 4:
            return False
        for pos in range(0, len(x), 4):
            u, v = x[pos:pos+4], y[pos:pos+4]
            if u != v and (u not in a or v not in b or a[u] != b[v]):
                return False
        return True

    review = [k for k in delta if not likely_renumber(k)]
    print("After candidate phandle renumbering", len(review))
    for p, k in review:
        print("DIFF", p, k, repr(old.get((p, k)))[:70], repr(new.get((p, k)))[:70])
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
    if key in ("gpueb-support", "gpueb-mem-table"):
        print("GPUEB board", node, key, value.hex())
    if key == "compatible" and any(part in value for part in
          (b"ufshci", b"mt6878-uarthub", b"vmm_spm_mt6878", b"mt6878-mdpm",
           b"mt6878-cm_mgr", b"mt6878-oc-debug", b"mt6878-mml\0")):
        print("BOARD", node, value, board.get((node, "status"), b"okay"),
              "bypass_vccqx", (node, "mediatek,ufs-bypass-vccqx-lpm") in board,
              "uarthub-disable", board.get((node, "uarthub-disable")))

# Static hints only. A string in a source file does not prove the target builds.
def match_strings(folder):
    output = subprocess.check_output([
        "git", "-C", folder, "grep", "-h", "-E", "-o",
        '"[-a-zA-Z0-9_.,+@/]+,[-a-zA-Z0-9_.,+@/]+"', "--", "drivers/*.c", "drivers/*.h",
        "sound/*.c", "sound/*.h"], text=False)
    return {s.strip(b'"') for s in output.splitlines()}


if len(sys.argv) > 2:
    old_names, new_names = match_strings(sys.argv[2]), match_strings(".")
    entries = {}
    for (path, key), value in board.items():
        if key != "compatible":
            continue
        parts = path.split("/")
        if any(board.get(("/".join(parts[:i]) or "/", "status"), b"okay").rstrip(b"\0")
               not in (b"okay", b"ok") for i in range(1, len(parts)+1)):
            continue
        names = value.rstrip(b"\0").split(b"\0")
        for name in names:
            if name in old_names and name not in new_names:
                entries.setdefault(name, (path, bool(set(names) & new_names)))
    print("Enabled compatible strings needing review", len(entries))
    for name, (path, fallback) in sorted(entries.items()):
        print("REVIEW", name.decode(errors="replace"), path, "alternative", fallback)

# Compare the wiring, not the raw VIN index (renumbered in the 6.12 binding).
def check_ntc(props):
    adc = "/soc/spmi@1cc04000/second_pmic@5/mt6369-auxadc"
    ntc = adc + "/vin1-100k"
    if props[ntc, "pures"] != bytes(4) or (adc + "/vin1-open", "channel") in props:
        raise ValueError("unexpected MB_NTC pull-up")
    if props["/thermal-ntc6", "io-channels"] != props[adc, "phandle"] + props[ntc, "channel"]:
        raise ValueError("MB_NTC does not resolve to MT6369 VIN1")
    if (adc.rsplit("/", 1)[0] + "/regulators/vant18", "regulator-always-on") not in props:
        raise ValueError("missing board VANT18 constraint")
    print("MB_NTC VIN1 100k, VANT18 always-on verified", props[ntc, "channel"].hex())


check_ntc(read("old-board.dtb"))
check_ntc(board)


def check_gpu(props):
    node = "/soc/gpueb@13c00000"

    def cells(key):
        data = props[node, key]
        return struct.unpack(f">{len(data) // 4}I", data)

    def names(key):
        return props[node, key].rstrip(b"\0").split(b"\0")

    if (cells("gpueb-support") != (1,) or cells("gpueb-logger-support") != (0,)
            or cells("gpueb-mem-table") != (0, 0x4000, 1, 0x180000)
            or names("gpueb-mem-name-table") != [b"MEM_ID_GPUFREQ", b"MEM_ID_LOG"]):
        raise ValueError("unexpected GPUEB memory contract")
    if (cells("slot-size") != (4,) or cells("mbox-size") != (160,)
            or cells("mbox-count") != (1,) or cells("ts-mbox") != (0,)):
        raise ValueError("unexpected GPUEB mailbox")
    required = {b"gpueb_base", b"gpueb_gpr_base", b"gpueb_reg_base",
                b"mbox0_base", b"mbox0_send", b"mbox0_recv", b"mbox0_set", b"mbox0_clr"}
    if not required.issubset(names("reg-names")):
        raise ValueError("missing MT6878 GPUEB register resource")
    used = 0
    for direction, width in [("send", 3), ("recv", 5)]:
        table = cells(direction + "-table")
        labels = names(direction + "-name-table")
        if len(table) != 11 * width or len(labels) != 11 or labels[1] != b"IPI_ID_GPUFREQ":
            raise ValueError(f"unexpected {direction} channels")
        if direction == "send" and (labels[3] != b"IPI_ID_TIMER" or table[11] != 6):
            raise ValueError("unexpected timer channel")
        if labels[7] != b"IPI_ID_FAST_DVFS" or table[7 * width + 2] != 6:
            raise ValueError("unexpected GED command or reply size")
        if direction == "recv" and (labels[0] != b"IPI_ID_FAST_DVFS_EVENT"
                                    or table[:5] != (0, 0, 4, 0, 0)):
            raise ValueError("unexpected GED event channel")
        for i, channel in enumerate(range(0, len(table), width)):
            ident, box, slots = table[channel:channel + 3]
            if ident != i or box or not slots or (i == 1 and slots != 8):
                raise ValueError(f"invalid {direction} channel {i}")
            used += slots
    if used > 160:
        raise ValueError("GPUEB pin tables exceed mailbox")
    print(f"GPUEB MT6878: 16 KiB GPUFreq, TX/RX 32 bytes, {used}/160 slots")


for image in (read("old-board.dtb"), board):
    check_gpu(image)


# Exercise the rejection paths on copies of the merged tree.
def test_invalid_gpu(props):
    cases = [("slot-size", 0, 8), ("mbox-size", 0, 80), ("gpueb-logger-support", 0, 1),
             ("gpueb-mem-table", 1, 8192), ("send-table", 5, 9), ("recv-table", 7, 7),
             ("recv-table", 0, 1), ("send-table", 0, 9), ("recv-table", 2, 160),
             ("send-table", 11, 5), ("send-table", 23, 5), ("recv-table", 37, 7),
             ("recv-table", 2, 3), ("recv-table", 4, 1)]
    for key, idx, value in cases:
        path = ("/soc/gpueb@13c00000", key)
        data = bytearray(props[path])
        struct.pack_into(">I", data, idx * 4, value)
        try:
            check_gpu({**props, path: bytes(data)})
        except ValueError:
            continue
        raise AssertionError(f"invalid {key}[{idx}] accepted")
    print(f"GPUEB rejected {len(cases)} incompatible DT variants")


test_invalid_gpu(board)


def active_nodes(props, compatibles):
    """Count only devices enabled through the full ancestor chain."""
    def enabled(node):
        while node:
            if props.get((node, "status"), b"okay\0").rstrip(b"\0") not in (b"ok", b"okay"):
                return False
            node = node.rpartition("/")[0] or ("/" if node != "/" else "")
        return True

    result = {}
    for name in compatibles:
        compat = name.encode()
        result[name] = sorted(node for (node, key), value in props.items()
                              if key == "compatible" and compat in value.split(b"\0")
                              and enabled(node))
    return result


def storage_nodes(props):
    names = ("mt8183-ufshci", "mt8183-ufsphy", "mt6878-mmc", "ise-mbox", "ise-lpm",
             "mt6878-disp-iommu", "mt6878-apu-iommu0")
    nodes = active_nodes(props, ["mediatek," + name for name in names])
    return {name: nodes["mediatek," + name] for name in names}


reference = storage_nodes(read("old-board.dtb"))
candidate = storage_nodes(board)
for name, paths in reference.items():
    print("MT6878 active", name, "reference", paths, "candidate", candidate[name])
    if paths != candidate[name]:
        raise ValueError(f"changed active devices for {name}")
if candidate["mt8183-ufshci"] != ["/soc/ufshci@112b0000"]:
    raise ValueError("expected a single active Malachite UFS host")
if not (candidate["ise-mbox"] and candidate["ise-lpm"]):
    print("ISE variant only: UFS ISE providers lack active DT matches")
for node in ("/soc", "/soc/ufshci@112b0000"):
    changed = {**board, (node, "status"): b"disabled\0"}
    if storage_nodes(changed)["mt8183-ufshci"]:
        raise AssertionError(f"disabled {node} left the UFS host active")


def tee_nodes(props):
    for (node, key), value in sorted(props.items()):
        if key != "compatible":
            continue
        for compat in value.rstrip(b"\0").split(b"\0"):
            if compat in (b"trustonic,mobicore", b"xiaomi,mitee", b"microtrust,utos",
                          b"linaro,optee-tz", b"android,trusty-smc-v1"):
                yield (node, compat, props.get((node, "status"), b"okay\0"),
                       props.get((node, "trustonic,real-drv")))


old = read("old-board.dtb")
for image in (old, board):
    print("TEE declarations", list(tee_nodes(image)))
    if ("/soc/ufshci@112b0000", "mediatek,ufs-bypass-vccqx-lpm") not in image:
        raise ValueError("lost Malachite UFS VCCQX power policy")
if list(tee_nodes(old)) != list(tee_nodes(board)):
    raise ValueError("TEE declarations differ from reference")

# MiTEE reads logical CPU indices from binding-core when supplied.
for image in (old, board):
    if ("/mitee", b"xiaomi,mitee", b"okay\0", None) not in tee_nodes(image):
        raise ValueError("missing enabled MiTEE node")
    binding = image.get(("/mitee", "binding-core"))
    if binding != old.get(("/mitee", "binding-core")):
        raise ValueError("changed MiTEE CPU binding")
    if binding is not None and (not binding or len(binding) % 4):
        raise ValueError("malformed MiTEE CPU binding")
    print("MiTEE CPU binding:", list(struct.iter_unpack(">I", binding)) if binding else "online CPUs")


def check_dvfsrc(props):
    # Resolve references separately because phandle numbers can differ.
    rc = "/soc/dvfsrc@1c00f000"
    supply = rc + "/dvfsrc-vcore"
    helper = rc + "/dvfsrc-helper"
    if props[rc, "#interconnect-cells"] != struct.pack(">I", 1):
        raise ValueError("unexpected number of DVFSRC interconnect cells")
    if (supply, "regulator-always-on") not in props:
        raise ValueError("lost VCORE always-on constraint")
    if props[helper, "rc-vcore-supply"] != props[supply, "phandle"]:
        raise ValueError("DVFSRC helper references another VCORE regulator")
    limits = tuple(struct.unpack(">I", props[supply, f"regulator-{k}-microvolt"])[0]
                   for k in ("min", "max"))
    peak = []
    refs = bytearray()
    for i in range(7):
        opp = f"{rc}/opp{i}"
        refs.extend(props[opp, "phandle"])
        peak.append(struct.unpack(">I", props[opp, "opp-peak-KBps"])[0])
    if props[helper, "required-opps"] != refs:
        raise ValueError("DVFSRC OPP order mismatch")
    if any(x <= y for x, y in zip(peak, peak[1:])):
        raise ValueError("DVFSRC bandwidth must decrease from OPP0 to OPP6")
    return limits, peak


baseline = check_dvfsrc(old)
print("MT6878 VCORE limits (uV), DRAM peaks (KBps)", baseline)
if check_dvfsrc(board) != baseline:
    raise ValueError("VCORE limits or DRAM peak bandwidth differ from reference")
rc = "/soc/dvfsrc@1c00f000"
for key in ((rc + "/dvfsrc-helper", "required-opps"),
            (rc + "/dvfsrc-helper", "rc-vcore-supply"),
            (rc + "/opp1", "opp-peak-KBps")):
    try:
        check_dvfsrc({**board, key: bytes(len(board[key]))})
    except ValueError:
        continue
    raise AssertionError(f"DVFSRC accepted broken {key}")
print("Rejected three inconsistent DVFSRC references or bandwidth values")


power_compat = ("mediatek,mtu3", "mediatek,xsphy", "mediatek,mtk-xhci", "mediatek,extcon-usb",
                "mediatek,mt6375-tcpc", "mediatek,mt6375-chg", "mediatek,mt6375-gauge",
                "mediatek,mt6375-charger-cooler", "mediatek,mt6375-lbat-service",
                "mediatek,mt6363-pmic-temp", "mediatek,mt6369-pmic-temp", "mediatek,therm_intf",
                "mediatek,mt6878-lvts", "mediatek,mt6878-virtual-tskin", "mediatek,backlight-cooler",
                "richtek,rt5133", "richtek,rt6160", "mediatek,mt6375",
                "mediatek,mt6375-adc", "mediatek,mt6375-auxadc", "mediatek,mt6338_pmic",
                "mediatek,mt6363-keys", "mediatek,mt6363-auxadc", "mediatek,mt6363-pinctrl",
                "mediatek,mt6878-dvfsrc", "mediatek,dvfsrc-helper")
power = active_nodes(board, power_compat)
for name, paths in active_nodes(old, power_compat).items():
    print("Power DT", name, "reference", paths, "candidate", power[name])
    if paths != power[name]:
        raise ValueError(f"changed active power devices for {name}")

# Check resolved wiring, since the ADC channel numbers changed across kernels.
pmic = "/soc/i2c@11280000/mt6375@34"
gauge = pmic + "/mtk-gauge"
charger = pmic + "/chg"
tcpc = pmic + "/tcpc"


def channels(props, node):
    handles = {v: p for (p, k), v in props.items() if k == "phandle"}
    result = []
    for handle, index in struct.iter_unpack(">4s4s", props[node, "io-channels"]):
        provider = handles[handle]
        if props[provider, "#io-channel-cells"] != struct.pack(">I", 1):
            raise ValueError(f"unexpected ADC specifier for {node}")
        # MT6363/9 enumerate their inputs by name. MT6375 has fixed indexes.
        # pmic_adc_fwnode_xlate encodes the pull-up in bits 8..15.
        value = int.from_bytes(index, "big")
        children = [p for (p, k), v in props.items() if k == "channel"
                    and p.rpartition("/")[0] == provider
                    and v == struct.pack(">I", value & 0xff)
                    and props.get((p, "pures"), bytes(4)) == struct.pack(">I", value >> 8)]
        if len(children) > 1 or (not children and provider.endswith("-auxadc")):
            raise ValueError(f"invalid ADC mapping at {node}: {provider} {value}")
        result.append(children[0] if children else (provider, int.from_bytes(index, "big")))
    return result


def check_wiring(props):
    for node in (tcpc, gauge):
        if props[node, "charger"] != props[charger, "phandle"]:
            raise ValueError(f"{node} lost MT6375 charger")
    for node in (charger, gauge, tcpc, "/thermal-ntc4", "/thermal-ntc5", "/thermal-ntc6"):
        resolved = channels(props, node)
        print("ADC wiring", node, resolved)
        if not resolved or resolved != channels(old, node):
            raise ValueError(f"ADC wiring changed for {node}")
        if node.startswith("/thermal-"):
            for key in ("io-channel-names", "temperature-lookup-table"):
                if props[node, key] != old[node, key]:
                    raise ValueError(f"changed {key} on {node}")


check_wiring(board)
for node in (tcpc, gauge):
    try:
        check_wiring({**board, (node, "charger"): bytes(4)})
    except ValueError:
        continue
    raise AssertionError(f"accepted missing charger for {node}")

# Report calibration differences separately. Never substitute a profile blindly.
for node, key in [(charger, "otg-lbp"), ("/extcon-usb", "vbus-voltage")] + [
        (gauge, f"vbat2-det1-voltage{i}") for i in range(1, 4)]:
    values = [struct.unpack(">I", img[node, key])[0] for img in (old, board)]
    print("Charging property (reference, candidate)", key, values)
print("TCPC en-fod (reference, candidate)", [(tcpc, "tcpc,en-fod") in img for img in (old, board)])
for img in (old, board):
    count = 0
    for battery in range(4):
        for temp in range(5):
            stem = f"battery{battery}_profile_t{temp}"
            fields = [img.get((gauge, stem + tag + "_cycle_400")) for tag in ("", "_num", "_col")]
            if all(x is None for x in fields):
                continue
            if any(x is None for x in fields):
                raise ValueError(f"incomplete cycle-400 profile {stem}")
            table, rows, cols = fields
            if len(table) != 4 * int.from_bytes(rows, "big") * int.from_bytes(cols, "big"):
                raise ValueError(f"invalid cycle-400 table dimensions {stem}")
            count += 1
    print("Legacy cycle-400 profile count", count)


def check_usb(props):
    ctrl = "/soc/usb0@11201000"
    ext = "/extcon-usb"
    for endpoint, target in ((ctrl, ext), (ext, ctrl)):
        if props[endpoint + "/port/endpoint", "remote-endpoint"] != props[target + "/port/endpoint", "phandle"]:
            raise ValueError("broken USB role switch endpoint")
    if props[ext, "charger"] != props[charger, "phandle"] or props[ext, "tcpc"] != props[tcpc, "tcpc,name"]:
        raise ValueError("USB role provider mismatch")
    if props[charger, "phys"] != props[ctrl, "phys"] or props[charger, "usb"] != props[ctrl, "phandle"]:
        raise ValueError("charger and USB controller disagree")
    if props[ctrl, "dr_mode"] != b"otg\0" or (ctrl, "usb-role-switch") not in props:
        raise ValueError("missing OTG role switch")
    if props[ctrl, "maximum-speed"] != b"high-speed\0":
        raise ValueError("unexpected USB speed")
    print("Shared charger PHY and bidirectional USB role endpoints verified")


check_usb(old)
check_usb(board)
try:
    check_usb({**board, ("/extcon-usb/port/endpoint", "remote-endpoint"): bytes(4)})
except ValueError:
    pass
else:
    raise AssertionError("broken USB role switch accepted")


# Compare physical locations independently of phandle allocation. The stock
# overlay lists alternative ICs. DT presence cannot identify the populated IC.
def check_peripherals(reference, candidate):
    expected = {
        "sc,sc8541-standalone": "/soc/i2c@11e00000/sc8541@6A",
        "bq,bq25960-standalone": "/soc/i2c@11e00000/bq25960@65",
        "mediatek,mt6375": "/soc/i2c@11280000/mt6375@34",
        "goodix,gt9916r": "/soc/spi3@11013000/gdx-cli@0",
        "xiaomi,xiaomi-fp": "/soc/spi0@11010000/fingerprint@0",
        "xiaomi,onewire_gpio": "/onewire_gpio",
        "acl,slg": "/acl_slg",
        "st,stick": "/st_stick",
        "maxim,ds28e30": "/maxim_ds28e16",
    }
    for props in (reference, candidate):
        enabled = active_nodes(props, expected)
        for compat, node in expected.items():
            # The platform /touch node may also advertise GT9916R.
            matches = enabled[compat]
            if compat == "goodix,gt9916r":
                matches = [p for p in matches if p != "/touch"]
            if matches != [node]:
                raise ValueError(f"{compat}: unexpected active nodes {enabled[compat]}")
            if node.startswith("/soc/"):
                bus = node.rpartition("/")[0]
                reg = props.get((node, "reg"))
                address = int(node.rpartition("@")[2], 16)
                if reg != struct.pack(">I", address):
                    raise ValueError(f"{node}: incorrect peripheral address")
                if props is candidate:
                    controller = "i2c" if "/i2c@" in bus else "spi"
                    match = f"mediatek,mt6989-{controller}".encode()
                    if match not in props[bus, "compatible"].split(b"\0"):
                        raise ValueError(f"{bus}: controller match changed")

    def resolve(props, node, key):
        cells = props.get((node, key), b"")
        if len(cells) < 4 or len(cells) % 4:
            raise ValueError(f"{node}: missing or truncated {key}")
        target, = [path for (path, k), v in props.items()
                   if k == "phandle" and v == cells[:4]]
        return target, cells[4:]

    for name, key in (("sc,sc8541-standalone", "sc8541,intr_gpio"),
                      ("bq,bq25960-standalone", "bq25960,intr_gpio"),
                      ("goodix,gt9916r", "goodix,reset-gpio"),
                      ("goodix,gt9916r", "goodix,irq-gpio"),
                      ("xiaomi,xiaomi-fp", "xiaomi,gpio_irq"),
                      ("xiaomi,xiaomi-fp", "vfp-supply"),
                      ("xiaomi,onewire_gpio", "gpios"),
                      ("xiaomi,onewire_gpio", "vfp-supply")):
        node = expected[name]
        before, after = (resolve(props, node, key) for props in (reference, candidate))
        if len(after[1]) != (0 if key.endswith("-supply") else 8):
            raise ValueError(f"{node}: invalid {key} cell count")
        if before != after:
            raise ValueError(f"{node}: changed {key} wiring")
        print("Peripheral wiring", node, key, after[0], after[1].hex())


check_peripherals(old, board)
for change in ({("/soc/i2c@11e00000", "status"): b"disabled\0"},
               {("/soc/spi3@11013000/gdx-cli@0", "reg"): struct.pack(">I", 1)},
               {("/soc/spi0@11010000", "compatible"): b"invalid\0"}):
    try:
        check_peripherals(old, {**board, **change})
    except ValueError:
        continue
    raise AssertionError("invalid bus or peripheral accepted")
print("Verified peripheral locations, I2C/SPI matches and negative tests")

# A disabled UART hub still leaves the three serial ports using APDMA.
def check_serial(props):
    dma = "/soc/dma-controller@11300b00"
    ports = [f"/soc/serial@{0x11001000 + i * 0x1000:x}" for i in range(3)]
    serial, controller = "mediatek,mt6577-uart", "mediatek,mt6985-uart-dma"
    enabled = active_nodes(props, (serial, controller))
    if enabled[serial] != ports or enabled[controller] != [dma]:
        raise ValueError(f"unexpected UART buses {enabled}")
    if props["/uarthub", "uarthub-disable"] != struct.pack(">I", 1):
        raise ValueError("review UART hub platform support before enabling it")
    if props[dma, "#dma-cells"] != struct.pack(">I", 1) or props[dma, "dma-requests"] != struct.pack(">I", 6):
        raise ValueError("unexpected UART DMA geometry")
    handle = props[dma, "phandle"]
    if len(handle) != 4 or handle in (bytes(4), b"\xff" * 4):
        raise ValueError("invalid APDMA handle")
    for i, path in enumerate(ports):
        if props[path, "dma-names"] != b"tx\0rx\0":
            raise ValueError(f"{path}: expected TX then RX")
        if props[path, "dmas"] != struct.pack(">4sI4sI", handle, i * 2, handle, i * 2 + 1):
            raise ValueError(f"{path}: incorrect DMA provider or channel pair")


check_serial(old)
check_serial(board)
for key, value in [
    (("/soc/serial@11001000", "dmas"), board["/soc/serial@11002000", "dmas"]),
    (("/soc/serial@11002000", "dma-names"), b"rx\0tx\0"),
    (("/soc/dma-controller@11300b00", "status"), b"disabled\0"),
    (("/uarthub", "uarthub-disable"), bytes(4)),
]:
    try:
        check_serial({**board, key: value})
    except ValueError:
        continue
    raise AssertionError(f"invalid UART property accepted: {key}")
print("UART: verified 3 ports, 6 DMA channels and disabled hub on both boards")


def check_mmqos(props):
    node, emi = "/interconnect", "/soc/dvfsrc@1c00f000"
    targets = {"mediatek,mt6878-mmqos": [node], "mediatek,mt6878-dvfsrc": [emi]}
    if active_nodes(props, targets) != targets:
        raise ValueError("missing active MMQoS or DVFSRC provider")

    def handle(path):
        value = props.get((path, "phandle"))
        if not value or len(value) != 4 or value in (bytes(4), b"\xff" * 4):
            raise ValueError(f"bad phandle for {path}")
        return value

    one = struct.pack(">I", 1)
    if props[emi, "#interconnect-cells"] != one or props[node, "#mtk-interconnect-cells"] != one:
        raise ValueError("unexpected interconnect geometry")
    # Resolve each provider in its own DTB. Phandle numbering can change.
    links = b"".join(handle(emi) + struct.pack(">I", port) for port in (8, 0, 26, 25))
    expected = {
        "interconnects": links,
        "interconnect-names": b"icc-bw\0icc-hrt-bw\0",
        "mediatek,commons-supply": handle("/smi-disp-comm@1e801000"),
        "clock-names": b"mm\0",
        "clocks": handle("/syscon@10000000") + struct.pack(">I", 5),
        "mmqos-state": struct.pack(">I", 0xc8d),
    }
    for name, value in expected.items():
        if props[node, name] != value:
            raise ValueError(f"unexpected MMQoS {name}")
    larbs = props[node, "mediatek,larbs-supply"]
    if len(larbs) != 21 * 4:
        raise ValueError("unexpected SMI larb count")
    paths = {v: p for (p, k), v in props.items() if k == "phandle"}
    routes = tuple(paths.get(larbs[i:i+4], "") for i in range(0, len(larbs), 4))
    if len(set(routes)) != 21 or any(not p.startswith("/smi-larb") or
            props.get((p, "status"), b"okay\0") not in (b"okay\0", b"ok\0") for p in routes):
        raise ValueError("invalid or disabled SMI larb")
    return routes


if check_mmqos(old) != check_mmqos(board):
    raise ValueError("MMQoS SMI routes changed")
for name, value in [
    ("interconnect-names", b"icc-hrt-bw\0icc-bw\0"),
    ("interconnects", bytes(32)),
    ("mediatek,larbs-supply", board["/interconnect", "mediatek,larbs-supply"][:4] * 21),
    ("mmqos-state", bytes(4)),
]:
    try:
        check_mmqos({**board, ("/interconnect", name): value})
    except ValueError:
        continue
    raise AssertionError(f"invalid MMQoS property accepted: {name}")
print("MMQoS: verified both DVFSRC paths, 21 SMI larbs, clock and state on both boards")

# A new monitor node requires a platform backend and a matching MMQoS build.
monitor_ids = ("mediatek,mm-axi-monitor", "mediatek,mm-ela", "mediatek,mm-cti",
               "mediatek,mm-fake-engine", "mediatek,mm-axi-monitor-limiter",
               "mediatek,mmmc-config-mt6993")
for tree in (old, board):
    if any(active_nodes(tree, monitor_ids).values()):
        raise ValueError("active multimedia monitor requires a platform backend")
print("MT6878: no enabled MMMC devices on either board")


def validate_xm_power(reference, candidate):
    cp, charger = "/pd_cp_manager", "/charger"
    nodes = {"pd_cp_manager": [cp], "mediatek,charger": [charger]}
    for tree in (reference, candidate):
        if active_nodes(tree, nodes) != nodes:
            raise ValueError("unexpected Xiaomi PD or charger node")
    fields = """fv_ffc fv max_fcc max_vbus max_ibus fcc_low_hyst fcc_high_hyst
        low_tbat high_tbat high_vbat high_soc low_fcc cv_vbat cv_vbat_ffc cv_ibat
        switch1_1_enter switch1_1_exit switch2_1_enter switch2_1_exit pdm_ibus_gap
        min_pdo_vbus max_pdo_vbus""".split()
    sizes = {(cp, name): 4 for name in fields}
    for cycle in [1, *range(100, 1201, 100)]:
        for suffix in ("", "_gl", "_normal"):
            sizes[charger, f"step_chg_cfg_{cycle}_cycle{suffix}"] = 4 * 3 * 4
        for pack in range(4):
            for band in ("", "_little_warm", "_warm", "_hot"):
                sizes[charger, f"iterm_ffc{band}_{cycle}_cycle_{pack}"] = 4
    for name, width in (("fcc_cfg_cn", 5), ("fcc_cfg_gl", 5), ("fv_cfg", 3)):
        sizes[charger, "jeita_" + name] = 6 * width * 4
    for key, size in sizes.items():
        expected = reference.get(key, b"")
        if len(expected) != size or candidate.get(key) != expected:
            raise ValueError(f"missing, resized or changed charging property {key}")
    for key in ("support_4_1_mode", "mt6375_control_gpio"):
        if (cp, key) in candidate or (cp, key) in reference:
            raise ValueError(f"review optional PD control {key} before enabling")
    return len(sizes)


checked = validate_xm_power(old, board)
for key in [("/pd_cp_manager", "fv"), ("/charger", "step_chg_cfg_1_cycle_gl"),
            ("/charger", "iterm_ffc_hot_1200_cycle_3"), ("/charger", "jeita_fv_cfg"),
            ("/pd_cp_manager", "support_4_1_mode")]:
    bad = dict(board)
    value = board.get(key, b"")
    bad[key] = bytes([value[0] ^ 1]) + value[1:] if value else b""
    try:
        validate_xm_power(old, bad)
    except ValueError:
        continue
    raise AssertionError(f"changed power data accepted: {key}")
print("Verified", checked, "Xiaomi power properties and 5 rejection tests")


def exercise_profiles(board, reference):
    import re
    import shutil
    import tempfile

    supply = pathlib.Path("drivers/power/supply")
    source = reference / supply
    header = (source / "mtk_charger.h").read_text()
    battery = (source / "mtk_battery.h").read_text()
    ids = "SWD_5500MAH = 0, NVT_5500MAH, SWD_5110MAH, NVT_5110MAH,"
    if ids not in " ".join(battery.split()):
        raise ValueError("review Xiaomi pack IDs")
    macros = "\n".join(re.findall(r"^#define BATTERY_CYCLE_\w+\s+\d+$", header, re.M))

    def rows(name, width, count):
        data = board["/charger", name]
        values = list(struct.iter_unpack(">" + "i" * width, data))
        if len(values) != count or any(low > high for low, high, *_ in values):
            raise ValueError(name)
        if any(a[1]+1 != b[0] for a, b in zip(values, values[1:])):
            raise ValueError("discontinuous ranges in " + name)
        return values

    temp = rows("jeita_fv_cfg", 3, 6)
    for suffix in ("cn", "gl"):
        current = rows("jeita_fcc_cfg_" + suffix, 5, 6)
        if [a[:2] for a in current] != [a[:2] for a in temp]:
            raise ValueError("inconsistent JEITA boundaries")
    cases = []
    for pack in range(4):
        for cycle in [1, *range(100, 1201, 100)]:
            key = f"step_chg_cfg_{cycle}_cycle" + ("_gl" if pack >= 2 else "")
            levels = rows(key, 3, 4)
            currents = [struct.unpack(">I", board["/charger", f"iterm_ffc{band}_{cycle}_cycle_{pack}"])[0]
                        for band in ("", "_little_warm", "_warm", "_hot")]
            numbers = [pack, cycle, *(n for row in levels for n in row), *currents]
            cases.append("{" + ",".join(map(str, numbers)) + "}")
    with tempfile.TemporaryDirectory() as tmp:
        dest = pathlib.Path(tmp) / supply
        dest.mkdir(parents=True)
        name = "step_jeita_charge.c"
        shutil.copy(source / name, dest)
        patch = pathlib.Path(__file__).resolve().with_name("xiaomi-power.patch")
        subprocess.run(["git", "apply", "--include=" + str(supply / name), str(patch)],
                       cwd=tmp, check=True)
        src = (dest / name).read_text()

        def extract(signature):
            start = src.index(signature)
            return src[start:src.index("\n}", start)+2] + "\n"

        program = macros + "\n" + next(line for line in src.splitlines()
                                        if line.startswith("#define XM_STEP_COUNT ")) + "\n"
        program += "static unsigned data[52][18] = {" + ",".join(cases) + "};\n"
        program += r"""
#include <stdio.h>
#include <errno.h>
#include <stdbool.h>
#include <assert.h>
#include <string.h>
typedef unsigned int u32;
#define SWD_5110MAH 2
#define NVT_5110MAH 3
#define chr_err(...)
#define is_between(a,b,x) ((a) <= (x) && (x) <= (b))
#define POWER_SUPPLY_PROP_CYCLE_COUNT 1
#define power_supply_get_by_name(x) NULL
union power_supply_propval { int intval; };
struct device_node { int dummy; };
struct platform_device { struct { struct device_node *of_node; } dev; };
struct step_jeita_cfg0 { int low_threshold, high_threshold, value; };
struct mtk_charger {
    struct platform_device *pdev;
    struct step_jeita_cfg0 step_chg_cfg[4];
    void *battery_psy;
    int cycle_count, battery_cycle, batt_id, iterm_ffc, iterm_ffc_little_warm;
    int iterm_ffc_warm, iterm_ffc_hot, step_fallback_hyst, step_forward_hyst;
    int step_chg_index[2], vbat_now, step_chg_fcc;
};
static int debug_cycle_count, count, reads;
static unsigned *sample;
static int power_supply_get_property(void *p, int key, union power_supply_propval *v) {
    v->intval = count;
    return 0;
}
static int of_property_count_elems_of_size(struct device_node *np, char *name, int width) {
    char key[64];
    snprintf(key, sizeof(key), "step_chg_cfg_%u_cycle%s", sample[1], sample[0]>=2?"_gl":"");
    assert(!strcmp(name,key) && width == 4);
    return 12;
}
static int of_property_read_u32_array(struct device_node *np, char *name, u32 *out, int n) {
    assert(n == 12);
    memcpy(out, sample+2, n*sizeof(*out));
    return 0;
}
static int of_property_read_u32(struct device_node *np, char *name, u32 *v) {
    char key[64];
    const char *band[] = {"","_little_warm","_warm","_hot"};
    assert(reads < 4);
    snprintf(key, sizeof(key), "iterm_ffc%s_%u_cycle_%u", band[reads], sample[1], sample[0]);
    assert(!strcmp(key,name));
    *v = sample[14+reads++];
    return 0;
}
"""
        for func in ("static void get_index(", "static void handle_step_charge(",
                     "static int parse_battery_cycle_dts(", "static int parse_step_charge_config("):
            program += extract(func)
        program += r"""
int main(void) {
    struct platform_device p = {0};
    for (int id=0; id<4; ++id) {
        struct mtk_charger m = {.pdev=&p,.batt_id=id,.battery_psy=&p};
        for (count=0; count<=1601; ++count) {
            int bin = count<=100 ? 0 : count>1200 ? 12 : (count-1)/100;
            sample = data[id*13+bin];
            reads = 0;
            int change = m.battery_cycle != sample[1];
            assert(parse_step_charge_config(&m,false) == 0);
            assert(reads == 4*change && m.battery_cycle == sample[1]);
            assert(m.iterm_ffc == sample[14] && m.iterm_ffc_little_warm == sample[15]);
            assert(m.iterm_ffc_warm == sample[16] && m.iterm_ffc_hot == sample[17]);
            if (!change) continue;
            for (int i=2; i<14; i+=3) {
                for (m.vbat_now=sample[i]; m.vbat_now<=sample[i+1]; ++m.vbat_now) {
                    handle_step_charge(&m);
                    assert(m.step_chg_fcc == sample[i+2] && m.step_chg_index[0] == (i-2)/3);
                }
            }
            handle_step_charge(&m);
            assert(!m.step_chg_fcc);
        }
    }
}
"""
        exe = pathlib.Path(tmp) / "profiles"
        subprocess.run(["cc", "-std=c11", "-Wall", "-Werror", "-x", "c", "-", "-o", exe],
                       input=program, text=True, check=True)
        subprocess.run([exe], check=True)
    print("Verified 52 merged charging profiles across 6408 cycle inputs and JEITA boundaries")


if len(sys.argv) > 2:
    exercise_profiles(board, pathlib.Path(sys.argv[2]))


def csf_selection(tree):
    compat = "arm,mali-valhall"
    devices = active_nodes(tree, [compat])[compat]
    if len(devices) != 1:
        raise ValueError(f"ambiguous Mali device {devices}")
    gpu, = devices
    if struct.unpack(">4I", tree[gpu, "reg"])[:2] != (0, 0x13000000):
        raise ValueError("unexpected GPU address")
    selected = tree.get((gpu, "firmware-name"), b"mali_csffw.bin\0")
    if selected != b"mali_csffw.bin\0":
        raise ValueError("unreviewed CSF override")
    for key in ("protected-memory-allocator", "physical-memory-group-manager"):
        name = "arm," + key
        targets = active_nodes(tree, [name])[name]
        refs = [node for node in targets if tree.get((node, "phandle")) == tree[gpu, key]]
        if len(refs) != 1 or len(tree[gpu, key]) != 4:
            raise ValueError(f"invalid Mali provider {key}")
    return gpu, selected


for tree in (old, board):
    gpu, selected = csf_selection(tree)
    print("Verified CSF selection", gpu, selected, "and both memory providers")
    for key, value in (("status", b"disabled\0"), ("firmware-name", b"other.bin\0"),
                       ("firmware-name", b""), ("physical-memory-group-manager", b"\0"*4),
                       ("protected-memory-allocator", b"\0"*4)):
        try:
            csf_selection({**tree, (gpu, key): value})
        except ValueError:
            continue
        raise AssertionError(key)


def check_cpu_domains(tree):
    hw, hybrid = "mediatek,cpufreq-hw", "mediatek,cpufreq-hybrid"
    nodes = active_nodes(tree, [hw, hybrid])
    controller, = nodes[hw]
    hvfs, = nodes[hybrid]
    if hvfs.split("/")[-1].split("@")[0] != "cpuhvfs":
        raise ValueError("missing cpuhvfs node lookup")
    windows = list(struct.iter_unpack(">QQ", tree[controller, "reg"]))
    regions = list(struct.iter_unpack(">QQ", tree[hvfs, "reg"]))
    if windows != [(0x11bc10, 0x120), (0x11bd30, 0x120)]:
        raise ValueError("unexpected CPU performance windows")
    if regions[:2] != [(0x114400, 0xc00), (0x11bc00, 0x1400)]:
        raise ValueError("unexpected USRAM/CSRAM aperture")
    if tree[controller, "#performance-domain-cells"] != struct.pack(">I", 1):
        raise ValueError("CPU performance cell count")
    for cluster in range(2):
        for core in range(4):
            node = f"/cpus/cpu@{cluster * 256 + core:x}"
            if tree[node, "performance-domains"] != tree[controller, "phandle"] + struct.pack(">I", cluster):
                raise ValueError(f"CPU domain mismatch {node}")
    print("Verified CPUFreq HW on eight cores, two domains and USRAM/CSRAM")


for tree in (old, board):
    check_cpu_domains(tree)

    if active_nodes(tree, ["mediatek,battery manager"])["mediatek,battery manager"]:
        raise ValueError("revisit dual-gauge manager exclusion")


def check_dcm(tree):
    import re

    directory = pathlib.Path("drivers/misc/mediatek/dcm")
    src = (directory / "mt6878_dcm_internal.c").read_text()
    header = (directory / "include/mt6878_dcm_autogen.h").read_text()
    names = re.findall(r"DCM_BASE_INFO\(dcm_(\w+)_base\)", src)
    bases = dict(re.findall(r"^#define\s+(\w+)_BASE\s+(0x[0-9a-fA-F]+)$", header, re.M))
    registers = re.findall(r"\((\w+)_BASE \+ (0x[0-9a-fA-F]+)\)", header)
    if len(names) != 5 or len(registers) != 21 or len(bases) != 5:
        raise ValueError("review DCM register declarations")
    compat = "mediatek,mt6878-dcm"
    node, = active_nodes(tree, [compat])[compat]
    regions = list(struct.iter_unpack(">QQ", tree[node, "reg"]))
    order = tree[node, "reg-names"].rstrip(b"\0").decode().split("\0")
    if order != names or len(regions) != len(names):
        raise ValueError("DCM resource ordering")
    sizes = {}
    for name, (base, length) in zip(names, regions):
        if base != int(bases[name.upper()], 16):
            raise ValueError(name)
        sizes[name.upper()] = length
    for name, offset in registers:
        if int(offset, 16) % 4 or int(offset, 16) + 4 > sizes[name]:
            raise ValueError(f"DCM register exceeds {name} resource")
    return node


def clock_bindings(tree):
    src = pathlib.Path("drivers/clk/mediatek/clk-fmeter-mt6878.c").read_text()
    import re
    sources = re.findall(r'\[FM_\w+\]\s*=\s*"(mediatek,mt6878-[^"]+)"', src)
    if len(set(sources)) != 5:
        raise ValueError("review frequency meter resources")
    bindings = {}
    for name, paths in active_nodes(tree, sources + ["mediatek,mt6878-clkchk", "mediatek,mt6878-pdchk"]).items():
        path, = paths
        if name in sources:
            bindings[name] = tree[path, "reg"]
    return bindings


if clock_bindings(old) != clock_bindings(board):
    raise ValueError("frequency meter register windows differ")
for image in (old, board):
    path = check_dcm(image)
    reg = image[path, "reg"]
    for index in range(5):
        bad = bytearray(reg)
        struct.pack_into(">Q", bad, 16*index+8, 4)
        try:
            check_dcm({**image, (path, "reg"): bad})
        except ValueError:
            continue
        raise AssertionError(index)
print("Verified five frequency meter sources, 21 DCM registers and ten truncated resources")


def pwm_and_clock_buffer(tree):
    ids = ["mediatek,pwm", "mediatek,irtx-pwm", "mediatek,mt6878-clkbuf"]
    devices = active_nodes(tree, ids)
    if any(len(paths) != 1 for paths in devices.values()):
        raise ValueError(f"unexpected MT6878 clock or IR devices {devices}")
    pwm, ir, buf = (devices[k][0] for k in ids)
    if tree[pwm, "reg"] != struct.pack(">QQ", 0x11008000, 0x1000):
        raise ValueError("PWM register range")
    if tree[ir, "pwm-ch"] != bytes(4) or tree[ir, "pwm-data-invert"] != bytes(4):
        raise ValueError("IR PWM channel or polarity changed")
    if tree[ir, "pwm-supply"] != b"mt6369_vio28\0":
        raise ValueError("IR supply name changed")
    handles = {v:p for (p,k),v in tree.items() if k == "phandle"}
    refs = tuple(handles[tree[buf, key]] for key in ("pmic","srclken-rc","pmif"))
    if b"mediatek,mt6685-clkbuf" not in tree[refs[0], "compatible"].split(b"\0"):
        raise ValueError("unexpected clock buffer PMIC")
    return refs, tree[pwm, "clock-names"]


if pwm_and_clock_buffer(old) != pwm_and_clock_buffer(board):
    raise ValueError("review PWM clocks or clock-buffer providers")
print("Verified IR PWM channel, polarity, supply name and clock-buffer providers")
subprocess.run([sys.executable, pathlib.Path(__file__).with_name("test-power-ir.py")], check=True)


def apu_resources(tree):
    names = ("mediatek,mt6878-apusys_rv", "mt6878,apu_top_3",
             "mediatek,mt6878-apu-iommu0", "mediatek,rv-apummu-mt6878")
    live = active_nodes(tree, names)
    if any(len(live[n]) != 1 for n in names):
        raise ValueError(f"missing or duplicated MT6878 APU nodes {live}")
    rv, power, iommu, mmu = (live[n][0] for n in names)
    for node, key, target in ((rv, "mediatek,apusys-power", power),
                              (rv, "apu-iommu0", iommu),
                              (iommu, "mediatek,apu-power", rv)):
        if tree[node, key] != tree[target, "phandle"]:
            raise ValueError(f"APU link {node} {key} must point to {target}")
    if tree[iommu, "#iommu-cells"] != struct.pack(">I", 1):
        raise ValueError("APU IOMMU cell count")
    for node in (rv, mmu):
        if tree[node, "iommus"] != tree[iommu, "phandle"] + struct.pack(">I", 0x120541):
            raise ValueError(f"APU DMA route changed on {node}")
    regions = []
    for node, expected in (
        (rv, "apu_mbox md32_sysctrl apu_wdt apu_sctrl_reviser md32_cache_dump "
             "apu_ao_ctl md32_tcm md32_debug_apb"),
        (power, "sys_vlp sys_spm apu_rcx apu_rcx_dla apu_are apu_vcore apu_md32_mbox "
                "apu_rpc apu_pcu apu_ao_ctl apu_acc apu_pll apu_rpctop_mdla"),
    ):
        labels = expected.split()
        if tree[node, "reg-names"] != b"".join(x.encode() + b"\0" for x in labels):
            raise ValueError(f"APU register order on {node}")
        reg = tree[node, "reg"]
        if len(reg) != 16 * len(labels) or any(not size for _, size in struct.iter_unpack(">QQ", reg)):
            raise ValueError(f"invalid APU register range on {node}")
        regions.append(reg)
    if (tree[rv, "interrupt-names"] != b"apu_wdt\0mbox0_irq\0mbox1_irq\0ce_exp_irq\0"
            or len(tree[rv, "interrupts"]) != 64):
        raise ValueError("APU IRQ layout")
    return regions, tree[rv, "interrupts"], tree[iommu, "reg"]


if apu_resources(old) != apu_resources(board):
    raise ValueError("MT6878 APU register or interrupt mapping changed")
print("Verified MT6878 APU power, IOMMU routes, 21 register ranges and four IRQs")


from check_panels import verify as verify_panels
verify_panels(old, board, pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else None, active_nodes)

from check_modem import verify as verify_modem
verify_modem(old, board, active_nodes)


def check_af_route(tree):
    # Static routing only. This cannot prove the ET5904 driver will probe.
    ids = ("mediatek,main_vcm", "mediatek,mtk_composite_v4l2_2",
           "mediatek,mtk_composite_v4l2_1", "etek,et5904")
    nodes = active_nodes(tree, ids)
    if any(len(nodes[c]) != 1 for c in ids):
        raise ValueError(f"review camera routing {nodes}")
    motor, focus, flash, pmic = (nodes[c][0] for c in ids)
    if motor.rpartition("/")[0] != "/soc/i2c@11e03000" or tree[motor, "reg"] != struct.pack(">I", 10):
        raise ValueError("main VCM I2C address")
    if pmic.rpartition("/")[0] != "/soc/i2c@11e01000" or tree[pmic, "reg"] != struct.pack(">I", 0x50):
        raise ValueError("ET5904 I2C address")
    handles = {v:p for (p,k),v in tree.items() if k == "phandle"}
    supply = handles.get(tree.get((motor, "vin-supply")))
    if not supply or supply.rpartition("/")[0] != pmic or tree.get((supply, "regulator-name")) != b"et5904-l4\0":
        raise ValueError("main VCM requires ET5904 L4")
    if tree.get((supply, "init-voltage")) != struct.pack(">I", 2800000):
        raise ValueError("review VCM supply initialization")
    local = motor + "/port/endpoint"
    remote = focus + "/port@0/endpoint"
    if flash == focus or handles.get(tree.get((local, "remote-endpoint"))) != remote or \
            handles.get(tree.get((remote, "remote-endpoint"))) != local:
        raise ValueError("autofocus endpoints")
    return motor, supply, local, remote


if check_af_route(old) != check_af_route(board):
    raise ValueError("changed main autofocus route")
motor, rail, local, remote = check_af_route(board)
for key in ((motor, "reg"), (motor, "vin-supply"), (rail, "init-voltage"),
            (local, "remote-endpoint"), (remote, "remote-endpoint")):
    broken = board.copy()
    broken[key] = bytes(4)
    try:
        check_af_route(broken)
    except ValueError:
        continue
    raise AssertionError(key)
print("Verified main autofocus route and ET5904 L4 on both trees, 5 invalid routes rejected")
