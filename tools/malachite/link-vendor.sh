#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Strict ARM64 build only. Never load these drivers or change device policy.
set -euo pipefail
kernel=$(realpath "$1")
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
m=$PWD/drivers/misc/mediatek
th=$PWD/drivers/thermal/mediatek
perf=$m/performance
cp "$m"/power_throttling/mtk_{cpu,gpu,md}_power_throttling.c "$out/"
cp "$th"/{thermal_trace,md_cooling,md_cooling_debugfs}.c "$out/"
cp "$m"/cm_mgr/{mtk_cm_ipi,mtk_cm_mgr_common,mtk_cm_mgr_mt6878}.c "$out/"
cp "$m"/ssc/ssc_module.c "$m"/atf/{tfa_debug,atf_log}.c "$out/"
cp "$perf"/perf_ioctl/{ioctl_touch_boost,ioctl_powerhal,perf_ioctl}.c "$out/"
cp "$perf"/{load_track/load_track,uload_ind/uload_ind}.c "$out/"
cp -r "$m/mddp" "$out/"
gz=$m/geniezone
cp "$gz"/gz-trusty/{trusty,smcnr-table,trusty-ipc,trusty-irq,gz-log,trusty-virtio,trusty-mem}.c "$out/"
cp "$gz"/tz_system.c "$gz"/mtee-kree/{kree_mem,tz_mmap}.c "$out/"
cp "$m"/ssc/debug/v2/ssc_dbg_v2.c "$m"/pmic_protect/mtk-pmic-oc-debug.c "$out/"
cp "$m"/sensor/2.0/core/hf_manager.c "$out/"
cp "$m"/usb/c2k_usb/{f_rawbulk,rawbulk,rawbulk_transfer,f_via_atc,f_via_ets,f_via_modem}.c "$out/"
# These two targets use different local headers with the same basename.
mkdir -p "$out"/{af,flash}
cp "$m"/lens/vcm/v4l2/media/mtk-composite.{c,h} "$out/af/"
cp "$m"/flashlight/mtk-composite.{c,h} "$out/flash/"
for lens in main_vcm main2_vcm main3_vcm main4_vcm sub_vcm; do
    cp "$m/lens/vcm/v4l2/$lens/$lens.c" "$out/"
done
cp "$m"/usb/usb_rndis/{u_ether,f_rndis,rndis}.c "$out/"
cp "$m"/{mmstat/trace_mmstat,vmm/mtk-vmm-notifier,performance/perf_ioctl/perf_ioctl_magt}.c "$out/"
cp sound/soc/mediatek/common/mtk-btcvsd.c "$out/"
cp "$m"/cache-auditor/cpuqos_v3/{cpuqos_sys_common,cpuqos_v3_proto}.c "$out/"
cp -r "$m/sched" "$out/"
cp "$m"/cg_ppt/mtk_cg_peak_power_throttling_{core,def,table}.c "$out/"
cp "$m"/vow/ver02/{vow,vow_scp}.c "$out/"
cp sound/soc/mediatek/ultrasound/ultra_common/mtk-scp-ultra.c "$out/"
cp drivers/media/platform/mtk-jpeg/mtk_jpeg_{core,dec_hw,dec_parse,enc_hw}.c "$out/"
cp -r "$m"/{cci_lite,cpufreq_lite,task_turbo} "$out/"
cp "$perf"/{touch_boost/touch_boost,powerhal_cpu_ctrl/powerhal_cpu_ctrl}.c "$out/"
cp "$m/sched/common.c" "$out/sched/scheduler_common.c"
cp -r "$m"/{swpm,lpm,perf_common} "$out/"
# Expand DDK source globs in the disposable tree, relative to Kbuild.
objects() (
    cd "$out"
    shopt -s nullglob
    local pattern f
    for pattern in "$@"; do
        for f in $pattern; do printf '%s.o ' "${f%.c}"; done
    done
)
snd=$PWD/sound/soc/mediatek
mkdir "$out/clients"
cp -r "drivers/misc/mediatek/adsp" "$out/clients/adsp"
cp -r "drivers/misc/mediatek/mcupm/v2" "$out/clients/v2"
cp -r "drivers/misc/mediatek/vcp/rv" "$out/clients/rv"
cp -r "drivers/misc/mediatek/sensor/2.0/sensorhub" "$out/clients/sensorhub"
cp -r "drivers/misc/mediatek/audio_ipi" "$out/clients/audio_ipi"
cp -r "sound/soc/mediatek/audio_scp" "$out/clients/audio_scp"
cp -r "sound/soc/mediatek/audio_dsp" "$out/clients/audio_dsp"
cp -r "sound/soc/mediatek/common" "$out/clients/common"
cp -r "sound/soc/mediatek/vow" "$out/clients/vow"
cp -r "sound/soc/mediatek/ultrasound/ultra_scp" "$out/clients/ultra_scp"
cp -r "sound/soc/codecs" "$out/clients/codecs"
# Build the Malachite variants in the disposable tree. Keep the 6.12 GPU ABI.
legacy="$out/legacy"
rev=034b70b1cbe1bb56f134bcb9d462daaec89aec7b
git init -q "$legacy"
git -C "$legacy" remote add origin https://github.com/mt6878-devs/android_kernel_device_modules.git
git -C "$legacy" fetch -q --depth=1 --filter=blob:none origin "$rev"
git -C "$legacy" checkout -q "$rev" -- drivers/regulator/et5904.c include/linux/hardware_info.h \
    drivers/misc/mediatek/{aw_haptic,si_haptic,simtray,nfc/nxp-i2c,nfc/p73-spi,pbm}
