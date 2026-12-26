# MT6878 GPU frequency control and GPUEB

**Build experiment only. Do not install, load or mix with the generic GPU stack.** This is the control path for frequency and power. Mali rendering, GED and firmware execution are outside this test.

## Sources

Adapted MediaTek GPL-2.0 files from [GPUFreq v2](https://github.com/mt6878-devs/android_kernel_device_modules/tree/034b70b1cbe1bb56f134bcb9d462daaec89aec7b/drivers/gpu/mediatek/gpufreq/v2) and [GPUEB](https://github.com/mt6878-devs/android_kernel_device_modules/tree/034b70b1cbe1bb56f134bcb9d462daaec89aec7b/drivers/gpu/mediatek/gpueb). The common 6.12 transport expects gpueb_cfgreg_base and mfg0_pwr_con. The MT6878 tree supplies gpueb_reg_base and a different resource set. Do not invent addresses or alias register names.

## Checks

[GitHub Actions](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/51962867167) compiles 15 translation units into three relocatable ARM64 objects with [gpu-objects.sh](../gpu-objects.sh). It compares the status and IPI headers byte for byte with the pinned originals. Compile-time assertions check the ARM64 layout inside the wrapper. The [board check](../compare_dt.py) runs on both merged trees.

| Interface | Expected by the staged driver |
| --- | --- |
| GPUEB memory block 0 | MEM_ID_GPUFREQ, 16 KiB |
| GPUEB memory block 1 | MEM_ID_LOG, 1.5 MiB, logger off |
| Shared status | 9,452 bytes, ceiling at 172, floor at 176, working table at 1,004 |
| IPI GPUFreq | Channel 1, eight 4-byte slots each way |
| Mailbox 0 | 88 of 160 slots occupied across all channels |
| Time sync | Send channel 3, six slots |

The transport owns the reserved mapping. The wrapper waits for transport initialization before clearing block 0. The platform driver waits for the wrapper handshake before registering callbacks. Regulator errors propagate to the driver core. Saved interrupt state is local to each call. The disabled power-control path returns before entering the lock.

## Remaining integration work

The scan found 12 cross-object references with corresponding export labels and 104 other symbols across the three objects. These include kernel symbols. Ten altered board configurations were rejected.

[Strict transport build](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/51962867101) linked `mtk-mbox.ko`, `mtk_rpmsg_mbox.ko`, `mtk_tinysys_ipi.ko` and `gpueb.ko` against verified configuration and Module.symvers from [the ACK run](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/51870553732). Kbuild verified symbol resolution. All four carry __versions and vermagic starting with `6.12.52-4k-g105b5745f1d7`. The metadata-only replay lacks vmlinux, so Kbuild skipped module BTF. The temporary files were removed.

To reproduce the transport link locally, run `bash tools/malachite/link-gpueb.sh /path/to/built/ack` at the repository root with LLVM and kmod installed. The separate [CI workflow](../../../.github/workflows/malachite-gpueb.yml) triggers on changes to that script or workflow. It requires the ACK metadata artifact, retained for seven days. Rerun the pinned ACK build after expiration and verify both checksums before changing the workflow pins.

1. For the two GPUFreq objects, resolve PBM, AEE crash records and GPU utility callbacks and run strict modpost with the same kernel and vendor Module.symvers. The object scan checks cross-object export labels only. It cannot verify CRCs, KMI policy, namespaces or runtime behavior.
2. Audit late-probe failures, callback lifetimes and suspend/resume ordering. These vendor drivers assume an always-present device. Do not attempt unload or rebinding.
3. Verify bootloader-provided gpueb_mem_addr and gpueb_mem_size, firmware version, reply semantics and the matching Mali/GED components on the actual firmware base. The static board images do not establish what firmware is running.
4. Only after those checks, select exactly one provider set in the device build and validate the first handshake, idle power, DVFS, thermal limits and suspend on recoverable hardware.
