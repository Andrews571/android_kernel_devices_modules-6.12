# Malachite 6.12 module candidates

These are the [tested CI load orders](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52296393200) for revision 63b3126569a685f1c02a67e00e0296b4c8ff88d0. Use them for comparison only. They are incomplete and must not replace production lists.

| Context | Standard | ISE |
| --- | ---: | ---: |
| vendor_ramdisk | [176](standard/modules.load.vendor_ramdisk) | [178](ISE/modules.load.vendor_ramdisk) |
| recovery | [178](standard/modules.load.recovery) | [180](ISE/modules.load.recovery) |
| vendor | [33](standard/modules.load.vendor) | [33](ISE/modules.load.vendor) |

The union covers every compiled generic module except the intentionally excluded mtk_battery_manager. Each profile has a separate boot and recovery sequence. The vendor sequence assumes normal boot providers are already present. Both profiles share the [system list](../modules.load.system.6.12) from the independent full ACK build. Do not combine ISE and standard storage modules or substitute the separate Xiaomi power variant.

## Panel review

[Board CI](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52330488137) checked both merged trees against the 12 legacy panel drivers named below. None of their device-tree identifiers matched an enabled node. Keep the names in the raw comparison for reproducibility. They are not priorities for this board unless the bootloader, overlay or driver binding changes.

| List | Unmatched names | Panel sources without an active match | Other names to review |
| --- | ---: | ---: | ---: |
| Vendor ramdisk | 45 | 12 | 33 |
| Recovery | 41 | 12 | 29 |
| Vendor | 172 | 0 | 172 |

The 12 names are shared by the first two lists. The [test](../check_panels.py) validates five O16U routes including the virtual fallback, reciprocal DSI endpoints, reset GPIO 90, DVDD GPIO 184, and the VCI and VIO18 supply references. It checks both storage profiles and rejects 25 intentionally changed inputs. Device-tree support alone cannot identify the installed screen. No panel was powered on.

## Unmatched reference names

The following sets compare distinct normalized names from the pinned FMIUI lists with the audited device module graph. An absent name can mean a rename, built-in functionality, a device alternative or missing code. These counts overlap across lists. They are not a count of missing drivers. Review providers and board bindings before resolving any entry. For example ffa_v11 provides the checked FF-A registration imports while the reference still names ffa_v10.

### vendor_ramdisk (45)

- adsp
- aee_hangdet
- aee_rs
- cmdq_helper_inf
- cpq
- et5904
- ffa_v10
- ft3683g
- isee_ffa
- mdp_drv_mt6878
- mediatek_drm_gateic
- mediatek_drm_panel_drv
- mi_async_reclaim
- mi_memory
- mi_rmap_efficiency
- mtk_afe_external
- mtk_cmdq_drv_ext
- mtk_dpc
- mtk_mbox_mailbox
- mtk_mminfra_debug
- mtk_mminfra_imax
- mtk_slbc
- mtk_swpm_perf_arm_pmu
- mtk_wp
- mux_switch
- panel_alpha_jdi_nt36672e_cphy_vdo
- panel_alpha_jdi_nt36672e_vdo_120hz
- panel_alpha_jdi_nt36672e_vdo_120hz_hfp
- panel_alpha_jdi_nt36672e_vdo_120hz_threshold
- panel_alpha_jdi_nt36672e_vdo_144hz
- panel_alpha_jdi_nt36672e_vdo_60hz
- panel_nt37701a_cmd
- panel_nt37801_cmd_120hz
- panel_nt37801_cmd_spr
- panel_samsung_ana6705_cmd
- panel_truly_nt35595_cmd
- panel_truly_td4330_cmd
- pd_single_cp_manager
- perf_helper
- rt4831a_drv
- smpu
- smpu_hook_v1
- uarthub_drv
- usb_boost
- usb_logger

### recovery (41)

- aee_hangdet
- aee_rs
- cmdq_helper_inf
- et5904
- ffa_v10
- ft3683g
- isee_ffa
- mdp_drv_mt6878
- mediatek_drm_gateic
- mediatek_drm_panel_drv
- mi_memory
- mtk_afe_external
- mtk_cmdq_drv_ext
- mtk_dpc
- mtk_mbox_mailbox
- mtk_mmdvfs_v3_start
- mtk_mminfra_debug
- mtk_mminfra_imax
- mtk_wp
- mux_switch
- panel_alpha_jdi_nt36672e_cphy_vdo
- panel_alpha_jdi_nt36672e_vdo_120hz
- panel_alpha_jdi_nt36672e_vdo_120hz_hfp
- panel_alpha_jdi_nt36672e_vdo_120hz_threshold
- panel_alpha_jdi_nt36672e_vdo_144hz
- panel_alpha_jdi_nt36672e_vdo_60hz
- panel_nt37701a_cmd
- panel_nt37801_cmd_120hz
- panel_nt37801_cmd_spr
- panel_samsung_ana6705_cmd
- panel_truly_nt35595_cmd
- panel_truly_td4330_cmd
- pd_single_cp_manager
- rt4831a_drv
- sec
- simtray
- smpu
- smpu_hook_v1
- uarthub_drv
- usb_boost
- usb_logger