# Keep the shared types and exported callbacks consistent with both V1 drivers.
git -C "$legacy" checkout -q "$rev" -- drivers/media/platform/{mtk-vcodec,mtk-videobuf}
cp -r "$legacy"/drivers/media/platform/{mtk-vcodec,mtk-videobuf} "$out/clients/"
lm="$legacy/drivers/misc/mediatek"
# Match the speaker IDs and I2S routes used by the MT6878 machine driver.
git -C "$legacy" checkout -q "$rev" -- sound/soc/mediatek/common/mtk-sp-spk-amp.{h,c}
cp "$legacy"/sound/soc/mediatek/common/mtk-sp-spk-amp.{c,h} "$out/clients/common/"
sed -i '/^static int mtk_spk_i2c_probe(/ {N;s/client,.*id)/client)/;};s/i2c_probe(client, id)/i2c_probe(client, i2c_client_get_device_id(client))/' "$out/clients/common/mtk-sp-spk-amp.c"
cp "$legacy/drivers/regulator/et5904.c" "$out/"
cp "$lm/simtray/simtray.c" "$out/"
cp -r "$lm"/{aw_haptic,si_haptic,nfc,pbm} "$out/"
cp "$m"/flashlight/{flashlight-core,flashlight-device,v4l2/lm3644}.c "$out/"
python3 - "$out" "$m" <<'PY'
from pathlib import Path
import re
import sys
base, m = map(Path, sys.argv[1:])
def change(name, pattern, replacement):
    path = base / name
    data, n = re.subn(pattern, lambda _: replacement, path.read_text())
    if n != 1:
        raise ValueError((name, pattern, n))
    path.write_text(data)
for name, fn in [('et5904.c', 'et5904_regulator_probe'),
                 ('aw_haptic/aw_haptic.c', 'awinic_i2c_probe'),
                 ('si_haptic/haptic.c', 'sih_i2c_probe')]:
    change(name, fn + r'\(struct i2c_client \*\w+,\s*const struct i2c_device_id \*id\)',
           fn + '(struct i2c_client *' + ('client' if name == 'et5904.c' else 'i2c') + ')')
for name in ('et5904.c', 'nfc/nxp-i2c/common.c'):
    change(name, r'class_create\(THIS_MODULE, ', 'class_create(')
for name, fn in [('simtray.c', 'simtray_remove'), ('pbm/mtk_peak_power_budget.c', 'peak_power_budget_remove')]:
    data = (base / name).read_text()
    body = re.search(r'static int ' + fn + r'\(struct platform_device \*pdev\)\s*\{[^{}]*?return 0;\s*\}', data)[0]
    change(name, re.escape(body), body.replace('static int', 'static void').replace('\treturn 0;\n', ''))
# Keep the public two-argument NFC helper intact.
file = 'nfc/nxp-i2c/i2c_drv.c'
decl = 'static struct i2c_driver nfc_i2c_dev_driver'
change(file, decl, 'static int malachite_nfc_probe(struct i2c_client *client)\n{\n\treturn nfc_i2c_dev_probe(client, i2c_client_get_device_id(client));\n}\n\n' + decl)
change(file, r'\.probe = nfc_i2c_dev_probe,', '.probe = malachite_nfc_probe,')
change("clients/sensorhub/timesync.c", r'\tstruct rtc_time android_time;\n', '')
# Preserve full-width DMA masks and the unsigned 32-bit segment limit.
vcp = base / 'clients/rv/vcp_helper.c'
data = vcp.read_text()
if data.count('DMA_BIT_MASK(64)') != 4:
    raise ValueError('review VCP DMA setup')
