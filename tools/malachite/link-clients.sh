#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Build-only candidates. Keep both donor checkouts at the verified revisions.
set -euo pipefail
kernel=$(realpath "$1")
legacy=$(realpath "$2")
cam=$(realpath "$3")
test "$(git -C "$legacy" rev-parse FETCH_HEAD)" = 034b70b1cbe1bb56f134bcb9d462daaec89aec7b
test "$(git -C "$cam" rev-parse FETCH_HEAD)" = ce0e09550e0952ede49a10b602aa0198f52d625f
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
m=$PWD/drivers/misc/mediatek
lm=$legacy/drivers/misc/mediatek
snd=$PWD/sound/soc/mediatek
gud=$PWD/drivers/tee/gud/700
git -C "$legacy" checkout -q FETCH_HEAD -- sound/soc/codecs/{et7480,fs19xx,aw882xx,sia81xx} sound/soc/mediatek/mt6878 \
    drivers/misc/mediatek/{nfc/tmsdrv,elliptic,mbraink} drivers/media/platform/mtk-vcodec drivers/thermal/xiaomi drivers/power/supply/mtk_charger.h drivers/misc/mediatek/imgsensor/inc include/linux/remoteproc/mtk_ccd_mem.h drivers/media/platform/mtk-videobuf sound/soc/mediatek/common/mtk-sp-spk-amp.h
git -C "$cam" checkout -q FETCH_HEAD -- mtkcam/{ccusys,camsys/rpmsg,camsys/remoteproc,mtk-aie,mtk-dpe/isp_7sp,cam_cal,imgsensor/src-v4l2/imgsensor-glue}
git -C "$cam" checkout -q FETCH_HEAD -- ':(glob)mtkcam/imgsensor/src-v4l2/*.h' mtkcam/imgsensor/inc mtkcam/imgsensor/src-v4l2/{async-setting,frame-sync} mtkcam/include/ gpu/gpu_mali/mali_avalon/mali-r44p1/drivers/base/arm/dma_buf_test_exporter/ gpu/gpu_mali/mali_avalon/mali-r44p1/drivers/gpu/arm/midgard/include
cp -r "$cam/gpu/gpu_mali/mali_avalon/mali-r44p1/drivers/base/arm/dma_buf_test_exporter/" "$out/"
cp -r "$m/mmdvfs" "$out/"
cp -r "$PWD/drivers/input/touchscreen/tui_common" "$out/"
cp -r "$legacy/sound" "$out/"
cp -r "$snd"/{common,audio_dsp,audio_scp} "$out/sound/soc/mediatek/"
cp "$legacy/sound/soc/mediatek/common/mtk-sp-spk-amp.h" "$out/sound/soc/mediatek/common/"
cp -r "$legacy/drivers/media/platform/mtk-videobuf" "$out/"
cp "$PWD"/sound/soc/codecs/mt6369*.h "$out/sound/soc/codecs/"
cp -r "$lm"/{nfc/tmsdrv,elliptic,mbraink} "$legacy"/drivers/{media/platform/mtk-vcodec,thermal/xiaomi} "$out/"
cp -r "$cam"/mtkcam/{ccusys,camsys,mtk-aie,mtk-dpe,cam_cal,imgsensor,include} "$out/"
cp -r "$m"/{flashlight,lens/ois/dw9781c} "$gud/TlcTui" "$out/"
mkdir "$out/regulator"
cp drivers/regulator/mtk-vmm-isp71-regulator.c "$out/regulator/"
cp "$kernel/drivers/regulator/internal.h" "$out/regulator/"
sed -i -e 's@../../../../../kernel-6.1/drivers/base/base.h@base.h@' -e 's@../../../../../kernel-6.1/drivers/thermal/thermal_core.h@thermal_core.h@' \
    -e 's@../../power/supply/mtk_charger.h@mtk_charger.h@' "$out/xiaomi/mi_thermal_interface.c"
python3 - "$out" <<'PY'
from pathlib import Path
import re, sys
root = Path(sys.argv[1])
def remove(m):
    body = re.sub(r'return (?:0|ret|SUCCESS|-E\w+);', 'return;', m[2])
    return 'void ' + m[1] + body
