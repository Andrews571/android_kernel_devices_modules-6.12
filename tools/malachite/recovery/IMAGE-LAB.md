# Private Malachite image checks

These tests leave source files untouched. Keep the ROM, dumps, backup summary and temporary signing material outside the checkout. Keep ROM-based replay on a private host. CI can export freshly built unsigned Linux module inputs only. Never use a test result as authorization to flash.

## Inputs

Use Python 3.11 or newer, OpenSSL, legacy LZ4 and the Android host fec tool. Pin [avbtool.py](https://github.com/LineageOS/android_external_avb/blob/01ecfc9c3df4fbe3e785185742f3313252e70a18/avbtool.py) to the reviewed file. The two commands that use it check its SHA-256 before execution.

* ROM contains boot.img, init_boot.img, vendor_boot.img, dtbo.img, vbmeta.img and mapped system_dlkm, vendor_dlkm and odm_dlkm dumps with their slot suffixes, for example vendor_dlkm_a.img.
* BACKUP points to a verified summary with slot, particoes, copias_verificadas and vbmeta_sha256_8192. Retain the full backup separately.
* ACK contains boot-v4.unsigned.test and system_dlkm.lz4.test from ack-layout-test-only.
* XM contains test-standard and test-ISE from xm-layout-inputs-test-only. Use the artifact from one successful integration run. This is the baseline Xiaomi variant, separate from V8 and JOINT. Do not substitute a different vendor EROFS, even if its size matches.
* AVBTOOL points to the pinned script. Run from the repository root.

```sh
d=tools/malachite/recovery
python3 -m unittest discover -s "$d" -v
python3 "$d/reference_set.py" "$ROM" "$BACKUP" "$AVBTOOL"
```

A nonzero reference result blocks deployment. Supply vbmeta_system.img and vbmeta_vendor.img alongside vbmeta.img. The tool checks embedded signatures, parent key agreement and flags in all three metadata images and boot. It checks direct hash descriptors, the embedded boot hash, root digests over mapped DLKM data, and backup identity. A shorter vbmeta is compared after zero padding in memory. A mapped device can omit the tree and parity area. Its length alone does not establish a physical partition limit. These checks do not authenticate the external root of trust or prove rollback compatibility.

## Independent layout experiments

Even when a reference boot is inconsistent, it is possible to measure a substitute ACK boot separately in the lab. The first command checks a two-fragment Android v4 layout with platform first and recovery second. It preserves the reference DTB, recovery fragment and platform records outside lib/modules. The module files and both load orders must round-trip. It does not model a bootloader, prove DT bindings or execute Android init.

```sh
python3 "$d/replay_vendor.py" "$ROM" "$ACK" "$XM"
python3 "$d/avb_lab.py" "$ROM" "$ACK" "$XM" "$AVBTOOL"
```

The second command uses a fresh temporary RSA key, chains boot at rollback location 3 and includes descriptors for init_boot, dtbo, vendor_boot and the two new DLKM images. It checks both profiles, six single-byte mutations per profile and a swapped vendor_boot. The test deletes the key and disposable images. It omits the production root of trust, ODM, other logical partitions and device rollback state. Validate the provenance of both CI artifacts externally. A new local signature by itself proves nothing about where a payload came from.

The baseline reports above are separate from JOINT coverage. The combined CI artifact contains test orders and hashes only. The generic and Xiaomi module-only v4 fixtures in CI use a rebuilt DT and a reference overlay, while the private rehearsal retains the ROM DTB and the separate recovery payload.

## Private DPC1-JOINT replay

Use the integration workflow's opt-in `[dpc1-replay]` commit marker only when a private rehearsal is needed. The runner retains the new unsigned module fragments and vendor EROFS for one day. No ROM, recovery, keys or signed images go to the runner. Use the matching dpc1-replay-test-only and malachite-combined-reports from the same successful run and the exact ACK inputs identified in the reports. Use the verified mapped ODM EROFS for the intended slot. The optional ODM measurement appends a temporary footer without presuming a physical partition capacity.

```sh
python3 "$d/avb_lab.py" "$ROM" "$ACK" "$DPC1" "$AVBTOOL" "$REPORTS" "$ODM"
```

The private path binds both profiles to the combined reports by SHA-256, validates ARM64 kernel and module releases, reads the generic init ramdisk, replaces only the platform modules and checks the original recovery and DT bytes. It verifies boot at rollback location 3 and the direct descriptors of init_boot, dtbo, vendor_boot and three DLKM images. It rejects seven individual payload changes per profile and a mixed vendor_boot. The temporary test key is not trusted by the device. This partial graph excludes production vbmeta_system, vbmeta_vendor, the rest of super and persistent rollback state. It cannot repair a mismatched backup or authorize deployment.
