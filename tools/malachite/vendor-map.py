#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Read pinned reference ELF metadata. No driver installation or execution."""
import csv
import io
import json
from pathlib import Path
import re
import struct
import subprocess
import sys

REV = "f999ba382c37626a336fe054672f3f048924ba38"
HERE = Path(__file__).resolve().parent


def key(name):
    return name.removesuffix(".ko").replace("-", "_")


def read_list(path):
    entries = path.read_text().splitlines()
    if not entries or any(not re.fullmatch(r"[\w.+-]+\.ko", e) for e in entries):
        raise ValueError(path)
    return entries


def metadata(path):
    data = path.read_bytes()
    if data[:6] != b"\x7fELF\x02\x01" or struct.unpack_from("<H", data, 18)[0] != 183:
        raise ValueError(path)
    off = struct.unpack_from("<Q", data, 40)[0]
    stride, count, table = struct.unpack_from("<HHH", data, 58)
    if stride != 64 or off + stride * count > len(data) or table >= count:
        raise ValueError(path)

    def section(i):
        start, size = struct.unpack_from("<QQ", data, off + i * stride + 24)
        if start + size > len(data):
            raise ValueError(path)
        return data[start:start+size]

    names = section(table)
    for i in range(count):
        idx = struct.unpack_from("<I", data, off + i * stride)[0]
        if names[idx:idx+9] == b".modinfo\0":
            fields = section(i).split(b"\0")
            info = dict(x.split(b"=", 1) for x in fields if b"=" in x)
            name = info[b"name"].decode("ascii")
            deps = sorted({key(d) for d in info[b"depends"].decode("ascii").split(",") if d})
            return name, deps, info[b"vermagic"].split()[0].decode("ascii")
    raise ValueError(f"no module metadata {path}")


def source_targets(root):
    targets = {}
    for path in sorted(root.rglob("BUILD.bazel")):
        data = path.read_text(errors="replace")
        for body in re.split(r"(?m)^\s*define_mgk_ddk_ko\s*\(", data)[1:]:
            stanza = body.split("\n)")[0]
            match = re.search(r'(?m)^\s*out\s*=\s*"([\w.+-]+\.ko)"\s*,', stanza)
            if not match and not re.search(r'(?m)^\s*out\s*=', stanza):
                match = re.search(r'(?m)^\s*name\s*=\s*"([\w.+-]+)"\s*,', stanza)
            if match:
                targets.setdefault(key(match[1]), []).append(str(path.relative_to(root)))
    return targets


def scan(root, checkout):
    head = subprocess.check_output(["git", "-C", root, "rev-parse", "HEAD"], text=True).strip()
    if head != REV:
        raise ValueError("unexpected reference revision")
    names = read_list(root / "modules.load.vendor")
    if len({key(n) for n in names}) != 208 or len(names) != 208:
        raise ValueError("unexpected inventory")
    targets = source_targets(checkout)
    for entry in names:
        path = root / "vendor_dlkm" / entry
        if path.is_symlink() or not path.is_file():
            raise ValueError(entry)
        name, deps, release = metadata(path)
        row = [entry, name, deps, release, targets.get(key(entry), [])]
        print("Reference module", json.dumps(row, separators=(",", ":")))


