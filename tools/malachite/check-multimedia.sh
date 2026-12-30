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
git -C "$legacy" checkout -q FETCH_HEAD -- drivers/media/platform/{mtk-vcodec,mtk-videobuf} drivers/misc/mediatek/imgsensor/inc include/linux/hardware_info.h include/linux/remoteproc/mtk_ccd_mem.h
fetch "$cam" android_vendor_mediatek_kernel_modules ce0e09550e0952ede49a10b602aa0198f52d625f
git -C "$cam" checkout -q FETCH_HEAD -- mtkcam/{include,imgsensor,camsys/isp7sp,camsys/common,camsys/remoteproc,camsys/rpmsg,ccusys}
src=$cam/mtkcam
isp=$src/camsys/isp7sp/cam
sensor=$src/imgsensor/src-v4l2
v=$legacy/drivers/media/platform/mtk-vcodec
ln -s "$base" "$out/device_modules"
drivers="malachiteimx355ultra_mipi_raw malachiteimx882wide_mipi_raw malachiteov02b10macro_mipi_raw malachiteov20bfront_mipi_raw malachites5khp3wide_mipi_raw"
for name in $drivers; do test -d "$sensor/common/$name"; done
sed -i 's|$(srctree)/$(src)|$(src)|g' "$isp/Kbuild"
sed -i '/^obj-y += imgsensor-glue/d' "$sensor/Kbuild"
sed -Ei 's/__assign_str\(([[:alnum:]_]+),.*\);/__assign_str(\1);/' "$isp/mtk_cam-trace.h"
sed -i 's/container_of_safe(work,/container_of(work,/' "$isp/mtk_cam-seninf-tsrec.c"
git -C "$cam" apply "$base/tools/malachite/isp7sp-612.patch"
sed -i 's/return vcp_ao;/return is_vcp_ao_ex();/' "$v/mtk_vcodec_dec.c"
for side in dec enc; do
    id="V${side^^}_FEATURE_ID"
    # vcp_status is loaded before the provider finishes probe. Its accessor
    # returns NULL until vcp_set_fp(), but the IPI subsystem expects a device.
    drv="$v/mtk_vcodec_${side}_drv.c"
    test "$(grep -c 'dev = devm_kzalloc(mtk_smmu_get_shared_device' "$drv")" = 1
    sed -i "/dev = devm_kzalloc(mtk_smmu_get_shared_device/i\\