sources = """sound/soc/codecs/fs19xx/fsm_sysfs.c sound/soc/codecs/fs19xx/fsm_misc.c sound/soc/codecs/fs19xx/fsm_codec.c mtk-aie/mem/aie_videobuf2-memops.h mtk-videobuf/mtk_dma_contig.c tmsdrv/nfc/nfc_driver.h sound/soc/codecs/sia81xx/sipa_91xx.h sound/soc/codecs/aw882xx/aw882xx.c sound/soc/codecs/aw882xx/aw882xx_monitor.c sound/soc/codecs/aw882xx/aw882xx_init.c sound/soc/codecs/aw882xx/aw882xx_dsp.c sound/soc/codecs/aw882xx/aw882xx_device.c sound/soc/codecs/aw882xx/aw882xx_calib.c sound/soc/codecs/aw882xx/aw882xx_bin_parse.c sound/soc/codecs/aw882xx/aw882xx_spin.c sound/soc/codecs/fs19xx/fs18yn.c sound/soc/codecs/fs19xx/fs1958.c sound/soc/codecs/fs19xx/fsm_core.c sound/soc/codecs/fs19xx/fsm_i2c.c sound/soc/mediatek/mt6878/mt6878-afe-pcm.c sound/soc/mediatek/mt6878/mt6878-afe-clk.c sound/soc/mediatek/mt6878/mt6878-afe-gpio.c sound/soc/mediatek/mt6878/mt6878-dai-adda.c sound/soc/mediatek/mt6878/mt6878-afe-control.c sound/soc/mediatek/mt6878/mt6878-dai-i2s.c sound/soc/mediatek/mt6878/mt6878-dai-hw-gain.c sound/soc/mediatek/mt6878/mt6878-dai-src.c sound/soc/mediatek/mt6878/mt6878-dai-pcm.c sound/soc/mediatek/mt6878/mt6878-dai-hostless.c sound/soc/mediatek/mt6878/mt6878-misc-control.c sound/soc/mediatek/mt6878/mt6878-afe-cm.c sound/soc/codecs/et7480/et7480.c sound/soc/codecs/sia81xx/sipa.c sound/soc/codecs/sia81xx/sipa_regmap.c sound/soc/codecs/sia81xx/sipa_aux_dev_if.c sound/soc/codecs/sia81xx/sipa_91xx.c sound/soc/codecs/sia81xx/sipa_parameter.c sound/soc/codecs/sia81xx/sipa_tuning_misc.c sound/soc/codecs/sia81xx/sipa_tuning_if.c sound/soc/mediatek/mt6878/mt6878-mt6369.c elliptic/elliptic.c elliptic/elliptic_mixer_controls.c elliptic/io_modules/mtk/elliptic_data_mtk_io.c elliptic/elliptic_sysfs.c xiaomi/mi_thermal_interface.c tmsdrv/tms_common.c tmsdrv/tms_driver_init.c tmsdrv/nfc/nfc_common.c tmsdrv/nfc/nfc_driver.c tmsdrv/ese/ese_common.c tmsdrv/ese/ese_driver.c mbraink/mbraink_power.c mbraink/mbraink_video.c mbraink/mbraink_process.c mbraink/mbraink.c mbraink/mbraink_memory.c mbraink/mbraink_gpu.c mbraink/mbraink_audio.c mbraink/mbraink_cpufreq.c mbraink/mbraink_battery.c mbraink/mbraink_pmu.c ccusys/mtk_ccu_isp71.c ccusys/mtk_ccu_common.c ccusys/mtk_ccu_ipi.c camsys/rpmsg/mtk_ccd_rpmsg.c camsys/rpmsg/mtk_ccd_rpmsg_ipi.c camsys/remoteproc/mtk_ccd.c camsys/remoteproc/mtk_ccd_mem.c mtk-aie/mem/aie_videobuf2-dma-contig.c mtk-aie/mem/aie_videobuf2-memops.c mtk-aie/mem/aie_videobuf2-vmalloc.c mtk-aie/mtk_aie_53.c mtk-aie/mtk_aie-trace.c mtk-aie/mtk_aie_drv_isp7s.c mtk-aie/mtk_aie_drv_isp7sp.c mtk-aie/mtk_aie_debug_7sp_2.c mtk-dpe/isp_7sp/engine_request.c mtk-dpe/isp_7sp/camera_dpe.c mtk-dpe/isp_7sp/videobuf2-dma-contig.c imgsensor/src-v4l2/imgsensor-glue/imgsensor-glue.c cam_cal/src_v4l2/common/v2/eeprom_driver.c cam_cal/src_v4l2/common/v2/eeprom_i2c_common_driver.c cam_cal/src_v4l2/common/v2/eeprom_utils.c cam_cal/src_v4l2/custom/eeprom_i2c_custom_driver.c cam_cal/src_v4l2/custom/cam_cal_list.c cam_cal/src_v4l2/custom/xiaomi_cam_cal_config.c cam_cal/src_v4l2/custom/cam_cal_config.c mtk-vcodec/v1/mtk_vcodec_dec_pm_plat.c mtk-vcodec/v1/vcodec_dvfs.c mtk-vcodec/vdec/vdec_common_if.c mtk-vcodec/vdec/vdec_vcu_if.c mtk-vcodec/vdec/vdec_vcp_if.c mtk-vcodec/mtk_vcodec_dec_drv.c mtk-vcodec/vdec_drv_if.c mtk-vcodec/mtk_vcodec_dec.c mtk-vcodec/mtk_vcodec_dec_pm.c mtk-vcodec/mtk_vcodec_dec_slc.c mtk-vcodec/v1/mtk_vcodec_enc_pm_plat.c mtk-vcodec/v1/vcodec_dvfs.c mtk-vcodec/venc/venc_common_if.c mtk-vcodec/venc/venc_vcu_if.c mtk-vcodec/venc/venc_vcp_if.c mtk-vcodec/mtk_vcodec_enc_drv.c mtk-vcodec/venc_drv_if.c mtk-vcodec/mtk_vcodec_enc.c mtk-vcodec/mtk_vcodec_enc_pm.c flashlight/flashlights-led191.c dw9781c/dw9781c.c regulator/mtk-vmm-isp71-regulator.c TlcTui/main.c TlcTui/tlcTui.c TlcTui/trustedui.c TlcTui/tui-hal_mt.c""".split()
for name in sources:
    p = root / name
    s = p.read_text(encoding='latin1')
    s = s.replace('class_create(THIS_MODULE, ', 'class_create(')
    s = re.sub(r'(?:signed )?int ((?!exfsm_)\w+_remove\(struct (?:platform_device|i2c_client) \*\w+\))(\s*\{.*?\n\}|;)', remove, s, flags=re.S)
    s = re.sub(r'(int (?:aw882xx_i2c|fsm_i2c|et7480|sipa_i2c|nfc_device|eeprom)_probe\(\s*struct i2c_client \*\w+),\s*const struct i2c_device_id \*id\)', r'\1)', s)
    s = s.replace('return fsm_i2c_probe(i2c, id);', 'return fsm_i2c_probe(i2c);')
    s = re.sub(r'ret = (dma_set_max_seg_size\(.*?;)', r'\1 ret = 0;', s)
    s = s.replace('return dma_set_max_seg_size(dev, size);', '{ dma_set_max_seg_size(dev, size); return 0; }')
    s = s.replace('min_buffers_needed','min_queued_buffers')
    s = re.sub(r'__assign_str\((\w+),\s*\1\)',r'__assign_str(\1)',s)
    if name.endswith(('aw882xx_calib.c', 'fsm_sysfs.c')):
        s = re.sub(r'struct +class \*class', 'const struct class *class', s)
        s = s.replace('struct class_attribute *attr', 'const struct class_attribute *attr')
        s = re.sub(r'(static struct class aw_cali_class = \{[^}]*?)\.owner = THIS_MODULE,',r'\1',s)
    if name.startswith('sound/soc/mediatek/mt6878/'):
        s = s.replace('asoc_rtd_to_cpu(', 'snd_soc_rtd_to_cpu(').replace('asoc_rtd_to_codec(', 'snd_soc_rtd_to_codec(')
        for direction in ['playback','capture']:
            s = s.replace('dai->'+direction+'_widget', 'snd_soc_dai_get_widget_'+direction+'(dai)')
        s = s.replace('.copy_user = mtk_afe_pcm_copy_user', '.copy = mtk_afe_pcm_copy_user')
        s = s.replace('void *buf, unsigned long bytes,', 'struct iov_iter *buf, unsigned long bytes,')
        s = s.replace('#include <linux/module.h>', '#include <linux/module.h>\n#include <linux/of_platform.h>')
    if name.startswith('tmsdrv/'):
        s = s.replace('->master', '->controller').replace('client->chip_select,','spi_get_chipselect(client, 0),')
        s = re.sub(r'\.llseek\s*=\s*no_llseek,', '', s)
        if 'of_get_named_gpio_flags(' in s:
            # Preserve active-low polarity when reading the legacy initial level.
            s = re.sub(r'(\w+->hw_res\.\w+_gpio) = of_get_named_gpio_flags\(np, ("[^"]+"), 0,\s*&([^)]+)\);', r'\1 = of_get_named_gpio(np, \2, 0);\n    if (gpio_is_valid(\1)) {\n        \3 = gpiod_is_active_low(gpio_to_desc(\1));\n    }', s)
    if name.endswith(('videobuf2-dma-contig.c','aie_videobuf2-vmalloc.c')):
        s = s.replace('struct vb2_vmalloc_attachment {','struct vb2_vmalloc_attachment {\n\tstruct mutex map_lock;')
        s = s.replace('struct vb2_dc_attachment {','struct vb2_dc_attachment {\n\tstruct mutex map_lock;')
        s = s.replace('attach->dma_dir = DMA_NONE;', 'mutex_init(&attach->map_lock);\n\tattach->dma_dir = DMA_NONE;', 1)
        s = s.replace('/* stealing dmabuf mutex to serialize map/unmap operations */','/* Serialize this attachment only. */')
        s = s.replace('&db_attach->dmabuf->lock', '&attach->map_lock')
    s = s.replace('get_vaddr_frames(start & PAGE_MASK, nr, vec)', 'get_vaddr_frames(start & PAGE_MASK, nr, write, vec)')
    s = s.replace('vb2_create_framevec(vaddr, size)', 'vb2_create_framevec(vaddr, size, buf->dma_dir != DMA_TO_DEVICE)')
    s = s.replace('static void _mbraink_gen_pmu_count','static void __maybe_unused _mbraink_gen_pmu_count')
    s = s.replace('class_create_release(struct class *','class_create_release(const struct class *')
    if name == 'mbraink/mbraink.c':
        s = '#include <linux/vmalloc.h>\n'+s
    if name.endswith('aw882xx.c'):
        s = s.replace('GPIOF_DIR_IN,','GPIOF_IN,')
    if name.endswith('fsm_misc.c'):
        s = re.sub(r'\.llseek\s*=\s*no_llseek,','',s)
    if name.endswith('fsm_codec.c'):
        s = s.replace('strlcpy(', 'strscpy(')
    if name == 'mbraink/mbraink.c':
        s = re.sub(r'(\.name\s*=\s*"mbraink_host",)\s*\.owner\s*=\s*THIS_MODULE,',r'\1',s)
    if name.endswith(('aie_videobuf2-memops.h','aie_videobuf2-memops.c')):
        s = re.sub(r'(aie_vb2_create_framevec\(unsigned long start,\s*unsigned long length)\)',r'\1, bool write)',s)
    if name.endswith('mtk_dma_contig.c'):
        s = '#include <linux/iosys-map.h>\n'+s
        for op in ('vaddr','cookie','attach_dmabuf'):
            s = s.replace('static void *vb2_dc_'+op+'(', 'static void *vb2_dc_'+op+'(struct vb2_buffer *vb, ')
        s = s.replace('unsigned long size, enum dma_data_direction dma_dir)', 'unsigned long size)')
        s = s.replace('buf->dma_dir = dma_dir;', 'buf->dma_dir = vb->vb2_queue->dma_dir;\n\tbuf->vb = vb;')
        s = s.replace('buf->vaddr = dma_buf_vmap(buf->db_attach->dmabuf);','''{
            struct iosys_map map = {};
            if (dma_buf_vmap_unlocked(buf->db_attach->dmabuf, &map))
                return NULL;
            if (map.is_iomem) {
                dma_buf_vunmap_unlocked(buf->db_attach->dmabuf, &map);
                return NULL;
            }
            buf->vaddr = map.vaddr;
        }''')
        s = s.replace('dma_buf_vunmap(buf->db_attach->dmabuf, buf->vaddr);','struct iosys_map map = IOSYS_MAP_INIT_VADDR(buf->vaddr);\n\t\t\tdma_buf_vunmap_unlocked(buf->db_attach->dmabuf, &map);')
        s = s.replace('dma_buf_map_attachment(', 'dma_buf_map_attachment_unlocked(').replace('dma_buf_unmap_attachment(', 'dma_buf_unmap_attachment_unlocked(')
    if name.startswith('mtk-vcodec/'):
        if 'vcp_' in s or 'is_vcp_ready' in s:
            s = re.sub(r'(?m)^#include ', '#include "vcp_status.h"\n#include ',s,count=1)
        s = re.sub(r'(\w+)->num_buffers',r'vb2_get_num_buffers(\1)',s)
        s = s.replace('VCP_IOMMU_WORK_256MB2','VCP_IOMMU_WORK').replace('VCP_IOMMU_256MB1','VCP_IOMMU_VCP')
        s = s.replace('VCP_IOMMU_VDEC_512MB1','VCP_IOMMU_VDEC').replace('VCP_IOMMU_VENC_512MB2','VCP_IOMMU_VENC')
        s = s.replace('is_vcp_ready(VCP_A_ID)', 'is_vcp_ready_ex('+('VENC' if 'venc' in name else 'VDEC')+'_FEATURE_ID)')
        s = re.sub(r'\b(vcp_(?:get_io_device|get_reserve_mem_(?:virt|phys|size)|A_register_notify|A_unregister_notify|register_feature|deregister_feature))\(',r'\1_ex(',s)
        s = s.replace('vcp_A_register_notify_ex(&dev->vcp_notify)', 'vcp_A_register_notify_ex('+('VENC' if 'venc' in name else 'VDEC')+'_FEATURE_ID, &dev->vcp_notify)')
        if name.endswith('mtk_vcodec_enc.c'):
            s = re.sub(r'virt_addr_valid\(((?:rResult\.)?(?:frm|bs)_va)\)', r'virt_addr_valid((void *)\1)', s)
        if 'vzalloc(' in s or 'vfree(' in s:
            s = re.sub(r'(?m)^#include ', '#include <linux/vmalloc.h>\n#include ',s,count=1)
    p.write_text(s,encoding='latin1')