def report(rows, base=HERE):
    if len(rows) != 208 or len({key(row[0]) for row in rows}) != 208:
        raise ValueError("partial inventory")
    profiles = []
    for profile in ("standard", "ISE"):
        folder = base / "candidates" / profile
        groups = {part: set(map(key, read_list(folder / ("modules.load." + part))))
                  for part in ("vendor_ramdisk", "vendor")}
        groups["system"] = set(map(key, read_list(base / "modules.load.system.6.12")))
        profiles.append(groups)
    graph = {key(row[0]): set(row[2]) for row in rows}
    available = set.intersection(*(set.union(*p.values()) for p in profiles))
    missing = graph.keys() - available
    flat = {}

    def blockers(n):
        seen, todo = set(), [n]
        while todo:
            cur = todo.pop()
            if cur in seen or cur in available:
                continue
            seen.add(cur)
            todo.extend(graph.get(cur, ()))
        return seen - {n}

    for n in missing:
        flat[n] = blockers(n)
    ranking = {n: sum(n in others for others in flat.values()) for n in missing}
    print("Names not covered in both normal-boot candidates", len(missing))
    for n in sorted(ranking, key=lambda x: (-ranking[x], x))[:15]:
        print("Reference dependents", n, ranking[n], "missing chain", *sorted(flat[n]))
    print("Unmatched with literal DDK targets",
          sum(key(r[0]) in missing and bool(r[4]) for r in rows))
    print("External unresolved", sorted(set().union(*flat.values()) - graph.keys()))
    for entry, name, deps, release, paths in rows:
        n = key(entry)
        if n != key(name):
            print("Review internal name", n, name)
        for p in profiles:
            if n in p["system"]:
                print("Review system overlap", entry)
                break
    return flat, ranking


