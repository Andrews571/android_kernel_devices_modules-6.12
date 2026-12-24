## clk MT6878
- O quê: removido CLK_NO_RES de 3 PLLs.
- Por quê: a flag não existe no 6.12.
- Como: sem hwv_done_ofs, o 6.12 já pula o voto de recurso.
## Clock ligado ao build
- O quê: Kconfig, Makefile, BUILD.bazel e mgk_64.bzl.
- Por quê: gerar os módulos de clock do MT6878.
- Como: entradas copiadas do 6.1 e macro v2 do 6.12.
