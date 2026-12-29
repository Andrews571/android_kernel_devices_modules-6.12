# Malachite 6.12 module candidates

These are the [tested CI load orders](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52421978065) for revision 513077a9ae326489b5ac64fbd2eeb096e2ecaeb6. Use them for comparison only. They are incomplete and must not replace production lists.

| Context | Standard | ISE |
| --- | ---: | ---: |
| vendor_ramdisk | [188](standard/modules.load.vendor_ramdisk) | [190](ISE/modules.load.vendor_ramdisk) |
| recovery | [190](standard/modules.load.recovery) | [192](ISE/modules.load.recovery) |
| vendor | [128](standard/modules.load.vendor) | [128](ISE/modules.load.vendor) |

The union covers every compiled generic module except the intentionally excluded mtk_battery_manager. Each profile has a separate boot and recovery sequence. The vendor sequence assumes normal boot providers are already present. Both profiles share the [system list](../modules.load.system.6.12) from the independent full ACK build. Do not combine ISE and standard storage modules or substitute the separate Xiaomi power variant.

## Como ler as pendências do vendor

A [tabela de 208 entradas](vendor.csv) cruza o [inventário de referência](../vendor-reference.json) com as listas de teste. Os números após # indicam a posição de carregamento, a partir de 1. A lista de recuperação não fornece módulos à inicialização normal.

| Destino nos dois perfis | Nomes |
| --- | ---: |
| vendor_dlkm | 127 |
| Ramdisk de inicialização | 3 |
| system_dlkm, com revisão de propriedade do Bluetooth | 1 |
| Sem correspondência por nome | 77 |

A comparação bruta indica 78 nomes ausentes do conjunto de drivers do dispositivo. Ela inclui bluetooth.ko, que aparece na lista separada do sistema. Não adicione outra cópia sem avaliar o proprietário e as versões dos símbolos. A correspondência de nomes não comprova funcionamento.

Dos 77 nomes restantes, 21 têm uma declaração literal em BUILD.bazel. Em 9 desses 21 casos, todas as dependências diretas da referência têm correspondência por nome. Os demais podem exigir outras fontes, nomes gerados ou mudanças de arquitetura. O arquivo flashlights-led191.ko declara 6.1.167, enquanto os outros 207 declaram 6.1.115. Não reutilize esses binários no 6.12.

A coluna de dependentes conta quantas outras pendências alcançam o módulo pelo grafo de referência. Cada dependente entra apenas uma vez. Os dados orientam a investigação e não substituem a verificação de símbolos do novo kernel. No teste 6.12, cpufreq_sugov_ext declarou thermal_interface como único módulo provedor e cpuqos_v3 não declarou módulos provedores. A referência 6.1 ainda liga metis a scheduler. No 6.12, scheduler importa símbolos de cpufreq_sugov_ext, thermal_interface, cpuqos_v3 e powerhal_cpu_ctrl. O PowerHAL precisa de ccidvfs e mtk_ioctl_powerhal. Por isso a lista tem 128 entradas para 127 nomes da referência. O provedor adicional é ccidvfs. A política de frequência e o comportamento em execução continuam sem validação. O ADSP e o ET5904 entram no ramdisk de boot. A recuperação usa ET5904 e simtray. A câmera ainda depende de mtk_ccu e mtk_ccu_mssv.

Para conferir a tabela no Windows, use o PowerShell na raiz do repositório.

```powershell
py -3 tools/malachite/vendor-map.py check
```

O comando também verifica a presença de 83 módulos do lote vendor e a ordem de 126 dependências diretas do 6.12 nos dois perfis. Ele lê apenas arquivos locais e não exige telefone, ADB ou root.

## Onde procurar os 77 nomes pendentes

