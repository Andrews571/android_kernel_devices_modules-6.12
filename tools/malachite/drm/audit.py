#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Collect link evidence from temporary builds. No driver is installed or loaded."""
import hashlib
import shutil
import json
import os
import subprocess
import sys
from graphlib import TopologicalSorter
from pathlib import Path


def canonical(name):
    return name.replace("-", "_")


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def collect(root, directories):
    for directory in directories:
        for ko in Path(directory).glob("*.ko"):
            if ko.name == "mtk_drm_arr.ko" or (
                ko.name == "ged.ko" and Path(directory).name == "ged" and
                (ko.parent / "mtk_drm_arr.ko").exists()
            ):
                continue
            name = canonical(ko.stem)
            if name in ("mtk_drm_arr", "mi_disp_notifier"):
                raise ValueError(f"test-only provider {name}")
            info = output("modinfo", "-F", "depends", ko)
            deps = sorted(canonical(n) for n in info.split(",") if n)
            imports = {}
            for line in output("modprobe", "--show-modversions", ko).splitlines():
                crc, sym = line.split()
                imports[sym] = int(crc, 16)
            if not imports:
                raise ValueError(f"{name}: no import versions")
            exports = {}
            table = ko.parent / "Module.symvers"
            # A shared Kbuild invocation links mediatek_v2 and mml from their parent.
            if ko.parent.name in ("mediatek_v2", "mml"):
                table = ko.parent.parent / "Module.symvers"
            for line in table.read_text().splitlines():
                crc, sym, owner, *_ = line.split()
                if canonical(Path(owner).name) == name:
                    exports[sym] = int(crc, 16)
            stage = root.parent / "binaries"
            stage.mkdir(exist_ok=True)
            with ko.open("rb") as src:
                checksum = hashlib.file_digest(src, "sha256").hexdigest()
            shutil.copyfile(ko, stage / ko.name)
            (stage / (ko.name + ".sha256")).write_text(checksum + "\n")
            with (root / (name + ".json")).open("x") as fp:
                json.dump(dict(deps=deps, imports=imports, exports=exports), fp)


ACK_MODULES = ("mm/zsmalloc", "net/rfkill/rfkill", "lib/crypto/libarc4",
               "net/bluetooth/bluetooth")


def check_rebuilt(mods, ack):
    for module in ACK_MODULES:
        name = Path(module).name
        expected = {}
        for line in ack.splitlines():
            crc, sym, owner, *_ = line.split()
            if owner == module:
                expected[sym] = int(crc, 16)
        if not expected or expected != mods[name]["exports"]:
            raise ValueError(f"rebuilt {name} differs from pinned ACK exports")
        print(f"{name} ACK export match {len(expected)}/{len(expected)} (100%)")


def verify(mods, ack):
    check_rebuilt(mods, ack)
    providers = {}
    for line in ack.splitlines():
        crc, sym, owner, *_ = line.split()
        if owner not in ACK_MODULES:
            providers[sym] = (canonical(Path(owner).name), int(crc, 16))
    for name, mod in mods.items():
        for sym, crc in mod["exports"].items():
            if sym in providers:
                raise ValueError(f"duplicate export {sym} in {name} and {providers[sym][0]}")
            providers[sym] = (name, crc)
    graph = {}
    count = 0
    for name, mod in mods.items():
        required = set()
        for sym, crc in mod["imports"].items():
            owner, expected = providers[sym]
            if expected != crc:
                raise ValueError(f"{name}: {sym} CRC {crc:#x} != {expected:#x} from {owner}")
            if owner not in ("vmlinux", name):
                required.add(owner)
            count += 1
        declared = set(mod["deps"])
        if required != declared:
            raise ValueError(f"{name}: dependency mismatch {sorted(required ^ declared)}")
        graph[name] = declared & mods.keys()
    order = list(TopologicalSorter(graph).static_order())
    print(f"Verified {count} import versions across {len(order)} modules")
    print("Dependency order only, not a first-stage load list:", *order)
    return graph


