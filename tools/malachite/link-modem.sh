#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Compile only. Never boot the modem or copy reference firmware into the build.
set -euo pipefail
kernel=$(realpath "$1")
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
m=$PWD/drivers/misc/mediatek
e=$m/eccci
cp -r "$m"/{ccci_util,eccci,ccmni,rps,scp,conn_scp} "$out/"
mods=(scp connscp ccci_fsm_scp rps_perf ccmni ccci_util_lib ccci_auxadc ccci_md_all ccci_ccif ccci_dpmaif)
cat > "$out/Kbuild" <<EOF
LINUXINCLUDE := -I$PWD/include -I$PWD/include/uapi \$(LINUXINCLUDE)
ccflags-y += -I$m/include -I$m/include/mt-plat -I$m/ccci_util -I$m/ccmni -I$m/rps -I$m/conn_md/include -I$m/c2k_ccci
ccflags-y += -I$e -I$e/inc -I$e/hif -I$e/hif/inc -I$e/port -I$e/fsm -I$e/udc -I$e/udc/udc_lib_inc
ccflags-y += -I$m/pbm -I$m/mdpm -I$m/slbc -I$m/sda -I$m/pmic -I$PWD/drivers/clk/mediatek
ccflags-y += -I$PWD/drivers/memory/mediatek -I$PWD/include/soc/mediatek -I$PWD/drivers/gpu/drm/mediatek/mediatek_v2
ccflags-y += -I$PWD/drivers/soc/mediatek/devapc -I$PWD/drivers/ufs -I$PWD/drivers/spmi
obj-m := ${mods[*]/%/.o}
CFLAGS_scp/rv/scp_excep.o += -I$m/aee/aed
ccflags-y += -I$m/scp/include -I$m/scp/rv -I$PWD/sound/soc/mediatek/common -I$PWD/drivers/pinctrl/mediatek
ccflags-y += -I$m/conn_scp -I$m/conn_scp/aolserv -I$m/conn_scp/conap_scp -I$m/connectivity/common -I$kernel
scp-y := scp/rv/scp_helper.o scp/rv/scp_excep.o scp/rv/scp_wrapper_ipi.o scp/rv/scp_irq.o scp/rv/scp_logger.o scp/rv/scp_l1c.o scp/rv/scp_scpctl.o scp/rv/scp_chre_manager.o scp/rv/scp_feature_table.o scp/rv/scp_awake.o scp/rv/scp_dvfs.o scp/rv/scp_hwvoter_dbg.o scp/rv/scp_low_pwr_dbg.o scp/rv/scp_mbrain_dbg.o scp/rv/scp_tmon_dbg.o scp/rv/sap.o
connscp-y := conn_scp/conn_scp.o conn_scp/aolserv/aol_buf_list.o conn_scp/aolserv/aol_flp.o conn_scp/aolserv/aol_geofence.o conn_scp/conap_scp/conap_platform_data.o conn_scp/conap_scp/conap_scp_core.o conn_scp/conap_scp/conap_scp_ipi.o conn_scp/conap_scp/msg_thread.o
ccci_fsm_scp-y := eccci/fsm/ccci_fsm_scp_c.o
rps_perf-y := rps/rps_perf.o
ccmni-y := ccmni/ccmni.o
ccci_util_lib-y := \$(patsubst \$(src)/%.c,%.o,\$(wildcard \$(src)/ccci_util/*.c))
ccci_auxadc-y := eccci/ccci_auxadc.o
ccci_md_all-y := eccci/ccci_bm.o eccci/ccci_core.o eccci/ccci_modem.o eccci/port/ccci_mbrain.o eccci/port/ccci_swtp.o eccci/port/port_cfg.o eccci/port/port_char.o eccci/port/port_ctlmsg.o eccci/port/port_ipc.o eccci/port/port_kernel_interface.o eccci/port/port_poller.o eccci/port/port_proxy.o eccci/port/port_rpc.o eccci/port/port_smem.o eccci/port/port_sysmsg.o eccci/port/port_udc.o eccci/udc/udc.o
ccci_md_all-y += eccci/fsm/ap_md_mem.o eccci/fsm/ap_md_reg_dump.o eccci/fsm/ap_md_reg_dump_gen93.o eccci/fsm/ap_md_reg_dump_gen95.o eccci/fsm/ap_md_reg_dump_gen97.o eccci/fsm/ccci_fsm.o eccci/fsm/ccci_fsm_ee.o eccci/fsm/ccci_fsm_ioctl.o eccci/fsm/ccci_fsm_monitor.o eccci/fsm/ccci_fsm_poller.o eccci/fsm/ccci_fsm_sys.o eccci/fsm/mdee_dumper_v1.o eccci/fsm/mdee_dumper_v2.o eccci/fsm/mdee_dumper_v3.o eccci/fsm/mdee_dumper_v5.o eccci/fsm/mdee_dumper_v6.o eccci/fsm/md_sys1_platform.o eccci/fsm/modem_sys1.o eccci/hif/ccci_hif.o
ccci_ccif-y := eccci/hif/ccci_hif_ccif.o eccci/hif/ccci_ringbuf.o
ccci_dpmaif-y := eccci/hif/ccci_dpmaif_bat.o eccci/hif/ccci_dpmaif_com.o eccci/hif/ccci_dpmaif_debug.o eccci/hif/ccci_dpmaif_drv_com.o eccci/hif/ccci_dpmaif_drv_v1.o eccci/hif/ccci_dpmaif_drv_v2.o eccci/hif/ccci_dpmaif_drv_v3.o eccci/hif/ccci_dpmaif_page_pool.o eccci/hif/ccci_dpmaif_resv_mem.o eccci/hif/ccci_dpmaif_v1_6789.o eccci/hif/md_spd_dvfs_fn.o eccci/hif/md_spd_dvfs_method.o eccci/hif/net_pool.o eccci/hif/net_speed.o
EOF
cat >> "$out/Kbuild" <<'EOF'
# AUXADC also owns a module-local ccci_debug_enable, as in eccci/BUILD.bazel.
$(foreach unit,$(ccci_fsm_scp-y) $(ccci_auxadc-y) $(ccci_md_all-y) $(ccci_ccif-y) $(ccci_dpmaif-y),$(eval CFLAGS_$(unit) += -DCCCI_KMODULE_ENABLE))
$(foreach unit,$(ccci_dpmaif-y),$(eval CFLAGS_$(unit) += -DRX_PAGE_POOL))
EOF
cfg=arch/arm64/configs/mgk_64_k612_defconfig
for key in MTK_TINYSYS_SCP_SUPPORT MTK_CONN_SCP MTK_TINYSYS_MBOX DEVICE_MODULES_MFD_MT6397 MTK_ECCCI_DRIVER MTK_ECCCI_C2K_USB MTK_AEE_FEATURE MTK_AEE_AED MTK_AEE_IPANIC MTK_SLBC MTK_PBM MTK_MDPM MTK_IRQ_DBG MTK_EMI MTK_DVFSRC DEVAPC_MT6878 DEVICE_MODULES_SPMI_MTK_PMIF; do
    grep -qx "CONFIG_$key=m" "$cfg"
    echo "ccflags-y += -DCONFIG_${key}_MODULE=1" >> "$out/Kbuild"
done
for key in MTK_TINYSYS_SAP_SUPPORT MTK_TINYSYS_SCP_LOGGER_SUPPORT MTK_CCCI_DEVICES MTK_ECCCI_C2K; do
    grep -qx "CONFIG_$key=y" "$cfg"
    echo "ccflags-y += -DCONFIG_$key=1" >> "$out/Kbuild"
done
grep -qx CONFIG_MTK_MD1_SUPPORT=25 "$cfg"
echo 'ccflags-y += -DCONFIG_MTK_MD1_SUPPORT=25' >> "$out/Kbuild"
providers=("$MALACHITE_EXPORTS"/{gpu,early,cmdq,ged,supply,dvfsrc,power,panel,drm,peripherals,connadp}.symvers)
make -C "$kernel" ARCH=arm64 LLVM=1 -k -j3 M="$out" KBUILD_EXTRA_SYMBOLS="${providers[*]}" modules
for name in "${mods[@]}"; do
    ko=$out/$name.ko
    llvm-readelf -h "$ko" | grep AArch64
    test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
    echo "$name.ko depends on $(modinfo -F depends "$ko")"
    modinfo -F depends "$ko" | tr ',' '\n' | tr '-' '_' > "$out/$name.deps"
done
for binding in scp:scp scp:scp-dvfs ccci_fsm_scp:ccci_md_scp; do
    strings "$out/${binding%:*}.ko" | grep -Fx "mediatek,${binding#*:}"
done
for pair in scp:mtk_tinysys_ipi scp:mtk_mbox scp:mtk_afe_external connscp:scp connscp:connadp ccci_fsm_scp:scp ccci_fsm_scp:ccci_md_all ccmni:rps_perf ccci_auxadc:ccci_util_lib ccci_md_all:ccci_util_lib ccci_md_all:ccmni ccci_ccif:ccci_md_all ccci_dpmaif:ccci_md_all; do
    grep -Fx "${pair#*:}" "$out/${pair%:*}.deps"
done
python3 tools/malachite/drm/audit.py collect "$out"
cp "$out/Module.symvers" "$MALACHITE_EXPORTS/modem.symvers"