\\tif (!vcp_get_ipidev($id))\\n\\t\\treturn -EPROBE_DEFER;\\n" "$drv"
    sed -i -E "
        s/VCP_IOMMU_256MB1/VCP_IOMMU_VCP/g
        s/VCP_IOMMU_WORK_256MB2/VCP_IOMMU_WORK/g
        s/VCP_IOMMU_(VDEC|VENC)_512MB[12]/VCP_IOMMU_\\1/g
        s/is_vcp_ready\\(VCP_A_ID\\)/is_vcp_ready_ex($id)/g
        s/vcp_A_register_notify\\(/vcp_A_register_notify_ex($id, /g
        s/get_vcp_generation\\(\\)/vcp_cmd_ex($id, VCP_GET_GEN, \"v${side}_srv\")/g
        s/trigger_vcp_halt\\(VCP_A_ID, ([^,]+), true\\)/vcp_cmd_ex($id, VCP_SET_HALT, \\1)/g
        s/\\&vcp_ipidev/vcp_get_ipidev($id)/g
        s/(vcp_get_io_device|vcp_get_reserve_mem_(virt|phys|size)|dump_vcp_irq_status|vcp_(de)?register_feature)\\(/\\1_ex(/g
        s/([a-z_]+)->num_buffers/vb2_get_num_buffers(\\1)/g
        s/virt_addr_valid\\(([^)]+)\\)/virt_addr_valid((void *)\\1)/g
        /ret = dma_set_max_seg_size/{N;N;s/ret = (dma_set_max_seg_size[^;]+;).*/\\1/;}
        /^static int mtk_vcodec_${side}_remove\\(/,/^}/ { s/static int/static void/; /return 0;/d; }
    " "$v"/mtk_vcodec_"$side"*.c "$v"/v"$side"/*.c
done
cp "$v/Makefile" "$v/Kbuild"
echo 'ccflags-y += -include vcp_status.h' >> "$v/Kbuild"
cat > "$out/Kbuild" <<EOF
LINUXINCLUDE := -I$base/include -I$base/include/uapi \$(LINUXINCLUDE)
subdir-ccflags-y += -include linux/vmalloc.h -include linux/of_platform.h -include linux/io.h -I$m/geniezone/public -I$m/geniezone/include -DCONFIG_HAVE_MTK_ENABLE_GENIEZONE=1 -DCONFIG_MTK_ENABLE_GENIEZONE_MODULE=1
subdir-ccflags-y += -I$m/mmdvfs -I$m/mmdebug -I$m/cmdq/mailbox -I$m/mmp -I$m/slbc -I$m/flashlight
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
if [[ ${2:-} == --strict ]]; then
    # The same V1 common objects already supply mtk-vcu in the vendor tier.
    sed -i '/+= mtk-vcodec-common.o$/d' "$v/Kbuild"
    providers=("$MALACHITE_EXPORTS"/{gpu,early,cmdq,ged,supply,dvfsrc,power,panel,drm,thermal,modem,peripherals,ffa,mobicore,iommu,mmqos,charging,vendor,media,isp,xm-auth,cpufreq,blocktag,clients}.symvers)
    targets=(KBUILD_EXTRA_SYMBOLS="${providers[*]}" modules)
else
    targets=(legacy/drivers/media/platform/mtk-vcodec/mtk-vcodec-{common,dec-v1,enc-v1}.o \
    vendor/mediatek/kernel_modules/mtkcam/{camsys/isp7sp/cam/mtk-cam-isp7sp,imgsensor/src-v4l2/imgsensor}.o)
fi
make -s -C "$kernel" M="$out" ARCH=arm64 LLVM=1 -k -j4 DEVICE_MODULES_PATH="$out/device_modules" MTK_PLATFORM=mt6878 \
    CONFIG_MTK_IMGSENSOR_PROJECT=malachite CONFIG_BUILD_XIAOMI_CAMERA_IMAGE_NAMES=malachite CONFIG_CUSTOM_KERNEL_IMGSENSOR="$drivers" \
    CONFIG_VIDEO_MTK_ISP_CAMSYS=m CONFIG_MTK_V4L2_IMGSENSOR=m CONFIG_VIDEO_MEDIATEK_VCODEC_V1=y CONFIG_MTK_TINYSYS_VCP_SUPPORT=m \
    CONFIG_DEVICE_MODULES_VIDEO_MEDIATEK_VCODEC=m CONFIG_VIDEO_MEDIATEK_VCU=m \
    "${targets[@]}"
for name in $drivers; do llvm-nm "$sensor/imgsensor.o" | grep -w "${name}_entry"; done
llvm-nm -u "$v"/mtk-vcodec-*.o "$isp/mtk-cam-isp7sp.o" "$sensor/imgsensor.o" | awk 'NF==2{print $NF}' | sort -u > "$out/imports"
awk '{print $2}' "$kernel/Module.symvers" | sort -u > "$out/ack"
comm -23 "$out/imports" "$out/ack"

if [[ ${2:-} == --strict ]]; then
    for ko in "$v"/mtk-vcodec-{dec,enc}-v1.ko "$sensor/imgsensor.ko" "$isp/mtk-cam-isp7sp.ko"; do
        llvm-readelf -h "$ko" | grep AArch64
        test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
        echo "${ko##*/} depends on $(modinfo -F depends "$ko")"
        cp "$ko" "$out/"
    done
    python3 tools/malachite/drm/audit.py collect "$out"
fi
