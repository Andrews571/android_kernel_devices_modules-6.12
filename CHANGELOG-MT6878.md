## clk MT6878
- O quê: removido CLK_NO_RES de 3 PLLs.
- Por quê: a flag não existe no 6.12.
- Como: sem hwv_done_ofs, o 6.12 já pula o voto de recurso.