PY
cal=$out/cam_cal/src_v4l2
layout=("$cal"/custom/layout/*.c)
test -f "$layout"
mods=(mtk-vb2 mali_dmabuf_test_mt6878_r44 mtk-mmdvfs-debug-v3 mtk-mmdvfs-v3-start tui-common snd-soc-aw882xx snd-soc-fs19xx snd-soc-mt6878-afe et7480 snd-soc-sipa snd-soc-sipa-tuning mt6878-mt6369 tms_device_modules mtk_mbraink mtk_ccuv ccd_rpmsg mtk_ccd_remoteproc mtk_aie mtk_aie_debug_7sp_2 camera_dpe_isp7sp imgsensor-glue camera_eeprom_v4l2 mtk-vcodec-dec-v1 mtk-vcodec-enc-v1 flashlights-led191 dw9781c mtk-vmm-isp71-regulator t-base-tui)
cat > "$out/Kbuild" <<EOF
LINUXINCLUDE := -I$PWD/include -I$PWD/include/uapi \$(LINUXINCLUDE)
ccflags-y += -I$m/include -I$m/include/mt-plat -I$PWD/include/soc/mediatek -I$PWD/include/linux/soc/mediatek
ccflags-y += -I$m/audio_ipi/include -I$m/audio_ipi/common -I$m/adsp/include -I$m/scp/rv -I$m/scp/include -I$m/sensor/2.0/core -I$out/elliptic
ccflags-y += -I$out/sound/soc/mediatek/common -I$snd/common -I$snd/audio_dsp -I$snd/audio_scp -I$snd/vow -I$snd/ultrasound -I$PWD/sound/soc/codecs -I$m/pbm -I$m/base/power/include
ccflags-y += -I$m/vcp/include -I$m/vcp/rv -I$m/iommu -I$m/mtk-interconnect -I$m/slbc -I$m/smi -I$m/cmdq/mailbox -I$m/mmp -I$m/mmdvfs -I$m/flashlight
ccflags-y += -I$PWD/drivers/iommu -I$PWD/drivers/iommu/arm/arm-smmu-v3 -I$PWD/drivers/dma-buf/heaps -I$PWD/drivers/regulator -I$kernel/drivers/regulator
ccflags-y += -I$kernel/drivers/base -I$kernel/drivers/thermal -I$legacy/drivers/power/supply -I$kernel/drivers/rpmsg -I$kernel/drivers/remoteproc
ccflags-y += -I$out/mtk-vcodec -I$PWD/drivers/media/platform/mtk-vcu -I$PWD/drivers/media/platform/mtk-videobuf -I$m/sched/eas -I$out/include
ccflags-y += -I$out/camsys/rpmsg -I$out/camsys/remoteproc -I$out/mtk-aie -I$lm/imgsensor/inc -I$m/imgsensor/inc -I$m/cam_cal/inc -I$out/cam_cal/inc -I$cal/custom -I$cal/common/v2
ccflags-y += -I$out/TlcTui -I$out/TlcTui/inc -I$out/TlcTui/public -I$gud/MobiCoreDriver/public -I$m/trusted_mem -I$m/swpm/inc
ccflags-y += -I$m/performance/fpsgo_v3/fstb -I$m/performance/fpsgo_v3/mt-plat -I$PWD/drivers/gpu/mediatek/ged/include -I$PWD/drivers/gpu/mediatek/gpufreq/v2/include
ccflags-y += -I$m/lpm/modules/debug/sys_res -I$m/lpm/inc -I$m/lpm/modules/include -I$m/lpm/modules/debug/v2 -I$m/sspm/v3
ccflags-y += -DSIPA_COMPILE_TO_MODULE -DCONFIG_TMS_NFC_DEVICE_MODULE=1 -DCONFIG_TMS_ESE_DEVICE_MODULE=1 -D__XIAOMI_CAMERA__
ccflags-y += -DCONFIG_DEVICE_MODULES_SND_SOC_MT6878_MODULE=1 -DCONFIG_DEVICE_MODULES_SND_SOC_MT6878_MT6369_MODULE=1
ccflags-y += -DCONFIG_VIDEO_MEDIATEK_VCODEC_V1=1 -DCONFIG_DEVICE_MODULES_MTK_SMI_MODULE=1 -DCONFIG_MTK_MMPROFILE_SUPPORT=1
ccflags-y += -DCONFIG_MTK_TINYSYS_SSPM_V3=1 -DCONFIG_DEVICE_MODULES_MTK_IOMMU_MODULE=1 -DCONFIG_MTK_GZ_KREE=1
ccflags-y += -I$cam/gpu/gpu_mali/mali_avalon/mali-r44p1/drivers/gpu/arm/midgard/include -I$PWD/drivers/clk/mediatek -I$m/mmdvfs -I$m/mmdebug -I$PWD/drivers/soc/mediatek
ccflags-y += -I$gud/MobiCoreDriver -I$gud/MobiCoreDriver/public/GP -I$m/trusted_mem/public -I$out/tui_common
mali_dmabuf_test_mt6878_r44-y := dma_buf_test_exporter/dma-buf-test-exporter.o
mtk-mmdvfs-debug-v3-y := mmdvfs/mtk-mmdvfs-debug-v3.o
mtk-mmdvfs-v3-start-y := mmdvfs/mtk-mmdvfs-v3-start.o
tui-common-y := tui_common/tui-common.o
mtk-vb2-y := mtk-videobuf/mtk_dma_contig.o
ccflags-y += -I$legacy/include -I$out/mtk-videobuf -I$out/imgsensor/src-v4l2 -I$out/imgsensor/inc -I$kernel/drivers/android -I$m/sensor/2.0/core
ccflags-y += -DCONFIG_TRUSTONIC_TRUSTED_UI_MODULE=1 -DCONFIG_MTK_IOMMU_MISC_DBG_MODULE=1
ccflags-y += -I$out/imgsensor/src-v4l2/async-setting -I$out/imgsensor/src-v4l2/async-setting/task-queue -I$out/imgsensor/src-v4l2/frame-sync
obj-m := ${mods[*]/%/.o}
snd-soc-aw882xx-y := sound/soc/codecs/aw882xx/aw882xx.o sound/soc/codecs/aw882xx/aw882xx_monitor.o sound/soc/codecs/aw882xx/aw882xx_init.o sound/soc/codecs/aw882xx/aw882xx_dsp.o sound/soc/codecs/aw882xx/aw882xx_device.o sound/soc/codecs/aw882xx/aw882xx_calib.o sound/soc/codecs/aw882xx/aw882xx_bin_parse.o sound/soc/codecs/aw882xx/aw882xx_spin.o
snd-soc-fs19xx-y := sound/soc/codecs/fs19xx/fs18yn.o sound/soc/codecs/fs19xx/fs1958.o sound/soc/codecs/fs19xx/fsm_core.o sound/soc/codecs/fs19xx/fsm_i2c.o
snd-soc-mt6878-afe-y := sound/soc/mediatek/mt6878/mt6878-afe-pcm.o sound/soc/mediatek/mt6878/mt6878-afe-clk.o sound/soc/mediatek/mt6878/mt6878-afe-gpio.o sound/soc/mediatek/mt6878/mt6878-dai-adda.o sound/soc/mediatek/mt6878/mt6878-afe-control.o sound/soc/mediatek/mt6878/mt6878-dai-i2s.o sound/soc/mediatek/mt6878/mt6878-dai-hw-gain.o sound/soc/mediatek/mt6878/mt6878-dai-src.o sound/soc/mediatek/mt6878/mt6878-dai-pcm.o sound/soc/mediatek/mt6878/mt6878-dai-hostless.o sound/soc/mediatek/mt6878/mt6878-misc-control.o sound/soc/mediatek/mt6878/mt6878-afe-cm.o
et7480-y := sound/soc/codecs/et7480/et7480.o
snd-soc-sipa-y := sound/soc/codecs/sia81xx/sipa.o sound/soc/codecs/sia81xx/sipa_regmap.o sound/soc/codecs/sia81xx/sipa_aux_dev_if.o sound/soc/codecs/sia81xx/sipa_91xx.o sound/soc/codecs/sia81xx/sipa_parameter.o
snd-soc-sipa-tuning-y := sound/soc/codecs/sia81xx/sipa_tuning_misc.o sound/soc/codecs/sia81xx/sipa_tuning_if.o
mt6878-mt6369-y := sound/soc/mediatek/mt6878/mt6878-mt6369.o
tms_device_modules-y := tmsdrv/tms_common.o tmsdrv/tms_driver_init.o tmsdrv/nfc/nfc_common.o tmsdrv/nfc/nfc_driver.o tmsdrv/ese/ese_common.o tmsdrv/ese/ese_driver.o
mtk_mbraink-y := mbraink/mbraink_power.o mbraink/mbraink_video.o mbraink/mbraink_process.o mbraink/mbraink.o mbraink/mbraink_memory.o mbraink/mbraink_gpu.o mbraink/mbraink_audio.o mbraink/mbraink_cpufreq.o mbraink/mbraink_battery.o mbraink/mbraink_pmu.o
mtk_ccuv-y := ccusys/mtk_ccu_isp71.o ccusys/mtk_ccu_common.o ccusys/mtk_ccu_ipi.o
ccd_rpmsg-y := camsys/rpmsg/mtk_ccd_rpmsg.o camsys/rpmsg/mtk_ccd_rpmsg_ipi.o
mtk_ccd_remoteproc-y := camsys/remoteproc/mtk_ccd.o camsys/remoteproc/mtk_ccd_mem.o
mtk_aie-y := mtk-aie/mem/aie_videobuf2-dma-contig.o mtk-aie/mem/aie_videobuf2-memops.o mtk-aie/mem/aie_videobuf2-vmalloc.o mtk-aie/mtk_aie_53.o mtk-aie/mtk_aie-trace.o mtk-aie/mtk_aie_drv_isp7s.o mtk-aie/mtk_aie_drv_isp7sp.o
mtk_aie_debug_7sp_2-y := mtk-aie/mtk_aie_debug_7sp_2.o
camera_dpe_isp7sp-y := mtk-dpe/isp_7sp/engine_request.o mtk-dpe/isp_7sp/camera_dpe.o mtk-dpe/isp_7sp/videobuf2-dma-contig.o
imgsensor-glue-y := imgsensor/src-v4l2/imgsensor-glue/imgsensor-glue.o
camera_eeprom_v4l2-y := cam_cal/src_v4l2/common/v2/eeprom_driver.o cam_cal/src_v4l2/common/v2/eeprom_i2c_common_driver.o cam_cal/src_v4l2/common/v2/eeprom_utils.o cam_cal/src_v4l2/custom/eeprom_i2c_custom_driver.o cam_cal/src_v4l2/custom/cam_cal_list.o cam_cal/src_v4l2/custom/xiaomi_cam_cal_config.o cam_cal/src_v4l2/custom/cam_cal_config.o
mtk-vcodec-dec-v1-y := mtk-vcodec/v1/mtk_vcodec_dec_pm_plat.o mtk-vcodec/v1/vcodec_dvfs.o mtk-vcodec/vdec/vdec_common_if.o mtk-vcodec/vdec/vdec_vcu_if.o mtk-vcodec/vdec/vdec_vcp_if.o mtk-vcodec/mtk_vcodec_dec_drv.o mtk-vcodec/vdec_drv_if.o mtk-vcodec/mtk_vcodec_dec.o mtk-vcodec/mtk_vcodec_dec_pm.o mtk-vcodec/mtk_vcodec_dec_slc.o
mtk-vcodec-enc-v1-y := mtk-vcodec/v1/mtk_vcodec_enc_pm_plat.o mtk-vcodec/v1/vcodec_dvfs.o mtk-vcodec/venc/venc_common_if.o mtk-vcodec/venc/venc_vcu_if.o mtk-vcodec/venc/venc_vcp_if.o mtk-vcodec/mtk_vcodec_enc_drv.o mtk-vcodec/venc_drv_if.o mtk-vcodec/mtk_vcodec_enc.o mtk-vcodec/mtk_vcodec_enc_pm.o
flashlights-led191-y := flashlight/flashlights-led191.o
dw9781c-y := dw9781c/dw9781c.o
mtk-vmm-isp71-regulator-y := regulator/mtk-vmm-isp71-regulator.o
t-base-tui-y := TlcTui/main.o TlcTui/tlcTui.o TlcTui/trustedui.o TlcTui/tui-hal_mt.o
EOF
for obj in main tlcTui trustedui tui-hal_mt; do
    echo "CFLAGS_TlcTui/$obj.o += -DNDEBUG -DTUI_ENABLE_DISPLAY -DTUI_ENABLE_TOUCH" >> "$out/Kbuild"
done
names=()
for path in "${layout[@]}"; do
    n=$(basename "$path" .c)
    [[ $n =~ ^[[:alnum:]_]+$ ]]
    names+=("E($n)")
    echo "camera_eeprom_v4l2-y += cam_cal/src_v4l2/custom/layout/$n.o" >> "$out/Kbuild"
done
(IFS=,; echo "ccflags-y += -D'CAM_CAL_CONFIG_LIST=${names[*]}'") >> "$out/Kbuild"
cfg=arch/arm64/configs/mgk_64_k612_defconfig
for key in MTK_TINYSYS_VCP_SUPPORT MTK_TINYSYS_SCP_SUPPORT MTK_TINYSYS_SSPM_SUPPORT MTK_CCU_RPROC MTK_CCU MTK_V4L2_IMGSENSOR MTK_V4L2_CAM_CAL MTK_V4L2_LENS MTK_V4L2_FLASHLIGHT MTK_FLASHLIGHT MTK_SLBC MTK_SENSOR_SUPPORT MTK_SENSORHUB MTK_VOW_SUPPORT MTK_AUDIO_IPI SND_SOC_MTK_AUDIO_DSP MTK_AUDIODSP_SUPPORT SND_SOC_MTK_OFFLOAD SND_SOC_MT6369_ACCDET MTK_ULTRASND_PROXIMITY DEVICE_MODULES_VIDEO_MEDIATEK_VCODEC VIDEO_MEDIATEK_VCU RPMSG_MTK_CCD MTK_CCD_REMOTEPROC MTK_CAMERA_DPE_ISP7SP MTK_CAMERA_FD_ISP7S_ISP7SP MTK_CMDQ_MBOX_EXT MTK_TRUSTED_MEMORY_SUBSYSTEM MTK_SWPM_MODULE MTK_LOW_POWER_MODULE MTK_MMDVFS MTK_MMDVFS_VCP MTK_AEE_FEATURE; do
    grep -qx "CONFIG_$key=m" "$cfg"
    echo "ccflags-y += -DCONFIG_${key}_MODULE=1" >> "$out/Kbuild"
done
providers=("$MALACHITE_EXPORTS"/{gpu,early,cmdq,ged,supply,dvfsrc,power,panel,drm,thermal,modem,peripherals,ffa,mobicore,iommu,mmqos,charging,vendor,media,isp,xm-auth,cpufreq,blocktag}.symvers)
make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$out" KBUILD_EXTRA_SYMBOLS="${providers[*]}" modules || {
    # Report imports absent from ACK, earlier modules and this batch.
    (
        cd "$out"
        llvm-nm -u ${mods[@]/%/.o} | awk '$1=="U" {print $2}' | sort -u > imports
        { awk '{print $2}' "$kernel/Module.symvers" "${providers[@]}"
          llvm-nm ${mods[@]/%/.o} | awk 'NF == 3 {print $3}'
        } | sort -u > definitions
        comm -23 imports definitions | sed 's/^/Unresolved import: /'
    )
    exit 1
}
for mod in "${mods[@]}"; do
    ko="$out/$mod.ko"
    llvm-readelf -h "$ko" | grep AArch64
    test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
    echo "$mod.ko depends on $(modinfo -F depends "$ko")"
done
python3 tools/malachite/drm/audit.py collect "$out"
