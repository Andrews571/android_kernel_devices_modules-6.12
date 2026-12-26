## clk MT6878
- O quê: removido CLK_NO_RES de 3 PLLs.
- Por quê: a flag não existe no 6.12.
- Como: sem hwv_done_ofs, o 6.12 já pula o voto de recurso.
## Clock ligado ao build
- O quê: Kconfig, Makefile, BUILD.bazel e mgk_64.bzl.
- Por quê: gerar os módulos de clock do MT6878.
- Como: entradas copiadas do 6.1 e macro v2 do 6.12.
## Power domains e pinctrl
- O quê: scpsys e pinctrl do MT6878.
- Por quê: próximos blocos básicos depois do clock.
- Como: fontes do 6.1 sem alteração, mais Makefile, Kconfig e Bazel.
## devapc e DCM
- O quê: devapc e DCM do MT6878.
- Por quê: estão na lista de módulos de boot.
- Como: fontes do 6.1; no devapc, .remove agora retorna void.
## MMQoS, CMDQ e MDP
- O quê: drivers MT6878 dos três.
- Por quê: estão na lista de módulos de boot.
- Como: fontes do 6.1; trocado header EMI no mmqos e removido const inútil no mdp.
## SMI
- O quê: tabelas MT6878 em mtk-smi.c.
- Por quê: o SMI está na base de memória e multimídia.
- Como: blocos copiados do 6.1 sem alterar valores.
## IOMMU
- O quê: dados MT6878 em mtk_iommu.c/.h.
- Por quê: controla o acesso dos blocos do chip à memória.
- Como: blocos copiados do 6.1 sem alterar valores.
## IOMMU debug
- O quê: portas e dados MT6878.
- Por quê: identifica o bloco que causou falha de memória.
- Como: blocos copiados do 6.1 sem alterar valores.
## Device tree
- O quê: mt6878.dts e includes.
- Por quê: descreve o chip e ativa os drivers.
- Como: copiados do 6.1 só os arquivos ausentes no 6.12.
## LVTS, clkbuf, FHCTL, SPMI, mmqos-wrapper, vtskin
- O quê: dados MT6878.
- Por quê: temperatura, clock e energia.
- Como: blocos copiados do 6.1; vtskin usa dados do MT6985.

## Integração do Malachite no 6.12
- Adicionados dados e adaptações para VMM SPM, MML, CM Manager, MDPM, PMIC, UART Hub, UFS, MMC, DRM e vídeo.
- Ajustados o VIN1 do MT6369 e o regulador VANT18 com base na árvore do aparelho. Habilitados clocks, pinctrl, DEVAPC, CM Manager e MMQoS do MT6878 na configuração MGK.
- O CI compilou 30 objetos ARM64. Em uma compilação separada do ACK, gerou o módulo VMM SPM com verificação de símbolos.
- A comunicação com o firmware da GPU ainda requer adaptação. Sem imagem para instalação. Consulte [MALACHITE.md](MALACHITE.md) para resultados e pendências.

## GPUFreq e provedores do MT6878
- O teste isolado gerou 14 módulos ARM64 para 6.12.52 com modpost estrito. O wrapper inclui a dependência de device-apc-common presente na referência FMIUI.
- HAL e PBM usam a numeração de limites do MT6878. O CI verifica os cabeçalhos utilizados e os provedores de 69 símbolos importados pelo GED de referência.
- O teste usou os metadados do ACK sem vmlinux. Os módulos ficaram sem BTF e foram descartados ao final. GED, Mali e testes de hardware continuam pendentes. Consulte [o relatório de GPUFreq](tools/malachite/mt6878-gpu/README.md).

## GED do MT6878 no 6.12
- O CI compilou 22 arquivos do GED e gerou ged.ko com as oito dependências diretas. Foram 24 módulos ao todo, incluindo os 14 da etapa anterior.
- O teste compila o registro de callbacks de frequência separado do DRM. A integração final deve usar uma única cópia dentro do driver de tela.
- O aviso de prontidão ao GPUEB agora tem limite de três tentativas. O tratamento de eventos confere o tamanho da mensagem em bytes. O teste de árvores rejeitou 14 variantes incompatíveis.
- Sem teste físico ou pacote de instalação. Veja [os resultados do GED](tools/malachite/mt6878-ged/README.md).
