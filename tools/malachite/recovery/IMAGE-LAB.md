# Private Malachite image checks

These tests leave source files untouched. Keep the ROM, dumps, backup summary and temporary signing material outside the checkout. Run only the unit tests on public runners. Never use a test result as authorization to flash.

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

A nonzero reference result blocks deployment. The tool checks direct hash descriptors, the embedded boot hash, root digests over mapped DLKM data, and backup identity. A shorter vbmeta is compared after zero padding in memory. A mapped device can omit the tree and parity area. Its length alone does not establish a physical partition limit. These checks do not authenticate keys or prove rollback compatibility.

## Independent layout experiments

Even when a reference boot is inconsistent, it is possible to measure a substitute ACK boot separately in the lab. The first command checks a two-fragment Android v4 layout with platform first and recovery second. It preserves the reference DTB, recovery fragment and platform records outside lib/modules. The module files and both load orders must round-trip. It does not model a bootloader, prove DT bindings or execute Android init.

```sh
python3 "$d/replay_vendor.py" "$ROM" "$ACK" "$XM"
python3 "$d/avb_lab.py" "$ROM" "$ACK" "$XM" "$AVBTOOL"
```

The second command uses a fresh temporary RSA key, chains boot at rollback location 3 and includes descriptors for init_boot, dtbo, vendor_boot and the two new DLKM images. It checks both profiles, four single-byte mutations per profile and a swapped vendor_boot. The test deletes the key and disposable images. It omits the production root of trust, ODM, other logical partitions and device rollback state. Validate the provenance of both CI artifacts externally. A new local signature by itself proves nothing about where a payload came from.

Do not combine these reports with the JOINT coverage claim. The combined CI artifact contains test orders and hashes only. The generic and Xiaomi module-only v4 fixtures in CI use a rebuilt DT and a reference overlay, while the private rehearsal retains the ROM DTB and the separate recovery payload.
