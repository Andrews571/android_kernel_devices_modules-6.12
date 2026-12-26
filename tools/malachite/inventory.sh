#!/system/bin/sh
# Read-only Android inventory. Run in an Android shell or via adb shell.
# No root, partition reads, serial numbers, IMEI, network or file writes.
if ! command -v getprop >/dev/null 2>&1; then
    echo "Run this inside Android." >&2
    exit 1
fi
echo "Malachite inventory v1"
uname -r
for key in ro.product.device ro.product.vendor.device ro.board.platform \
           ro.build.version.release ro.build.version.sdk ro.vendor.build.version.sdk \
           ro.product.first_api_level ro.vendor.api_level ro.build.version.incremental \
           ro.vendor.build.version.incremental ro.boot.slot_suffix \
           ro.boot.verifiedbootstate ro.boot.flash.locked ro.boot.dynamic_partitions; do
    printf '%s=%s\n' "$key" "$(getprop "$key")"
done
printf 'page_bytes='
getconf PAGESIZE 2>/dev/null || echo unavailable
for part in boot init_boot vendor_boot dtbo vendor_dlkm system_dlkm odm_dlkm vbmeta; do
    for suffix in "" _a _b; do
        p="/dev/block/by-name/$part$suffix"
        if [ -L "$p" ] || [ -e "$p" ]; then echo "visible=$part$suffix"; fi
    done
done
for path in /vendor/lib/modules /system/lib/modules /odm/lib/modules /lib/modules; do
    if [ -r "$path/modules.load" ]; then
        printf '%s entries=' "$path"
        wc -l < "$path/modules.load"
    else
        echo "$path/modules.load unavailable"
    fi
done
if [ -r /proc/modules ]; then
    echo "Loaded module names"
    awk '{print $1}' /proc/modules | sort
else
    echo "/proc/modules unavailable"
fi
echo "Unavailable entries may reflect Android access restrictions."
