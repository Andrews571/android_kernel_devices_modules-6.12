#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
kernel=$(realpath "$1")
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
base=$PWD
m=$base/drivers/misc/mediatek
legacy=$out/legacy
cam=$out/vendor/mediatek/kernel_modules
fetch() {
    git init -q "$1"
    git -C "$1" remote add origin "https://github.com/mt6878-devs/$2.git"
    git -C "$1" fetch -q --filter=blob:none --depth=1 origin "$3"
}
fetch "$legacy" android_kernel_device_modules 034b70b1cbe1bb56f134bcb9d462daaec89aec7b
git -C "$legacy" checkout -q FETCH_HEAD -- drivers/media/platform/{mtk-vcodec,mtk-videobuf} drivers/misc/mediatek/imgsensor/inc include/linux/remoteproc/mtk_ccd_mem.h
fetch "$cam" android_vendor_mediatek_kernel_modules ce0e09550e0952ede49a10b602aa0198f52d625f
git -C "$cam" checkout -q FETCH_HEAD -- mtkcam/{include,imgsensor,camsys/isp7sp,ccusys}
src=$cam/mtkcam
isp=$src/camsys/isp7sp/cam
sensor=$src/imgsensor/src-v4l2
v=$legacy/drivers/media/platform/mtk-vcodec
ln -s "$base" "$out/device_modules"
ref=https://raw.githubusercontent.com/FMIUI/android_device_xiaomi_malachite-kernel/f999ba382c37626a336fe054672f3f048924ba38/vendor_dlkm
curl -fsSL --retry 3 "$ref/imgsensor.ko" -o "$out/reference"
llvm-nm "$out/reference" | awk '$NF ~ /_mipi_.*_entry$/ {print $NF}' | sort -u
strings "$out/reference" | grep -Ei '^[a-z0-9_]+_mipi_(raw|mono|yuv)$' | sort -u || true
find "$sensor" -type d | grep -Ei 'malachite|o16' | head -40 || true
drivers=$(llvm-nm "$out/reference" | awk '$NF ~ /_mipi_.*_entry$/ {sub(/_entry$/, "", $NF); print $NF}' | sort -u | xargs)
sed -i 's|$(srctree)/$(src)|$(src)|g' "$isp/Kbuild"
sed -i '/^obj-y += imgsensor-glue/d' "$sensor/Kbuild"
cp "$v/Makefile" "$v/Kbuild"
cat > "$out/Kbuild" <<EOF
LINUXINCLUDE := -I$base/include -I$base/include/uapi \$(LINUXINCLUDE)
subdir-ccflags-y += -I$legacy/include -I$legacy/drivers/misc/mediatek/imgsensor/inc -I$src/include -I$src -I$src/imgsensor/inc
subdir-ccflags-y += -I$m/include -I$m/include/mt-plat -I$m/mtk-interconnect -I$m/iommu -I$m/smi -I$m/vcp/rv -I$m/vcp/include
subdir-ccflags-y += -I$base/drivers/iommu -I$base/drivers/iommu/arm/arm-smmu-v3 -I$base/drivers/media/platform/mtk-vcu
subdir-ccflags-y += -I$v -I$v/../mtk-videobuf -I$kernel/drivers/remoteproc -I$kernel/drivers/android -I$base/drivers/dma-buf/heaps
subdir-ccflags-y += -DCONFIG_DEVICE_MODULES_MTK_IOMMU_MODULE=1 -DCONFIG_DEVICE_MODULES_MTK_SMI_MODULE=1 -DCONFIG_MTK_GZ_KREE=1
subdir-ccflags-y += -DCONFIG_VIDEO_MEDIATEK_VCODEC_V1=1 -DCONFIG_MTK_CCU_RPROC_MODULE=1 -DCONFIG_MTK_V4L2_IMGSENSOR_MODULE=1
obj-m := legacy/drivers/media/platform/mtk-vcodec/ vendor/mediatek/kernel_modules/mtkcam/camsys/isp7sp/cam/ vendor/mediatek/kernel_modules/mtkcam/imgsensor/src-v4l2/
EOF
for key in MTK_TINYSYS_VCP_SUPPORT VIDEO_MEDIATEK_VCU MTK_SLBC MTK_CMDQ_MBOX_EXT MTK_AEE_FEATURE MTK_IOMMU_MISC_DBG MTK_MMDVFS MTK_MMDVFS_VCP MTK_CCU MTK_CCD_REMOTEPROC; do
    echo "subdir-ccflags-y += -DCONFIG_${key}_MODULE=1" >> "$out/Kbuild"
done
make -s -C "$kernel" M="$out" ARCH=arm64 LLVM=1 -k -j4 DEVICE_MODULES_PATH="$out/device_modules" MTK_PLATFORM=mt6878 \
    CONFIG_MTK_IMGSENSOR_PROJECT=malachite CONFIG_BUILD_XIAOMI_CAMERA_IMAGE_NAMES=malachite CONFIG_CUSTOM_KERNEL_IMGSENSOR="$drivers" \
    CONFIG_VIDEO_MTK_ISP_CAMSYS=m CONFIG_MTK_V4L2_IMGSENSOR=m CONFIG_VIDEO_MEDIATEK_VCODEC_V1=y CONFIG_MTK_TINYSYS_VCP_SUPPORT=m \
    CONFIG_DEVICE_MODULES_VIDEO_MEDIATEK_VCODEC=m CONFIG_VIDEO_MEDIATEK_VCU=m modules
