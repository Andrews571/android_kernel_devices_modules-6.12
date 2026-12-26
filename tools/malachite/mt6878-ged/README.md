# MT6878 GED on Android common 6.12

**Isolated build only. No boot or runtime validation.** Do not load this set on an Android device. The standalone refresh registry and the full MediaTek DRM module must never both provide the same symbols.

## Source and reproduction

The [GED](https://github.com/mt6878-devs/android_kernel_device_modules/tree/034b70b1cbe1bb56f134bcb9d462daaec89aec7b/drivers/gpu/mediatek/ged) and [GPU bandwidth](https://github.com/mt6878-devs/android_kernel_device_modules/tree/034b70b1cbe1bb56f134bcb9d462daaec89aec7b/drivers/gpu/mediatek/gpu_bm) sources retain MediaTek's GPL-2.0 notices. They use the MT6878 GPUFreq header, which assigns limiter 12 to FPSGO. The generic 6.12 GED uses different callback and limiter conventions.

[Strict ARM64 job](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/51967785299) · [Board checks](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/51967785288)

From the repository root, run `bash tools/malachite/link-gpueb.sh /path/to/built/ack` with LLVM, kmod and a prepared ARM64 ACK build matching [the GPUFreq environment](../mt6878-gpu/README.md). The script works in a temporary directory and deletes its outputs. CI uses checked ACK metadata, so BTF generation is skipped without vmlinux. No images or installable artifacts are published.

[The script](../link-gpueb.sh) builds the first 14 modules and supplies their Module.symvers to a second Kbuild invocation through KBUILD_EXTRA_SYMBOLS. The second group contains GED and nine providers. A strict modpost checks both stages. The script verifies the release and __versions for all 24 modules and checks the direct dependencies below.

| GED dependency | Role |
| --- | --- |
| mtk_gpufreq_wrapper | Limits, power and frequency callbacks |
| mtk_gpu_hal | GPU utility callbacks |
| gpueb | GPUEB mailbox lookup |
| mtk_tinysys_ipi | Firmware messaging |
| mtk_gpu_qos | GPU bandwidth and power model |
| sspm_v3 | Reserved memory services |
| system_heap | DMA buffer naming |
| mtk_drm_arr | Real refresh callback registry, compiled separately for this test |

The [reference GED](https://github.com/FMIUI/android_device_xiaomi_malachite-kernel/blob/f999ba382c37626a336fe054672f3f048924ba38/vendor_dlkm/ged.ko) depends on mediatek-drm for refresh callbacks. The isolated target compiles the same registry source used by the 6.12 display driver, with kernel logging and standalone module metadata. This verifies callback linkage only. For the device build, keep the registry inside mediatek-drm, omit the standalone target and repeat modpost with the full DRM exports.

## Changes and limits

- Ported procfs, platform removal, trace strings, task ID and fence formatting to 6.12. GED_PRE_FREQ now returns the previous frequency. GED_PRE_FREQ_IDX still returns the index.
- Preserved the GPU QoS firmware argument of five words. The CPU validates the mapping and clears exactly 20 bytes. Verify firmware interpretation before hardware use.
- The fast-DVFS command and reply each use six slots on channel 7. Channel 0 delivers four slots to the interrupt callback as **16 bytes**. Only accept the board layout validated in the GPUEB driver. Keep the device tree policy unchanged.
- Initialize the event queue before registering callbacks. Cancel pending work and the timer before releasing resources. The GED-ready worker now attempts at most three sends with 20 ms and 40 ms between retries. Each send also has its own timeout. Persistent failure logs an error. The asynchronous notification does not prove a successful handshake.
- The [board checks](../compare_dt.py) inspect both merged boards and reject 14 altered configurations. Host-only checks exercised registration, duplicate registration, removal, slot reuse and the bounded retry handler with simulated kernel primitives. These do not test IRQ races or hardware.

## Before device integration

1. The current mgk_64.bzl references Mali in the external vendor/mediatek/kernel_modules/gpu/gpu_mali tree and does not list a GPU Mali target for MT6878. Match the Mali kernel driver and userspace libraries to the actual firmware. Confirm GPU utilization callbacks, clock notifications and limits on the target.
2. Rebuild with the full DRM stack and vendor Kconfig. Validate KMI, module load order and heap ownership. The standalone compilation uses selected vendor defines.
3. Audit all late-probe failure paths and concurrent callbacks before any unload or rebind test. Verify QoS and SSPM readiness, thermal limits, idle, suspend and resume on recoverable hardware.
