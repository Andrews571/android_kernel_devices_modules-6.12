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