# Direct module imports reported by modinfo in the strict 6.12 vendor job.
# Keep separate from the 6.1 graph used only for ranking missing names.
VENDOR_CLIENTS = {
    "imgsensor": ["hardware_info", "imgsensor_glue", "mtk_ccuv"],
    "mtk_cam_isp7sp": ["ccd_rpmsg", "clk_common", "gz_tz_system", "iommu_debug", "mtk_ccuv", "mtk_cmdq_drv_ext", "mtk_mmdvfs_v3", "mtk_sec_heap", "mtk_slbc", "mtk_smi", "mtk_smi_dbg", "system_heap"],
    "mtk_vcodec_enc_v1": ["iommu_debug", "mtk_mmdvfs_v3", "mtk_slbc", "mtk_smi", "mtk_smi_dbg", "mtk_tinysys_ipi", "mtk_vcodec_common", "vcp", "vcp_status"],
    "mtk_vcodec_dec_v1": ["iommu_debug", "mtk_mmdvfs_v3", "mtk_slbc", "mtk_tinysys_ipi", "mtk_vcodec_common", "system_heap", "vcp", "vcp_status"],
    "wlan_drv_gen4m_6878": ["ccci_md_all", "cfg80211", "connadp", "connfem", "conninfra", "mddp", "pmic_lbat_service", "wmt_chrdev_wifi_connac2"],
    "lb": [],
    "apusys": ["aee_aed", "apu_top", "irq_dbg", "mrdump", "mtk_peak_power_budget", "mtk_qos", "mtk_slbc", "system_heap", "tinysys_scmi"],
    "apu_top": ["aee_aed"],
    "bt_drv_6878": ["bluetooth", "connadp", "connfem", "conninfra", "mtk_disp_notify"],
    "cfg80211": ["rfkill"],
    "conninfra": ["ccci_md_all", "connadp", "device_apc_common", "mtk_disp_notify"],
    "cpumaxfreq": [],
    "fmradio_drv_connac2x": ["conninfra"],
    "gps_drv_dl_v051": ["conninfra"],
    "mac80211": ["cfg80211", "libarc4"],
    "mi_sw_sync": [],
    "wmt_chrdev_wifi_connac2": [],
    "xiaomi_wifi_gpio": [],
    "camera_dpe_isp7sp": ["mtk_cmdq_drv_ext", "mtk_mmdvfs_v3"],
    "camera_eeprom_v4l2": [],
    "ccd_rpmsg": [],
    "dw9781c": ["hf_manager"],
    "et7480": [],
    "flashlights_led191": ["flashlight"],
    "imgsensor_glue": [],
    "mali_dmabuf_test_mt6878_r44": [],
    "mt6878_mt6369": ["mt6369_accdet", "mtk_sp_spk_amp", "snd_soc_mt6369", "snd_soc_mt6878_afe", "snd_soc_sipa"],
    "mtk_aie": ["cmdq_sec_drv", "mtk_cmdq_drv_ext", "system_heap"],
    "mtk_aie_debug_7sp_2": ["mtk_aie"],
    "mtk_ccd_remoteproc": ["ccd_rpmsg"],
    "mtk_ccuv": ["mtk_smi_dbg"],
    "mtk_mbraink": ["ged", "mtk_dvfsrc_helper", "mtk_gpufreq_wrapper", "mtk_lpm_dbg_common_v2", "mtk_swpm", "scp"],
    "mtk_mmdvfs_debug_v3": ["clk_common", "mtk_mmdvfs", "mtk_mmdvfs_debug", "mtk_mmdvfs_ftrace", "mtk_mmdvfs_v3", "mtk_smi_dbg"],
    "mtk_mmdvfs_v3_start": ["mtk_mmdvfs_debug_v3", "mtk_mmdvfs_v3"],
    "mtk_vmm_isp71_regulator": ["mtk_ccuv"],
    "snd_soc_aw882xx": ["hardware_info", "mtk_sp_spk_amp"],
    "snd_soc_fs19xx": ["hardware_info", "mtk_sp_spk_amp"],
    "snd_soc_mt6878_afe": ["mtk_peak_power_budget", "snd_soc_audiodsp_common", "snd_soc_mtk_common"],
    "snd_soc_sipa": [],
    "snd_soc_sipa_tuning": ["snd_soc_sipa"],
    "t_base_tui": ["mcDrvModule_ffa", "mediatek_drm", "mtk_sec_heap", "tmem_ffa", "tui_common"],
    "tms_device_modules": ["spi_mt65xx"],
    "tui_common": [],
    "c2ps_perf_ioctl": [],
    "connfem": [],
    "frs": ["mtk_fpsgo"],
    "gps_pwr": ["connadp"],
    "gps_scp": ["connscp"],
    "hbt": [],
    "iommu_test": [],
    "mtk_c2ps": ["c2ps_perf_ioctl", "cpufreq_sugov_ext", "scheduler"],
    "mtk_disp_sec": ["cmdq_sec_drv", "mediatek_drm", "mtk_cmdq_drv_ext", "mtk_sec_heap"],
    "mtk_fpsgo": ["cpufreq_sugov_ext", "ged", "mediatek_drm", "mtk_perf_ioctl", "powerhal_cpu_ctrl", "scheduler"],
    "mtk_hcp": ["mtk_slbc", "system_heap"],
    "mtk_imgsys_cmdq": ["cmdq_sec_drv", "mtk_cmdq_drv_ext", "mtk_smi_dbg"],
    "mtk_imgsys_isp7sp": ["mtk_hcp", "mtk_imgsys_v4l2", "mtk_smi"],
    "mtk_imgsys_v4l2": ["iommu_debug", "mtk_hcp", "mtk_imgsys_cmdq", "mtk_ipesys_me", "mtk_smi"],
    "mtk_ipesys_me": [],
    "mtk_lpm_dbg_mt6878": ["mtk_lpm_dbg_common_v2", "mtk_swpm"],
    "mtk_swpm_cpu_dbg_v6878": ["mtk_swpm", "sspm_v3"],
    "mtk_swpm_dbg_v6878": ["mtk_qos", "mtk_swpm", "mtk_swpm_dbg_common_v1", "sspm_v3"],
    "sec": [],
    "xiaomi_spi_tee": ["mtk_disp_notify", "spi_mt65xx"],
    "cmdq_sec_drv": ["gz_tz_system", "mmprofile", "mtk_cmdq_drv_ext"],
    "fhctl": ["clk_common", "gpueb", "mcupm", "mtk_tinysys_ipi"],
    "gz_main_mod": ["ffa_v11", "gz_ipc_mod", "gz_trusty_mod", "gz_tz_system", "mtk_sec_heap"],
    "iommu_gz": ["gz_tz_system"],
    "mtk_heap_debug": ["mtk_sec_heap", "system_heap"],
    "mtk_sec_heap": ["iommu_gz", "system_heap", "tmem_ffa"],
    "mtk_vcu": ["cmdq_sec_drv", "iommu_gz", "mtk_cmdq_drv_ext", "mtk_sec_heap", "mtk_vcodec_common", "vcp_status"],
    "pda_drv_mt6878": ["mtk_mmdvfs_v3"],
    "sapu": ["gz_trusty_mod", "gz_tz_system", "mtk_sec_heap"],
    "tmem_ffa": ["ffa_v11", "gz_tz_system", "iommu_gz", "mcDrvModule_ffa"],
    "usb_offload": ["adsp", "audio_ipi", "clk_common", "mtu3", "xhci_mtk_hcd_v2"],
    "widevine_driver": ["mtk_sec_heap"],
    "atf_logger": [],
    "audio_ipi": ["adsp"],
    "c2k_usb": ["ccci_md_all"],
    "c2k_usb_f_via_atc": ["c2k_usb"],
    "c2k_usb_f_via_ets": ["c2k_usb"],
    "c2k_usb_f_via_modem": ["c2k_usb"],
    "camera_af_media": [],
    "ccidvfs": ["cpufreq_sugov_ext"],
    "cpudvfs": [],
    "cpufreq_sugov_ext": ["thermal_interface"],
    "cpuqos_v3": [],
    "flashlight": ["mtk_battery_oc_throttling", "mtk_bp_thl", "mtk_low_battery_throttling", "mtk_pbm", "mtk_peak_power_budget"],
    "gz_ipc_mod": ["gz_trusty_mod"],
    "gz_irq_mod": ["gz_trusty_mod"],
    "gz_log_mod": ["gz_trusty_mod"],
    "gz_trusty_mod": [],
    "gz_tz_system": ["gz_ipc_mod", "gz_trusty_mod"],
    "gz_virtio_mod": ["gz_trusty_mod"],
    "haptic": ["hardware_info"],
    "hf_manager": [],
    "lm3644": ["flashlight"],
    "load_track": [],
    "main2_vcm": [],
    "main3_vcm": [],
    "main4_vcm": [],
    "main_vcm": [],
    "mcupm": ["mtk_mbox", "mtk_tinysys_ipi"],
    "md_cooling_all": ["ccci_md_all", "thermal_trace"],
    "mddp": ["ccci_md_all"],
    "mt6369_accdet": [],
    "mtk_btcvsd": [],
    "mtk_cg_peak_power_throttling": [],
    "mtk_cm_ipi": ["tinysys_scmi"],
    "mtk_cm_mgr": ["mtk_cm_ipi", "mtk_disp_notify"],
    "mtk_cm_mgr_mt6878": ["mtk_cm_ipi", "mtk_cm_mgr", "mtk_dramc", "mtk_dvfsrc"],
    "mtk_composite": [],
    "mtk_core_ctl": ["cpufreq_sugov_ext", "mtk_cpu_power_throttling", "scheduler", "thermal_interface"],
    "mtk_cpu_power_throttling": ["mtk_battery_oc_throttling", "mtk_bp_thl", "mtk_low_battery_throttling"],
    "mtk_gpu_power_throttling": ["mtk_battery_oc_throttling", "mtk_bp_thl", "mtk_gpufreq_wrapper", "mtk_low_battery_throttling"],
    "mtk_ioctl_powerhal": [],
    "mtk_ioctl_touch_boost": [],
    "mtk_jpeg": ["mtk_smi"],
    "mtk_lpm": [],
    "mtk_lpm_dbg_common_v2": ["mtk_lpm", "mtk_swpm"],
    "mtk_lpm_plat_v1": ["mtk_lpm", "mtk_lpm_dbg_common_v2"],
    "mtk_md_power_throttling": ["ccci_md_all", "mtk_battery_oc_throttling", "mtk_bp_thl", "mtk_low_battery_throttling", "pmic_lbat_service"],
    "mtk_peak_power_budget": ["mtk_battery_oc_throttling", "mtk_low_battery_throttling"],
    "mtk_perf_common": ["blocktag", "cpufreq_sugov_ext", "mtk_qos", "thermal_interface"],
    "mtk_perf_ioctl": [],
    "mtk_perf_ioctl_magt": [],
    "mtk_pmic_oc_debug": ["ccci_md_all"],
    "mtk_scp_audiocommon": ["adsp", "mtk_mbox", "scp"],
    "mtk_scp_ultra": ["mtk_afe_external"],
    "mtk_scp_vow": ["mtk_afe_external", "mtk_vow", "scp"],
    "mtk_soc_offload_common": ["audio_ipi", "mtk_afe_external", "snd_soc_audiodsp_common"],
    "mtk_sp_spk_amp": ["audio_ipi", "snd_soc_audiodsp_common"],
    "mtk_ssc": ["tinysys_scmi"],
    "mtk_ssc_dbg_v2": ["mtk_ssc"],
    "mtk_swpm": ["mtk_qos", "sspm_v3", "tinysys_scmi"],
    "mtk_swpm_dbg_common_v1": ["ged", "mtk_gpu_hal", "mtk_swpm", "mtk_swpm_perf_arm_pmu"],
    "mtk_u_ether": ["rps_perf"],
    "mtk_usb_f_rndis": ["mtk_u_ether"],
    "mtk_vcodec_common": ["scheduler", "system_heap"],
    "mtk_vmm_notifier": [],
    "mtk_vow": ["mtk_tinysys_ipi", "scp"],
    "nxp_i2c": [],
    "p73": ["nxp_i2c", "spi_mt65xx"],
    "powerhal_cpu_ctrl": ["ccidvfs", "mtk_ioctl_powerhal"],
    "scheduler": ["cpufreq_sugov_ext", "cpuqos_v3", "powerhal_cpu_ctrl", "thermal_interface"],
    "sensorhub": ["hf_manager", "mtk_tinysys_ipi", "scp"],
    "si_haptic": ["hardware_info"],
    "simtray": [],
    "snd_soc_audiodsp_common": ["adsp", "audio_ipi", "mtk_afe_external"],
    "snd_soc_mt6369": ["mt6369_accdet"],
    "snd_soc_mtk_common": ["adsp", "audio_ipi", "ccci_md_all", "ccci_util_lib", "mtk_afe_external", "mtk_scp_ultra", "snd_soc_audiodsp_common"],
    "snd_soc_mtk_scp_ultra": ["mtk_afe_external", "mtk_scp_ultra", "mtk_tinysys_ipi", "scp"],
    "sub_vcm": [],
    "task_turbo": ["cpufreq_sugov_ext", "scheduler"],
    "thermal_trace": ["thermal_interface"],
    "touch_boost": ["mtk_ioctl_touch_boost"],
    "trace_mmstat": [],
    "uload_ind": ["load_track"],
    "vcp": ["clk_common", "irq_dbg", "mtk_mbox", "mtk_smi_dbg", "mtk_tinysys_ipi", "system_heap", "vcp_status"],
}


