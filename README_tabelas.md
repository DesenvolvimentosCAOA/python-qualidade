# Tabelas SQLite do QAPP

Mapeamento dos bancos locais em dbfiles/*/app.db, com tabelas e colunas principais e onde o schema e definido no codigo.

## core (dbfiles/core/app.db)
- users: id, username, password_hash. Definido em [app/db_sqlite.py](app/db_sqlite.py).
- password_resets: id, user_id, token, expires_at, used_at, created_at. Definido em [app/db_sqlite.py](app/db_sqlite.py).
- usuarios: id, Nome, Matricula, Senha, Setor, Cargo, Nivel_User, Colaborador (triggers sincronizam Colaborador). Definido em [app/routes/usuarios/bd_usuarios.py](app/routes/usuarios/bd_usuarios.py).
- usuario_acessos: matricula, sistema, menu, pagina, visualizar, interagir (PK composta). Definido em [app/routes/usuarios/bd_usuarios.py](app/routes/usuarios/bd_usuarios.py).
- nivel_acessos: nivel, sistema, menu, pagina, visualizar, interagir (PK composta). Definido em [app/routes/usuarios/bd_usuarios.py](app/routes/usuarios/bd_usuarios.py).
- job_carros: seq, data_it, predio, aps, titulo_op, part_number, part_name_eng, part_name, versao, estacao, lado, grupo_envio, range, qtd_carro, imagem_url, grau_peca. Definido em [app/routes/banco_dados/job_carros_model.py](app/routes/banco_dados/job_carros_model.py).

## sqe (dbfiles/sqe/app.db)
- reclamacoes: id, external_id, title, description, system, created_at. Definido em [app/db_sqlite.py](app/db_sqlite.py).
- registros_takttime: code (PK), tipo, item, conteudo, atividade, atividade_eng, tempo. Definido em [app/db_sqlite.py](app/db_sqlite.py) e [app/routes/sqe/registros/db_takttime.py](app/routes/sqe/registros/db_takttime.py) (com migracoes leves de colunas).
- ![1770126400612](image/README_tabelas/1770126400612.png): ID, display_id, Marca, part_number, part_name, problema, code, bqri, predio. Definido em [app/routes/sqe/registros/cadastro.py](app/routes/sqe/registros/cadastro.py).
- bd_cadastros_retr_insp_arquivo: ID, display_id, Marca, part_number, part_name, problema, code, bqri, predio, archived_at. Definido em [app/routes/sqe/registros/cadastro.py](app/routes/sqe/registros/cadastro.py).
- bd_input_retrabalho: id, data, part_number, part_name, qtd, prob, tempo, code, colaborador, lote, lote_case, predio, selected_id. Definido em [app/routes/sqe/registros/lancamento.py](app/routes/sqe/registros/lancamento.py).
- bd_input_inspecao: id, data, part_number, part_name, qtd_ok, qtd_ng, qtd_ttl, tempo, prob, code, colaborador, lote, lote_case, predio, selected_id. Definido em [app/routes/sqe/registros/lancamento.py](app/routes/sqe/registros/lancamento.py).

## banco_dados (dbfiles/banco_dados/app.db)
- pendencias_sqe: bqr (PK), tipo_pendencia, comentario, colaborador, status, data_abertura, data_fechamento. Definido em [app/routes/sqe/reclamacoes/pendencias.py](app/routes/sqe/reclamacoes/pendencias.py).
- id_ckd: id, bqr, tipo_id, id_ano, ano, data, colaborador, marca, modelo, part_number, part_name, qtde, lote, lote_case, origem, grupo_falha, modo_falha, local_problema, predio, descricao_problema, diferenca_okng, impacto, teste_aba, resultado_aba, contencao, reparo, titulo_concatenado. Definido em [app/routes/sqe/reclamacoes/id.py](app/routes/sqe/reclamacoes/id.py).
- id_ckd_arquivo: mesmo schema de id_ckd. Definido em [app/routes/sqe/reclamacoes/id.py](app/routes/sqe/reclamacoes/id.py).
- Master e tabelas job_* (chery, hyundai, changan, *_nc): todas usam o mesmo schema seq, data_it, predio, aps, titulo_op, part_number, part_name_eng, part_name, versao, estacao, lado, grupo_envio, range, qtd_carro, imagem_url, grau_peca. Definidas em [app/routes/banco_dados/job_carros_model.py](app/routes/banco_dados/job_carros_model.py). Tabelas criadas: Master, job_chery_tiggo5_T19_48V_ADAS, job_chery_tiggo5_T19_ICE_LC, job_chery_tiggo5_T19_ICE_HC, job_chery_tiggo7_T1E_48V_ADAS, job_chery_tiggo7_T1E_ADAS, job_chery_tiggo7_T1E_ICE_LC, job_chery_tiggo8_T18_FL3, job_hyundai_tucson_TL_FLPE, job_hyundai_hr_HR_D984, job_hyundai_hr_HR_DBLE, job_changan_s202_comum, job_changan_s202_lv2, job_changan_s202_lv4, job_changan_c928_comum, job_changan_c928_lv2, job_changan_c928_lv4, job_chery_nc, job_hyundai_nc, job_changan_nc.

## nacionais (dbfiles/nacionais/app.db)
- job_nacionais: id, part_number, part_name, unidade, fornecedor_item, fonte, estrutura_media, lote_minimo, valor_unitario. Definido em [app/routes/nacionais/banco_dados.py](app/routes/nacionais/banco_dados.py).
