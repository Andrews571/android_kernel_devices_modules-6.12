# Malachite 6.12 module candidates

These are the [tested CI load orders](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52736364239) for revision c92599ddadf8533a22d1909ed68ba28276c73150. Use them for comparison only. They are incomplete and must not replace production lists.

| Context | Standard | ISE |
| --- | ---: | ---: |
| vendor_ramdisk | [189](standard/modules.load.vendor_ramdisk) | [191](ISE/modules.load.vendor_ramdisk) |
| recovery | [193](standard/modules.load.recovery) | [195](ISE/modules.load.recovery) |
| vendor | [203](standard/modules.load.vendor) | [203](ISE/modules.load.vendor) |

The union covers every compiled generic module except the intentionally excluded mtk_battery_manager. Each profile has a separate boot and recovery sequence. The vendor sequence assumes normal boot providers are already present. Both profiles share the [system list](../modules.load.system.6.12) from the independent full ACK build. Do not combine ISE and standard storage modules or substitute the separate Xiaomi power variant.

## Como ler as pendências do vendor

A [tabela de 208 entradas](vendor.csv) cruza o [inventário de referência](../vendor-reference.json) com as listas de teste. Os números após # indicam a posição de carregamento, a partir de 1. A lista de recuperação não fornece módulos à inicialização normal.

| Destino nos dois perfis | Nomes |
| --- | ---: |
| vendor_dlkm | 199 |
| Ramdisk de inicialização | 4 |
| system_dlkm, com revisão de propriedade do Bluetooth | 1 |
| Sem correspondência por nome | 4 |

A comparação bruta indica 5 nomes ausentes do conjunto de drivers do dispositivo. Ela inclui bluetooth.ko, que aparece na lista separada do sistema. Não adicione outra cópia sem avaliar o proprietário e as versões dos símbolos. A correspondência de nomes não comprova funcionamento.

Nenhum dos 4 nomes restantes tem uma declaração literal em BUILD.bazel nesta árvore. Eles podem exigir outras fontes, nomes gerados ou mudanças de arquitetura. O arquivo flashlights-led191.ko declara 6.1.167, enquanto os outros 207 declaram 6.1.115. Não reutilize esses binários no 6.12.

A coluna de dependentes conta quantas outras pendências alcançam o módulo pelo grafo de referência. Cada dependente entra apenas uma vez. Os dados orientam a investigação e não substituem a verificação de símbolos do novo kernel. No teste 6.12, cpufreq_sugov_ext declarou thermal_interface como único módulo provedor e cpuqos_v3 não declarou módulos provedores. A referência 6.1 ainda liga metis a scheduler. No 6.12, scheduler importa símbolos de cpufreq_sugov_ext, thermal_interface, cpuqos_v3 e powerhal_cpu_ctrl. O PowerHAL precisa de ccidvfs e mtk_ioctl_powerhal. Por isso a lista tem 203 entradas para 199 nomes da referência. Os quatro provedores adicionais são ccidvfs, iommu_gz, mtk-mmdvfs-debug-v3 e tui-common. A política de frequência e o comportamento em execução continuam sem validação. O ADSP, o ET5904 e o perf_helper entram no ramdisk de boot. A recuperação usa ET5904 e simtray. Na integração 6.12, mtk_ccuv fornece o serviço CCU aos dois módulos de câmera.

Para conferir a tabela no Windows, use o PowerShell na raiz do repositório.

```powershell
py -3 tools/malachite/vendor-map.py check
```

O comando também verifica a presença de 158 módulos do lote vendor e a ordem de 311 dependências diretas do 6.12 nos dois perfis. Ele lê apenas arquivos locais e não exige telefone, ADB ou root.

O teste rejeitou 633 alterações inválidas em cada perfil, incluindo módulos ausentes, duplicados e dependências fora de ordem. A memória protegida usa a sequência iommu_gz, tmem_ffa e mtk_sec_heap com ffa_v11 no ramdisk. O controlador de foco PDA usa a estrutura completa das regiões de interesse do MT6878. A ligação dos módulos não comprova o funcionamento da câmera, da memória protegida ou da reprodução com DRM no aparelho.

