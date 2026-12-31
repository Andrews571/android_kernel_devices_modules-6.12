# Malachite · MT6878 · Linux 6.12 integration

**Development only. No flashable build.** No boot, hardware or power tests have run. This branch starts at [port/clock](https://github.com/Andrews571/android_kernel_devices_modules-6.12/commit/427f64b08a1d2ca5a11055d7183d690d35563a08).

## Overall port estimate

**48/100 points toward a daily-use build on the POCO X7 5G.** This engineering estimate weights milestones. It does not predict time remaining. The previous baseline scored 46 under the same criteria. Reopen points if a regression invalidates a check.

### DPC1 private boot and recovery replay · 2026-12-31

[Full assembly](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/53024617084) and [display checks](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/53024617132) passed at d741c1e. [Recovery audit](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/53025382750) and [ARM64 checks](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/53025382830) passed at b931658. The [private lab](tools/malachite/recovery/IMAGE-LAB.md) bound the DPC1 module archives, vendor EROFS and ACK files to the same combined reports. The 19,083,264-byte test boot and every first-stage module matched ARM64 release 6.12.52-4k-g105b5745f1d7. Replacing only platform modules preserved the separate recovery payload and DT bytes and retained independent load orders. These figures describe the private two-fragment rehearsal.

| Profile | Distinct first-stage files | Boot order | Recovery order | Unsigned vendor_boot bytes | Lab vendor_boot headroom |
|---|---:|---:|---:|---:|---:|
| standard | 215 | 207 | 210 | 48,209,920 | 18,829,312 |
| ISE | 217 | 209 | 212 | 48,230,400 | 18,808,832 |

A temporary partial AVB chain verified boot at rollback location 3, init_boot, dtbo, vendor_boot and all three DLKM images. It rejected 14 individual payload changes and one cross-profile vendor_boot swap. The measured ODM image occupied 65,536 bytes including test metadata. Physical capacity is unconfirmed. Host tests used liblz4 and a local two-root FEC adapter cross-checked against a second encoder. Repeat with Android host tools before relying on size estimates. No production signing or boot occurred.

The original boot descriptor length disagrees with its footer. The backup and supplied boot refer to different kernel builds. The original init_boot differs from the backup despite consistent payload hashes. All three supplied vbmeta images failed embedded signature checks. Their flags were 2. The three mapped DLKM roots still disagree with the descriptors. Keep the reference gate closed until a matching authenticated image set is available.

DPC1 now leaves runtime PM references with their owners during suspend. Host tests preserved reference counts across 600 simulated cycles and checked the DISP and MML idle masks for 2,048 capability combinations. The observed board has no explicit DPC power domain and uses mask 0x43e. No energy savings or suspend behavior have been measured on hardware. The estimate remains at 48/100.

### STORAGE-JOINT and the exclusive MT6878 DPC v1 trial · 2026-12-31

[Full assembly](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/53019700962), [isolated display and FF-A tests](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/53019700900) and [ARM64 checks](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/53019700902) ran at fc770d2. An [independent storage run](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/53018218540) checked the two storage modules at b893f24. Both JOINT variants now include cpq and mi_memory in the normal and recovery lists, with 50 and 31 versioned imports respectively. Keep CPQ opt-in and the memory telemetry read-only.

| Assembly | Profile | Early boot | Recovery | Unique normal boot | OxygenOS names missing per list |
|---|---|---:|---:|---:|---:|
| STORAGE-JOINT | standard | 208 | 211 | 477 | 17 |
| STORAGE-JOINT | ISE | 210 | 213 | 479 | 17 |
| DPC1-JOINT | standard | 207 | 210 | 476 | 16 |
| DPC1-JOINT | ISE | 209 | 212 | 478 | 16 |

The storage control preserves EARLY-JOINT order and appends the pair after the UFS host. The alternative removes mtk_dpc_v2 and mtk_vdisp_v2 and inserts mtk_dpc in place of the former DPC. It covers 193/209 requested boot names and 199/215 recovery names. Both variants preserve the 61 system and 210 vendor entries and fit the vendor budget at 16,744,448 bytes. The rebuilds check EROFS file contents on readback. Whole-image digests can differ. The single-fragment v4 fixture tests layout only.

* **DPC**. The [isolated patch](tools/malachite/dpc-mt6878.patch) binds only MT6878, checks each mapping and propagates both IRQ failures and platform registration errors. All eight named register regions in the inspected board match v1. Only two matched the v2 requests. The [host test](tools/malachite/test-dpc1.py) covers 17 resource and 10 IRQ cases. The 81 imports include MMDVFS/VCP interfaces. Leave the vendor MT6878 settings count at zero pending runtime evidence. Confirm panel idle, display power transitions, suspend, wake, VCP recovery and MML use before accepting this replacement.
* **FF-A**. Keep ffa_v11 as the only provider. All five legacy export names remain available with different CRCs. The assembled graph checks the actual provider against mitee, mcDrvModule_ffa, isee_ffa, gz_main_mod and tmem_ffa. [Host simulations](tools/malachite/ffa-partitions.py) exercise 1.0 and 1.1 RX discovery, descriptor stride, release behavior and UUID fallback. Live firmware, notifications, shared memory and client probe remain open.
* **Other names**. Twelve alternate panel modules and two generic display drivers had no active matching OF nodes in the inspected overlay. The UART Hub was disabled. The load plans retain all five O16U routes, RT4831A before display LEDs and 8250_mtk without a hard UART Hub dependency. Keep these exclusions conditional on the board and bootloader selection.

The 48/100 estimate stays unchanged. The local image audit still reports a boot descriptor/footer length mismatch, an init_boot backup difference and three unmatched mapped DLKM roots. Keep private inputs out of CI and reconcile the image set before considering an installation.

### EARLY-JOINT and read-only memory telemetry · 2026-12-31

The [full partition run](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52980459106) at 887d1ef checked 275 versioned imports for aee_hangdet, aee_rs, rt4831a_drv, mtk_wp and isee_ffa. Both EARLY-JOINT profiles place rt4831a_drv before leds_mtk_disp. Removing the five additions restores MM-JOINT order. Both retain 61 system and 210 vendor entries and a 16,744,448-byte vendor EROFS.

| Profile | Early boot | Recovery | Unique normal boot | Test vendor_boot bytes |
|---|---:|---:|---:|---:|
| standard | 206 | 209 | 475 | 10,182,656 |
| ISE | 208 | 211 | 477 | 10,207,232 |

The [storage trial](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/53016696609) and [ARM64 checks](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/53016696437) passed at 0e3e710. The trial checked 50 CPQ and 31 mi_memory imports and rebuilt the early ramdisks only. Boot/recovery counts rose to 208/211 for standard and 210/213 for ISE. OxygenOS name coverage rose from 190/209 boot and 196/215 recovery in EARLY-JOINT to 192/209 and 198/215 in the trial. The 17 remaining names include 14 without an active OF match in the inspected tree, disabled UART Hub and two legacy names (ffa_v10 and mtk_dpc). Verify panel selection and firmware behavior before accepting substitutions.

CPQ remains opt-in for non-zoned queues. Its cost table needs device measurements. The partial mi_memory port exposes DDR data, a summary, five health fields, up to 35 UFS device fields and seven controller fields. Descriptor queries require an active device. Bootloader properties may be absent. Private diagnostics and raw serial reads are excluded. Keep the score unchanged pending runtime evidence. The boot/init_boot AVB discrepancy remains open.

### MMInfra partition integration and early candidates · 2026-12-31

The [MM-JOINT build](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52973847583) at 9bc085f replays the control and extended variants from the same inputs. The latter adds mtk_mminfra_util before mtk_mminfra_debug. It checks exports from eight real providers, 85 versioned imports, both load orders, the compressed CPIO readback, the test vendor_boot v4 table and the EROFS round trip. The kernel, ACK system image and system/vendor load lists match the control.

| Profile | Early | Recovery | Normal unique | Test vendor_boot bytes | Vendor EROFS bytes |
|---|---:|---:|---:|---:|---:|
| standard | 201 | 204 | 470 | 9977856 | 16744448 |
| ISE | 203 | 206 | 472 | 10002432 | 16744448 |

The [separate trial at ee75ccd](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52976046715) and [ARM64 checks](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52976046730) cover a later revision. The trial uses the Xiaomi inputs from 52956079187, display, MMInfra and the canonical ACK memory modules. It repeats the compressed fragment round trip with five more modules. Removing those five entries reproduces both MM-JOINT lists for both profiles. The extended trial does not rebuild the JOINT vendor image.

| Candidate | Versioned imports | Evidence and limit |
| --- | ---: | --- |
| aee_hangdet | 96 | Uses mrdump. Timer behavior requires a device. |
| aee_rs | 8 | Uses aee_aed. The 6.12 DAL commands return without rendering. |
| isee_ffa | 141 | Requires FF-A registration, unregistration and bootprof imports. Firmware negotiation is untested. |
| mtk_wp | 16 | MMC-specific policy. Do not infer a need to set write-protection parameters on UFS. |
| rt4831a_drv | 14 | Comes before leds_mtk_disp. The I2C node alone cannot establish panel power behavior. |

The rebuilt LED consumer retains all 18 versioned imports. The I2C brightness path returns -ENODEV when the selected weak callback is absent. Host tests cover all four provider combinations, failed initialization, partial transfers, detach and re-probe. No GPIO or bus activity was performed. The controller now keeps its devm GPIO until detach and releases its notifier before teardown. Check pin ownership and power sequencing before device use.

The MM-JOINT sequence keeps its control prefix. The reference ROM places MMInfra earlier, before DRM. Passing depmod does not establish runtime probe order. Keep the trials separate from a release build until display resume, storage, firmware and recovery startup have been checked.

### Partition checkpoint · 2026-12-31

[Integration at d13eeb9](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52956079187) passed. The combined report binds the Xiaomi module fragment in each vendor_boot fixture, the pinned ACK boot, the full 61-module system_dlkm and two compressed vendor_dlkm readbacks. The revision retains unresolved requests when deriving V8 and JOINT plans. The previous replay kept only the successfully placed early and system names, which could make pending requests disappear.

| Variant | Early | Recovery | System | Vendor | Unresolved vendor |
| --- | ---: | ---: | ---: | ---: | --- |
| V8 standard | 194 | 198 | 61 | 208 | migt |
| V8 ISE | 196 | 200 | 61 | 208 | migt |
| JOINT standard | 194 | 198 | 61 | 211 | none by name |
| JOINT ISE | 196 | 200 | 61 | 211 | none by name |
| DISPLAY-JOINT standard | 199 | 202 | 61 | 210 | none by name |
| DISPLAY-JOINT ISE | 201 | 204 | 61 | 210 | none by name |

These are list lengths. Early and recovery share storage, but neither can assume the other has loaded any provider. In V8 and JOINT, nine recovery modules absent from the early boot list also have vendor copies for normal boot. Those four manifests retain 29 early and 26 recovery requests from the reference planning inputs. Other ROM lists can differ. The Xiaomi recovery order now includes perf_helper independently. The ACK files for bluetooth, libarc4, rfkill, zram and zsmalloc differ in bytes from the five locally rebuilt comparison files. Their versioned imports and dependencies agree.

The [isolated display link](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52955174730) checked 663 exports across 14 real ramdisk providers and linked cmdq_helper_inf, mdp_drv_mt6878, mtk_vdisp_v2 and mtk_dpc_v2. The four modules passed 363 versioned import checks. The registration chain needs both MDP and VDISP before DPC v2. Normal boot also needs mtk_mmdvfs_debug_v3 earlier. Confirm the active bindings and callback lifetime before promoting these modules.

The [DISPLAY-JOINT trial](tools/malachite/display-layout.py) additionally rebuilt the module fragments, the single-DLKM vendor_boot v4 fixtures and the 4 KiB cluster vendor EROFS using JOINT inputs. It placed mtk_mmdvfs_debug_v3 in early boot and removed its redundant vendor copy. It used the ACK system copies of zram and zsmalloc in the ramdisk and compared the readback byte for byte. The complete normal-boot depmod checks covered 468 distinct modules for standard and 470 for ISE. Both vendor images used 16,744,448 bytes. The standard vendor_boot fixture used 9,932,800 bytes and ISE used 9,961,472 bytes. They contain the DLKM fragment and a test DT, without the full ROM platform and recovery payloads. The DISPLAY-JOINT records report pending vendor names only. They do not close every early boot request.

[ARM64](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52956079177) and the [separate baseline display trial](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52956079098) also passed at d13eeb9.

[Host checks](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52956079101) passed the source audit and eleven unit tests. The [private replay instructions](tools/malachite/recovery/IMAGE-LAB.md) cover the separate two-fragment ROM rehearsal and temporary partial AVB chain. CI uses development inputs only. The original firmware and backup must stay outside the checkout.

**Next work.** Resolve outstanding early roles, review display power and UFS behavior, verify a coherent boot, init_boot, vbmeta and logical partition set, and confirm the actual recovery and rollback path. Production signing and physical boot remain open. The estimate stays at 48/100.

### Previous scheduler and offline checks

The scheduler probe at [run 52906632931](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52906632931) passed at `d4e54176`. Its ARM64 object and link work also passed in [run 52906632962](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52906632962). The private temporary tree produced 150 MIGT object imports, exercised 783,360 candidate masks and 3,000 frequency requests, and completed the host fixtures with 19 initialization-failure paths, 12 proc-input cases and 140 worker cases. The new [offline scheduler safety audit](tools/malachite/audit-sched-safety.py) reports 30 invariants covering load-event gates and callback arguments, RCU hook lifetime, UID bounds, task reference release, proc permissions and privileged controls.

The offline image/recovery audit passed in [run 52920703373](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52920703373) on commit `ec2d88b9517f42a534bd42058db0c51bf7753fa6`. It checked 20 safeguards in the partition planner, first-stage comparison, unsigned boot-v4 test and system EROFS staging. The checks cover independent recovery ordering, normal-boot provider boundaries, dependency closure, conflicting-copy rejection, explicit unresolved/build-only entries, EROFS readback, depmod validation, 4 KiB boot-v4 layout and the absence of device commands. The accompanying [ARM64 object run 52920703343](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52920703343) also passed.

This improves offline validation coverage. It does not change the image score, because the artifacts remain unsigned test fixtures and no bootloader or physical device has accepted them.

| Milestone | Points earned | Evidence or remaining gate |
| --- | ---: | --- |
| ARM64 kernel baseline | 10/10 | Pinned 4K ACK image, configuration and reproducible build checks |
| Isolated driver integration | 20/20 | Ten groups pass both build gates. Xiaomi battery and PD use an isolated variant |
| Board and firmware | 10/10 | Static board, battery profile, vendor, CSF selection and simulated FF-A transport checks. Live firmware and peripheral behavior are scored separately |
| Image assembly | 8/10 | Staging, boot v4 and vendor_boot layout tests. Final partition assignments and a complete signed image set remain open |
| Device boot | 0/15 | Verify storage, Android startup and repeatable cold boots |
| Hardware functionality | 0/25 | Test display, input, biometrics, cameras, audio, radios, sensors, USB and charging |
| Daily-use validation | 0/10 | Exercise suspend, sustained load, stability, battery drain and thermal control |

Each driver group earns one point for its isolated build and one for integrated dependency checks. Credited groups cover clock and pin control, PMIC and regulators, storage and IOMMU, GPU, display and touch, USB and thermal drivers, ZRAM and reboot support, and UART with APDMA. Memory interconnect and QoS passed both gates. Xiaomi battery and PD passed both isolated compilation and the provider check in a separate build. Runtime functionality is scored separately.

## Firmware and CPU frequency checks

* [Kbase selection](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52283877969) checks the default request path in the pinned r44p1 driver. The [board job](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52736364254) resolves the enabled Mali device at 0x13000000 and both memory providers in each merged tree. Both select the audited mali_csffw.bin under default module parameters. A bootloader override, different ROM or fw_name parameter can change the live result.
* [MiTEE transport](tools/malachite/test-mitee.py) compiles the actual vendor bus matching, binding and probing routines with synthetic partition replies. The reference and rebuilt MiTEE binaries contain the same endpoint UUID and register against ffa_v10 and ffa_v11 respectively. The [port patch](tools/malachite/mitee-6.12.patch) propagates shared memory transport errors, rejects wrapped or empty intervals before allocation and returns errors in the optional capability path. The pinned source keeps that optional path disabled. Fourteen host cases exercise memory setup and cleanup. No live secure partition, shared memory exchange, RPMB transfer or hardware-backed service was tested.
* [CPUFreq HW](tools/malachite/link-cpufreq.sh) links both MT6878 driver units and verifies registration and teardown imports. Both boards have two four-core performance domains and matching USRAM and CSRAM resources. Failure and removal now unregister the die and panic callbacks. The build leaves clock, governor and thermal settings unchanged. The pinned vendor ramdisk requests CPUFreq. Recovery omits it.

## Clock, power and infrared integration

The [early link](tools/malachite/link-early.sh) and [thermal link](tools/malachite/link-thermal.sh) cover 19 additional ARM64 modules. They add MT6878 clock checks, measurement and debugging, dynamic clock management, SoC information, ADC temperature sensing, PMIC eFuse support, DVFSRC startup, power domains, battery throttling, MT6685 clock buffering, PWM and IR transmission. No clock rates or thermal thresholds were raised. Keep the separate Xiaomi power experiment outside both generic profiles.

The [board test](tools/malachite/compare_dt.py) compared five clock sources and 21 DCM register offsets with both merged trees and rejected ten shortened regions. [Host probe tests](tools/malachite/test-clock-probes.py) cover failed mappings and missing nodes. [Power and IR tests](tools/malachite/test-power-ir.py) exercise 16 reference ownership cases and check PWM sizing. The transmitter requires valid carrier and duty configuration. It rejects duty settings of 40 percent and above because the current encoder only implements the three-step waveform. Validate HAL requests, regulator ownership and waveform on a bench before use. Driver unload, suspend and resume still require testing.

The port estimate remains at 48 points. The earlier isolated driver milestones were already credited. Review unmatched names before finalizing partition assignments. The combined audit now includes five rebuilt system providers, including bluetooth.ko.

## O16U display routing

The [panel check](tools/malachite/check_panels.py) passed on both merged boards in [CI](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52330488137). All four boot and recovery orders preserve the four physical O16U alternatives and virtual fallback. The 12 other panel drivers in the reference lists have no active device-tree match on either board. That leaves 33 other unmatched normal-boot names and 29 recovery names to review. No names were removed from the reference totals. Confirm the installed display and touch controller on hardware.

## Partition candidates

The [full ACK job](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52283291728) rebuilt the 4K kernel, matched the pinned configuration and Module.symvers hashes and verified a 19,091,456-byte unsigned boot v4 round trip. [System staging](tools/malachite/system-dlkm.py) satisfied 60 system requests with [61 ordered modules](tools/malachite/modules.load.system.6.12), including pwrseq-core before hci_uart. TIPC diagnostics use net/tipc/tipc_diag.ko in 6.12. The job checked 3,862 versioned imports, generated depmod indexes and read back every file from a 10,551,296-byte unsigned EROFS image.

The [partition planner](tools/malachite/partition-plan.py) uses separate dependency closures for normal boot and recovery. Only normal boot and system providers can satisfy early dependencies of vendor modules. The generic mtk_battery_manager stays build-only because the board has no active matching node and the module can create its own fallback device. The existing MT6375 battery path remains in the candidate. Recheck battery ownership before deployment.

The [candidate lists and remaining reference names](tools/malachite/candidates/README.md) cover 189 normal boot and 193 recovery modules for standard storage, or 191 and 195 for ISE. Each vendor_dlkm test image contained 203 modules and measured 43,986,944 bytes. Removing debug data from unsigned staging copies reduced combined module size from 323,108,536 to 43,886,920 bytes. Both passed EROFS readback. A combined depmod run checked the extracted files against normal boot providers only. It verified 166 direct cross-partition dependencies in each profile, covering 395 distinct modules on standard and 397 on ISE. The vendor device-module comparison still has 4 unmatched names, in addition to separate comparisons for the ramdisk and recovery. The system subset covers zram, zsmalloc, rfkill, libarc4 and bluetooth. The separate full system build resolves the remaining system requests.

The separate system and vendor jobs use matching kernel metadata. They have not been assembled into a single Android build. Images are temporary test fixtures without production file contexts, verified boot footers or signing. The image score stays at 8/10 until final device load lists and partition assignments are complete, followed by validation of the signed set.

## Separate Xiaomi power experiment

[Tested revision](https://github.com/Andrews571/android_kernel_devices_modules-6.12/commit/6e403b8db6effd967f65907748707bff3d15bb7a) · [ARM64 objects](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52278570996) · [Board and profile replay](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52278570887) · [Strict module link](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52278570919)

The strict build verified **660 versioned imports across 10 ARM64 modules** with no cycle inside the variant. The modules cover the charging framework, charger and adapter classes, algorithm class, PD adapter, PD manager, MT6375 battery, low-battery policy and both pump candidates. SC8541 and BQ25960 compile with the Xiaomi operations table and depend on the same charger class as the PD manager. They are alternatives for the same board role. The two generic UFS builds also passed their original checks.

The [build script](tools/malachite/build-xm-power.sh) applies the [power patch](tools/malachite/xiaomi-power.patch) to a disposable tree pinned at 034b70b. It never copies these drivers into the 394 or 392 module staging sets. The Xiaomi charger class and the generic class expose different operations under the same module names. Do not combine their binaries.

* The [board test](tools/malachite/compare_dt.py) compares 272 properties against the merged FMIUI baseline, then compiles the patched C selector with host substitutes for device access. All four pack IDs and 13 cycle ranges are exercised across 6,408 counter values (0 through 1,601 per ID). IDs 0 and 1 select the 5500 mAh tables, 2 and 3 select the 5110 mAh tables. The test checks all four termination settings per profile, the voltage intervals with zero test hysteresis and matching JEITA temperature boundaries. This earns one static board point. It cannot verify physical pack identity or the gauge's state of health.
* The driver separates four voltage rows from six temperature rows. Above the fourth range it selects zero step current. It does not transfer the former sixth-row offset to the last populated row. The DT limits are unchanged. Confirm vote semantics and hysteresis on the target before use.
* The 6.12 candidate replaces the missing get_pd_usb_connected dependency in the SDP path with matching sink-ready states from the charger and the active adapter. This is a porting assumption. Check detach, hard resets and USB enumeration on hardware. The [host tests](tools/malachite/test-xm-power.py) include missing properties, GPIO errors, partial ownership and cleanup.
* The dependency check uses ACK exports plus selected authentication, TCPC, low-battery, system voltage and DRM providers. A version match checks the binary's recorded imports. It cannot establish module initialization order at runtime, layout compatibility of every private structure or correct physical negotiation.

## Integrated build status

[Strict link and dependency audit](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52736364239) · [ARM64 and board tests](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52736364254) · [Tested source revision](https://github.com/Andrews571/android_kernel_devices_modules-6.12/commit/c92599ddadf8533a22d1909ed68ba28276c73150)

The isolated ARM64 build for `6.12.52-4k-g105b5745f1d7` passed [the audit](tools/malachite/drm/audit.py) for **398 modules and 23,413 versioned imports**. The audit checks exported CRCs against the matching ACK and module symbol tables, compares required and declared providers and rejects dependency cycles. Its topological order is diagnostic only. Runtime dependencies such as device links, firmware and deferred probes require separate checks.

* The complete composite `mediatek-drm.ko` linked with 16 direct providers, including MML, CMDQ, SMI, LED, fence, MMProfile, DMA and DisplayPort helpers. The helpers were built externally from pinned ACK sources. The final kernel configuration must supply each helper once.
* All four physical panels and the virtual fallback declare mediatek-drm, mtk_panel_ext and tp_get_lcd_name. GT9916R now declares mediatek-drm, xiaomi_touch_common and tp_get_lcd_name. GED was relinked against the real refresh callbacks with unchanged export CRCs. Neither temporary provider belongs in the final set. The first GED pass still uses an isolated ARR registry to bootstrap the checks.
* The [75-module checkpoint](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52043426831) covered 4,180 versioned imports after adding MT6315, MT6363 and MT6369 regulators, PMIC wrap, SPMI PMIC, PMIF, MPU and the UFS PHY.
* The [power check](tools/malachite/link-power.sh) verifies the three post-load modules named by mtk-dvfsrc (regulator, devfreq and mtk-emi). It also builds the DVFSRC helper, MMDVFS diagnostics and tracing, and MT6363 pin control, keys and ADC. These checks cover declared dependencies and link compatibility. Runtime registration and voltage transitions still need testing.
* Both merged boards retain an always-on VCORE with limits of 575,000 and 725,000 µV. The [board test](tools/malachite/compare_dt.py) resolves the helper supply and seven OPP references independently in each tree. OPP0 through OPP6 retain peak bandwidth values of 17,500,000, 13,400,000, 9,800,000, 6,600,000, 4,900,000, 2,400,000 and 0 KB/s. Three negative tests cover a broken supply link, OPP list and bandwidth ordering. No operating points were changed.
* The active RT5133, RT6160, MT6375 and MT6363 paths agree across both trees. RT5133 links to extdev_io_class. MT6375 ADC links to the triggered buffer and kfifo modules built from the pinned ACK. Supply these once in the final build. The MT6338 core compiled but neither tree exposes an active matching node. Do not infer its presence from the reference module list. The ADC results do not validate charger operation, battery readings or thermal safety.
* The [storage check](tools/malachite/check-ufs.sh) builds the composite UFS host, its debug driver, RPMB core, BlockTag, ISE mailbox, SCMI ISE power management and MT6878 DVFSRC. The audit requires the host to depend on ufs-mediatek-dbg, irq-dbg, blocktag, rpmb, ise_lpm and mtk-ise-mailbox. It checks ise_lpm against tinysys-scmi and mtk-dvfsrc, and BlockTag against mrdump. The platform DTS specifies `mediatek,mt8183-ufshci` and `mediatek,mt6878-dvfsrc`. This test uses selected vendor config flags in a scratch Kbuild.
* The [MMC and IOMMU checkpoint](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52048914998) adds mtk-mmc, mtk-mmc-dbg, cqhci, pinctrl-mtk-common-v2_debug, rpmb-mtk, mtk_iommu and iommu-secure. MMC now links to the GPIO diagnostics and RPMB registration providers. The IOMMU depends on iommu-secure, iommu-debug and mtk-smi-dbg. CI checks direct providers and reports transitive symbol dependencies. It fetches ACK while preparing host tools and waits for both to succeed.
* [Merged board checks](tools/malachite/compare_dt.py) compare enabled nodes including ancestor status. Both trees have one active MMC at 0x11230000, UFS at 0x112b0000, its PHY at 0x112a0000, display IOMMU at 0x1e802000 and APU IOMMU at 0x19010000. Tests also reject an inactive UFS host or parent.
* **First-stage UFS candidate.** The [standard vendor composition](tools/malachite/check-ufs.sh) passed a separate audit of **396 modules and 23,336 versioned imports**. Both builds retain the RPMB core, rpmb-mtk, mcDrvModule-ffa, ffa_v11 and teeperf. The standard host uses the existing MediaTek `ufs-mediatek-ise-dummy.c` for the optional ISE hook. That hook supplies no ISE service. The 398-module control retains the real ISE mailbox and power management modules. The jobs compare host export CRCs and check unchanged consumers. Neither build selects a production profile.
* [First-stage ELF comparison](tools/malachite/reference-storage.sh) reads the [FMIUI vendor ramdisk](https://github.com/FMIUI/android_device_xiaomi_malachite-kernel/blob/f999ba382c37626a336fe054672f3f048924ba38/modules.load.vendor_ramdisk). Its standard host and our 6.12 standard host both depend directly on blocktag, irq-dbg, rpmb and ufs-mediatek-dbg. The reference rpmb-mtk names ufs-mediatek-mod-ise in its metadata, yet the listed standard host exports `ufs_mtk_rpmb_get_raw_dev` with the expected 6.1 CRC (0x4dfeeb1d). This verifies that symbol within 6.1 only. Check actual module resolution and load order on the target. The standard profile matches 181 of 215 ramdisk entries (180 distinct names out of 214).
* [MiTEE integration](tools/malachite/link-mitee.sh) applies a [6.12 patch](tools/malachite/mitee-6.12.patch) to the [pinned 6.1 sources](https://github.com/mt6878-devs/android_kernel_device_modules/tree/034b70b1cbe1bb56f134bcb9d462daaec89aec7b/drivers/tee/mitee) in a disposable checkout. The patch updates the FF-A headers, class and bus APIs, platform remove callback and memory registration. Kernel buffers must be direct-mapped. Each acquired page reference pairs with put_page on release or partial failure. The user path still uses pin_user_pages_fast. Both overlaid boards select CPUs 4, 5 and 6 via binding-core.
* The [FF-A test](tools/malachite/check-ffa.py) compiles the vendor version selectors on the host. Five simulated replies cover unsupported calls, a version below 1.0, acceptance of 1.0 and 1.1 and selection of 1.1 for a 1.2 reply. Hardware validation must still cover partition discovery, notifications, shared memory registration and release, and MiTEE probe. A successful link cannot establish that the firmware exposes the required services.
* **Runtime firmware selection remains unverified.** The merged boards preserve the VCCQX low-power property and declare MiTEE, MobiCore, Trusty and Microtrust. Neither has active ISE mailbox or ISE power-management nodes. Neither static MobiCore node specifies `trustonic,real-drv`. Bootloader changes and the live ROM may differ. The 6.12 build exercises Trustonic 700 with FF-A 1.1 at link time. FMIUI uses ffa_v10 for both mcDrvModule-ffa and mitee. The 6.12 clients both link against ffa_v11. Verify transport compatibility, the actual TEE selection, secure storage and first-stage firmware before packaging.
* Comparing normalized file names with the [FMIUI recovery list](https://github.com/FMIUI/android_device_xiaomi_malachite-kernel/blob/f999ba382c37626a336fe054672f3f048924ba38/modules.load.recovery) finds 182 matches in 214 entries (181 distinct names). This is a different kernel and a recovery list, so this count cannot measure boot readiness. The CMDQ provider now uses the MediaTek target name. The separate cmdq_helper_inf entry remains unresolved. Verify UFS, MMC, regulators, IOMMU and the actual first-stage ramdisk independently.

The workflow builds in disposable directories. It does not change the default device build or produce flashable partitions. Historical standalone results below describe intermediate stages.

## MT6375, USB and thermal integration

The [charging build](tools/malachite/link-charging.sh) adds the MT6375 gauge, charger, low-battery service, USB Type-C controller and PD policy stack. The generic 6.12 charger framework requires monitor_hang and moto_chg_tcmd. Review these additional providers before choosing a production configuration. The source edit to the charger lookup is whitespace only. No charging limits were changed.

The [thermal build](tools/malachite/link-thermal.sh) resolves thermal_interface against DRM, DRAMC, the DVFSRC helper, LEDs and GPUFreq. Both LVTS and virtual skin sensing import thermal_interface. The test follows the vendor Bazel target for MT6878. It rejects a change introducing a dedicated GPU controller in the MT6878 LVTS data. The separate MFG0 check used by MT6991 and MT6993 is outside this build.

The [merged board checks](tools/malachite/compare_dt.py) resolve both the ADC channel and pull-up selector. Charger, fuel gauge, Type-C and NTC4–6 wiring agree with the reference, including VIN3, VIN4 and VIN1 with 100 kΩ pull-ups. The MTU3 controller and charger reference the same PHY. The role-switch endpoints link both ways and both boards select high-speed OTG. The isolated build now links xhci-mtk-hcd-v2 with the sources from [the vendor target](drivers/misc/mediatek/usb/usb_xhci/BUILD.bazel). CI verifies the mediatek,mtk-xhci OF alias and both storage profiles include the host. Its 206 additional versioned imports resolve without another module provider. Confirm only one driver claims the host in the final configuration. Device enumeration, role switching and external power delivery remain untested.

### Calibration and packaging blockers

Values below are raw merged DT properties. They are observations from the pinned FMIUI baseline and candidate, not settings for a live device.

| Property | FMIUI 6.1 | Candidate 6.12 |
| --- | ---: | ---: |
| extcon-usb vbus-voltage | 5300000 | 5000000 |
| Charger otg-lbp | 2700 | 2800 |
| Gauge vbat2-det1-voltage1 | 32500 | 34500 |
| Gauge vbat2-det1-voltage2 | 30000 | 32000 |
| Gauge vbat2-det1-voltage3 | 33000 | 35000 |
| TCPC tcpc,en-fod | absent | present |
| Legacy cycle_400 table groups | 20 | 0 |

The 6.12 gauge reload code uses a different cycle naming scheme. The count above covers the legacy names only. Confirm the selected battery profile, cycle interpretation and thresholds against the exact SKU and firmware before packaging. The wiring checks do not validate calibration. The gauge still falls back to ID 0 when identification fails. Confirm actual pack identity, gauge calibration and probe ordering before any deployment. Do not use this result to authorize charging or boot trials.

### Pinned vendor checks

The [userspace and firmware audit](tools/malachite/check-vendor.py) passed against [FMIUI vendor revision 8a89f63](https://github.com/FMIUI/proprietary_vendor_xiaomi_malachite/tree/8a89f6348aa2e2e19ac8cc8ac5ac562cbb51175a) in [CI](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52210194298). It reads files without executing vendor binaries. Each of the two checks below contributes one point to board and firmware readiness in addition to the five static board points.

* **MiTEE userspace.** The Gatekeeper, Identity Credential, KeyMint and tee-supplicant init entries select ARM64 binaries depending on libteecli.so. The checker verifies the five ELF headers, six default AIDL instances across five HALs, client device name patterns and init instructions for tee0, teepriv0 and rpmb0. The driver must still create these nodes with the expected numbering. Confirm bootloader selection, FF-A negotiation, RPMB access and actual service startup on the target.
* **Mali firmware.** The pinned mali_csffw.bin matches the 0.3 header expected by [r44p1](https://github.com/mt6878-devs/android_vendor_mediatek_kernel_modules/blob/ce0e09550e0952ede49a10b602aa0198f52d625f/gpu/gpu_mali/mali_avalon/mali-r44p1/drivers/gpu/arm/midgard/csf/mali_kbase_csf_firmware.c). The audit checks SHA-256, 26 directory entries, eight interface mappings, the shared mapping at 0x04000000 and seven rejection cases. This covers the image format only. GPU execution, protected memory and the separate GPUEB protocol still require validation.

### MT6878 memory interconnect and MMQoS

[Board checks](tools/malachite/compare_dt.py) resolve the interconnect paths through DVFSRC on the reference and merged trees. They compare 21 ordered SMI larb routes, the display common controller, the multimedia clock and the reference MMQoS state (0xc8d). Four rejection tests cover swapped names, invalid paths, duplicate larbs and a cleared state.

[The ARM64 build](tools/malachite/mmqos.sh) uses the MediaTek ICC extension, the five objects comprising mmqos-common and the MT6878 consumer. The strict build adds vcp_status, mtk-mmdvfs-v3 and the vendor mtk-mmdebug-vcp-stub specified in [the MMDVFS build rule](drivers/soc/mediatek/BUILD.bazel). The diagnostic stub reports ready without testing firmware. Verify VCP callbacks, MMUP communication, display traffic and frequency transitions on hardware.

The generic defconfig enables the optional multimedia monitor (MMMC). The [platform list](drivers/misc/mediatek/mm_monitor/BUILD.bazel) has no MT6878 backend. A build with the generic monitor failed modpost on eight platform symbols. The isolated Malachite build leaves CONFIG_MTK_MM_MONITOR unset. The [header](drivers/misc/mediatek/mm_monitor/mtk-mm-monitor-controller.h) now returns an empty monitor state for that configuration when MMQoS synchronizes with VCP. The board test rejects active nodes matching the six monitor compatibles. Keep the same configuration in a future device-specific build and review firmware expectations before boot. The generic defconfig is unchanged.

The integration audit checks that mmqos-mt6878 depends on mmqos-common and verifies the latter against nine direct providers. The emi module provides the memory channel count. The separate mtk-emi module handles DVFSRC requests.

### Module-only ramdisk experiments

[The staging script](tools/malachite/stage-ramdisk.py) runs after both UFS audits in [the reference comparison](tools/malachite/reference-storage.sh). It uses a fresh MALACHITE_EXPORTS directory, selects the corresponding audited ELF files and produces separate standard and ISE test trees. It includes the available reference entries plus their linked providers, inserts dependencies before consumers and records unmatched requests in missing.vendor_ramdisk and missing.recovery. Review these files before selecting a real load list. Matching names alone cannot identify working drivers or runtime dependencies.

The image assembly score includes four points for preflight, one for staging and verifying ordered 6.12 module sets with matching ZRAM copies, and one for building and unpacking the compressed module fragments. One further point requires final load lists and partition assignments. The boot v4 and vendor_boot v4 layout checks each add one point. The last image point requires validation of the complete signed set.

The script checks each selected ELF against its import evidence, checks the allocator and ZRAM pair in two locations, generates depmod indexes and checks the dependency sets. The ramdisk workflow's system list is a two-module memory fixture. The separate ACK workflow assembles the full system list. Test fragments contain only lib/modules and its loader metadata. They are archived as newc, compressed using legacy LZ4, decoded, extracted and compared file by file with SHA-256. Results stay in the runner workspace under test-standard and test-ISE. They omit init, firmware, device-specific resources, boot headers, DTBs and signing. Never flash these partial fragments.

The [staging run](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52736364239) checked SHA-256 against the collected originals before packaging. Both profiles passed the four-file memory check including all five ZRAM writeback markers. The vendor ramdisk and recovery reference lists still have 31 and 28 distinct unmatched names, respectively. Review renames, built-ins and missing drivers individually.

| Profile | Vendor load entries | Recovery load entries | Files after extraction | LZ4 bytes | Test vendor_boot bytes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Standard | 189 | 193 | 204 | 8,840,353 | 9,211,904 |
| ISE | 191 | 195 | 206 | 8,866,433 | 9,236,480 |

### Android v4 image layout tests

The [vendor boot test](tools/malachite/test-vendor-boot.sh) uses the [pinned Android image tools](https://github.com/LineageOS/android_system_tools_mkbootimg/tree/68697756a3ad6a2f123534b21ad55b9d4a97f0b5). It creates a single-entry DT table from the rebuilt MT6878 base, includes the module-only DLKM fragment and bootconfig, and checks the v4 addresses, page alignment, table entry and 64 MiB partition limit. The extracted fragment, bootconfig and DT table must match their inputs. The pinned overlay must apply to the extracted base with a byte-identical merged tree. The source overlay image stays unchanged.

[Before adding the verifier modules](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52209595702), the standard fragment shrank from 63,900,457 to 8,024,496 bytes and ISE from 64,182,961 to 8,051,570 bytes. Only staging copies of unsigned modules lose debug sections. The script checks source hashes, preserves BTF and compares module metadata and imported symbol versions before and after stripping. Signed inputs stay byte-identical. These are test images. Neither includes the full vendor or recovery environment, production signing or verified boot metadata.

[The ACK build](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52209396095) produced a temporary 19,079,168-byte unsigned [GKI boot v4 image](tools/malachite/test-boot.sh). The extracted legacy LZ4 payload decompressed to the original ARM64 Image byte for byte. The kernel configuration and 17,155-entry Module.symvers matched the hashes used by the module audits. The test leaves the generic ramdisk to a separate init_boot image. Only ACK metadata was retained.

### UART and APDMA

[Board checks](tools/malachite/compare_dt.py) verify three active MT6577-compatible UARTs at 0x11001000, 0x11002000 and 0x11003000. They use TX/RX pairs 0/1, 2/3 and 4/5 on the MT6985-compatible DMA controller at 0x11300b00. Four negative tests cover swapped channels, reversed names, disabled DMA and an enabled hub.

[The isolated build](tools/malachite/link-cmdq.sh) checks the aliases and symbol versions of 8250_mtk and mtk-uart-apdma. Keep the board's uarthub-disable value at 1. The vendor configuration enables callback code, but this build supplies no hub platform driver. Check actual probe, DMA traffic and suspend/resume on the device.

### ACK memory modules and early boot

[The isolated ACK build](tools/malachite/link-ack-boot.sh) compiles ZRAM and zsmalloc with the pinned 6.12 configuration and the upstream ZRAM Makefile. The graph audit requires the complete zsmalloc export map to match the original mm/zsmalloc provider before admitting the rebuilt module. It rejects duplicate exports from other modules. It checks zram against zsmalloc and syscon-reboot-mode against reboot-mode. The reset-ti-syscon and ARM DSU PMU objects also come from that ACK revision. Reboot mode, syscon reboot mode, reset and PMU are external build candidates. Their inclusion in a shipping configuration still requires review.

[The load-list comparison](tools/malachite/first-stage.py) reports both raw name coverage and distinct names whose full linked dependency set appears in the same reference list. It counts each repeated entry in the first percentage only. Neither metric establishes that a driver probes or that a device boots. The comparison includes the alternative MediaTek timer described below.

The pinned FMIUI vendor ramdisk has a 6.1.115 ZRAM pair. The system_dlkm copies identify as 6.1.166. Only the ramdisk ZRAM exposes all five writeback markers in the inspected binaries. In the ramdisk and recovery lists, zsmalloc and zram appear in positions 9 and 10. The system list places them at 3 and 5. Keep the allocator before ZRAM and use matching 6.12 builds for both partitions if retaining this layout. Do not load a second instance when the first is already active.

For a complete FMIUI prebuilt checkout, inspect the two reference pairs and run the seven rejection tests. A separately staged candidate directory must have uncompressed modules under vendor_ramdisk and system_dlkm plus the three modules.load lists at its root. The candidate check covers architecture, release, declared dependencies, imported symbol versions, ordering and writeback strings. Runtime writeback and final packaging remain unverified.

```sh
python3 tools/malachite/check-packaging.py "$ACK_METADATA" "$DEVICE" "$FMIUI_KERNEL" --reference-memory
python3 tools/malachite/test-memory-packaging.py "$ACK_METADATA" "$FMIUI_KERNEL"
python3 tools/malachite/check-packaging.py "$ACK_METADATA" "$DEVICE" "$FMIUI_KERNEL" --candidate-memory "$STAGED_612"
```

| Reference list | Name matches | Distinct names with all linked providers listed, standard UFS | Distinct names with all linked providers listed, ISE |
| --- | ---: | ---: | ---: |
| Vendor ramdisk | 181/215 (84.19%) | 167/214 (78.04%) | 166/214 (77.57%) |
| Recovery | 182/214 (85.05%) | 160/213 (75.12%) | 159/213 (74.65%) |

The [memory preflight revision](https://github.com/Andrews571/android_kernel_devices_modules-6.12/commit/e617a781fcefbcfdfc343aabbc2aaac76d075e3b) passed the [ARM64 workflow](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52152881897). Local reference checks passed for 4/4 files and all 7 negative tests. The rebuilt allocator matched all 11 ACK export CRCs in both storage audits.

### Vendor inventory and autofocus

The [vendor build](tools/malachite/link-vendor.sh) links 130 additional ARM64 modules. The first 16 cover thermal and power controls, MDDP, performance interfaces, SSC and ATF logging. Six GenieZone modules and two diagnostic modules follow. Four C2K functions, the sensor manager, five lens drivers and two distinct V4L2 composite targets complete the first 36. A [further 12](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52400317904) cover CPUQoS, sugov, MAGT, Ethernet and RNDIS, JPEG, VOW, ultrasound, Bluetooth audio, memory statistics, VMM notifications and peak power. The 6.12 sugov module linked against thermal_interface without a metis import. The [scheduler build](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52406186054) adds CPU and CCI DVFS, PowerHAL, scheduler, core control, touch boost and task turbo. The scheduler imports from sugov, PowerHAL, thermal_interface and cpuqos_v3. The extra ccidvfs provider is absent from the 208 original requests. Six more modules cover the shared LPM and SWPM layers and perf_common. The [next 24](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52519616237) include ADSP and ET5904 at boot, MCUPM, VCP, sensorhub, audio, video common, both haptic candidates, NFC, SIM tray, peak power budget and flash. The pinned MT6878 budget driver uses the older board interface and avoids assuming the generic 6.12 GPUEB protocol. Matching the kicker enum does not validate firmware semantics. The [source index](tools/malachite/candidates/fontes.csv) tracks the remaining normal-boot requests. No device tuning, secure firmware communication or camera operation was tested.

The [media build](tools/malachite/link-media.sh) adds 12 modules. Eleven match the vendor inventory and iommu_gz supplies the MT6878 IOMMU interface. The PDA callback uses the pinned MT6878 source and checks the complete header after adapting its argument to include ROI data. The FHCTL client uses the pinned GPUEB transport. The link audit checks actual versioned imports, including the FF-A v1.1 provider. Firmware protocol compatibility, secure allocation, camera operation and clock behavior still need device testing.

The [ISP and performance clients](tools/malachite/link-isp.sh) add ISP7sp processing, protected display, fingerprint, FPSGO, FRS, C2PS, HBT, MT6878 power diagnostics, sec, iommu_test, ConnFem and two GPS interfaces. The secure display source matches the DRM donor. Test C2PS workload selection and energy use on hardware before adoption. Exclude diagnostic drivers from production pending review. The [next batch](tools/malachite/link-clients.sh) covers 23 more reference names plus two providers. MMDVFS startup links to the V3 debug readiness export and the secure UI links against tui-common. The audio machine and speaker provider share the MT6878 amplifier IDs. The optional Elliptic controls remain disabled because SCP pins 50 and 51 belong to camera in the current headers. Keep the Mali test exporter out of production. Verify DW9781C firmware, LED191 hardware, NFC GPIO polarity and audio routing before any device trial.

The [multimedia build](tools/malachite/check-multimedia.sh) compiles the MT6878 ISP7sp, five Malachite sensor entries, and the V1 decoder and encoder against the same pinned kernel. The camera modules import the CCU service from mtk_ccuv. Both video modules use the V1 common implementation shared with mtk-vcu. The drivers defer probe until VCP publishes the IPI device. Check CCU and VCP firmware, sensor identification, stream start and stop, secure buffers and sustained encode/decode on hardware before claiming functional support.

The [reference comparison](tools/malachite/candidates/vendor.csv) resolves 199 names in vendor_dlkm, four in the early ramdisk and one in the separate system list. It leaves 4 without a normal boot match. The table uses the 6.1 dependency graph only for prioritization. The 6.12 load order comes from the strict build.

[Board checks](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52736364254) verified the primary focus motor at address 0x0a on I2C8, its reciprocal link to composite endpoint 2 and the ET5904 L4 supply on I2C6. Five invalid routes failed. The ET5904 module now links and is staged for both boot and recovery. The active board variant, probe and rail behavior need hardware checks. A compiled VCM module cannot establish working autofocus. Do not assume every reference lens is physically populated.

### Modem and connectivity prerequisites

The peripheral build links smpu against emi-mpu and aee_aed, checks the modem violation export and verifies the smpu-hook-v1 dependency. The mtk-afe-external build checks both semaphore notifier exports used by the reference SCP and retains its DRM soft dependency. No device was probed. The SCP now links against the mailbox, IPI, AFE, pin debug, clock and AEE providers. Both ccci_fsm_scp and connscp depend on that SCP. The merged board test compares 29 additional properties including SRAM, message tables, CCIF2, connectivity shared memory and Wi-Fi cooling. The candidate adds awake-timeout and disables the SCP mbrain diagnostic option. Check actual firmware responses and suspend on hardware.

The [modem build](tools/malachite/link-modem.sh) links rps_perf, ccmni, ccci_util_lib, ccci_auxadc, ccci_md_all, ccci_ccif and ccci_dpmaif. The [thermal build](tools/malachite/link-thermal.sh) adds connadp and wifi_cooling. These are vendor candidates only. The 6.12 modem core has no declared module dependency on mediatek-drm or device-apc-common, unlike the 6.1 reference. Review the corresponding callbacks before enabling the modem. The 6.12 DPMAIF module additionally depends on CCIF and SLBC.

The [board check](tools/malachite/check_modem.py) verifies generation 6299 on MT6878, the CCIF and DPMAIF register ranges, interrupts, clock selectors, two DMA reservations and three regulator references. Both bindings resolve to MT6363 VIN5 open despite different channel indices. All 40 individual property omissions were rejected. Hardware, firmware handshakes, SIM detection and data service remain untested.

Run `python3 tools/malachite/check-radio.py "$FMIUI_KERNEL" "$ACK_METADATA"` with the [reference checkout](https://github.com/FMIUI/android_device_xiaomi_malachite-kernel/tree/f999ba382c37626a336fe054672f3f048924ba38) and pinned ACK configuration and symbol table. This offline check reads 25 reference modules and compares provider names against both normal boot candidates and the separate system list. It reports 11 vendor dependencies listed after their consumers. A later list position alone does not prove a loader failure.

* Both Bluetooth cores export the five HCI names requested by bt_drv_6878. The vendor and system cores report 6.1.115 and 6.1.166 respectively. All five client CRCs differ from the 6.12 exports. The rebuilt 6.12 client now links against a single system Bluetooth core.
* The reference conninfra depends on ccci_md_all. Both profiles now order ccci_util_lib before ccci_auxadc and rps_perf before ccmni. The offline test rejects 633 invalid vendor orders per profile. GPS, FM and Bluetooth now link against conninfra.
* The pinned ACK has RFKILL and libarc4 modules but no CFG80211. The [radio build](tools/malachite/link-radio.sh) compiles cfg80211 and mac80211 externally from the same ACK revision. The [SOC7.0 AXI client](tools/malachite/check-wlan.sh) also passed the strict module audit. Hardware and firmware tests remain open. The separate 6.1 reference scan still excludes the original WLAN binary.

### Peripheral build and CMDQ identity

The [peripheral build](tools/malachite/link-peripherals.sh) adds mtk-mbox-mailbox, mux_switch, mtk-swpm-perf-arm-pmu, mtk_slbc, mtk-mminfra-imax, usb_boost and usb_logger. Both USB clients require the MTU3 and xHCI providers. The [CMDQ build](tools/malachite/link-cmdq.sh) uses the same three translation units as the [MediaTek target](drivers/misc/mediatek/cmdq/mailbox/BUILD.bazel) and checks the dependency declared by cmdq-platform-mt6878. Matching the module name does not establish compatibility with 6.1 binaries.

Keep USB boost and tracing off the device pending review. In [usb_boost_common.c](drivers/misc/mediatek/usb/usb_boost/usb_boost_common.c), both host callbacks register for giveback. Moving the Vcore request to enqueue could also trigger it on rejected requests because [xhci.c](drivers/misc/mediatek/usb/usb_xhci/xhci.c) traces submission before host validation. Check callback lifetime, refused submissions, idle power and suspend before changing policy.

### Timing, display and system diagnostics

The [final link stage](tools/malachite/link-thermal.sh) adds the display and PWM LED drivers, regulator vibrator, MediaTek timer, VMM SPM, PID map, printk control, cache and bus parity, debug error flag, debug top, last bus, PMIC low system voltage notifications and battery overcurrent monitoring. The LED modules use the real DRM and LED exports. The display LED driver also requires the panel extension's mtk_drm_get_lcm_version. The PMIC_LVSYS_NOTIFY define is a scratch selection for the MT6363 node. No runtime threshold was changed.

**Keep timer-mediatek.ko out of the load list with the tested ACK.** The ACK config has CONFIG_MTK_TIMER=y. The [built-in driver](https://github.com/aosp-mirror/kernel_common/blob/105b5745f1d771060aa9fb7f75821f69bb2298fd/drivers/clocksource/timer-mediatek.c) and the [vendor module](drivers/clocksource/timer-mediatek.c) both match the mediatek,mt6765-timer fallback at 0x1cc10000. The vendor fragment turns off the built-in, but that fragment is not the ACK configuration used for this audit. Choose one implementation in the final image. Module inventory totals include this comparison build.

### First-stage buses and Xiaomi battery components

The [first-stage comparison](tools/malachite/first-stage.py) checks both storage profiles against the pinned vendor ramdisk and recovery lists. In the standard UFS build the storage host needs no extra module name beyond the ramdisk list. The standard ramdisk also needs ffa_v11, moto_chg_tcmd, mtk_mbox, mtk_mmdebug_vcp_stub, mtk_rpmsg_mbox and mtk_tinysys_ipi outside the reference list. Recovery needs ffa_v11, moto_chg_tcmd, mtk_dvfsrc_helper, mtk_mmdebug_vcp_stub, mtk_slbc, tp_get_lcd_name and vcp_status. ISE adds ise_lpm and mtk_ise_mailbox. Resolve the differences before generating a load list. A shared name does not establish ABI compatibility.

The [merged board checks](tools/malachite/compare_dt.py) cover nine peripheral locations and eight GPIO or supply connections. Both pump candidates use GPIO 12 and register as cp_master. Identify the populated IC before hardware tests. The fingerprint sensor and one-wire interface share VFP. Verify regulator ownership and suspend sequencing. GT9916R appears on SPI3 and also on the platform /touch node.

The [battery build](tools/malachite/link-battery.sh) applies a [compatibility patch](tools/malachite/battery-6.12.patch) to a disposable [MT6878 checkout](https://github.com/mt6878-devs/android_kernel_device_modules/tree/034b70b1cbe1bb56f134bcb9d462daaec89aec7b). It builds hardware_info, battery_auth_class, auth_battery and both charge pumps. The [host test](tools/malachite/check-battery.py) exercises the delayed worker with simulated providers, covering absence, rejection, late registration, unknown ID, failed ID reads and recovery.

* [The isolated verifier build](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52211098741) links slg_verify, ds28e30_verify and stick_verify with battery_auth_class. The [compatibility changes](tools/malachite/verifiers-6.12.patch) adapt the three platform removal callbacks and guard the STICK diagnostic index using the existing conditional. The drivers are build candidates only. Review unregistration, pending work and GPIO ownership before loading them. The pinned FMIUI mt6375-battery ELF imports eight batt_auth functions. The available source lacks the get/set pairs for cycle_count and first_usage_date at both the batt_auth and auth_device layers. Resolve those interfaces and verify the gauge with the correct battery before use.
* The [pinned PD manager](https://github.com/mt6878-devs/android_kernel_device_modules/blob/034b70b1cbe1bb56f134bcb9d462daaec89aec7b/drivers/power/supply/pd_single_cp_manager.c) expects cp_master, primary_chg, USB and battery power supplies and the CHARGER_FCC, CHARGER_FV and CHARGER_ICL voting objects. Its failure path calls charger_dev_cp_set_en_fail_status. Neither pinned pump implements that callback. The [6.1 class wrapper](https://github.com/mt6878-devs/android_kernel_device_modules/blob/034b70b1cbe1bb56f134bcb9d462daaec89aec7b/drivers/power/supply/charger_class.c) returns -EOPNOTSUPP when the operation is absent. The isolated patch logs a failed report and preserves the exit transition. Host tests cover success, -EOPNOTSUPP and -EIO, plus 35 SDP state combinations. Confirm actual pump selection, shutdown and fault handling before enabling a PD client. The FMIUI PD ELF also imports charger_dev_set_mivr, which the pinned client source does not call directly.
* In the generic builds SC8541 and BQ25960 register five generic charger operations. Nine Xiaomi callbacks are type-checked in a separate structure. That generic build cannot host the Xiaomi PD client. The reference pd_single_cp_manager also imports adapter_dev_set_cap_xm, charge-pump operations, voting, USB properties, and smart and night charging state. No fast-charge policy has been enabled.

### Offline packaging checks

Run [check-packaging.py](tools/malachite/check-packaging.py) from the module repository with Python 3 and GNU readelf. Use extracted ack-build-metadata from [the pinned ACK job](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/51870553732), the [device tree](https://github.com/FMIUI/android_device_xiaomi_malachite/tree/0925324ab96c02fd817a1fbe371fc531e843f0fc) and [FMIUI prebuilts](https://github.com/FMIUI/android_device_xiaomi_malachite-kernel/tree/f999ba382c37626a336fe054672f3f048924ba38).

```sh
python3 tools/malachite/check-packaging.py /path/to/ack-build-metadata /path/to/device /path/to/prebuilts
readelf -Ws /path/to/prebuilts/vendor_ramdisk/mt6375-battery.ko | grep 'UND.*batt_auth_'
```

The offline check verified 37 built-in options, boot header v4, 4 KiB pages, Image.lz4 naming and 12 first-stage fstab entries. ZRAM and zsmalloc are built as a pair in the isolated audit. The 18 sampled 6.1 modules had 1,247 import occurrences. 1,028 had a different version CRC and 219 were absent from the ACK-only table, which excludes external vendor providers. Keep old binaries out of this build. The check cannot validate image sizes, actual mounts, firmware, module signing or bootloader acceptance.

## Reproducing the checks

Both jobs run on Ubuntu 24.04 for ARM64. Open the linked runs and use Re-run jobs on the same revision for an exact source replay. The workflows pin source revisions, but distribution tools can change.

* [ACK build and strict modpost](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/51870553732) runs on changes to the boot test, the VMM SPM source or [its workflow](.github/workflows/malachite-ack.yml). It builds [Android common](https://github.com/aosp-mirror/kernel_common/tree/105b5745f1d771060aa9fb7f75821f69bb2298fd) with gki_defconfig, Clang, 4 KiB pages, CFI, BTF and MODVERSIONS. The Image and in-tree modules built successfully. Module.symvers has 17,155 entries. External Kbuild linked mtk-vmm-spm.ko with vermagic starting with `6.12.52-4k-g105b5745f1d7`. The job checked __versions and the MT6878 compatible string. Only build metadata is retained for seven days. This check uses a source build and does not certify Android KMI compliance.
* [Board and object checks](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/51957099775) run on pushes to this branch except documentation and the ACK workflow. [The workflow](.github/workflows/malachite-check.yml) uses modules_prepare with an MGK fragment and explicit vendor defines for isolated compilation. External Kconfig symbols can disappear during olddefconfig. This is separate from the strict ACK job. All 30 objects compiled in two groups of 15, including MT6878 clocks, pinctrl, power domains, DEVAPC, MMQoS, UFS, MMC, MML, DRM and video components. The import scan covers the first group only. A successful compile does not resolve external dependencies.
* [The staged MT6878 GPU port](tools/malachite/mt6878-gpu/README.md) keeps the 6.1 firmware headers together with a dedicated transport. [Object checks](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/51967785288) compiled the DVFS pair and transport. [Strict modpost](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/51964328149) linked both GPUFreq modules with twelve other modules, including the MT6878 DEVAPC driver and real PBM, GPU HAL and AEE providers. The test also checks the names and providers of 69 symbols used by the reference GED binary. [The extended job](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/51967785299) links [GED and its providers](tools/malachite/mt6878-ged/README.md) for 24 modules in total. The test isolates the DRM refresh registry. The integrated run above supersedes this standalone check. This experiment is outside the default build.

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

The test builds ten ARM64 objects from the pinned [MT6878 source](https://github.com/mt6878-devs/android_kernel_device_modules/tree/034b70b1cbe1bb56f134bcb9d462daaec89aec7b/drivers/gpu/drm), including Xiaomi display support. It checks the four physical O16U variants and virtual fallback against the reference compatible strings. The physical objects contain callbacks for doze brightness, fingerprint illumination and dynamic FPS. DSI, MIPI TX, OVL and WDMA match the MT6878 identifiers. The tenth object is the MediaTek panel extension. No panel command sequence or voltage table has changed. This is an isolated build outside the default target. The integrated run above also links the panel modules.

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

**Packaging constraints.** The integrated run uses the notifier in mediatek-drm. Never install the isolated provider alongside the real one. The reference module's hardware_info dependency is absent in this source build. Verify the active controller, firmware selection, hardware reporting, DT2W, FOD, panel blanking and resume on the target. The 42_02_0d controller and FocalTech path remain unverified.

## MT6878 composite DRM and early drivers

The [composite build](tools/malachite/drm/build.sh) compiles the pinned MT6878 DRM sources with the base display patches and a separate set of [6.12 adjustments](tools/malachite/drm). The [first successful ARM64 object](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52013291118) contains the two refresh callbacks and three Xiaomi display notification functions. Keep the module tests separate until full driver linkage succeeds. The composite object cannot be loaded as a kernel module.

* The driver uses the MT6878 ioctl and LED declarations in its temporary build tree. Check ioctl layout, framebuffer mapping and color management with the target userspace. PRIME mapping now goes through the ACK fallback to the existing driver mmap file operation. The old DRM_UNLOCKED flag was removed while retaining authentication and render flags.
* Xiaomi sysfs, procfs, the notifier and physical O16U panel options are selected. The driver includes MediaTek display recovery. The optional MI ESD source refers to absent fields and an unavailable backlight command, and is excluded. Verify actual recovery and brightness after resume on the device.
* The [early link check](tools/malachite/link-early.sh) groups the shared clock operations into a test provider. The eleven chip clock modules depend on it. The V2 pin controller includes external interrupts, the common pin implementation and Paris. SCPSYS links to common clocks and the MT6878 power domains link to SCPSYS. Packaging names and integration in the default vendor build still need review.
* The [initial import inventory](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52013719614) found 543 imported names and 88 outside ACK and the tested providers. One is generated by Kbuild. The comparison excludes the isolated ARR and Xiaomi notifier exports. It checks names only, and cannot establish symbol versions, struct layouts or load order.

## Board evidence and release blockers

The [FMIUI reference](https://github.com/FMIUI/android_device_xiaomi_malachite-kernel/tree/f999ba382c37626a336fe054672f3f048924ba38) is a separate baseline. Sampled vendor modules target `6.1.115-android14-11-g15551c4b2ca8`. Never reuse those modules on 6.12. See [Android KMI scope](https://source.android.com/docs/core/architecture/kernel/stable-kmi).

1. **Early boot.** Build the entire vendor module graph and verify symbol versions, dependencies and first-stage load order for storage, pinctrl, clocks, power domains, regulators and IOMMU. Check that UFS power transitions follow the board property. A matching OF string cannot establish that a driver probes.
2. **Device tree.** The same pinned DTBO applies to both bases. The merged trees contain 571 and 576 distinct compatible strings with none lost. There are 128 property differences after heuristic phandle normalization. Check charging thresholds and battery tables against the actual SKU. CI checks the MT6369 VIN1 100 kΩ pull-up, thermal-ntc6 wiring and always-on VANT18. Validate the sensor on hardware before sustained load.
3. **GPU.** The generic 6.12 shared GPUEB status structure grows from 9,452 to 10,456 bytes. The ceiling and floor offsets move from 172/176 to 180/184 and working_table_gpu moves from 1,004 to 1,148. Confirm the firmware protocol and both ends of the shared layout before enabling GPU DVFS. See [layout probe](tools/malachite/gpueb-layout.sh).
4. **Display and input.** Verify MMSYS, OVL, WDMA, MIPI TX, DSI and panel probe order. Reconcile hardware_info with the target build. Test touch, fingerprint, AOD, refresh switching, DT2W and suspend separately.
5. **Packaging.** Match actual boot image headers, ramdisk and partition layout. Verify boot, vendor_boot, DTB/DTBO, system_dlkm, vendor_dlkm and any ODM modules as a set. Check VINTF, verified boot, firmware, recovery and rollback before device trials. [FMIUI BoardConfig](https://github.com/FMIUI/android_device_xiaomi_malachite/blob/shinkai/BoardConfig.mk) provides a prebuilt integration route once that set exists. A custom ROM may need additional HAL or init changes.

See the [read-only USB and offline recovery checks](tools/malachite/recovery/README.md) before considering hardware work. The [Shinkai device revision](https://github.com/FMIUI/android_device_xiaomi_malachite/tree/58d7f0ded3cf9d6dc88110984e2bb781522e790c) has the same BoardConfig.mk and init/fstab.mt6878 as the local reference. This does not identify any installed ROM or guarantee a restore path.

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