def radio_providers(base):
    expected = {"rfkill", "bluetooth", "libarc4"}
    order = [key(n) for n in read_list(base / "modules.load.system.6.12")]
    providers = [name for name in order if name in expected]
    if (set(providers) != expected or len(providers) != len(expected) or
            providers.index("rfkill") > providers.index("bluetooth")):
        raise ValueError("invalid system radio providers")
    return providers


def verify_clients(vendor, ramdisk):
    ordered = [key(name) for name in vendor]
    boot = [key(name) for name in ramdisk]
    if any(boot.count(mod) != 1 for mod in ("adsp", "et5904", "perf_helper")):
        raise ValueError("missing or duplicated early ADSP, ET5904 or perf_helper")
    for provider in ("mtk_mbox", "mtk_slbc", "aee_aed", "clk_common"):
        if provider not in boot or boot.index(provider) >= boot.index("adsp"):
            raise ValueError(f"adsp: unavailable provider {provider}")
    resident = set(boot)
    seen = set()
    for name in ordered:
        if name in seen or name in resident:
            raise ValueError(f"duplicate vendor module {name}")
        missing = set(VENDOR_CLIENTS.get(name, ())) - seen - resident
        if missing:
            raise ValueError(f"{name}: unavailable providers {sorted(missing)}")
        seen.add(name)
    absent = VENDOR_CLIENTS.keys() - seen
    if absent:
        raise ValueError(f"missing vendor clients {sorted(absent)}")