vcp.write_text(data.replace('(unsigned int)DMA_BIT_MASK(64)', 'U32_MAX').replace('DMA_BIT_MASK(64)', 'U64_MAX'))
for file in ('et5904.c', 'aw_haptic/aw_haptic.c', 'si_haptic/haptic.c'):
    p = base / file
    p.write_text(p.read_text().replace('GPIOF_DIR_IN', 'GPIOF_IN'))
change('si_haptic/haptic.c', r'strlcpy\(', 'strscpy(')
change('si_haptic/haptic.c', r'strtobool\(', 'kstrtobool(')
# MAP_SHARED already contributes VM_SHARED and VM_MAYSHARE below.
change('si_haptic/haptic_misc.c', r' \|\n\t\tcalc_vm_flag_bits\(filp, MAP_SHARED\)', '')
change('nfc/nxp-i2c/i2c_drv.c', r'\t\.llseek = no_llseek,\n', '')
change('nfc/p73-spi/p73.c', r'spi->chip_select, spi->master->bus_num', 'spi_get_chipselect(spi, 0), spi->controller->bus_num')
change('pbm/mtk_peak_power_budget_trace.h', r'#define TRACE_INCLUDE_PATH ../../drivers/misc/mediatek/pbm', '#define TRACE_INCLUDE_PATH .')
for src, header in [('pbm/mtk_peak_power_budget.c', 'platform_device.h'),
                    ('aw_haptic/aw_haptic.c', 'pinctrl/consumer.h'),
                    ('aw_haptic/aw8697.c', 'vmalloc.h'),
                    ('nfc/p73-spi/p73.c', 'pinctrl/consumer.h')]:
    path = base / src
    data = path.read_text()
    pos = data.index('#include')
    path.write_text(data[:pos] + '#include <linux/' + header + '>\n' + data[pos:])
def kicker(root):
    data = (root / 'pbm/mtk_peak_power_budget.h').read_text()
    return re.sub(r'\s+', '', re.search(r'enum ppb_kicker\s*\{[^}]+\}', data)[0])
if kicker(base) != kicker(m):
    raise ValueError('incompatible PPB clients')
PY
mods=(et5904 haptic si_haptic simtray nxp_i2c p73 mtk_peak_power_budget flashlight lm3644 adsp mcupm vcp sensorhub audio_ipi mtk-scp-audiocommon snd-soc-audiodsp-common mtk-soc-offload-common snd-soc-mtk-common mtk-sp-spk-amp mtk-scp-vow snd-soc-mtk-scp-ultra mt6369-accdet snd-soc-mt6369 mtk-vcodec-common mtk-swpm mtk-swpm-dbg-common-v1 mtk-lpm mtk-lpm-dbg-common-v2 mtk-lpm-plat-v1 mtk_perf_common cpudvfs ccidvfs powerhal_cpu_ctrl scheduler mtk_core_ctl touch_boost task_turbo mtk_jpeg mtk-vow mtk-scp-ultra mtk_cg_peak_power_throttling cpuqos_v3 cpufreq_sugov_ext mtk_u_ether mtk_usb_f_rndis trace_mmstat mtk-vmm-notifier mtk_perf_ioctl_magt mtk-btcvsd hf_manager camera_af_media mtk-composite main_vcm main2_vcm main3_vcm main4_vcm sub_vcm
      c2k_usb c2k_usb_f_via_atc c2k_usb_f_via_ets c2k_usb_f_via_modem gz_trusty_mod gz_ipc_mod gz_irq_mod gz_log_mod gz_virtio_mod gz_tz_system mtk-pmic-oc-debug mtk-ssc-dbg-v2 mtk_cpu_power_throttling mtk_gpu_power_throttling mtk_md_power_throttling thermal_trace md_cooling_all mtk_cm_ipi mtk_cm_mgr mtk_cm_mgr_mt6878 mtk-ssc mddp mtk_ioctl_touch_boost mtk_ioctl_powerhal mtk_perf_ioctl load_track uload_ind atf_logger)
