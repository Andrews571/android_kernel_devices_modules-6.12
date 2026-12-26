# Malachite · MT6878 · Linux 6.12 integration

**Development only. No flashable build.** No boot, hardware or power tests have run. This branch starts at [port/clock](https://github.com/Andrews571/android_kernel_devices_modules-6.12/commit/427f64b08a1d2ca5a11055d7183d690d35563a08).

## Reproducing the checks

Both jobs run on Ubuntu 24.04 for ARM64. Open the linked runs and use Re-run jobs on the same revision for an exact source replay. The workflows pin source revisions, but distribution tools can change.

* [ACK build and strict modpost](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/51870553732) runs on changes to the VMM SPM source or [its workflow](.github/workflows/malachite-ack.yml). It builds [Android common](https://github.com/aosp-mirror/kernel_common/tree/105b5745f1d771060aa9fb7f75821f69bb2298fd) with gki_defconfig, Clang, 4 KiB pages, CFI, BTF and MODVERSIONS. The Image and in-tree modules built successfully. Module.symvers has 17,155 entries. External Kbuild linked mtk-vmm-spm.ko with vermagic starting with `6.12.52-4k-g105b5745f1d7`. The job checked __versions and the MT6878 compatible string. Only build metadata is retained for seven days. This check uses a source build and does not certify Android KMI compliance.
* [Board and object checks](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/51957099775) run on pushes to this branch except documentation and the ACK workflow. [The workflow](.github/workflows/malachite-check.yml) uses modules_prepare with an MGK fragment and explicit vendor defines for isolated compilation. External Kconfig symbols can disappear during olddefconfig. This is separate from the strict ACK job. All 30 objects compiled in two groups of 15, including MT6878 clocks, pinctrl, power domains, DEVAPC, MMQoS, UFS, MMC, MML, DRM and video components. The import scan covers the first group only. A successful compile does not resolve external dependencies.
* [The staged MT6878 GPU port](tools/malachite/mt6878-gpu/README.md) keeps the 6.1 firmware headers together with a dedicated transport. [Object checks](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/51967785288) compiled the DVFS pair and transport. [Strict modpost](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/51964328149) linked both GPUFreq modules with twelve other modules, including the MT6878 DEVAPC driver and real PBM, GPU HAL and AEE providers. The test also checks the names and providers of 69 symbols used by the reference GED binary. [The extended job](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/51967785299) links [GED and its providers](tools/malachite/mt6878-ged/README.md) for 24 modules in total. The test isolates the DRM refresh registry. Full DRM and runtime integration are pending. This experiment is outside the default build.

## Mali r44p1 on MT6878

The FMIUI vendor load list names r44 modules. The [r44p1-01eac0 source](https://github.com/mt6878-devs/android_vendor_mediatek_kernel_modules/tree/ce0e09550e0952ede49a10b602aa0198f52d625f/gpu/gpu_mali/mali_avalon/mali-r44p1) has a dedicated MT6878 platform configuration. Matching the suffix alone cannot identify the exact SAGA revision or confirm userspace compatibility.

[Strict ARM64 run](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52007603187) · [Build script](tools/malachite/mali/build.sh) · [API changes](tools/malachite/mali/ack-6.12.patch)

The job links 27 modules including three external Mali drivers. The table maps their OF aliases to the merged reference tree. The inventory below only scans in-tree literals. None of these devices has been probed on hardware.

| Module | Direct dependencies | Matching node |
| --- | --- | --- |
| `mali_prot_alloc_mt6878_r44.ko` | None declared | `/soc/protected-memory-allocator@13c3f000` |
| `mali_mgm_mt6878_r44.ko` | emi | `/mgm` |
| `mali_kbase_mt6878_r44.ko` | mtk_gpufreq_wrapper, ged, mtk_gpu_hal, emi | `/soc/mali@13000000` |

The workflow checks AArch64, release, version sections and provider names. External module BTF is skipped because the metadata bundle omits vmlinux.

Run `bash tools/malachite/link-gpueb.sh /path/to/prepared/ack` from the repository root with the same ARM64 configuration, kernel release and Module.symvers as the workflow. The script downloads the pinned tree, patches a temporary checkout and builds against the preceding stages. No kernel modules are installed. The test excludes mali_dmabuf_test.

The port moves reclaim callbacks for the memory group manager, contexts, pools and CSF tiler heaps to dynamically allocated shrinkers. It also adapts platform removal, DMA segment sizing, debugfs file lifetime and unsigned offsets. The board configuration must select the same GPUFreq v2 and GED headers as the provider builds.

The [FMIUI proprietary file list](https://github.com/FMIUI/android_device_xiaomi_malachite/blob/0925324ab96c02fd817a1fbe371fc531e843f0fc/proprietary-files.txt) includes `vendor/firmware/mali_csffw.bin`, the default filename requested by Kbase. It also lists GLES and Vulkan libraries. File names do not establish firmware protocol or userspace ABI compatibility.

Before device testing, compare the CSF firmware and device tree with the target ROM, confirm protected memory and IOMMU mappings, and integrate the full DRM stack. Runtime checks should cover GPU context teardown under memory pressure, protected playback, suspend/resume and frequency transitions.

## Display and touchscreen bring-up

[Board run](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52008995801) · [Object build](tools/malachite/display/build.sh) · [6.12 adaptations](tools/malachite/display/ack-6.12.patch)

The test builds ten ARM64 objects from the pinned [MT6878 source](https://github.com/mt6878-devs/android_kernel_device_modules/tree/034b70b1cbe1bb56f134bcb9d462daaec89aec7b/drivers/gpu/drm), including Xiaomi display support. It checks the four physical O16U variants and virtual fallback against the reference compatible strings. The physical objects contain callbacks for doze brightness, fingerprint illumination and dynamic FPS. DSI, MIPI TX, OVL and WDMA match the MT6878 identifiers. The tenth object is the MediaTek panel extension. No panel command sequence or voltage table has changed. This is an isolated build outside the default target. The ten objects still need integration with the rest of DRM, CMDQ, clocks and power management.

[Strict module run](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52008995816) · [Module test](tools/malachite/display/link.sh) · [Panel identity](tools/malachite/display/tp_get_lcd_name.c)

Two supporting modules, `mtk_panel_ext.ko` and `tp_get_lcd_name.ko`, are linked separately against ACK. The latter stores an integer instead of retaining a panel-owned string. Reading before registration returns -1. A host test covers initial state, released name storage, three known IDs and unknown inputs.

| O16U suffix | Reference touch ID |
| --- | --- |
| 42_02_0a | 0 |
| 36_02_0b | 1 |
| 44_0f_0c | 2 |
| 42_02_0d or virtual | Unmapped (-1) |

The [reference Goodix driver](https://github.com/mt6878-devs/android_kernel_device_modules/blob/034b70b1cbe1bb56f134bcb9d462daaec89aec7b/drivers/input/touchscreen/GT9916R/goodix_ts_core.c#L4344-L4362) registers its SPI bus only for ID 0. If the panel has not probed yet, initialization can return success without registering touch. The [FMIUI recovery list](https://github.com/FMIUI/android_device_xiaomi_malachite-kernel/blob/f999ba382c37626a336fe054672f3f048924ba38/modules.load.recovery) orders panel drivers before GT9916R, but does not establish probe completion or normal boot order. Check module dependency resolution and defer touch binding until the active panel is known. Do not infer a controller for 42_02_0d from the shared prefix.

## Goodix GT9916R and Xiaomi Touch

[Strict ARM64 build](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52011737072) · [Board regression run](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52011736925) · [6.12 patch](tools/malachite/touch/ack-6.12.patch) · [Probe-order test](tools/malachite/touch/test-probe.sh)

The [display build](tools/malachite/display/link.sh) applies the touch patch to a disposable checkout at `034b70b1cbe1bb56f134bcb9d462daaec89aec7b`. Use `bash tools/malachite/display/link.sh /path/to/prepared/ack` from the repository root with the matching ACK configuration and Module.symvers. The [touch stage](tools/malachite/touch/link.sh) builds all nine Goodix sources, both Xiaomi Touch sources and the Xiaomi display notifier. This brings the isolated strict job to 32 modules, including test-only providers. The default vendor build is unchanged.

| Linked module | Check |
| --- | --- |
| `gt9916r.ko` | Declares tp_get_lcd_name, xiaomi_touch_common and mi_disp_notifier |
| `xiaomi_touch_common.ko` | Publishes readiness after setup and clears it before removal |
| `mi_disp_notifier.ko` | Standalone notifier for this link test only |

The driver registers the platform driver first, then SPI. A failed SPI registration unwinds the platform registration. SPI probe returns -EPROBE_DEFER before bus setup when the panel ID is negative or Xiaomi Touch is pending. IDs 1 and 2 return -ENODEV. Only ID 0 with a ready touch provider reaches SPI setup. An unmapped panel can remain deferred. A host harness runs the patched gate and registration routines with simulated buses. It does not exercise actual deferred probing, controller I/O or suspend. The port also uses the kernel-provided Netlink sender port for Xiaomi Touch registration. Check event delivery with the target userspace.

**Packaging constraints.** Integrate the notifier into mediatek-drm before shipping. Never install the isolated provider alongside the real one. The reference module's hardware_info dependency is absent in this source build. Verify the active controller, firmware selection, hardware reporting, DT2W, FOD, panel blanking and resume on the target. The 42_02_0d controller and FocalTech path remain unverified.

## Board evidence and release blockers

The [FMIUI reference](https://github.com/FMIUI/android_device_xiaomi_malachite-kernel/tree/f999ba382c37626a336fe054672f3f048924ba38) is a separate baseline. Sampled vendor modules target `6.1.115-android14-11-g15551c4b2ca8`. Never reuse those modules on 6.12. See [Android KMI scope](https://source.android.com/docs/core/architecture/kernel/stable-kmi).

1. **Early boot.** Build the entire vendor module graph and verify symbol versions, dependencies and first-stage load order for storage, pinctrl, clocks, power domains, regulators and IOMMU. Check that UFS power transitions follow the board property. A matching OF string cannot establish that a driver probes.
2. **Device tree.** The same pinned DTBO applies to both bases. The merged trees contain 571 and 576 distinct compatible strings with none lost. There are 128 property differences after heuristic phandle normalization. Check charging thresholds and battery tables against the actual SKU. CI checks the MT6369 VIN1 100 kΩ pull-up, thermal-ntc6 wiring and always-on VANT18. Validate the sensor on hardware before sustained load.
3. **GPU.** The generic 6.12 shared GPUEB status structure grows from 9,452 to 10,456 bytes. The ceiling and floor offsets move from 172/176 to 180/184 and working_table_gpu moves from 1,004 to 1,148. Confirm the firmware protocol and both ends of the shared layout before enabling GPU DVFS. See [layout probe](tools/malachite/gpueb-layout.sh).
4. **Display and input.** Link the full MMSYS, OVL, WDMA, MIPI TX, DSI and panel stack. Replace the temporary notifier with full mediatek-drm and reconcile hardware_info with the target build. Test touch, fingerprint, AOD, refresh switching, DT2W and suspend separately.
5. **Packaging.** Match actual boot image headers, ramdisk and partition layout. Verify boot, vendor_boot, DTB/DTBO, system_dlkm, vendor_dlkm and any ODM modules as a set. Check VINTF, verified boot, firmware, recovery and rollback before device trials. [FMIUI BoardConfig](https://github.com/FMIUI/android_device_xiaomi_malachite/blob/shinkai/BoardConfig.mk) provides a prebuilt integration route once that set exists. A custom ROM may need additional HAL or init changes.

For read-only device identification from a trusted local checkout, run `adb shell sh < tools/malachite/inventory.sh`. Do not commit personal device logs.

## Enabled nodes for source review

The [comparison](tools/malachite/compare_dt.py) found these 37 compatible strings in the 6.1 C or header files and the enabled merged tree, but did not find the same literals in the 6.12 drivers or sound sources. The last column indicates another literal for that node was found. This heuristic misses generated strings and external drivers. Multiple panels may represent alternative SKUs.

| Compatible | First matching node | Alternative literal |
| --- | --- | --- |
| `acl,slg` | `/acl_slg` | No |
| `arm,mali-valhall` | `/soc/mali@13000000` | Yes |
| `arm,physical-memory-group-manager` | `/mgm` | No |
| `arm,protected-memory-allocator` | `/soc/protected-memory-allocator@13c3f000` | No |
| `awinic,aw882xx_smartpa` | `/soc/i2c@11e01000/aw882xx@34` | No |
| `awinic,awinic_haptic` | `/soc/i2c@11d72000/haptic_hv@5A` | No |
| `bq,bq25960-standalone` | `/soc/i2c@11e00000/bq25960@65` | No |
| `etek,et5904` | `/soc/i2c@11e01000/etek,ldo@50` | No |
| `goodix,gt9916r` | `/soc/spi3@11013000/gdx-cli@0` | No |
| `maxim,ds28e30` | `/maxim_ds28e16` | No |
| `mediatek,et7480-audioswitch` | `/soc/i2c@11e01000/et7480@42` | No |
| `mediatek,mt6878-disp` | `/soc/dispsys-config@14000000` | No |
| `mediatek,mt6878-disp-mutex` | `/soc/disp-mutex0@14001000` | Yes |
| `mediatek,mt6878-disp-ovl` | `/soc/disp-ovl0-2l@14002000` | No |
| `mediatek,mt6878-disp-wdma` | `/soc/disp-wdma1@1401c000` | No |
| `mediatek,mt6878-dsi` | `/soc/dsi0@1401a000` | No |
| `mediatek,mt6878-mipi-tx` | `/soc/mipi-tx-config0@11e50000` | No |
| `mediatek,mt6878-mt6369-sound` | `/sound` | No |
| `mediatek,mt6878-sound` | `/soc/mt6878-afe-pcm@11050000` | No |
| `mediatek,pmic-auxadc` | `/soc/i2c@11280000/mt6375@34/auxadc` | Yes |
| `mt6878,apu_top_3` | `/soc/apu-top-3@1c000000` | No |
| `nxp,p61` | `/soc/spi5@11015000/p61@0` | No |
| `o16u_36_02_0b_dsc_vdo,lcm` | `/soc/dsi0@1401a000/panel2@1` | No |
| `o16u_42_02_0a_dsc_vdo,lcm` | `/soc/dsi0@1401a000/panel1@0` | No |
| `o16u_42_02_0d_dsc_vdo,lcm` | `/soc/dsi0@1401a000/panel4@3` | No |
| `o16u_44_0f_0c_dsc_vdo,lcm` | `/soc/dsi0@1401a000/panel3@2` | No |
| `o16u_virtual_default_dsc_vdo,lcm` | `/soc/dsi0@1401a000/panel5@4` | No |
| `qcom,nq-nci` | `/soc/i2c@11c22000/nxp@28` | No |
| `sc,sc8541-standalone` | `/soc/i2c@11e00000/sc8541@6A` | No |
| `si,sia91xx` | `/odm/sia91xx@L` | No |
| `si,sia91xx-i2c` | `/soc/i2c@11e01000/sia91xx_i2c@L` | No |
| `silicon,sih_haptic_688X` | `/soc/i2c@11d72000/sih6887_haptic@6B` | No |
| `st,stick` | `/st_stick` | No |
| `xiaomi,mitee` | `/mitee` | No |
| `xiaomi,onewire_gpio` | `/onewire_gpio` | No |
| `xiaomi,simtray-status` | `/simtray` | No |
| `xiaomi,xiaomi-fp` | `/soc/spi0@11010000/fingerprint@0` | No |