def test_client_order(base=HERE):
    """Reject missing clients, duplicates and provider order regressions."""
    for profile in ("standard", "ISE"):
        root = base / "candidates" / profile
        vendor, early = ([key(n) for n in read_list(root / ("modules.load." + part))]
                         for part in ("vendor", "vendor_ramdisk"))
        early.extend(radio_providers(base))
        verify_clients(vendor, early)
        tests = 0

        def reject(late, boot):
            nonlocal tests
            try:
                verify_clients(late, boot)
            except ValueError:
                tests += 1
                return
            raise AssertionError(f"{profile}: accepted invalid module order")

        for name, deps in VENDOR_CLIENTS.items():
            reject([n for n in vendor if n != name], early)
            reject(vendor + [name], early)
            for dep in deps:
                if dep in early:
                    reject(vendor, [n for n in early if n != dep])
                else:
                    broken = vendor.copy()
                    broken.remove(dep)
                    broken.insert(broken.index(name) + 1, dep)
                    reject(broken, early)
        for name in ("adsp", "et5904", "perf_helper"):
            reject(vendor, early + [name])
            reject(vendor, [n for n in early if n != name])
        print(profile, "invalid load orders rejected", tests)


def matrix(rows, base=HERE):
    """Generate a deterministic reference-to-candidate table, never a load list."""
    flat, ranking = report(rows, base)
    profiles = []
    for profile in ("standard", "ISE"):
        folder = base / "candidates" / profile
        parts = {"ramdisk": folder / "modules.load.vendor_ramdisk",
                 "vendor": folder / "modules.load.vendor",
                 "system": base / "modules.load.system.6.12"}
        verify_clients(read_list(parts["vendor"]), read_list(parts["ramdisk"]) + radio_providers(base))
        mapping = {}
        for part, path in parts.items():
            for index, module in enumerate(read_list(path), 1):
                mapping.setdefault(key(module), []).append(f"{part}#{index}")
        profiles.append(mapping)
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["Referência", "Arquivo", "Kernel original", "Padrão", "ISE",
                     "Dependentes pendentes", "Dependências ausentes diretas",
                     "Alvos literais no código", "Revisão"])
    for index, (entry, name, deps, release, targets) in enumerate(rows, 1):
        n = key(entry)
        where = [" ".join(p.get(n, ())) for p in profiles]
        flags = []
        if n != key(name):
            flags.append("nome interno divergente")
        if release != "6.1.115-android14-11-g15551c4b2ca8":
            flags.append("versão de origem divergente")
        if any("system#" in place for place in where):
            flags.append("verificar proprietário no sistema")
        if n in flat:
            flags.append("revisar dependências" if flat[n] else "sem bloqueio por nome")
        writer.writerow([index, entry, release, *where, ranking.get(n, ""),
                         " ".join(d for d in deps if any(d not in p for p in profiles)),
                         " ".join(targets), " / ".join(flags)])
    return buf.getvalue()


if __name__ == "__main__":
    if sys.argv[1] == "scan":
        scan(Path(sys.argv[2]), Path.cwd())
    elif sys.argv[1] == "report":
        report(json.loads((HERE / "vendor-reference.json").read_text()))
    elif sys.argv[1] in ("matrix", "check"):
        if sys.argv[1] == "check":
            test_client_order()
        contents = matrix(json.loads((HERE / "vendor-reference.json").read_text()))
        table = HERE / "candidates" / "vendor.csv"
        if sys.argv[1] == "matrix":
            table.write_text(contents, encoding="utf-8")
        elif table.read_text(encoding="utf-8") != contents:
            raise ValueError("vendor.csv differs from the audited inventories")
    else:
        raise SystemExit("use scan PATH, report, matrix or check")