### vendor (172)

- apu_top
- apusys
- atf_logger
- audio_ipi
- bluetooth
- bt_drv_6878
- c2k_usb
- c2k_usb_f_via_atc
- c2k_usb_f_via_ets
- c2k_usb_f_via_modem
- c2ps_perf_ioctl
- camera_af_media
- camera_dpe_isp7sp
- camera_eeprom_v4l2
- ccci_auxadc
- ccci_ccif
- ccci_dpmaif
- ccci_fsm_scp
- ccci_md_all
- ccci_util_lib
- ccd_rpmsg
- ccmni
- cfg80211
- cmdq_sec_drv
- connadp
- connfem
- conninfra
- connscp
- cpudvfs
- cpufreq_sugov_ext
- cpumaxfreq
- cpuqos_v3
- dw9781c
- elliptic_ultrasound
- et7480
- fhctl
- flashlight
- flashlights_led191
- fmradio_drv_connac2x
- fpsgo
- frs
- gps_drv_dl_v051
- gps_pwr
- gps_scp
- gz_ipc_mod
- gz_irq_mod
- gz_log_mod
- gz_main_mod
- gz_trusty_mod
- gz_tz_system
- gz_virtio_mod
- haptic
- hbt
- hf_manager
- imgsensor
- imgsensor_glue
- iommu_test
- lb
- lm3644
- load_track
- mac80211
- main2_vcm
- main3_vcm
- main4_vcm
- main_vcm
- mali_dmabuf_test_mt6878_r44
- mcupm
- md_cooling_all
- mddp
- mi_sw_sync
- mi_thermal_interface
- migt
- mt6369_accdet
- mt6878_mt6369
- mtk_aie
- mtk_aie_debug_7sp_2
- mtk_btcvsd
- mtk_c2ps
- mtk_cam_isp7sp
- mtk_ccd_remoteproc
- mtk_ccuv
- mtk_cg_peak_power_throttling
- mtk_cm_ipi
- mtk_cm_mgr
- mtk_cm_mgr_mt6878
- mtk_composite
- mtk_core_ctl
- mtk_cpu_power_throttling
- mtk_disp_sec
- mtk_fpsgo
- mtk_gpu_power_throttling
- mtk_hcp
- mtk_heap_debug
- mtk_imgsys_cmdq
- mtk_imgsys_isp7sp
- mtk_imgsys_v4l2
- mtk_ioctl_powerhal
- mtk_ioctl_touch_boost
- mtk_ipesys_me
- mtk_jpeg
- mtk_lpm
- mtk_lpm_dbg_common_v2
- mtk_lpm_dbg_mt6878
- mtk_lpm_plat_v1
- mtk_mbraink
- mtk_md_power_throttling
- mtk_mmdvfs_v3_start
- mtk_peak_power_budget
- mtk_perf_common
- mtk_perf_ioctl
- mtk_perf_ioctl_magt
- mtk_pmic_oc_debug
- mtk_scp_audiocommon
- mtk_scp_ultra
- mtk_scp_vow
- mtk_sec_heap
- mtk_soc_offload_common
- mtk_sp_spk_amp
- mtk_ssc
- mtk_ssc_dbg_v2
- mtk_swpm
- mtk_swpm_cpu_dbg_v6878
- mtk_swpm_dbg_common_v1
- mtk_swpm_dbg_v6878
- mtk_u_ether
- mtk_usb_f_rndis
- mtk_vcodec_common
- mtk_vcodec_dec_v1
- mtk_vcodec_enc_v1
- mtk_vcu
- mtk_vmm_isp71_regulator
- mtk_vmm_notifier
- mtk_vow
- nxp_i2c
- p73
- pda_drv_mt6878
- perf_helper
- powerhal_cpu_ctrl
- rps_perf
- sapu
- scheduler
- scp
- sec
- sensorhub
- si_haptic
- simtray
- snd_soc_audiodsp_common
- snd_soc_aw882xx
- snd_soc_fs19xx
- snd_soc_mt6369
- snd_soc_mt6878_afe
- snd_soc_mtk_common
- snd_soc_mtk_scp_ultra
- snd_soc_sipa
- snd_soc_sipa_tuning
- sub_vcm
- t_base_tui
- task_turbo
- thermal_trace
- tmem_ffa
- tms_device_modules
- touch_boost
- trace_mmstat
- uload_ind
- usb_offload
- vcp
- widevine_driver
- wifi_cooling
- wlan_drv_gen4m_6878
- wmt_chrdev_wifi_connac2
- xiaomi_spi_tee
- xiaomi_wifi_gpio