O [lote de 20 módulos](../link-isp.sh) passou na verificação de símbolos nos dois perfis. O módulo sec também entrou na recuperação. O teste não carrega os módulos. Mantenha iommu_test fora de qualquer lista de produção até revisar sua finalidade. O C2PS passou a usar o seletor conjunto de CPU e DSU do 6.12. O efeito sobre o consumo ainda precisa ser medido. O [lote seguinte](../link-clients.sh) cobre 23 nomes da referência e dois provedores adicionais. O mtk-mmdvfs-debug-v3 fornece mtk_is_mmdvfs_v3_debug_init_done ao mtk-mmdvfs-v3-start. Ambos também entram na recuperação. O tui-common fornece as chamadas de toque da interface protegida.

O teste de áudio usa a mesma tabela de amplificadores no provedor e na placa. A interface opcional Elliptic fica de fora porque os canais 50 e 51 do SCP correspondem à câmera nesta árvore. Os codecs V1 ainda exigem compatibilidade com o provedor de vídeo e a interface do VCP. A interface térmica Xiaomi depende da integração do carregador.

Não carregue os módulos de diagnóstico no aparelho. O exportador DMA-BUF da Mali serve apenas para testes. Antes de habilitar o DW9781C, confirme o componente instalado e o firmware. Confira também a variante LED191 e a polaridade dos GPIOs do NFC na placa.

## Integração de conectividade e energia

O [teste de conectividade](../link-radio.sh) recompila cfg80211 e mac80211 do ACK e usa rfkill, libarc4 e bluetooth do sistema. A comparação de símbolos e CRCs conferiu 15, 2 e 91 exportações, respectivamente. O módulo conninfra importa símbolos de ccci_md_all, connadp, device_apc_common e mtk_disp_notify. Bluetooth, GPS e FM usam conninfra. O [driver WLAN](../check-wlan.sh) usa a configuração MT6878 SOC7.0 AXI e a interface de reset L0 do WMT. As opções de endereço MAC e potência de transmissão da Motorola foram retiradas. Faltam testes de firmware, calibração, regulamentação, suspensão e conexão real.

Os [módulos de compatibilidade](../board-compat) implementam a leitura de cpumaxfreq, duas operações de mi_sw_sync e a comunicação do GPIO de antena para a variante CN. Ainda é preciso confirmar a região, as permissões e o comportamento com a ROM instalada. O [teste da APU](../link-aputop.sh) ligou apu_top ao aee_aed com o controle térmico do MT6878. O [módulo apusys](../check-apusys.sh) usa o código de plataforma do MT6878 e o núcleo do 6.12. Ele passou na ligação com nove provedores. A [verificação das duas árvores](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52736364254) confirmou as conexões de energia e IOMMU, 21 regiões de registradores e quatro interrupções. A inicialização do firmware e o processamento na APU precisam de testes no aparelho.

### Memória e abertura de aplicativos

O [perf_helper](../board-compat/perf_helper.c) usa uma implementação GPL adaptada da árvore dash. Cada solicitação de recuperação de memória limita a seleção de páginas à tarefa solicitante. A afinidade de kdamond exige CAP_SYS_NICE. A coleta de páginas e as solicitações de recuperação de memória exigem CAP_SYS_ADMIN. É preciso conferir se os serviços da ROM possuem as permissões necessárias sem conceder privilégios adicionais. O [lb](../board-compat/lb.c) implementa o formato de coleta de páginas do Poco com os eventos de leitura e mapeamento do ACK. Ele mantém uma coleta ativa por vez, por até 30 segundos, e limita o histórico a 10 MiB.

Os [testes de lógica](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52642997951) usam arquivos e memória simulados com ASan e UBSan. No aparelho, verificar as permissões de acesso, a resposta do serviço MIMD, a leitura dos registros, o consumo de memória e a latência. A compilação não confirma compatibilidade com a política SELinux da ROM.

### Câmera e vídeo

A [compilação de multimídia](../check-multimedia.sh) verificou as entradas IMX355, IMX882, OV02B10, OV20B e S5KHP3 do malachite. Os dois perfis incluem imgsensor, mtk-cam-isp7sp e os codecs V1 de decodificação e codificação. O teste cobre 32 dependências diretas desses quatro módulos. A identificação dos sensores instalados e a captura e reprodução de vídeo exigem testes no aparelho.

### Validação isolada dos módulos Xiaomi

