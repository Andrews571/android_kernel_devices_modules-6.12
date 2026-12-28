# Malachite 6.12 module candidates

These are the [tested CI load orders](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52410409784) for revision a8f231ac88d975d8613f102a6da90ab8ed907fa4. Use them for comparison only. They are incomplete and must not replace production lists.

| Context | Standard | ISE |
| --- | ---: | ---: |
| vendor_ramdisk | [186](standard/modules.load.vendor_ramdisk) | [188](ISE/modules.load.vendor_ramdisk) |
| recovery | [188](standard/modules.load.recovery) | [190](ISE/modules.load.recovery) |
| vendor | [106](standard/modules.load.vendor) | [106](ISE/modules.load.vendor) |

The union covers every compiled generic module except the intentionally excluded mtk_battery_manager. Each profile has a separate boot and recovery sequence. The vendor sequence assumes normal boot providers are already present. Both profiles share the [system list](../modules.load.system.6.12) from the independent full ACK build. Do not combine ISE and standard storage modules or substitute the separate Xiaomi power variant.

## Como ler as pendências do vendor

A [tabela de 208 entradas](vendor.csv) cruza o [inventário de referência](../vendor-reference.json) com as listas de teste. Os números após # indicam a posição de carregamento, a partir de 1. A lista de recuperação não fornece módulos à inicialização normal.

| Destino nos dois perfis | Nomes |
| --- | ---: |
| vendor_dlkm | 105 |
| Ramdisk de inicialização | 3 |
| system_dlkm, com revisão de propriedade do Bluetooth | 1 |
| Sem correspondência por nome | 99 |

A comparação bruta indica 100 nomes ausentes do conjunto de drivers do dispositivo. Ela inclui bluetooth.ko, que aparece na lista separada do sistema. Não adicione outra cópia sem avaliar o proprietário e as versões dos símbolos. A correspondência de nomes não comprova funcionamento.

Dos 99 nomes restantes, 37 têm uma declaração literal em BUILD.bazel. Em 14 desses 37 casos, todas as dependências diretas da referência têm correspondência por nome. Os demais podem exigir outras fontes, nomes gerados ou mudanças de arquitetura. O arquivo flashlights-led191.ko declara 6.1.167, enquanto os outros 207 declaram 6.1.115. Não reutilize esses binários no 6.12.

A coluna de dependentes conta quantas outras pendências alcançam o módulo pelo grafo de referência. Cada dependente entra apenas uma vez. Os dados orientam a investigação e não substituem a verificação de símbolos do novo kernel. No teste 6.12, cpufreq_sugov_ext declarou thermal_interface como único módulo provedor e cpuqos_v3 não declarou módulos provedores. A referência 6.1 ainda liga metis a scheduler. No 6.12, scheduler importa símbolos de cpufreq_sugov_ext, thermal_interface, cpuqos_v3 e powerhal_cpu_ctrl. O PowerHAL precisa de ccidvfs e mtk_ioctl_powerhal. Por isso a lista tem 106 entradas para 105 nomes da referência. O provedor adicional é ccidvfs. A política de frequência e o comportamento em execução continuam sem validação. A cadeia de áudio passa por adsp e a da câmera envolve mtk_ccu e mtk_ccu_mssv.

Para conferir a tabela no Windows, use o PowerShell na raiz do repositório.

```powershell
py -3 tools/malachite/vendor-map.py check
```

O comando também verifica a presença de 61 módulos do lote vendor e a ordem de 73 dependências diretas do 6.12 nos dois perfis. Ele lê apenas arquivos locais e não exige telefone, ADB ou root.

## Panel review

[Board CI](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52330488137) checked both merged trees against the 12 legacy panel drivers named below. None of their device-tree identifiers matched an enabled node. Keep the names in the raw comparison for reproducibility. They are not priorities for this board unless the bootloader, overlay or driver binding changes.

| List | Unmatched names | Panel sources without an active match | Other names to review |
| --- | ---: | ---: | ---: |
| Vendor ramdisk | 34 | 12 | 22 |
| Recovery | 32 | 12 | 20 |
| Vendor | 124 | 0 | 124 |

The 12 names are shared by the first two lists. The [test](../check_panels.py) validates five O16U routes including the virtual fallback, reciprocal DSI endpoints, reset GPIO 90, DVDD GPIO 184, and the VCI and VIO18 supply references. It checks both storage profiles and rejects 25 intentionally changed inputs. Device-tree support alone cannot identify the installed screen. No panel was powered on.

## Unmatched reference names

The following sets compare distinct normalized names from the pinned FMIUI lists with the audited device module graph. An absent name can mean a rename, built-in functionality, a device alternative or missing code. These counts overlap across lists. They are not a count of missing drivers. Review providers and board bindings before resolving any entry. For example ffa_v11 provides the checked FF-A registration imports while the reference still names ffa_v10.

### vendor_ramdisk (34)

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
- mtk_dpc
- mtk_mminfra_debug
- mtk_wp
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
- uarthub_drv

### recovery (32)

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
- mtk_dpc
- mtk_mmdvfs_v3_start
- mtk_mminfra_debug
- mtk_wp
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
- uarthub_drv

### vendor (100)

- apu_top
- apusys
- audio_ipi
- bluetooth
- bt_drv_6878
- c2ps_perf_ioctl
- camera_dpe_isp7sp
- camera_eeprom_v4l2
- ccd_rpmsg
- cfg80211
- cmdq_sec_drv
- connfem
- conninfra
- cpumaxfreq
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
- gz_main_mod
- haptic
- hbt
- imgsensor
- imgsensor_glue
- iommu_test
- lb
- lm3644
- mac80211
- mali_dmabuf_test_mt6878_r44
- mcupm
- mi_sw_sync
- mi_thermal_interface
- migt
- mt6369_accdet
- mt6878_mt6369
- mtk_aie
- mtk_aie_debug_7sp_2
- mtk_c2ps
- mtk_cam_isp7sp
- mtk_ccd_remoteproc
- mtk_ccuv
- mtk_disp_sec
- mtk_fpsgo
- mtk_hcp
- mtk_heap_debug
- mtk_imgsys_cmdq
- mtk_imgsys_isp7sp
- mtk_imgsys_v4l2
- mtk_ipesys_me
- mtk_lpm_dbg_mt6878
- mtk_mbraink
- mtk_mmdvfs_v3_start
- mtk_peak_power_budget
- mtk_scp_audiocommon
- mtk_scp_vow
- mtk_sec_heap
- mtk_soc_offload_common
- mtk_sp_spk_amp
- mtk_swpm_cpu_dbg_v6878
- mtk_swpm_dbg_v6878
- mtk_vcodec_common
- mtk_vcodec_dec_v1
- mtk_vcodec_enc_v1
- mtk_vcu
- mtk_vmm_isp71_regulator
- nxp_i2c
- p73
- pda_drv_mt6878
- perf_helper
- sapu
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
- t_base_tui
- tmem_ffa
- tms_device_modules
- usb_offload
- vcp
- widevine_driver
- wlan_drv_gen4m_6878
- wmt_chrdev_wifi_connac2
- xiaomi_spi_tee
- xiaomi_wifi_gpio