cat > "$out/Kbuild" <<EOF
LINUXINCLUDE := -I$PWD/include -I$PWD/include/uapi \$(LINUXINCLUDE)
ccflags-y += -I$th -I$kernel/drivers/thermal -I$m/include -I$m/include/mt-plat -I$m/power_throttling -I$m/sched/core_ctl
ccflags-y += -I$PWD/drivers/gpu/mediatek/gpufreq/v2/include -I$PWD/drivers/gpu/drm/mediatek/mediatek_v2
ccflags-y += -I$m/cm_mgr -I$m/tinysys_scmi -I$m/ssc/inc -I$m/ssc -I$m/atf -I$m/sspm -I$m/sspm/v3
ccflags-y += -I$PWD/drivers/memory/mediatek -I$PWD/drivers/soc/mediatek -I$PWD/include/soc/mediatek
ccflags-y += -I$perf -I$perf/include -I$perf/perf_ioctl -I$perf/fpsgo_v8/base/include -I$perf/uload_ind -I$perf/load_track
ccflags-y += -I$m/mddp -I$m/mddp/include -I$m/mddp/ctrl -I$m/mddp/filter -I$m/mddp/usage
ccflags-y += -DCONFIG_MTK_GPUFREQ_V2=1 -DCONFIG_DEVICE_MODULES_MTK_THERMAL=1 -DCONFIG_MTK_TINYSYS_SSPM_V3=1
obj-m := ${mods[*]/%/.o}
ccflags-y += -I$gz/public -I$gz/gz-trusty -I$gz/include -I$gz -I$gz/mtee-kree -I$m/ssc/debug/v2 -I$m/pmic_protect/include
ccflags-y += -DCONFIG_MTK_GZ_KREE=1 -DCONFIG_HAVE_MTK_ENABLE_GENIEZONE=1 -DCONFIG_HAVE_MTK_GZ_LOG=1
ccflags-y += -I$m/sensor/2.0/core -I$m/usb/c2k_usb -I$kernel/drivers/usb/gadget -I$m/lens
ccflags-y += -I$m/usb/usb_rndis -I$kernel/drivers/usb/gadget/udc -I$m/rps -I$m/mmstat -I$PWD/sound/soc/mediatek/common
ccflags-y += -I$m/cache-auditor/cpuqos_v3 -I$m/cache-auditor -I$m/sched -I$m/sched/sugov -I$kernel/kernel -I$PWD/drivers/cpufreq -I$m/include/upower
ccflags-y += -I$m -DCONFIG_MAX_NR_CPUS=8
CFLAGS_mtk_jpeg_core.o += -DCONFIG_DEVICE_MODULES_MTK_SMI_MODULE=1
ccflags-y += -I$m/cg_ppt -I$m/vow/ver02 -I$m/vow -I$m/scp/include -I$m/scp/rv -I$PWD/sound/soc/mediatek/ultrasound/ultra_common
ccflags-y += -I$PWD/drivers/media/platform/mtk-jpeg -I$PWD/drivers/dma-buf/heaps -I$PWD/drivers/iommu/arm/arm-smmu-v3 -I$m/mtk-interconnect
mtk-vow-y := vow.o vow_scp.o
mtk_cg_peak_power_throttling-y := mtk_cg_peak_power_throttling_core.o mtk_cg_peak_power_throttling_def.o mtk_cg_peak_power_throttling_table.o
mtk_jpeg-y := mtk_jpeg_core.o mtk_jpeg_dec_hw.o mtk_jpeg_dec_parse.o mtk_jpeg_enc_hw.o
ccflags-y += -I$m/sched/eas -I$m/cci_lite -I$m/cpufreq_lite -I$PWD/include/linux/soc/mediatek -I$m/task_turbo -I$kernel
ccflags-y += -I$perf/touch_boost -I$perf/powerhal_cpu_ctrl
ccflags-y += -I$m/swpm/modules/debug/v1 -I$m/swpm/inc -I$m/swpm/mtk_swpm_fs -I$m/swpm/modules/include -I$m/qos -I$m/pmsr/v3
ccflags-y += -I$m/lpm -I$m/lpm/inc -I$m/lpm/platform -I$m/lpm/inc/lpm_trace_event -I$m/lpm/lpm_trace_event -I$m/lpm/mtk_lpm_fs
ccflags-y += -I$m/lpm/modules -I$m/lpm/modules/include -I$m/lpm/modules/debug -I$m/lpm/modules/debug/v2 -I$m/lpm/modules/debug/v2/cpc -I$m/lpm/modules/debug/sys_res
ccflags-y += -I$m/lpm/modules/platform/v1 -I$m/lpm/modules/platform/v1/suspend -I$m/pbm -I$m/mbraink -I$m/mcupm/include -I$PWD/drivers/gpu/mediatek/gpueb
ccflags-y += -I$m/perf_common -I$m/perf_common/include -I$kernel/include/ufs -I$PWD/drivers/ufs -I$m/cpufreq_v2/inc -I$PWD/drivers/gpu/mediatek/mt-plat
mtk-swpm-y := swpm/mtk_swpm_fs/mtk_swpm_common_sysfs.o swpm/mtk_swpm_fs/mtk_swpm_sysfs_procfs.o swpm/swpm_module.o swpm/swpm_module_psp.o
mtk-swpm-dbg-common-v1-y := swpm/modules/debug/v1/swpm_dbg_fs_common.o
mtk-lpm-y := lpm/lpm_call.o lpm/lpm_module.o lpm/lpm_registry.o $(objects 'lpm/lpm_trace_event/*.c' 'lpm/platform/*.c' 'lpm/mtk_lpm_fs/*.c')
mtk-lpm-dbg-common-v2-y := $(objects 'lpm/modules/debug/v2/*.c' 'lpm/modules/debug/v2/cpc/*.c' 'lpm/modules/debug/sys_res/*.c')
mtk-lpm-plat-v1-y := $(objects 'lpm/modules/platform/v1/*.c' 'lpm/modules/platform/v1/suspend/*.c')
mtk_perf_common-y := $(objects 'perf_common/*.c')
ccflags-y += -I$m/adsp/include -I$m/adsp -I$m/mcupm/v2 -I$m/mcupm/v2/include -I$m/vcp/include -I$m/vcp/rv
ccflags-y += -I$m/sensor/2.0/sensorhub -I$m/audio_ipi/include -I$m/audio_ipi/common -I$m/audio_ipi/v4 -I$m/audio_scp -I$m/aee
ccflags-y += -I$PWD/drivers/clk/mediatek -I$out/clients/mtk-vcodec -I$out/clients/mtk-videobuf -I$PWD/sound/soc/codecs
ccflags-y += -I$snd/audio_dsp -I$snd/audio_scp -I$snd/vow -I$snd/ultrasound -I$snd/ultrasound/ultra_scp
ccflags-y += -I$m/ccci_util -I$m/eccci -I$m/slbc -I$m/irq_monitor -I$m/emi -I$m/emi/inc
ccflags-y += -I$m/aee/aed -I$PWD/drivers/media/platform/mtk-vcu -DCONFIG_DEVICE_MODULES_MTK_SMI_MODULE=1 -DCONFIG_MTK_TINYSYS_SAP_SUPPORT=1
adsp-y := clients/adsp/adsp_core.o clients/adsp/adsp_fs.o clients/adsp/adsp_semaphore.o clients/adsp/adsp_logger.o clients/adsp/adsp_feature_table.o clients/adsp/adsp_timesync.o clients/adsp/adsp_awake.o clients/adsp/adsp_reserved_mem.o clients/adsp/adsp_platform_wrap.o clients/adsp/adsp_mbox.o clients/adsp/adsp_platform_driver.o clients/adsp/adsp_excep.o clients/adsp/adsp_qos.o clients/adsp/adsp_bus_monitor.o clients/adsp/adsp_ipic.o clients/adsp/adsp_dbg_dump.o clients/adsp/adsp_dbg.o
mcupm-y := clients/v2/mcupm_driver.o clients/v2/mcupm_logger.o clients/v2/mcupm_plt.o clients/v2/mcupm_timesync.o
vcp-y := clients/rv/vcp_helper.o clients/rv/vcp_excep.o clients/rv/vcp_irq.o clients/rv/vcp_logger.o clients/rv/vcp_l1c.o clients/rv/vcp_vcpctl.o clients/rv/vcp_feature_table.o clients/rv/vcp_awake.o clients/rv/vcp_hwvoter_dbg.o
sensorhub-y := clients/sensorhub/tiny_crc8.o clients/sensorhub/tiny_crc32.o clients/sensorhub/ready.o clients/sensorhub/ipi_comm.o clients/sensorhub/sensor_comm.o clients/sensorhub/sensor_list.o clients/sensorhub/transceiver.o clients/sensorhub/share_memory.o clients/sensorhub/timesync.o clients/sensorhub/debug.o clients/sensorhub/custom_cmd.o clients/sensorhub/sensor_freq.o clients/sensorhub/sap_custom_cmd.o
audio_ipi-y := clients/audio_ipi/common/audio_ipi.o clients/audio_ipi/common/audio_task_manager.o clients/audio_ipi/common/audio_messenger_ipi.o clients/audio_ipi/common/audio_ipi_queue.o clients/audio_ipi/common/adsp_ipi_queue.o clients/audio_ipi/common/audio_ipi_dma.o clients/audio_ipi/common/audio_ringbuf.o clients/audio_ipi/common/audio_ipi_platform_common.o clients/audio_ipi/v4/audio_ipi_platform.o
mtk-scp-audiocommon-y := clients/audio_scp/audio_mbox.o clients/audio_scp/scp_audio_ipi.o clients/audio_scp/scp_audio_fs.o
snd-soc-audiodsp-common-y := clients/audio_dsp/audio_buf.o clients/audio_dsp/mtk-dsp-dai.o clients/audio_dsp/mtk-dsp-pcm.o clients/audio_dsp/mtk-dsp-common.o clients/audio_dsp/mtk-dsp-platform-driver.o clients/audio_dsp/mtk-dsp-mem-control.o
mtk-soc-offload-common-y := clients/audio_dsp/mtk-soc-offload-common.o
snd-soc-mtk-common-y := clients/common/mtk-afe-platform-driver.o clients/common/mtk-afe-fe-dai.o clients/common/mtk-mmap-ion.o clients/common/mtk-usb-offload-ops.o clients/common/mtk-sram-manager.o clients/common/mtk-sp-pcm-ops.o clients/common/mtk-afe-debug.o clients/common/mtk-usip.o
mtk-sp-spk-amp-y := clients/common/mtk-sp-spk-amp.o
mtk-scp-vow-y := clients/vow/mtk-scp-vow.o
snd-soc-mtk-scp-ultra-y := clients/ultra_scp/mtk-scp-ultra-pcm.o clients/ultra_scp/mtk-scp-ultra-mem-control.o clients/ultra_scp/mtk-scp-ultra-platform-driver.o clients/ultra_scp/mtk-scp-ultra-common.o clients/ultra_scp/ultra_ipi.o
mt6369-accdet-y := clients/codecs/mt6369-accdet.o
snd-soc-mt6369-y := clients/codecs/mt6369.o
CFLAGS_clients/mtk-vcodec/mtk_vcodec_util.o += -include linux/vmalloc.h
mtk-vcodec-common-y := clients/mtk-vcodec/mtk_vcodec_util.o clients/mtk-vcodec/mtk_vcodec_intr.o clients/mtk-vcodec/mtk_vcodec_fence.o
ccflags-y += -I$legacy/include -I$out/aw_haptic -I$out/si_haptic -I$m/flashlight -I$m/flashlight/v4l2
LINUXINCLUDE := -I$out/pbm \$(LINUXINCLUDE)
haptic-y := aw_haptic/aw_haptic.o aw_haptic/ringbuffer.o aw_haptic/aw8697.o aw_haptic/aw86927.o
si_haptic-y := si_haptic/haptic.o si_haptic/sih688x_func_config.o si_haptic/haptic_mid.o si_haptic/sih688x.o si_haptic/sih688x_reg.o si_haptic/haptic_misc.o si_haptic/haptic_regmap.o si_haptic/ringbuffer.o
nxp_i2c-y := nfc/nxp-i2c/common.o nfc/nxp-i2c/common_ese.o nfc/nxp-i2c/i2c_drv.o
p73-y := nfc/p73-spi/p73.o
mtk_peak_power_budget-y := pbm/mtk_peak_power_budget.o
flashlight-y := flashlight-core.o flashlight-device.o
cpudvfs-y := cpufreq_lite/cpufreq-dbg-lite.o cpufreq_lite/mtk_freq_qos.o cpufreq_lite/pf_ctrl.o
ccidvfs-y := $(cd "$out" && printf '%s ' cci_lite/*.c | sed 's/\.c /.o /g')
scheduler-y := sched/eas/sched_main.o sched/eas/sched_sys_common.o sched/eas/eas_plus.o sched/eas/rt.o
scheduler-y += sched/eas/shortcut/compress.o sched/eas/shortcut/gather.o sched/eas/balance.o sched/eas/topology.o
scheduler-y += sched/eas/eas_adpf.o sched/util/tsk_util.o sched/scheduler_common.o sched/fair.o
scheduler-y += sched/eas/core_pause.o sched/eas/rotate.o sched/eas/vip.o sched/eas/flt_init.o sched/eas/flt_api.o
scheduler-y += sched/eas/flt_utility_v2.o sched/eas/flt_utility_v3.o sched/eas/flt_utility_v4.o sched/eas/flt_cal_build_utility.o sched/eas/group.o
mtk_core_ctl-y := sched/core_ctl/core_ctl.o sched/core_ctl/sched_avg.o
task_turbo-y := task_turbo/task_turbo.o
cpuqos_v3-y := cpuqos_sys_common.o cpuqos_v3_proto.o
cpufreq_sugov_ext-y := sched/mtk_energy_model/v3/static_power.o sched/sugov/cpufreq_sugov_main.o sched/sugov/nonlinear_opp_cap.o sched/sugov/dsu_interface.o sched/sugov/sched_version_ctrl.o sched/util/cpu_util.o sched/common.o
mtk_u_ether-y := u_ether.o
mtk_usb_f_rndis-y := f_rndis.o rndis.o
mtk_perf_ioctl_magt-y := perf_ioctl_magt.o
camera_af_media-y := af/mtk-composite.o
mtk-composite-y := flash/mtk-composite.o
c2k_usb-y := f_rawbulk.o rawbulk.o rawbulk_transfer.o
c2k_usb_f_via_atc-y := f_via_atc.o
c2k_usb_f_via_ets-y := f_via_ets.o
c2k_usb_f_via_modem-y := f_via_modem.o
gz_trusty_mod-y := trusty.o smcnr-table.o
gz_ipc_mod-y := trusty-ipc.o
gz_irq_mod-y := trusty-irq.o
gz_log_mod-y := gz-log.o
gz_virtio_mod-y := trusty-virtio.o trusty-mem.o
gz_tz_system-y := tz_system.o tz_mmap.o kree_mem.o
mtk-ssc-dbg-v2-y := ssc_dbg_v2.o
md_cooling_all-y := md_cooling.o md_cooling_debugfs.o
mtk_cm_mgr-y := mtk_cm_mgr_common.o
mtk-ssc-y := ssc_module.o
mtk_ioctl_touch_boost-y := ioctl_touch_boost.o
mtk_ioctl_powerhal-y := ioctl_powerhal.o
mtk_perf_ioctl-y := perf_ioctl.o
atf_logger-y := tfa_debug.o atf_log.o
mddp-y := mddp/ctrl/mddp_dev.o mddp/ctrl/mddp_if.o mddp/ctrl/mddp_ipc.o mddp/ctrl/mddp_sm.o mddp/ctrl/mddpwh_sm.o
mddp-y += mddp/filter/mddp_f_dev.o mddp/filter/mddp_filter.o mddp/usage/mddp_usage.o
EOF
config=arch/arm64/configs/mgk_64_k612_defconfig
grep -A4 '^config MAX_NR_CPUS$' "$m/sched/Kconfig" | grep -Eq '^[[:space:]]+default "8"$'
if grep -q '^CONFIG_MAX_NR_CPUS=' "$config"; then grep -qx CONFIG_MAX_NR_CPUS=8 "$config"; fi
for key in MTK_TINYSYS_SAP_SUPPORT MTK_FLASHLIGHT_PT MTK_FLASHLIGHT_PT_STRICT MTK_FLASHLIGHT_DLPT MTK_FLASHLIGHT_PPB MTK_FLASHLIGHT_THERMAL MTK_PERF_TRACKER MTK_CORE_PAUSE MTK_SCHED_BIG_TASK_ROTATE MTK_SCHED_VIP_TASK MTK_SCHED_UPDOWN_MIGRATE MTK_NEWIDLE_BALANCE MTK_THERMAL_AWARE_SCHEDULING MTK_LEAKAGE_AWARE_TEMP MTK_GEARLESS_SUPPORT MTK_OPP_CAP_INFO MTK_OPP_MIN NONLINEAR_FREQ_CTL MTK_EAS MTK_SCHED_FAST_LOAD_TRACKING; do
    grep -qx "CONFIG_$key=y" "$config"
    echo "ccflags-y += -DCONFIG_${key}=1" >> "$out/Kbuild"
done
for key in MTK_PEAK_POWER_BUDGET MTK_FLASHLIGHT MTK_VIDEO_LM3644 MTK_PBM MTK_ADSP_V1 MTK_ADSP_V2 MTK_ADSP_V3 MTK_TINYSYS_MCUPM_SUPPORT MTK_TINYSYS_VCP_SUPPORT MTK_TINYSYS_VCP_V2_SUPPORT MTK_SENSORHUB MTK_AUDIO_IPI SND_SOC_MTK_AUDIO_DSP MTK_AUDIODSP_SUPPORT SND_SOC_MTK_OFFLOAD SND_SOC_MT6369_ACCDET DEVICE_MODULES_VIDEO_MEDIATEK_VCODEC MTK_SLBC MT635X_EFUSE MTK_LOW_POWER_MODULE MTK_SWPM_MODULE MTK_SWPM_PERF_ARMV8_PMU MTK_PERF_COMMON MTK_QOS_FRAMEWORK MTK_BLOCK_IO_TRACER MTK_TASK_TURBO MTK_CORE_CTL MEDIATEK_CCI_DEBUG_LITE MEDIATEK_CPUFREQ_DEBUG_LITE MTK_SCHEDULER MTK_SCHED_GROUP_AWARE MTK_JPEG MTK_VOW_SUPPORT MTK_TINYSYS_SCP_SUPPORT MTK_CG_PEAK_POWER_THROTTLING MTK_ULTRASND_PROXIMITY MTK_CPUQOS_V3 MTK_CPUFREQ_SUGOV_EXT MTK_NET_RPS MTK_USB_CONFIGFS_RNDIS MMSTAT_TRACER MTK_VMM_NOTIFIER MTK_PERF_IOCTL_MAGT DEVICE_MODULES_SND_SOC_MTK_BTCVSD MTK_V4L2_FLASHLIGHT MTK_LENS MTK_SENSOR_SUPPORT MTK_ECCCI_C2K_USB MTK_ENABLE_GENIEZONE MTK_GZ_LOG MTK_GZ_VIRTIO MTK_GZ_VIRTIO_IPC MTK_GZ_IRQ MTK_GZ_TZ_SYSTEM \
    MTK_PMIC_PROTECT MTK_SSC_DBG_V2 MTK_LOW_BATTERY_POWER_THROTTLING MTK_BATTERY_OC_POWER_THROTTLING MTK_BATTERY_PERCENT_THROTTLING \
    MTK_CPU_POWER_THROTTLING MTK_GPU_POWER_THROTTLING MTK_MD_POWER_THROTTLING MTK_MD_THERMAL MTK_THERMAL_INTERFACE \
    MTK_THERMAL_TRACE MTK_CM_IPI MTK_CM_MGR MTK_CM_MGR_MT6878 MTK_DRAMC MTK_DVFSRC DEVICE_MODULES_DRM_MEDIATEK \
    MTK_SSC_MODULE MTK_AEE_FEATURE MTK_MDDP_SUPPORT MTK_ECCCI_DRIVER MTK_ATF_LOGGER MTK_LOAD_TRACKER \
    MTK_TINYSYS_SCMI MTK_TINYSYS_SSPM_SUPPORT MTK_FPSGO_V8 MTK_FPSGO_V3; do
    grep -qx "CONFIG_$key=m" arch/arm64/configs/mgk_64_k612_defconfig
    echo "ccflags-y += -DCONFIG_${key}_MODULE=1" >> "$out/Kbuild"
done
providers=("$MALACHITE_EXPORTS"/{gpu,early,cmdq,ged,supply,dvfsrc,power,panel,drm,xm-tcpc,thermal,modem,cpufreq,peripherals,blocktag,xm-auth,spi,vcp-status}.symvers)
make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$out" KBUILD_EXTRA_SYMBOLS="${providers[*]}" modules
for mod in "${mods[@]}"; do
    ko="$out/$mod.ko"
    llvm-readelf -h "$ko" | grep AArch64
    test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
    echo "$mod.ko depends on $(modinfo -F depends "$ko")"
done
for pair in camera_af_media:mtk_composite_v4l2_2 mtk-composite:mtk_composite_v4l2_1; do
    strings "$out/${pair%:*}.ko" | grep -Fx "mediatek,${pair#*:}"
done
for pair in p73:spi_mt65xx vcp:vcp_status mtk_perf_common:blocktag mtk_usb_f_rndis:mtk_u_ether mtk_u_ether:rps_perf c2k_usb:ccci_md_all c2k_usb_f_via_atc:c2k_usb c2k_usb_f_via_ets:c2k_usb c2k_usb_f_via_modem:c2k_usb \
    gz_ipc_mod:gz_trusty_mod gz_irq_mod:gz_trusty_mod gz_log_mod:gz_trusty_mod \
    gz_virtio_mod:gz_trusty_mod gz_tz_system:gz_ipc_mod mtk-ssc-dbg-v2:mtk_ssc; do
    modinfo -F depends "$out/${pair%:*}.ko" | tr ',' '\n' | tr '-' '_' | grep -Fx "${pair#*:}"
done
python3 tools/malachite/drm/audit.py collect "$out"
cp "$out/Module.symvers" "$MALACHITE_EXPORTS/vendor.symvers"
pda=drivers/misc/mediatek/cameraisp/pda/isp_7sp
fh=drivers/clk/mediatek/clk-fhctl-gpueb.c
git -C "$legacy" checkout -q "$rev" -- "$fh" "$pda"/{pda_mt6878.c,camera_pda.h}
bash tools/malachite/link-media.sh "$kernel" "$legacy/$pda" "$legacy/$fh"
bash tools/malachite/link-isp.sh "$kernel" "$legacy"