if __name__ == "__main__":
    root = Path(os.environ["MALACHITE_EXPORTS"]) / "evidence"
    root.mkdir(exist_ok=True)
    if sys.argv[1] == "collect":
        collect(root, sys.argv[2:])
    else:
        mods = {p.stem: json.loads(p.read_text()) for p in sorted(root.glob("*.json"))}
        if "xhci_mtk_hcd_v2" not in mods:
            raise ValueError("missing MediaTek USB host controller")
        first_stage = set("""i2c_mt65xx spi_mt65xx pwm_mtk_disp mtk_wdt
            sec_rng nvmem_mtk_devinfo mt6685_core mt6685_audclk rtc_mt6685
            bootprof log_store usb_meta mtk_pep mtk_pep20 mtk_pep40 mtk_pep45
            leds_mtk_disp leds_mtk_pwm regulator_vibrator timer_mediatek mtk_vmm_spm pidmap mtk_printk_ctrl
            cache_parity bus_parity dbg_error_flag dbgtop_drm last_bus pmic_lvsys_notify mtk_battery_oc_throttling
            mtk_mbox_mailbox mux_switch mtk_swpm_perf_arm_pmu mtk_slbc mtk_mminfra_imax usb_boost usb_logger
            mtk_scpsys_bringup clkbuf mtk_pwm mtk_irtx_pwm
            thermal_generic_adc nvmem_mt635x_efuse mtk_pm_domain_disable_unused mtk_dvfsrc_start
            mtk_low_battery_throttling mtk_bp_thl clk_bringup clk_disable_unused clk_fmeter_mt6878 clk_chk_mt6878 pd_chk_mt6878
            clk_dbg_mt6878 mtk_dcm mt6878_dcm mtk_socinfo mediatek_cpufreq_hw zsmalloc zram reboot_mode syscon_reboot_mode reset_ti_syscon arm_dsu_pmu 8250_mtk mtk_uart_apdma mtk_icc_core
            vcp_status mtk_mmdebug_vcp_stub mtk_mmdvfs_v3 mmqos_common mmqos_mt6878""".split())
        if first_stage - mods.keys():
            raise ValueError(f"missing first-stage candidates: {sorted(first_stage - mods.keys())}")
        clients = set("""imgsensor mtk_cam_isp7sp mtk_vcodec_dec_v1 mtk_vcodec_enc_v1 wlan_drv_gen4m_6878 lb perf_helper apusys apu_top xiaomi_wifi_gpio cpumaxfreq mi_sw_sync cfg80211 mac80211 conninfra wmt_chrdev_wifi_connac2 bt_drv_6878 fmradio_drv_connac2x gps_drv_dl_v051 mali_dmabuf_test_mt6878_r44 mtk_mmdvfs_debug_v3 mtk_mmdvfs_v3_start tui_common snd_soc_aw882xx snd_soc_fs19xx snd_soc_mt6878_afe et7480 snd_soc_sipa snd_soc_sipa_tuning mt6878_mt6369 tms_device_modules mtk_mbraink mtk_ccuv ccd_rpmsg mtk_ccd_remoteproc mtk_aie mtk_aie_debug_7sp_2 camera_dpe_isp7sp imgsensor_glue camera_eeprom_v4l2 flashlights_led191 dw9781c mtk_vmm_isp71_regulator t_base_tui mtk_hcp mtk_imgsys_cmdq mtk_imgsys_v4l2 mtk_imgsys_isp7sp mtk_ipesys_me mtk_disp_sec iommu_test sec mtk_fpsgo frs mtk_swpm_dbg_v6878 mtk_swpm_cpu_dbg_v6878 mtk_lpm_dbg_mt6878 xiaomi_spi_tee mtk_c2ps c2ps_perf_ioctl hbt connfem gps_pwr gps_scp iommu_gz tmem_ffa gz_main_mod cmdq_sec_drv pda_drv_mt6878 mtk_sec_heap mtk_heap_debug usb_offload mtk_vcu widevine_driver sapu fhctl et5904 haptic si_haptic simtray nxp_i2c p73 mtk_peak_power_budget flashlight lm3644 adsp mcupm vcp sensorhub audio_ipi mtk_scp_audiocommon snd_soc_audiodsp_common mtk_soc_offload_common snd_soc_mtk_common mtk_sp_spk_amp mtk_scp_vow snd_soc_mtk_scp_ultra mt6369_accdet snd_soc_mt6369 mtk_vcodec_common mtk_swpm mtk_swpm_dbg_common_v1 mtk_lpm mtk_lpm_dbg_common_v2 mtk_lpm_plat_v1 mtk_perf_common cpudvfs ccidvfs powerhal_cpu_ctrl scheduler mtk_core_ctl touch_boost task_turbo mtk_jpeg mtk_vow mtk_scp_ultra mtk_cg_peak_power_throttling cpuqos_v3 cpufreq_sugov_ext mtk_u_ether mtk_usb_f_rndis trace_mmstat mtk_vmm_notifier mtk_perf_ioctl_magt mtk_btcvsd""".split())
        if clients - mods.keys():
            raise ValueError(f"missing vendor clients: {sorted(clients - mods.keys())}")
        if len(mods) != 398 or {"mtk_drm_arr", "mi_disp_notifier"} & mods.keys():
            raise ValueError(f"unexpected module set: {sorted(mods)}")
        graph = verify(mods, Path(sys.argv[1]).read_text())
        for consumer in ["gt9916r", "ged"] + [m for m in mods if m.startswith("panel_o16u_")]:
            if "mediatek_drm" not in graph[consumer]:
                raise ValueError(f"{consumer}: missing integrated DRM provider")

        # Guard against a config change silently compiling out storage support.
        storage = {
            "8250_mtk": {"mtk_uart_apdma", "irq_dbg"},
            "mtk_uart_apdma": {"irq_dbg"},
            "zram": {"zsmalloc"},
            "wlan_drv_gen4m_6878": {"cfg80211", "conninfra", "connfem", "connadp", "mddp", "wmt_chrdev_wifi_connac2"},
            "apusys": {"apu_top", "system_heap", "mtk_slbc"},
            "syscon_reboot_mode": {"reboot_mode"},
            "leds_mtk_disp": {"mtk_panel_ext", "mediatek_drm", "leds_mtk"},
            "leds_mtk_pwm": {"mediatek_drm", "leds_mtk"},
            "log_store": {"mrdump"},
            "mtk_pep": {"mtk_charger_algorithm_class", "charger_class", "mtk_charger_framework"},
            "mtk_pep20": {"mtk_charger_algorithm_class", "charger_class", "mtk_charger_framework"},
            "mtk_pep40": {"mtk_charger_algorithm_class", "charger_class", "adapter_class", "mtk_charger_framework"},
            "mtk_pep45": {"mtk_charger_algorithm_class", "charger_class", "adapter_class", "mtk_charger_framework"},
            "slg_verify": {"battery_auth_class"},
            "stick_verify": {"battery_auth_class"},
            "ds28e30_verify": {"battery_auth_class"},
            "auth_battery": {"hardware_info", "battery_auth_class"},
            "sc8541_charger": {"charger_class", "hardware_info"},
            "bq25960_charger": {"charger_class", "hardware_info"},
            "ufs_mediatek_mod": {"ufs_mediatek_dbg", "irq_dbg", "blocktag",
                                 "rpmb", "ise_lpm", "mtk_ise_mailbox"},
            "ise_lpm": {"tinysys_scmi", "mtk_dvfsrc"},
            "blocktag": {"mrdump"},
            "mtk_mmc": {"cqhci", "mtk_mmc_dbg", "rpmb_mtk", "blocktag",
                        "mtk_dvfsrc", "pinctrl_mtk_common_v2_debug"},
            "mtk_mmc_dbg": {"pinctrl_mtk_common_v2_debug", "blocktag", "mrdump"},
            "cqhci": {"blocktag"},
            "rpmb_mtk": {"ufs_mediatek_mod", "rpmb", "mcDrvModule_ffa"},
            "mitee": {"ffa_v11"},
            "mcDrvModule_ffa": {"ffa_v11"},
            "rt5133_regulator": {"extdev_io_class"},
            "mtk_charger_framework": {"charger_class", "adapter_class", "tcpc_class",
                                      "mtk_charger_algorithm_class", "monitor_hang", "moto_chg_tcmd"},
            "mt6375_charger": {"charger_class", "adapter_class"},
            "mtk_pd_charging": {"mtk_charger_framework", "mtk_charger_algorithm_class"},
            "mtk_pd_adapter": {"adapter_class", "tcpc_class"},
            "tcpc_mt6375": {"tcpc_class"},
            "tcpci_late_sync": {"tcpc_class"},
            "rt_pd_manager": {"tcpc_class"},
            "mt6375_adc": {"industrialio_triggered_buffer"},
            "industrialio_triggered_buffer": {"kfifo_buf"},
            "mtk_dvfsrc_helper": {"mtk_dvfsrc", "mtk_dramc", "mtk_mmdvfs_debug"},
            "mtk_dvfsrc_regulator": {"mtk_dvfsrc"},
            "mtk_dvfsrc_devfreq": {"mtk_dvfsrc"},
            "mmqos_mt6878": {"mmqos_common"},
            "mmqos_common": {"mtk_icc_core", "vcp_status",
                             "emi", "mtk_dramc", "mtk_tinysys_ipi", "mtk_mmdvfs_debug",
                             "mtk_mmdvfs_v3", "mtk_smi", "mtk_mmdvfs"},
            "mtk_emi": {"mtk_dvfsrc"},
            "pinctrl_mt6363": {"pinctrl_mtk_v2"},
            "mtk_iommu": {"iommu_secure", "mtk_smi_dbg", "iommu_debug"},
        }
        for consumer, providers in storage.items():
            missing = providers - graph[consumer]
            if missing:
                raise ValueError(f"{consumer}: missing required providers {sorted(missing)}")

        # This covers linked symbols only. Device links and softdeps are separate.
        closure = {}
        for name in TopologicalSorter(graph).static_order():
            closure[name] = set(graph[name])
            for dep in graph[name]:
                closure[name].update(closure[dep])
        for name in ("xhci_mtk_hcd_v2", "ufs_mediatek_mod", "mtk_mmc", "mtk_iommu"):
            print(f"{name} transitive providers ({len(closure[name])}):",
                  *sorted(closure[name]))

        # Recheck the same consumers against the stock standard UFS composition.
        other = root.parent / "standard" / "evidence"
        delta = {p.stem: json.loads(p.read_text()) for p in other.glob("*.json")}
        host = "ufs_mediatek_mod"
        if not {host, "rpmb", "rpmb_mtk", "mtk_mmc", "mcDrvModule_ffa"} <= delta.keys():
            raise ValueError("incomplete standard storage build")
        variant = dict(mods)
        for name in ("ise_lpm", "mtk_ise_mailbox"):
            del variant[name]
        for name, mod in delta.items():
            if name not in variant or mod["exports"] != mods[name]["exports"]:
                raise ValueError(f"{name}: standard variant changed exported ABI")
            if name != host and mod != mods[name]:
                raise ValueError(f"{name}: unexpected difference outside UFS host")
            variant[name] = mod
        print("Standard UFS comparison only (vendor non-ISE composition)")
        standard = verify(variant, Path(sys.argv[1]).read_text())
        if standard[host] != {"ufs_mediatek_dbg", "irq_dbg", "blocktag", "rpmb"}:
            raise ValueError(f"unexpected standard host providers {standard[host]}")
        for symbol in ("ufs_mtk_rpmb_get_raw_dev", "ufs_mtk_rpmb_init"):
            if symbol not in variant[host]["exports"]:
                raise ValueError(f"missing UFS export {symbol}")
        print("Standard host direct providers:", *sorted(standard[host]))
        (root.parent / "profiles-verified").touch()
