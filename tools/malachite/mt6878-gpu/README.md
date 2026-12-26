# MT6878 GPU frequency control and GPUEB

**Build experiment only. Do not install, load or mix with the generic GPU stack.** This is the control path for frequency and power. Mali rendering, GED and firmware execution are outside this test.

## Sources

Adapted MediaTek GPL-2.0 files from [GPUFreq v2](https://github.com/mt6878-devs/android_kernel_device_modules/tree/034b70b1cbe1bb56f134bcb9d462daaec89aec7b/drivers/gpu/mediatek/gpufreq/v2) and [GPUEB](https://github.com/mt6878-devs/android_kernel_device_modules/tree/034b70b1cbe1bb56f134bcb9d462daaec89aec7b/drivers/gpu/mediatek/gpueb). The common 6.12 transport expects gpueb_cfgreg_base and mfg0_pwr_con. The MT6878 tree supplies gpueb_reg_base and a different resource set. Do not invent addresses or alias register names.

## Checks

[GitHub Actions](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/51964328164) compiles 15 translation units into three relocatable ARM64 objects with [gpu-objects.sh](../gpu-objects.sh). It compares the status and IPI headers byte for byte with the pinned originals. Compile-time assertions check the ARM64 layout inside the wrapper. The [board check](../compare_dt.py) runs on both merged trees.

| Interface | Expected by the staged driver |
| --- | --- |
| GPUEB memory block 0 | MEM_ID_GPUFREQ, 16 KiB |
| GPUEB memory block 1 | MEM_ID_LOG, 1.5 MiB, logger off |
| Shared status | 9,452 bytes, ceiling at 172, floor at 176, working table at 1,004 |
| IPI GPUFreq | Channel 1, eight 4-byte slots each way |
| Mailbox 0 | 88 of 160 slots occupied across all channels |
| Time sync | Send channel 3, six slots |

The transport owns the reserved mapping. The wrapper waits for transport initialization before clearing block 0. The platform driver waits for the wrapper handshake before registering callbacks. Regulator errors propagate to the driver core. Saved interrupt state is local to each call. The disabled power-control path returns before entering the lock.

The scan found 12 cross-object references with corresponding export labels and 104 other symbols across the three objects. These include kernel symbols. Ten altered board configurations were rejected.

## Strict GPUFreq link

[The strict job](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/51964328149) builds the following 14 ARM64 modules together using real 6.12 providers and the staged MT6878 sources. The script checks __versions, kernel release, dependencies and the provider of each GED-facing symbol.

| Role | Modules |
| --- | --- |
| Transport | mtk-mbox, mtk_rpmsg_mbox, mtk_tinysys_ipi, gpueb |
| Power and GPU utility | mtk_dynamic_loading_throttling, mtk_mdpm, mtk_pbm, mtk_gpu_hal |
| Diagnostics and device access | mrdump, aee_aed, device-apc-common, device-apc-mt6878 |
| Frequency control | mtk_gpufreq_wrapper, mtk_gpufreq_mt6878 |

The MT6878 platform module depends on the wrapper and mrdump. The wrapper depends on GPUEB, tinysys IPI, the GPU HAL, PBM and device-apc-common. The MT6878 DEVAPC Kconfig selects DEVICE_MODULES_MTK_DEVAPC and DEVAPC_ARCH_MULTI. The standalone test reproduces these selections explicitly.

**Limiter ABI.** The generic 6.12 header assigns PowerHAL to 12 and FIXCMD to 13. The MT6878 ABI assigns FPSGO to 12 and has 13 entries total. [The board selector](include/mtk_gpufreq.h) pins the values for PBM and GPU HAL. The job checks Kbuild dependency files so the generic header cannot silently replace it. Never send generic limiter IDs to this firmware.

**GED coverage.** [The symbol list](../ged-provider-symbols.tsv) records the intersection of the undefined ELF symbols in [FMIUI ged.ko](https://github.com/FMIUI/android_device_xiaomi_malachite-kernel/blob/f999ba382c37626a336fe054672f3f048924ba38/vendor_dlkm/ged.ko) with the exported symbols of the wrapper (21), GPU HAL (45) and GPUEB (3) at that revision. Both the names and providers match the new Module.symvers. This covers 69 of the 229 undefined names in the reference GED binary. It does not check type signatures, other providers, firmware replies or whether GED runs. Never load the 6.1 binary on 6.12.

The ACK [build metadata](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/51870553732) supplies the verified configuration, kernel release and Module.symvers. Kbuild skipped module BTF because this replay lacks vmlinux. No .ko is retained. These are isolated external Kbuild tests, outside the default vendor build.

Run `bash tools/malachite/link-gpueb.sh /path/to/built/ack` at the repository root with LLVM, kmod and a matching ARM64 ACK build. The [CI workflow](../../../.github/workflows/malachite-gpueb.yml) needs the ACK metadata artifact, retained for seven days. After expiration rerun the pinned ACK build and verify checksums before updating any pins.

## Remaining integration work

1. Port the matching GED source and verify its links to DRM, system_heap, SSPM and GPU QoS. The generic GED source uses PowerHAL and callbacks absent in this firmware generation. The 6.1 GED source uses FPSGO and the direct tinysys IPI path. Validate the selected Mali stack separately.
2. Audit late-probe failures, callback lifetimes and suspend/resume ordering. These vendor drivers assume an always-present device. Do not attempt unload or rebinding.
3. Verify bootloader-provided gpueb_mem_addr and gpueb_mem_size, firmware version, reply semantics and the matching Mali/GED components on the actual firmware base. The static board images do not establish what firmware is running.
4. Only after those checks, select exactly one provider set in the device build and validate the first handshake, idle power, DVFS, thermal limits and suspend on recoverable hardware.