O [teste de integração](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52743664436) confirmou as versões de 51 importações de mi_thermal_interface e 68 de elliptic-ultrasound. Os dois módulos ficam fora das listas genéricas. O primeiro usa a variante de carregamento Xiaomi. O segundo exige confirmação explícita de propriedade dos recursos SCP. A árvore de teste não ativa esse recurso.

A [verificação de pares](../check-image-pair.py) compara os módulos extraídos com o manifesto, a ordem de carregamento e os hashes dos dois perfis. As imagens de layout contêm apenas o fragmento de módulos e não reproduzem o ambiente de recuperação de uma ROM instalada.

### Pendências antes das imagens finais

| Módulos | Próxima verificação |
| --- | --- |
| mi_thermal_interface | Validar a criação de thermal_message, a resposta dos limites por política de CPU e o recebimento da temperatura pelo carregador Xiaomi no aparelho. |
| elliptic-ultrasound | Confirmar a propriedade exclusiva dos canais 50 e 51 e da região 20 pelo firmware antes de permitir a ativação. O cabeçalho SCP do 6.12 atribui os canais à câmera e a memória a DBI. |
| fpsgo | Obter fonte ou versão compatível de xgf_v3_ko_quark.o. O módulo mtk_fpsgo já está no conjunto. |
| migt | Verificar as interfaces de escalonamento de metis e mi_schedule. |

## Onde procurar os 4 nomes pendentes

O [mapa de fontes](fontes.csv) usa os arquivos de build desta árvore e das revisões fixadas de [device](https://github.com/mt6878-devs/android_kernel_device_modules/tree/034b70b1cbe1bb56f134bcb9d462daaec89aec7b) e [vendor](https://github.com/mt6878-devs/android_vendor_mediatek_kernel_modules/tree/ce0e09550e0952ede49a10b602aa0198f52d625f). Cada caminho indica a linha após o sinal #. Um alvo é uma declaração literal de saída ou uma regra obj-*. Uma menção pode ser apenas uma lista ou dependência. A busca não expande variáveis e não comprova suporte ao aparelho.

| Próxima verificação | Nomes |
| --- | ---: |
| Conferir configuração, fontes e provedores do 6.12 | 0 |
| Revisar o port de código do MT6878 6.1 | 3 |
| Encontrar a implementação citada em listas | 0 |
| Investigar outros nomes, alvos gerados ou fontes externas | 1 |

O lote recompila fontes do MT6878 para o regulador ET5904, vibração, NFC, bandeja SIM e orçamento de potência. A validação do orçamento de potência inclui a comparação dos identificadores dos consumidores nos dois cabeçalhos. Ainda faltam testes do protocolo com o firmware e dos limites reais de potência. Não instale as imagens de CI.

## Panel review

[Board CI](https://github.com/Andrews571/android_kernel_devices_modules-6.12/actions/runs/52330488137) checked both merged trees against the 12 legacy panel drivers named below. None of their device-tree identifiers matched an enabled node. Keep the names in the raw comparison for reproducibility. They are not priorities for this board unless the bootloader, overlay or driver binding changes.

| List | Unmatched names | Panel sources without an active match | Other names to review |
| --- | ---: | ---: | ---: |
| Vendor ramdisk | 31 | 12 | 19 |
| Recovery | 28 | 12 | 16 |
| Vendor | 5 | 0 | 5 |

The 12 names are shared by the first two lists. The [test](../check_panels.py) validates five O16U routes including the virtual fallback, reciprocal DSI endpoints, reset GPIO 90, DVDD GPIO 184, and the VCI and VIO18 supply references. It checks both storage profiles and rejects 25 intentionally changed inputs. Device-tree support alone cannot identify the installed screen. No panel was powered on.

## Unmatched reference names

The following sets compare distinct normalized names from the pinned FMIUI lists with the audited device module graph. An absent name can mean a rename, built-in functionality, a device alternative or missing code. These counts overlap across lists. They are not a count of missing drivers. Review providers and board bindings before resolving any entry. For example ffa_v11 provides the checked FF-A registration imports while the reference still names ffa_v10.

### vendor_ramdisk (31)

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
- rt4831a_drv
- uarthub_drv

### recovery (28)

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
- uarthub_drv

### vendor (5)

- bluetooth
- elliptic_ultrasound
- fpsgo
- mi_thermal_interface
- migt