O [mapa de fontes](fontes.csv) usa os arquivos de build desta árvore e das revisões fixadas de [device](https://github.com/mt6878-devs/android_kernel_device_modules/tree/034b70b1cbe1bb56f134bcb9d462daaec89aec7b) e [vendor](https://github.com/mt6878-devs/android_vendor_mediatek_kernel_modules/tree/ce0e09550e0952ede49a10b602aa0198f52d625f). Cada caminho indica a linha após o sinal #. Um alvo é uma declaração literal de saída ou uma regra obj-*. Uma menção pode ser apenas uma lista ou dependência. A busca não expande variáveis e não comprova suporte ao aparelho.

| Próxima verificação | Nomes |
| --- | ---: |
| Conferir configuração, fontes e provedores do 6.12 | 25 |
| Revisar o port de código do MT6878 6.1 | 23 |
| Encontrar a implementação citada em listas | 18 |
| Investigar outros nomes, alvos gerados ou fontes externas | 9 |
| Confirmar a variante LED191 e o firmware do DW9781C | 2 |

O lote recompila fontes do MT6878 para o regulador ET5904, vibração, NFC, bandeja SIM e orçamento de potência. A validação do orçamento de potência inclui a comparação dos identificadores dos consumidores nos dois cabeçalhos. Ainda faltam testes do protocolo com o firmware e dos limites reais de potência. Não instale as imagens de CI.

## Panel review

[Board CI](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52330488137) checked both merged trees against the 12 legacy panel drivers named below. None of their device-tree identifiers matched an enabled node. Keep the names in the raw comparison for reproducibility. They are not priorities for this board unless the bootloader, overlay or driver binding changes.

| List | Unmatched names | Panel sources without an active match | Other names to review |
| --- | ---: | ---: | ---: |
| Vendor ramdisk | 32 | 12 | 20 |
| Recovery | 30 | 12 | 18 |
| Vendor | 78 | 0 | 78 |

The 12 names are shared by the first two lists. The [test](../check_panels.py) validates five O16U routes including the virtual fallback, reciprocal DSI endpoints, reset GPIO 90, DVDD GPIO 184, and the VCI and VIO18 supply references. It checks both storage profiles and rejects 25 intentionally changed inputs. Device-tree support alone cannot identify the installed screen. No panel was powered on.

## Unmatched reference names

The following sets compare distinct normalized names from the pinned FMIUI lists with the audited device module graph. An absent name can mean a rename, built-in functionality, a device alternative or missing code. These counts overlap across lists. They are not a count of missing drivers. Review providers and board bindings before resolving any entry. For example ffa_v11 provides the checked FF-A registration imports while the reference still names ffa_v10.

### vendor_ramdisk (32)

- aee_hangdet
- aee_rs
- cmdq_helper_inf
- cpq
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

### recovery (30)

- aee_hangdet
- aee_rs
- cmdq_helper_inf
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
- uarthub_drv

### vendor (78)

- apu_top
- apusys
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
- flashlights_led191
- fmradio_drv_connac2x
- fpsgo
- frs
- gps_drv_dl_v051
- gps_pwr
- gps_scp
- gz_main_mod
- hbt
- imgsensor
- imgsensor_glue
- iommu_test
- lb
- mac80211
- mali_dmabuf_test_mt6878_r44
- mi_sw_sync
- mi_thermal_interface
- migt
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
- mtk_sec_heap
- mtk_swpm_cpu_dbg_v6878
- mtk_swpm_dbg_v6878
- mtk_vcodec_dec_v1
- mtk_vcodec_enc_v1
- mtk_vcu
- mtk_vmm_isp71_regulator
- pda_drv_mt6878
- perf_helper
- sapu
- sec
- snd_soc_aw882xx
- snd_soc_fs19xx
- snd_soc_mt6878_afe
- snd_soc_sipa
- snd_soc_sipa_tuning
- t_base_tui
- tmem_ffa
- tms_device_modules
- usb_offload
- widevine_driver
- wlan_drv_gen4m_6878
- wmt_chrdev_wifi_connac2
- xiaomi_spi_tee
- xiaomi_wifi_gpio
