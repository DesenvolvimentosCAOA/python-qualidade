-- referencia do schema 


-- dbfiles/audit_veicular/app.db 
CREATE TABLE acao (
    id INTEGER PRIMARY KEY AUTOINCREMENT, defeito_id INTEGER NOT NULL REFERENCES defeito(id),
    tipo TEXT CHECK (tipo IN ('CONTENÇÃO', 'DEFINITIVA')), descricao TEXT,
    s INTEGER CHECK (s BETWEEN 1 AND 10), o INTEGER CHECK (o BETWEEN 1 AND 10), d INTEGER CHECK (d BETWEEN 1 AND 10),
    rpn INTEGER, grupo_responsavel TEXT NOT NULL DEFAULT 'A DEFINIR', responsavel TEXT, prazo TEXT,
    status TEXT NOT NULL DEFAULT 'ABERTA' CHECK (status IN ('ABERTA', 'EM ANDAMENTO', 'CONCLUÍDA')),
    requer_validacao INTEGER NOT NULL DEFAULT 0, evidencia TEXT, contencao TEXT, evidencia_arquivo TEXT,
    evidencia_arquivos TEXT NOT NULL DEFAULT '[]', criado_em TEXT NOT NULL DEFAULT '', concluido_em TEXT, validado_em TEXT
, responsavel_matricula INTEGER, qualidade_matricula INTEGER, qualidade_nome TEXT);
CREATE TABLE acao_evento (
    id INTEGER PRIMARY KEY AUTOINCREMENT, acao_id INTEGER NOT NULL REFERENCES acao(id), tipo TEXT NOT NULL,
    de TEXT, para TEXT, comentario TEXT, usuario TEXT, usuario_nome TEXT, quando TEXT NOT NULL DEFAULT ''
);
CREATE TABLE auditoria (
    id INTEGER PRIMARY KEY AUTOINCREMENT, veiculo_id INTEGER NOT NULL REFERENCES veiculo(id),
    data_auditoria TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'ABERTA' CHECK (status IN ('ABERTA', 'FECHADA')),
    observacao TEXT, reaberta INTEGER NOT NULL DEFAULT 0, fechada_em TEXT, fecha_em TEXT,
    ativo INTEGER NOT NULL DEFAULT 1, criado_em TEXT NOT NULL DEFAULT '', criado_por TEXT
);
CREATE TABLE caracteristica (
    id INTEGER PRIMARY KEY AUTOINCREMENT, processo TEXT NOT NULL, nome TEXT NOT NULL, unidade TEXT,
    itens TEXT NOT NULL DEFAULT '[]', ordem INTEGER NOT NULL DEFAULT 0, UNIQUE (processo, nome)
);
CREATE TABLE cor (codigo TEXT PRIMARY KEY, nome TEXT);
CREATE TABLE defeito (
    id INTEGER PRIMARY KEY AUTOINCREMENT, auditoria_id INTEGER NOT NULL REFERENCES auditoria(id), posicao TEXT,
    peca TEXT NOT NULL, descricao TEXT NOT NULL, score INTEGER NOT NULL CHECK (score >= 0),
    departamento_codigo TEXT NOT NULL REFERENCES departamento(codigo), nota TEXT, foto_caminho TEXT,
    ativo INTEGER NOT NULL DEFAULT 1, criado_em TEXT NOT NULL DEFAULT '', criado_por TEXT,
    classe TEXT CHECK (classe IN ('APARÊNCIA', 'FUNCIONAL')), tipo_id INTEGER REFERENCES defeito_tipo(id),
    peca_codigo TEXT REFERENCES peca_catalogo(codigo), ponto_x REAL, ponto_y REAL, ponto_z REAL
, turno TEXT, responsavel_matricula INTEGER, responsavel_nome TEXT, qualidade_matricula INTEGER, qualidade_nome TEXT);
CREATE TABLE defeito_tipo (
    id INTEGER PRIMARY KEY AUTOINCREMENT, classe TEXT NOT NULL CHECK (classe IN ('APARÊNCIA', 'FUNCIONAL')),
    nome TEXT NOT NULL, ordem INTEGER NOT NULL DEFAULT 0, ativo INTEGER NOT NULL DEFAULT 1,
    provisorio INTEGER NOT NULL DEFAULT 1, UNIQUE (classe, nome)
);
CREATE TABLE departamento (
    codigo TEXT PRIMARY KEY, nome TEXT NOT NULL, teto_score INTEGER NOT NULL,
    tipo TEXT NOT NULL DEFAULT 'interno' CHECK (tipo IN ('interno', 'externo')),
    grupo_responsavel TEXT NOT NULL DEFAULT 'A DEFINIR', provisorio INTEGER NOT NULL DEFAULT 0,
    teto_pp1 INTEGER, teto_pp2 INTEGER, teto_pp3 INTEGER
, setor TEXT, estacao TEXT);
CREATE TABLE especificacao (
    id INTEGER PRIMARY KEY AUTOINCREMENT, caracteristica_id INTEGER NOT NULL REFERENCES caracteristica(id),
    modelo_codigo TEXT REFERENCES modelo(codigo), minimo REAL, maximo REAL,
    vigencia_inicio TEXT NOT NULL DEFAULT '2000-01-01', vigencia_fim TEXT, origem TEXT, item TEXT, lado TEXT,
    cor_codigo TEXT REFERENCES cor(codigo), orientacao TEXT CHECK (orientacao IN ('V', 'H')), nominal REAL,
    provisorio INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE historico_alteracao (
    id INTEGER PRIMARY KEY AUTOINCREMENT, tabela TEXT NOT NULL, registro_id TEXT NOT NULL, operacao TEXT NOT NULL,
    campo TEXT, antes TEXT, depois TEXT, usuario TEXT, usuario_nome TEXT, quando TEXT NOT NULL DEFAULT ''
);
CREATE TABLE medicao (
    id INTEGER PRIMARY KEY AUTOINCREMENT, sessao_id INTEGER NOT NULL REFERENCES sessao_medicao(id),
    caracteristica_id INTEGER NOT NULL REFERENCES caracteristica(id), item TEXT, valor REAL NOT NULL,
    minimo REAL, maximo REAL, resultado TEXT, especificacao_id INTEGER REFERENCES especificacao(id), lado TEXT, nominal REAL
);
CREATE TABLE meta_anual (
    ano INTEGER PRIMARY KEY, volume_producao INTEGER NOT NULL, taxa_auditoria REAL NOT NULL DEFAULT 0.003
);
CREATE TABLE modelo (codigo TEXT PRIMARY KEY, nome_comercial TEXT NOT NULL, marca TEXT NOT NULL);
CREATE TABLE naked_test (
    id INTEGER PRIMARY KEY AUTOINCREMENT, veiculo_id INTEGER NOT NULL REFERENCES veiculo(id), data TEXT NOT NULL,
    problema TEXT NOT NULL, criticidade TEXT NOT NULL, ativo INTEGER NOT NULL DEFAULT 1,
    criado_em TEXT NOT NULL DEFAULT '', criado_por TEXT
);
CREATE TABLE parametro (
    chave TEXT PRIMARY KEY, valor_num REAL, valor_txt TEXT, descricao TEXT, provisorio INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE peca_catalogo (
    codigo TEXT PRIMARY KEY, nome TEXT NOT NULL,
    regiao TEXT NOT NULL CHECK (regiao IN ('EXTERIOR', 'INTERIOR', 'COFRE DO MOTOR', 'PORTA-MALAS')),
    grupo TEXT, ordem INTEGER NOT NULL DEFAULT 0, ativo INTEGER NOT NULL DEFAULT 1,
    zona INTEGER NOT NULL DEFAULT 2 CHECK (zona BETWEEN 1 AND 16), seq INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE ponto_medicao (
    id INTEGER PRIMARY KEY AUTOINCREMENT, processo TEXT NOT NULL, codigo TEXT NOT NULL, nome TEXT NOT NULL, grupo TEXT,
    x REAL, y REAL, espelhar INTEGER NOT NULL DEFAULT 0, orientacao TEXT CHECK (orientacao IN ('V', 'H')),
    ordem INTEGER NOT NULL DEFAULT 0, ativo INTEGER NOT NULL DEFAULT 1, provisorio INTEGER NOT NULL DEFAULT 0,
    UNIQUE (processo, codigo)
);
CREATE TABLE ponto_posicao (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ponto_id INTEGER NOT NULL REFERENCES ponto_medicao(id),
    modelo_codigo TEXT NOT NULL REFERENCES modelo(codigo), x REAL NOT NULL, y REAL NOT NULL, UNIQUE (ponto_id, modelo_codigo)
);
CREATE TABLE rascunho_defeito (
    id INTEGER PRIMARY KEY AUTOINCREMENT, auditoria_id INTEGER NOT NULL REFERENCES auditoria(id), texto TEXT NOT NULL,
    peca_codigo TEXT, classe TEXT, tipo_id INTEGER,
    status TEXT NOT NULL DEFAULT 'PENDENTE' CHECK (status IN ('PENDENTE', 'COMPLETO', 'DESCARTADO', 'EXPIRADO')),
    defeito_id INTEGER REFERENCES defeito(id), criado_em TEXT NOT NULL DEFAULT '', criado_por TEXT
);
CREATE TABLE sessao_medicao (
    id INTEGER PRIMARY KEY AUTOINCREMENT, veiculo_id INTEGER NOT NULL REFERENCES veiculo(id), processo TEXT NOT NULL,
    data_medicao TEXT NOT NULL DEFAULT '', remedicao INTEGER NOT NULL DEFAULT 0, origem TEXT NOT NULL DEFAULT 'digitado',
    ativo INTEGER NOT NULL DEFAULT 1, criado_por TEXT
);
CREATE TABLE traducao_cache (
    id INTEGER PRIMARY KEY AUTOINCREMENT, texto TEXT NOT NULL, idioma TEXT NOT NULL CHECK (idioma IN ('pt', 'en', 'zh')),
    traduzido TEXT, criado_em TEXT NOT NULL DEFAULT '', UNIQUE (texto, idioma)
);
CREATE VIEW v_acao AS
SELECT ac.id, ac.defeito_id, ac.tipo, ac.descricao, ac.s, ac.o, ac.d, ac.rpn, ac.grupo_responsavel, ac.responsavel, ac.responsavel_matricula, ac.qualidade_matricula, ac.qualidade_nome, d.turno, ac.prazo,
       ac.status, ac.requer_validacao, ac.evidencia, ac.criado_em, ac.concluido_em, ac.validado_em,
       d.peca, d.descricao AS defeito_descricao, d.score, d.departamento_codigo, d.posicao,
       a.id AS auditoria_id, 'FAI-' || printf('%08d', a.id) AS numero, a.data_auditoria,
       v.id AS veiculo_id, v.barcode, v.vin, v.modelo_codigo,
       CASE WHEN ac.prazo IS NOT NULL AND ac.prazo < date('now', '-3 hours') AND ac.status IN ('ABERTA', 'EM ANDAMENTO')
            THEN 1 ELSE 0 END AS atrasada,
       CAST(julianday(date(COALESCE(ac.concluido_em, datetime('now', '-3 hours')))) - julianday(date(ac.criado_em)) AS INTEGER) AS aging,
       ac.contencao, ac.evidencia_arquivo, ac.evidencia_arquivos, COALESCE(pc.nome, d.peca) AS peca_nome, d.classe, m.marca
  FROM acao ac
  JOIN defeito d ON d.id = ac.defeito_id
  JOIN auditoria a ON a.id = d.auditoria_id
  JOIN veiculo v ON v.id = a.veiculo_id
  JOIN modelo m ON m.codigo = v.modelo_codigo
  LEFT JOIN peca_catalogo pc ON pc.codigo = d.peca_codigo;
CREATE VIEW v_auditoria AS
SELECT a.id, 'FAI-' || printf('%08d', a.id) AS numero, a.data_auditoria, a.status, a.observacao,
       v.id AS veiculo_id, v.barcode, v.vin, v.modelo_codigo, m.nome_comercial, m.marca, v.cor_codigo,
       CAST(COALESCE(SUM(d.score), 0) AS INTEGER) AS score, COUNT(d.id) AS qtd_defeitos,
       CAST(p.valor_num AS INTEGER) AS meta_score,
       CASE WHEN COALESCE(SUM(d.score), 0) <= p.valor_num THEN 100
            ELSE CAST(ROUND(p.valor_num / SUM(d.score) * 100) AS INTEGER) END AS nota,
       v.fase, a.fecha_em, a.reaberta,
       (SELECT COUNT(*) FROM rascunho_defeito r WHERE r.auditoria_id = a.id AND r.status = 'PENDENTE') AS rascunhos
  FROM auditoria a
  JOIN veiculo v ON v.id = a.veiculo_id
  JOIN modelo m ON m.codigo = v.modelo_codigo
  JOIN parametro p ON p.chave = CASE v.fase WHEN 'SOP' THEN 'meta_score_veiculo' ELSE 'meta_score_' || LOWER(v.fase) END
  LEFT JOIN defeito d ON d.auditoria_id = a.id AND d.ativo = 1
 WHERE a.ativo = 1
 GROUP BY a.id, v.id, m.codigo, p.valor_num;
CREATE VIEW v_defeito AS
SELECT d.id, d.auditoria_id, d.peca, d.peca_codigo, COALESCE(pc.nome, d.peca) AS peca_nome, pc.regiao, d.classe, d.tipo_id,
       d.descricao, d.nota, d.score, d.departamento_codigo, d.posicao, d.foto_caminho, d.ponto_x, d.ponto_y, d.ponto_z,
       d.turno, d.responsavel_nome, d.qualidade_nome, d.responsavel_matricula, d.qualidade_matricula, d.criado_em, a.data_auditoria, 'FAI-' || printf('%08d', a.id) AS numero, a.status AS auditoria_status,
       v.id AS veiculo_id, v.barcode, v.modelo_codigo, v.cor_codigo, m.marca
  FROM defeito d
  JOIN auditoria a ON a.id = d.auditoria_id AND a.ativo = 1
  JOIN veiculo v ON v.id = a.veiculo_id
  JOIN modelo m ON m.codigo = v.modelo_codigo
  LEFT JOIN peca_catalogo pc ON pc.codigo = d.peca_codigo
 WHERE d.ativo = 1;
CREATE VIEW v_medicao AS
SELECT me.id, me.sessao_id, me.caracteristica_id, me.item, me.valor, me.minimo, me.maximo, me.resultado, me.especificacao_id,
       c.processo, c.nome AS caracteristica, c.unidade, s.veiculo_id, s.data_medicao, s.remedicao, v.barcode, v.modelo_codigo,
       me.lado, me.nominal, c.ordem AS caracteristica_ordem, date(s.data_medicao) AS data, s.origem, v.cor_codigo, m.marca,
       es.provisorio AS limite_provisorio
  FROM medicao me
  JOIN caracteristica c ON c.id = me.caracteristica_id
  JOIN sessao_medicao s ON s.id = me.sessao_id AND s.ativo = 1
  JOIN veiculo v ON v.id = s.veiculo_id
  JOIN modelo m ON m.codigo = v.modelo_codigo
  LEFT JOIN especificacao es ON es.id = me.especificacao_id;
CREATE VIEW v_naked AS
SELECT n.id, n.veiculo_id, n.data, n.problema, n.criticidade, n.criado_em, v.barcode, v.modelo_codigo, m.marca
  FROM naked_test n
  JOIN veiculo v ON v.id = n.veiculo_id
  JOIN modelo m ON m.codigo = v.modelo_codigo
 WHERE n.ativo = 1;
CREATE TABLE veiculo (
    id INTEGER PRIMARY KEY AUTOINCREMENT, barcode TEXT NOT NULL UNIQUE, vin TEXT,
    modelo_codigo TEXT NOT NULL REFERENCES modelo(codigo), cor_codigo TEXT REFERENCES cor(codigo),
    fase TEXT NOT NULL DEFAULT 'SOP' CHECK (fase IN ('PP1', 'PP2', 'PP3', 'SOP')),
    ativo INTEGER NOT NULL DEFAULT 1, criado_em TEXT NOT NULL DEFAULT '', criado_por TEXT
);
CREATE INDEX idx_acao_defeito ON acao(defeito_id);
CREATE INDEX idx_acao_evento_acao ON acao_evento(acao_id);
CREATE INDEX idx_auditoria_veiculo ON auditoria(veiculo_id);
CREATE INDEX idx_defeito_auditoria ON defeito(auditoria_id);
CREATE INDEX idx_especificacao_caracteristica ON especificacao(caracteristica_id);
CREATE INDEX idx_hist_tabela_registro ON historico_alteracao(tabela, registro_id);
CREATE INDEX idx_medicao_sessao ON medicao(sessao_id);
CREATE INDEX idx_naked_veiculo ON naked_test(veiculo_id);
CREATE INDEX idx_rascunho_auditoria ON rascunho_defeito(auditoria_id, status);
CREATE INDEX idx_sessao_veiculo ON sessao_medicao(veiculo_id);

-- dbfiles/auditoria/audit.db
CREATE TABLE audit_eventos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts_utc TEXT NOT NULL,
                ts_local TEXT NOT NULL,
                matricula TEXT,
                ip TEXT,
                metodo TEXT,
                endpoint TEXT,
                caminho TEXT,
                consulta TEXT,
                status INTEGER,
                categoria TEXT NOT NULL,
                resultado TEXT NOT NULL,
                detalhe TEXT,
                navegador TEXT);
CREATE INDEX idx_audit_categoria ON audit_eventos (categoria);
CREATE INDEX idx_audit_matricula ON audit_eventos (matricula);
CREATE INDEX idx_audit_resultado ON audit_eventos (resultado);
CREATE INDEX idx_audit_ts_local ON audit_eventos (ts_local);

--  dbfiles/banco_dados/app.db 
CREATE TABLE "BD_Impacto_Body" ("ID" TEXT PRIMARY KEY, "Data" TEXT, "Inspetor" TEXT, "Barcode" TEXT, "Modelo" TEXT, "Barreira" TEXT, "peca" TEXT, "posicao" TEXT, "Problema" TEXT, "estacao" TEXT, "reparo_realizado" TEXT, "Intervalo" TEXT, "Criticidade" TEXT, "__dedupe_key" TEXT);
CREATE TABLE "BD_Impacto_FA" ("Data" TEXT, "Inspetor" TEXT, "vin_barcode" TEXT, "Modelo" TEXT, "Barreira" TEXT, "peca" TEXT, "posicao" TEXT, "Problema" TEXT, "estacao" TEXT, "Reparador" TEXT, "reparo_realizado" TEXT, "descricao_do_reparo" TEXT, "Status" TEXT, "Criticidade" TEXT, "__dedupe_key" TEXT);
CREATE TABLE "BD_Impacto_FAI" ("ID" TEXT PRIMARY KEY, "Data" TEXT, "Inspetor" TEXT, "vin_barcode" TEXT, "Modelo" TEXT, "Barreira" TEXT, "peca" TEXT, "posicao" TEXT, "Problema" TEXT, "estacao" TEXT, "reparo_realizado" TEXT, "Intervalo" TEXT, "Criticidade" TEXT, "__dedupe_key" TEXT);
CREATE TABLE "BD_Impacto_Master" ("Origem" TEXT, "Data" TEXT, "Turno" TEXT, "Inspetor" TEXT, "Barreira" TEXT, "Barcode" TEXT, "Modelo" TEXT, "peca" TEXT, "Problema" TEXT, "posicao" TEXT, "estacao" TEXT, "Criticidade" TEXT, "Status" TEXT, "versao" TEXT, "part_number" TEXT, "part_name" TEXT, "BQR" TEXT, "status_melhoria" TEXT, "BP" TEXT);
CREATE TABLE "BD_Impacto_Master_Map" (
                "Origem" TEXT NOT NULL,
                "source_id" TEXT NOT NULL,
                "master_rowid" INTEGER NOT NULL,
                PRIMARY KEY ("Origem", "source_id"),
                UNIQUE ("master_rowid")
            );
CREATE TABLE "BD_Impacto_PDI" ("Data" TEXT, "Inspetor" TEXT, "vin_barcode" TEXT, "Modelo" TEXT, "Barreira" TEXT, "peca" TEXT, "posicao" TEXT, "Problema" TEXT, "estacao" TEXT, "reparo_realizado" TEXT, "Criticidade" TEXT, "Status" TEXT, "data_liberacao" TEXT, "Bateria" TEXT, "Serial" TEXT, "__dedupe_key" TEXT);
CREATE TABLE "BD_Impacto_Paint" ("Inspetor" TEXT, "Barreira" TEXT, "Barcode" TEXT, "Modelo" TEXT, "Data" TEXT, "peca" TEXT, "posicao" TEXT, "Problema" TEXT, "Resp" TEXT, "Criticidade" TEXT, "__dedupe_key" TEXT);
CREATE TABLE "Master" (
    seq TEXT,
    data_it TEXT,
    predio TEXT,
    aps TEXT,
    titulo_op TEXT,
    part_number TEXT,
    part_name_eng TEXT,
    part_name TEXT,
    versao TEXT,
    estacao TEXT,
    lado TEXT,
    grupo_envio TEXT,
    range TEXT,
    qtd_carro INTEGER,
    imagem_url TEXT,
    grau_peca TEXT
, "marca" TEXT, "carro" TEXT);
CREATE TABLE "_job_model_meta" (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL DEFAULT ''
        );
CREATE TABLE "_job_process_control" (
            table_name TEXT PRIMARY KEY,
            marca TEXT NOT NULL DEFAULT '',
            carro TEXT NOT NULL DEFAULT '',
            versao TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'producao',
            updated_at TEXT NOT NULL DEFAULT '',
            updated_by TEXT NOT NULL DEFAULT ''
        );
CREATE TABLE "_job_process_scope" (
            scope_type TEXT NOT NULL,
            scope_key TEXT NOT NULL,
            marca TEXT NOT NULL DEFAULT '',
            carro TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'producao',
            updated_at TEXT NOT NULL DEFAULT '',
            updated_by TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (scope_type, scope_key)
        );
CREATE TABLE "audit_idms_changan" ("row_id" INTEGER PRIMARY KEY AUTOINCREMENT, "issue_no" TEXT, "QR_No" TEXT, "qr_create_time" TEXT, "QR_ID" TEXT, "Country" TEXT, "kd_factory_name" TEXT, "contract_no" TEXT, "package_batch" TEXT, "new_product_mass_production" TEXT, "kd_type" TEXT, "container_no" TEXT, "problem_description" TEXT, "unit_box_no" TEXT, "pt_no" TEXT, "kd_part_no" TEXT, "part_chinese_name" TEXT, "part_english_name" TEXT, "responsible_unit" TEXT, "vehicle_series" TEXT, "problem_discovery_date" TEXT, "fault_mode" TEXT, "secondary_fault_mode" TEXT, "urgency_level" TEXT, "compensation_mode_division" TEXT, "compensation_mode_logistics_center" TEXT, "disposition_mode" TEXT, "defect_quantity" TEXT, "repair_hours" TEXT, "application_date" TEXT, "supplier_cr_initiated" TEXT, "claim_initiated" TEXT, "process_status" TEXT, "internal_issue_no" TEXT, "current_audit_node" TEXT, "audit_opinion" TEXT, "Version" TEXT);
CREATE TABLE "audit_idms_chery" ("row_id" INTEGER PRIMARY KEY AUTOINCREMENT, "Distributor" TEXT, "Country" TEXT, "requisition_no" TEXT, "shipping_order_number" TEXT, "SaleConfirmationCode" TEXT, "ModelCode" TEXT, "claim_type" TEXT, "claim_accessories_type" TEXT, "emergency_level" TEXT, "method_of_payment" TEXT, "TransportationType" TEXT, "process_result" TEXT, "detailed_description_of_the_claim" TEXT, "whether_to_settle" TEXT, "Arbitration" TEXT, "Status" TEXT, "kdbom_code" TEXT, "kdbom_version" TEXT, "shipping_part_number" TEXT, "english_name_of_shipping_parts" TEXT, "shipping_parts_name" TEXT, "part_number_after_change" TEXT, "change_the_chinese_name_of_the_part" TEXT, "change_the_english_name_of_the_part" TEXT, "number_of_claims" TEXT, "is_it_from_kdbom" TEXT, "whether_sub" TEXT, "vendor_code" TEXT, "estimated_stocking_completion_date" TEXT, "the_end_date_for_stock_preparation" TEXT, "estimated_delivery_date" TEXT, "delivery_date" TEXT, "factory_representative_audit_time" TEXT, "project_manager_review_time" TEXT, "project_support_department_review_time" TEXT, "responsible_unit" TEXT, "responsible_unit_confirm_time" TEXT, "objection_responsible_unit" TEXT, "confirmation_time_of_the_objection_responsible_unit" TEXT, "quality_assurance_department_final_review_time" TEXT, "ultimate_responsibility_unit" TEXT, "audit_opinion_of_the_factory_representative" TEXT, "review_comments_from_the_project_support_department" TEXT, "auditor" TEXT, "ReviewComment" TEXT, "english_audit_opinion" TEXT, "batchno" TEXT, "kd_project_state" TEXT, "ClaimNo" TEXT, "rework_content" TEXT, "number_of_rework_defects" TEXT, "unit_price_of_working_hours" TEXT, "working_hours_price" TEXT, "frame_engine_gearbox" TEXT, "Currency" TEXT, "Remark" TEXT, "whether_it_is_sent_directly_by_the_supplier" TEXT);
CREATE TABLE "bd_impacto_paradas_linha" ("Tipo" TEXT, "Data" TEXT, "Turno" TEXT, "horario" TEXT, "Estacao" TEXT, "Linha" TEXT, "Tempo" TEXT, "responsavel" TEXT, "lider" TEXT, "Descricao" TEXT, "Status" TEXT, "Categoria" TEXT, "Modelo" TEXT, "Part_Number" TEXT, "Part_Name" TEXT, "BQR" TEXT, "Status_Melhoria" TEXT, "BP" TEXT, "__dedupe_key" TEXT);
CREATE TABLE "bd_sqe_lm_reposicao" (row_ID INTEGER PRIMARY KEY AUTOINCREMENT, "BQR" TEXT, "Marca" TEXT, "Tipo" TEXT, "part_number" TEXT, "part_name" TEXT, "Qtde" INTEGER, "DMS" TEXT, "status_dms" TEXT, "Feedback" TEXT);
CREATE TABLE "bd_sqe_lm_reposicao_arquivo" (row_ID INTEGER PRIMARY KEY AUTOINCREMENT, "BQR" TEXT, "Marca" TEXT, "Tipo" TEXT, "part_number" TEXT, "part_name" TEXT, "Qtde" INTEGER, "DMS" TEXT, "status_dms" TEXT, "Feedback" TEXT);
CREATE TABLE bd_testes_dev_mapa_elementos (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    codigo TEXT,
                    nome TEXT NOT NULL,
                    categoria TEXT NOT NULL,
                    cor TEXT NOT NULL,
                    descricao TEXT,
                    geometria TEXT NOT NULL,
                    criado_em TEXT,
                    criado_por TEXT,
                    atualizado_em TEXT,
                    atualizado_por TEXT
                );
CREATE TABLE bd_testes_dev_mapa_meta (chave TEXT PRIMARY KEY, valor TEXT);
CREATE TABLE bd_testes_dev_ppm_marca (
                marca TEXT PRIMARY KEY, pecas_por_veiculo REAL NOT NULL, atualizado_em TEXT, atualizado_por TEXT);
CREATE TABLE bd_testes_dev_ppm_producao (
                marca TEXT NOT NULL, ano INTEGER NOT NULL, mes INTEGER NOT NULL, veiculos INTEGER NOT NULL,
                atualizado_em TEXT, atualizado_por TEXT, PRIMARY KEY (marca, ano, mes));
CREATE TABLE controle_sistema_paginas (
                    endpoint TEXT PRIMARY KEY,
                    modo TEXT NOT NULL DEFAULT 'original',
                    mensagem TEXT NOT NULL DEFAULT '',
                    atualizado_por TEXT NOT NULL DEFAULT '',
                    atualizado_em TEXT NOT NULL DEFAULT ''
                );
CREATE TABLE id_ckd (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        bqr TEXT NOT NULL,
        tipo_id TEXT NOT NULL,
        data TEXT,
        colaborador TEXT,
        marca TEXT,
        modelo TEXT,
        part_number TEXT,
        part_name TEXT,
        qtde INTEGER,
        lote TEXT,
        lote_case TEXT,
        origem TEXT,
        grupo_falha TEXT,
        modo_falha TEXT,
        local_problema TEXT,
        descricao_problema TEXT,
        diferenca_okng TEXT,
        impacto TEXT,
        teste_aba TEXT,
        resultado_aba TEXT,
        contencao TEXT,
        reparo TEXT,
        titulo_concatenado TEXT
    , id_ano INTEGER, ano INTEGER, predio TEXT, created_by TEXT, status_registro TEXT, cancelado_em TEXT, cancelado_por TEXT);
CREATE TABLE id_ckd_arquivo (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        bqr TEXT NOT NULL,
        tipo_id TEXT NOT NULL,
        data TEXT,
        colaborador TEXT,
        marca TEXT,
        modelo TEXT,
        part_number TEXT,
        part_name TEXT,
        qtde INTEGER,
        lote TEXT,
        lote_case TEXT,
        origem TEXT,
        grupo_falha TEXT,
        modo_falha TEXT,
        local_problema TEXT,
        descricao_problema TEXT,
        diferenca_okng TEXT,
        impacto TEXT,
        teste_aba TEXT,
        resultado_aba TEXT,
        contencao TEXT,
        reparo TEXT,
        titulo_concatenado TEXT
    , id_ano INTEGER, ano INTEGER, predio TEXT, created_by TEXT, status_registro TEXT, cancelado_em TEXT, cancelado_por TEXT);
CREATE TABLE id_ckd_sequence (
        ano INTEGER NOT NULL,
        prefix TEXT NOT NULL,
        last_seq INTEGER NOT NULL DEFAULT 0,
        last_id_ano INTEGER NOT NULL DEFAULT 0,
        updated_at TEXT,
        PRIMARY KEY (ano, prefix)
    );
CREATE TABLE "job_changan_c655_comum" (
    seq TEXT,
    data_it TEXT,
    predio TEXT,
    aps TEXT,
    titulo_op TEXT,
    part_number TEXT,
    part_name_eng TEXT,
    part_name TEXT,
    versao TEXT,
    estacao TEXT,
    lado TEXT,
    grupo_envio TEXT,
    range TEXT,
    qtd_carro INTEGER,
    imagem_url TEXT,
    grau_peca TEXT,
    marca TEXT,
    carro TEXT
);
CREATE TABLE "job_changan_c655_lv2" (
    seq TEXT,
    data_it TEXT,
    predio TEXT,
    aps TEXT,
    titulo_op TEXT,
    part_number TEXT,
    part_name_eng TEXT,
    part_name TEXT,
    versao TEXT,
    estacao TEXT,
    lado TEXT,
    grupo_envio TEXT,
    range TEXT,
    qtd_carro INTEGER,
    imagem_url TEXT,
    grau_peca TEXT,
    marca TEXT,
    carro TEXT
);
CREATE TABLE "job_changan_c655_lv4" (
    seq TEXT,
    data_it TEXT,
    predio TEXT,
    aps TEXT,
    titulo_op TEXT,
    part_number TEXT,
    part_name_eng TEXT,
    part_name TEXT,
    versao TEXT,
    estacao TEXT,
    lado TEXT,
    grupo_envio TEXT,
    range TEXT,
    qtd_carro INTEGER,
    imagem_url TEXT,
    grau_peca TEXT,
    marca TEXT,
    carro TEXT
);
CREATE TABLE "job_changan_c928_comum" (
    seq TEXT,
    data_it TEXT,
    predio TEXT,
    aps TEXT,
    titulo_op TEXT,
    part_number TEXT,
    part_name_eng TEXT,
    part_name TEXT,
    versao TEXT,
    estacao TEXT,
    lado TEXT,
    grupo_envio TEXT,
    range TEXT,
    qtd_carro INTEGER,
    imagem_url TEXT,
    grau_peca TEXT,
    marca TEXT,
    carro TEXT
);
CREATE TABLE "job_changan_c928_lv2" (
    seq TEXT,
    data_it TEXT,
    predio TEXT,
    aps TEXT,
    titulo_op TEXT,
    part_number TEXT,
    part_name_eng TEXT,
    part_name TEXT,
    versao TEXT,
    estacao TEXT,
    lado TEXT,
    grupo_envio TEXT,
    range TEXT,
    qtd_carro INTEGER,
    imagem_url TEXT,
    grau_peca TEXT
, "marca" TEXT, "carro" TEXT);
CREATE TABLE "job_changan_c928_lv4" (
    seq TEXT,
    data_it TEXT,
    predio TEXT,
    aps TEXT,
    titulo_op TEXT,
    part_number TEXT,
    part_name_eng TEXT,
    part_name TEXT,
    versao TEXT,
    estacao TEXT,
    lado TEXT,
    grupo_envio TEXT,
    range TEXT,
    qtd_carro INTEGER,
    imagem_url TEXT,
    grau_peca TEXT
, "marca" TEXT, "carro" TEXT);
CREATE TABLE "job_changan_nc" (
    seq TEXT,
    data_it TEXT,
    predio TEXT,
    aps TEXT,
    titulo_op TEXT,
    part_number TEXT,
    part_name_eng TEXT,
    part_name TEXT,
    versao TEXT,
    estacao TEXT,
    lado TEXT,
    grupo_envio TEXT,
    range TEXT,
    qtd_carro INTEGER,
    imagem_url TEXT,
    grau_peca TEXT
, "marca" TEXT, "carro" TEXT);
CREATE TABLE "job_changan_s202_comum" (
    seq TEXT,
    data_it TEXT,
    predio TEXT,
    aps TEXT,
    titulo_op TEXT,
    part_number TEXT,
    part_name_eng TEXT,
    part_name TEXT,
    versao TEXT,
    estacao TEXT,
    lado TEXT,
    grupo_envio TEXT,
    range TEXT,
    qtd_carro INTEGER,
    imagem_url TEXT,
    grau_peca TEXT
, "marca" TEXT, "carro" TEXT);
CREATE TABLE "job_changan_s202_lv2" (
    seq TEXT,
    data_it TEXT,
    predio TEXT,
    aps TEXT,
    titulo_op TEXT,
    part_number TEXT,
    part_name_eng TEXT,
    part_name TEXT,
    versao TEXT,
    estacao TEXT,
    lado TEXT,
    grupo_envio TEXT,
    range TEXT,
    qtd_carro INTEGER,
    imagem_url TEXT,
    grau_peca TEXT
, "marca" TEXT, "carro" TEXT);
CREATE TABLE "job_changan_s202_lv4" (
    seq TEXT,
    data_it TEXT,
    predio TEXT,
    aps TEXT,
    titulo_op TEXT,
    part_number TEXT,
    part_name_eng TEXT,
    part_name TEXT,
    versao TEXT,
    estacao TEXT,
    lado TEXT,
    grupo_envio TEXT,
    range TEXT,
    qtd_carro INTEGER,
    imagem_url TEXT,
    grau_peca TEXT
, "marca" TEXT, "carro" TEXT);
CREATE TABLE "job_chery_nc" (
    seq TEXT,
    data_it TEXT,
    predio TEXT,
    aps TEXT,
    titulo_op TEXT,
    part_number TEXT,
    part_name_eng TEXT,
    part_name TEXT,
    versao TEXT,
    estacao TEXT,
    lado TEXT,
    grupo_envio TEXT,
    range TEXT,
    qtd_carro INTEGER,
    imagem_url TEXT,
    grau_peca TEXT
, "marca" TEXT, "carro" TEXT);
CREATE TABLE "job_chery_tiggo5_T19_48V_ADAS" (
    seq TEXT,
    data_it TEXT,
    predio TEXT,
    aps TEXT,
    titulo_op TEXT,
    part_number TEXT,
    part_name_eng TEXT,
    part_name TEXT,
    versao TEXT,
    estacao TEXT,
    lado TEXT,
    grupo_envio TEXT,
    range TEXT,
    qtd_carro INTEGER,
    imagem_url TEXT,
    grau_peca TEXT
, "marca" TEXT, "carro" TEXT);
CREATE TABLE "job_chery_tiggo5_T19_FL2" (
    seq TEXT,
    data_it TEXT,
    predio TEXT,
    aps TEXT,
    titulo_op TEXT,
    part_number TEXT,
    part_name_eng TEXT,
    part_name TEXT,
    versao TEXT,
    estacao TEXT,
    lado TEXT,
    grupo_envio TEXT,
    range TEXT,
    qtd_carro INTEGER,
    imagem_url TEXT,
    grau_peca TEXT,
    marca TEXT,
    carro TEXT
);
CREATE TABLE "job_chery_tiggo5_T19_ICE_HC" (
    seq TEXT,
    data_it TEXT,
    predio TEXT,
    aps TEXT,
    titulo_op TEXT,
    part_number TEXT,
    part_name_eng TEXT,
    part_name TEXT,
    versao TEXT,
    estacao TEXT,
    lado TEXT,
    grupo_envio TEXT,
    range TEXT,
    qtd_carro INTEGER,
    imagem_url TEXT,
    grau_peca TEXT
, "marca" TEXT, "carro" TEXT);
CREATE TABLE "job_chery_tiggo5_T19_ICE_LC" (
    seq TEXT,
    data_it TEXT,
    predio TEXT,
    aps TEXT,
    titulo_op TEXT,
    part_number TEXT,
    part_name_eng TEXT,
    part_name TEXT,
    versao TEXT,
    estacao TEXT,
    lado TEXT,
    grupo_envio TEXT,
    range TEXT,
    qtd_carro INTEGER,
    imagem_url TEXT,
    grau_peca TEXT
, "marca" TEXT, "carro" TEXT);
CREATE TABLE "job_chery_tiggo7_T1E_48V_ADAS" (
    seq TEXT,
    data_it TEXT,
    predio TEXT,
    aps TEXT,
    titulo_op TEXT,
    part_number TEXT,
    part_name_eng TEXT,
    part_name TEXT,
    versao TEXT,
    estacao TEXT,
    lado TEXT,
    grupo_envio TEXT,
    range TEXT,
    qtd_carro INTEGER,
    imagem_url TEXT,
    grau_peca TEXT
, "marca" TEXT, "carro" TEXT);
CREATE TABLE "job_chery_tiggo7_T1E_ADAS" (
    seq TEXT,
    data_it TEXT,
    predio TEXT,
    aps TEXT,
    titulo_op TEXT,
    part_number TEXT,
    part_name_eng TEXT,
    part_name TEXT,
    versao TEXT,
    estacao TEXT,
    lado TEXT,
    grupo_envio TEXT,
    range TEXT,
    qtd_carro INTEGER,
    imagem_url TEXT,
    grau_peca TEXT
, "marca" TEXT, "carro" TEXT);
CREATE TABLE "job_chery_tiggo7_T1E_ICE_LC" (
    seq TEXT,
    data_it TEXT,
    predio TEXT,
    aps TEXT,
    titulo_op TEXT,
    part_number TEXT,
    part_name_eng TEXT,
    part_name TEXT,
    versao TEXT,
    estacao TEXT,
    lado TEXT,
    grupo_envio TEXT,
    range TEXT,
    qtd_carro INTEGER,
    imagem_url TEXT,
    grau_peca TEXT
, "marca" TEXT, "carro" TEXT);
CREATE TABLE "job_chery_tiggo7_T1E_MY-ADAS" (
    seq TEXT,
    data_it TEXT,
    predio TEXT,
    aps TEXT,
    titulo_op TEXT,
    part_number TEXT,
    part_name_eng TEXT,
    part_name TEXT,
    versao TEXT,
    estacao TEXT,
    lado TEXT,
    grupo_envio TEXT,
    range TEXT,
    qtd_carro INTEGER,
    imagem_url TEXT,
    grau_peca TEXT,
    marca TEXT,
    carro TEXT
);
CREATE TABLE "job_chery_tiggo7_T1E_MY-LC" (
    seq TEXT,
    data_it TEXT,
    predio TEXT,
    aps TEXT,
    titulo_op TEXT,
    part_number TEXT,
    part_name_eng TEXT,
    part_name TEXT,
    versao TEXT,
    estacao TEXT,
    lado TEXT,
    grupo_envio TEXT,
    range TEXT,
    qtd_carro INTEGER,
    imagem_url TEXT,
    grau_peca TEXT,
    marca TEXT,
    carro TEXT
);
CREATE TABLE "job_chery_tiggo8_T18_FL3" (
    seq TEXT,
    data_it TEXT,
    predio TEXT,
    aps TEXT,
    titulo_op TEXT,
    part_number TEXT,
    part_name_eng TEXT,
    part_name TEXT,
    versao TEXT,
    estacao TEXT,
    lado TEXT,
    grupo_envio TEXT,
    range TEXT,
    qtd_carro INTEGER,
    imagem_url TEXT,
    grau_peca TEXT
, "marca" TEXT, "carro" TEXT);
CREATE TABLE "job_hyundai_hr_HR_D984" (
    seq TEXT,
    data_it TEXT,
    predio TEXT,
    aps TEXT,
    titulo_op TEXT,
    part_number TEXT,
    part_name_eng TEXT,
    part_name TEXT,
    versao TEXT,
    estacao TEXT,
    lado TEXT,
    grupo_envio TEXT,
    range TEXT,
    qtd_carro INTEGER,
    imagem_url TEXT,
    grau_peca TEXT
, "marca" TEXT, "carro" TEXT);
CREATE TABLE "job_hyundai_hr_HR_DBLE" (
    seq TEXT,
    data_it TEXT,
    predio TEXT,
    aps TEXT,
    titulo_op TEXT,
    part_number TEXT,
    part_name_eng TEXT,
    part_name TEXT,
    versao TEXT,
    estacao TEXT,
    lado TEXT,
    grupo_envio TEXT,
    range TEXT,
    qtd_carro INTEGER,
    imagem_url TEXT,
    grau_peca TEXT
, "marca" TEXT, "carro" TEXT);
CREATE TABLE "job_hyundai_nc" (
    seq TEXT,
    data_it TEXT,
    predio TEXT,
    aps TEXT,
    titulo_op TEXT,
    part_number TEXT,
    part_name_eng TEXT,
    part_name TEXT,
    versao TEXT,
    estacao TEXT,
    lado TEXT,
    grupo_envio TEXT,
    range TEXT,
    qtd_carro INTEGER,
    imagem_url TEXT,
    grau_peca TEXT
, "marca" TEXT, "carro" TEXT);
CREATE TABLE "job_hyundai_tucson_TL_FLPE" (
    seq TEXT,
    data_it TEXT,
    predio TEXT,
    aps TEXT,
    titulo_op TEXT,
    part_number TEXT,
    part_name_eng TEXT,
    part_name TEXT,
    versao TEXT,
    estacao TEXT,
    lado TEXT,
    grupo_envio TEXT,
    range TEXT,
    qtd_carro INTEGER,
    imagem_url TEXT,
    grau_peca TEXT
, "marca" TEXT, "carro" TEXT);
CREATE TABLE "job_nc_changan" (
    seq TEXT,
    data_it TEXT,
    predio TEXT,
    aps TEXT,
    titulo_op TEXT,
    part_number TEXT,
    part_name_eng TEXT,
    part_name TEXT,
    versao TEXT,
    estacao TEXT,
    lado TEXT,
    grupo_envio TEXT,
    range TEXT,
    qtd_carro INTEGER,
    imagem_url TEXT,
    grau_peca TEXT
, "marca" TEXT, "carro" TEXT);
CREATE TABLE "job_nc_chery" (
    seq TEXT,
    data_it TEXT,
    predio TEXT,
    aps TEXT,
    titulo_op TEXT,
    part_number TEXT,
    part_name_eng TEXT,
    part_name TEXT,
    versao TEXT,
    estacao TEXT,
    lado TEXT,
    grupo_envio TEXT,
    range TEXT,
    qtd_carro INTEGER,
    imagem_url TEXT,
    grau_peca TEXT
, "marca" TEXT, "carro" TEXT);
CREATE TABLE pecas_caoa (
	id INTEGER NOT NULL, 
	seq TEXT, 
	data_it TEXT, 
	predio TEXT, 
	aps TEXT, 
	titulo_op TEXT, 
	part_number TEXT, 
	part_name_eng TEXT, 
	part_name TEXT, 
	versao TEXT, 
	estacao TEXT, 
	lado TEXT, 
	grupo_envio TEXT, 
	range TEXT, 
	qtd_carro TEXT, 
	imagem_url TEXT, 
	grau_peca TEXT, 
	PRIMARY KEY (id)
);
CREATE TABLE pendencias_sqe (
  bqr TEXT PRIMARY KEY,
  tipo_pendencia TEXT,
  comentario TEXT,
  colaborador TEXT,
  status TEXT,
  data_abertura TEXT,
  data_fechamento TEXT
, item_pendencia TEXT, pendencias_json TEXT);
CREATE TABLE relatorios_status (
                rid INTEGER PRIMARY KEY,
                generated_at TEXT,
                generated_count INTEGER NOT NULL DEFAULT 0,
                downloaded_at TEXT,
                downloaded_count INTEGER NOT NULL DEFAULT 0
            );
CREATE UNIQUE INDEX "idx_audit_idms_changan_issue_no_unique" ON "audit_idms_changan" (TRIM("issue_no")) WHERE TRIM(COALESCE("issue_no", "")) <> "";
CREATE UNIQUE INDEX "idx_audit_idms_chery_requisition_no_unique" ON "audit_idms_chery" (TRIM("requisition_no")) WHERE TRIM(COALESCE("requisition_no", "")) <> "";
CREATE UNIQUE INDEX "idx_audit_idms_chery_requisition_unique" ON "audit_idms_chery" (TRIM("requisition_no")) WHERE TRIM(COALESCE("requisition_no", "")) <> "";
CREATE UNIQUE INDEX "idx_bdimpactobody_dedupe" ON "BD_Impacto_Body" (COALESCE("__dedupe_key", ""));
CREATE UNIQUE INDEX "idx_bdimpactofa_dedupe" ON "BD_Impacto_FA" (COALESCE("__dedupe_key", ""));
CREATE UNIQUE INDEX "idx_bdimpactofai_dedupe" ON "BD_Impacto_FAI" (COALESCE("__dedupe_key", ""));
CREATE UNIQUE INDEX "idx_bdimpactopaint_dedupe" ON "BD_Impacto_Paint" (COALESCE("__dedupe_key", ""));
CREATE UNIQUE INDEX "idx_bdimpactopdi_dedupe" ON "BD_Impacto_PDI" (COALESCE("__dedupe_key", ""));
CREATE INDEX idx_controle_sistema_paginas_modo ON controle_sistema_paginas(modo);
CREATE INDEX "idx_impacto_master_barcode" ON "BD_Impacto_Master" ("Barcode");
CREATE INDEX "idx_impacto_master_bqr" ON "BD_Impacto_Master" ("BQR");
CREATE INDEX "idx_impacto_master_origem" ON "BD_Impacto_Master" ("Origem");
CREATE UNIQUE INDEX "idx_impacto_paradas_linha_dedupe" ON "bd_impacto_paradas_linha" ("__dedupe_key");

--  dbfiles/body_shop/app.db 
CREATE TABLE bd_body_retrabalho (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                display_id TEXT,
                marca TEXT,
                modelo TEXT,
                part_number TEXT,
                part_name TEXT,
                problema TEXT,
                atividade TEXT,
                code TEXT,
                tempo TEXT,
                predio TEXT,
                observacao TEXT,
                status TEXT DEFAULT 'ATIVO',
                created_at TEXT,
                updated_at TEXT
            );

--  dbfiles/core/app.db 
CREATE TABLE _usuarios_meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL DEFAULT ''
        );
CREATE TABLE bd_chamados (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tipo TEXT NOT NULL DEFAULT 'MELHORIA',
                    prioridade TEXT NOT NULL DEFAULT 'MEDIA',
                    status TEXT NOT NULL DEFAULT 'ABERTO',
                    titulo TEXT NOT NULL DEFAULT '',
                    descricao TEXT NOT NULL DEFAULT '',
                    area TEXT NOT NULL DEFAULT '',
                    solicitante TEXT NOT NULL DEFAULT '',
                    solicitante_nome TEXT NOT NULL DEFAULT '',
                    solicitante_setor TEXT NOT NULL DEFAULT '',
                    aberto_em TEXT NOT NULL DEFAULT '',
                    previsao_fim TEXT NOT NULL DEFAULT '',
                    resposta TEXT NOT NULL DEFAULT '',
                    atualizado_em TEXT NOT NULL DEFAULT '',
                    atualizado_por TEXT NOT NULL DEFAULT '',
                    finalizado_em TEXT NOT NULL DEFAULT ''
                , status_anterior TEXT NOT NULL DEFAULT '', pedido_info TEXT NOT NULL DEFAULT '', respondido_em TEXT NOT NULL DEFAULT '', aberto_por TEXT NOT NULL DEFAULT '', aberto_por_nome TEXT NOT NULL DEFAULT '');
CREATE TABLE bd_chamados_anexos (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chamado_id INTEGER NOT NULL,
                    historico_id INTEGER NOT NULL DEFAULT 0,
                    nome_original TEXT NOT NULL DEFAULT '',
                    arquivo TEXT NOT NULL DEFAULT '',
                    mime TEXT NOT NULL DEFAULT '',
                    tamanho INTEGER NOT NULL DEFAULT 0,
                    enviado_por TEXT NOT NULL DEFAULT '',
                    enviado_em TEXT NOT NULL DEFAULT ''
                );
CREATE TABLE bd_chamados_historico (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chamado_id INTEGER NOT NULL,
                    evento TEXT NOT NULL DEFAULT '',
                    detalhe TEXT NOT NULL DEFAULT '',
                    por TEXT NOT NULL DEFAULT '',
                    em TEXT NOT NULL DEFAULT ''
                );
CREATE TABLE bd_chamados_leitura (
                    chamado_id INTEGER NOT NULL,
                    usuario TEXT NOT NULL,
                    visto_ate INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (chamado_id, usuario)
                );
CREATE TABLE capacidades_semeadas (chave TEXT PRIMARY KEY);
CREATE TABLE cargo_acessos (
            cargo TEXT NOT NULL,
            sistema TEXT NOT NULL,
            menu TEXT NOT NULL,
            pagina TEXT NOT NULL,
            visualizar INTEGER DEFAULT 0,
            interagir INTEGER DEFAULT 0,
            PRIMARY KEY (cargo, sistema, menu, pagina)
        );
CREATE TABLE catalogo_cargo (valor TEXT PRIMARY KEY, rotulo TEXT NOT NULL, ordem INTEGER NOT NULL DEFAULT 0, ativo INTEGER NOT NULL DEFAULT 1);
CREATE TABLE catalogo_estacao (estacao TEXT NOT NULL, setor TEXT NOT NULL, ordem INTEGER NOT NULL DEFAULT 0, ativo INTEGER NOT NULL DEFAULT 1, PRIMARY KEY (estacao, setor));
CREATE TABLE catalogo_setor (valor TEXT PRIMARY KEY, rotulo TEXT NOT NULL, ordem INTEGER NOT NULL DEFAULT 0, ativo INTEGER NOT NULL DEFAULT 1);
CREATE TABLE estacao_acessos (
            estacao TEXT NOT NULL,
            sistema TEXT NOT NULL,
            menu TEXT NOT NULL,
            pagina TEXT NOT NULL,
            visualizar INTEGER DEFAULT 0,
            interagir INTEGER DEFAULT 0,
            PRIMARY KEY (estacao, sistema, menu, pagina)
        );
CREATE TABLE global_acessos (
                    sistema TEXT NOT NULL,
                    menu TEXT NOT NULL,
                    pagina TEXT NOT NULL,
                    visualizar INTEGER DEFAULT 0,
                    interagir INTEGER DEFAULT 0,
                    PRIMARY KEY (sistema, menu, pagina)
                );
CREATE TABLE job_carros (
	seq INTEGER NOT NULL, 
	data_it VARCHAR(50) NOT NULL, 
	predio VARCHAR(100) NOT NULL, 
	aps VARCHAR(100) NOT NULL, 
	titulo_op VARCHAR(200) NOT NULL, 
	part_number VARCHAR(100) NOT NULL, 
	part_name_eng VARCHAR(200) NOT NULL, 
	part_name VARCHAR(200) NOT NULL, 
	versao VARCHAR(50) NOT NULL, 
	estacao VARCHAR(100) NOT NULL, 
	lado VARCHAR(50) NOT NULL, 
	grupo_envio VARCHAR(100) NOT NULL, 
	range VARCHAR(100) NOT NULL, 
	qtd_carro INTEGER NOT NULL, 
	imagem_url VARCHAR(500), 
	grau_peca VARCHAR(50) NOT NULL, 
	PRIMARY KEY (seq)
);
CREATE TABLE "legado_nivel_acessos" (
            nivel TEXT NOT NULL,
            sistema TEXT NOT NULL,
            menu TEXT NOT NULL,
            pagina TEXT NOT NULL,
            visualizar INTEGER DEFAULT 0,
            interagir INTEGER DEFAULT 0,
            PRIMARY KEY (nivel, sistema, menu, pagina)
        );
CREATE TABLE "legado_setor_nivel_acessos" (
            setor TEXT NOT NULL,
            nivel TEXT NOT NULL,
            sistema TEXT NOT NULL,
            menu TEXT NOT NULL,
            pagina TEXT NOT NULL,
            visualizar INTEGER DEFAULT 0,
            interagir INTEGER DEFAULT 0,
            PRIMARY KEY (setor, nivel, sistema, menu, pagina)
        );
CREATE TABLE password_reset_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            protocol_code TEXT UNIQUE,
            requester_user_id INTEGER NOT NULL,
            requester_username TEXT NOT NULL,
            requester_name TEXT,
            requester_setor TEXT,
            requester_nivel TEXT,
            request_reason TEXT,
            status TEXT NOT NULL DEFAULT 'PENDENTE',
            decision_type TEXT,
            decision_notes TEXT,
            decided_by_user_id INTEGER,
            decided_by_username TEXT,
            requested_at TEXT DEFAULT (datetime('now')),
            decided_at TEXT,
            reset_token TEXT,
            reset_expires_at TEXT,
            reset_used_at TEXT, requester_cargo TEXT,
            FOREIGN KEY(requester_user_id) REFERENCES users(id)
        );
CREATE TABLE password_resets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            token TEXT UNIQUE NOT NULL,
            expires_at TEXT NOT NULL,
            used_at TEXT,
            created_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY(user_id) REFERENCES users(id)
        );
CREATE TABLE setor_cargo_acessos (
            setor TEXT NOT NULL,
            cargo TEXT NOT NULL,
            sistema TEXT NOT NULL,
            menu TEXT NOT NULL,
            pagina TEXT NOT NULL,
            visualizar INTEGER DEFAULT 0,
            interagir INTEGER DEFAULT 0,
            PRIMARY KEY (setor, cargo, sistema, menu, pagina)
        );
CREATE TABLE testes_dev_detection_feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            username TEXT,
            query_signature TEXT NOT NULL,
            query_bqr TEXT,
            match_bqr TEXT,
            match_source TEXT,
            score INTEGER,
            verdict TEXT NOT NULL,
            notes TEXT,
            payload_json TEXT
        );
CREATE TRIGGER trg_usuarios_set_colaborador_after_insert
        AFTER INSERT ON usuarios
        BEGIN
            UPDATE usuarios
               SET Colaborador = printf('%06d', NEW.Matricula) || ' - ' || COALESCE(NEW.Nome, '')
             WHERE rowid = NEW.rowid;
        END;
CREATE TRIGGER trg_usuarios_set_colaborador_after_update
        AFTER UPDATE OF Nome, Matricula ON usuarios
        BEGIN
            UPDATE usuarios
               SET Colaborador = printf('%06d', NEW.Matricula) || ' - ' || COALESCE(NEW.Nome, '')
             WHERE rowid = NEW.rowid;
        END;
CREATE TABLE user (
	id INTEGER NOT NULL, 
	username VARCHAR(80) NOT NULL, 
	password_hash VARCHAR(128) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (username)
);
CREATE TABLE user_access_daily (
                    matricula INTEGER NOT NULL,
                    dia TEXT NOT NULL,
                    logins INTEGER NOT NULL DEFAULT 0,
                    hits INTEGER NOT NULL DEFAULT 0,
                    first_seen TEXT,
                    last_seen TEXT,
                    PRIMARY KEY (matricula, dia)
                );
CREATE TABLE user_sessions (
            matricula INTEGER PRIMARY KEY,
            nome TEXT,
            setor TEXT,
            cargo TEXT,
            nivel TEXT,
            since TEXT,
            last_seen TEXT,
            ip TEXT
        , sistema TEXT, pagina TEXT, caminho TEXT, estacao TEXT);
CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL
        , password_reset_required INTEGER NOT NULL DEFAULT 0, password_reviewed_hash TEXT);
CREATE TABLE usuario_acessos (
            matricula INTEGER NOT NULL,
            sistema TEXT NOT NULL,
            menu TEXT NOT NULL,
            pagina TEXT NOT NULL,
            visualizar INTEGER DEFAULT 0,
            interagir INTEGER DEFAULT 0,
            PRIMARY KEY (matricula, sistema, menu, pagina)
        );
CREATE TABLE usuario_notificacoes_desativadas (
            matricula INTEGER NOT NULL,
            chave TEXT NOT NULL,
            PRIMARY KEY (matricula, chave)
        );
CREATE TABLE usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            Nome TEXT,
            Matricula INTEGER UNIQUE,
            Senha TEXT,
            Setor TEXT,
            Cargo TEXT,
            Nivel_User TEXT,
            Colaborador TEXT
        , Turno TEXT, Estacao TEXT, Email TEXT, Estacao_legado TEXT);
CREATE INDEX idx_bd_chamados_aberto_por ON bd_chamados(aberto_por);
CREATE INDEX idx_bd_chamados_anexos_chamado ON bd_chamados_anexos(chamado_id);
CREATE INDEX idx_bd_chamados_historico_chamado ON bd_chamados_historico(chamado_id);
CREATE INDEX idx_bd_chamados_solicitante ON bd_chamados(solicitante);
CREATE INDEX idx_bd_chamados_status ON bd_chamados(status);
CREATE INDEX idx_cargo_acessos_cargo
            ON cargo_acessos(cargo)
        ;
CREATE INDEX idx_detection_feedback_pair
        ON testes_dev_detection_feedback(query_signature, match_bqr)
        ;
CREATE INDEX idx_nivel_acessos_nivel
            ON "legado_nivel_acessos"(nivel)
        ;
CREATE INDEX idx_password_reset_requests_requester ON password_reset_requests(requester_user_id);
CREATE INDEX idx_password_reset_requests_status ON password_reset_requests(status);
CREATE INDEX idx_password_reset_requests_token ON password_reset_requests(reset_token);
CREATE INDEX idx_password_resets_token ON password_resets(token);
CREATE INDEX idx_password_resets_user_id ON password_resets(user_id);
CREATE INDEX idx_setor_cargo_acessos_scope
            ON setor_cargo_acessos(setor, cargo)
        ;
CREATE INDEX idx_setor_nivel_acessos_scope
            ON "legado_setor_nivel_acessos"(setor, nivel)
        ;
CREATE INDEX idx_user_access_daily_dia ON user_access_daily(dia);
CREATE INDEX idx_user_sessions_last_seen
            ON user_sessions(last_seen)
        ;
CREATE INDEX idx_usuario_acessos_matricula
            ON usuario_acessos(matricula)
        ;

--  dbfiles/financeiro/app.db 
CREATE TABLE "bd_pecas_sb1" ("Produto" TEXT, "Desc_Produto" TEXT, "Tipo" TEXT, "Unidade" TEXT, "Desc_Tipo" TEXT, "Armazem" TEXT, "Grupo" TEXT, "Aliq_ICMS" REAL, "Descricao_Grupo" TEXT, "Aliq_ISS" REAL, "NCM" TEXT, "Aliq_IPI" REAL);
CREATE TABLE "bd_pecas_sb9" ("Produto" TEXT, "Valor_Unitario" REAL);
CREATE TABLE financeiro_cotacao_dolar (
                    quote_date TEXT PRIMARY KEY,
                    usd_brl_rate REAL NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT '',
                    updated_by TEXT NOT NULL DEFAULT ''
                );
CREATE TABLE financeiro_custom_clearance_costs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    lote_claim TEXT NOT NULL,
                    bl_hawb TEXT NOT NULL DEFAULT '',
                    tax_ii REAL NOT NULL DEFAULT 0,
                    tax_antidumping REAL NOT NULL DEFAULT 0,
                    tax_siscomex_di REAL NOT NULL DEFAULT 0,
                    clearance_dta REAL NOT NULL DEFAULT 0,
                    clearance_cargo_agent REAL NOT NULL DEFAULT 0,
                    clearance_di REAL NOT NULL DEFAULT 0,
                    clearance_capatazia REAL NOT NULL DEFAULT 0,
                    storage_di REAL NOT NULL DEFAULT 0,
                    frete_santos_ps REAL NOT NULL DEFAULT 0,
                    frete_ps_caoa REAL NOT NULL DEFAULT 0,
                    total_brl REAL NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL DEFAULT '',
                    created_by TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL DEFAULT '',
                    updated_by TEXT NOT NULL DEFAULT ''
                , brand TEXT NOT NULL DEFAULT 'CHERY');
CREATE TABLE financeiro_custos_padrao (
                    brand TEXT NOT NULL,
                    cost_type TEXT NOT NULL,
                    standard_cost REAL NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL DEFAULT '',
                    updated_by TEXT NOT NULL DEFAULT '',
                    PRIMARY KEY (brand, cost_type)
                );
CREATE TABLE financeiro_line_stop_monthly_inputs (
                    brand TEXT NOT NULL,
                    year INTEGER NOT NULL,
                    month INTEGER NOT NULL,
                    ggf_cost REAL NOT NULL DEFAULT 0,
                    mo_cost REAL NOT NULL DEFAULT 0,
                    ttl_produced INTEGER NOT NULL DEFAULT 0,
                    ttl_work_seconds INTEGER NOT NULL DEFAULT 0,
                    produce_meta INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL DEFAULT '',
                    updated_by TEXT NOT NULL DEFAULT '',
                    PRIMARY KEY (brand, year, month)
                );
CREATE TABLE financeiro_scrap_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    bqrc TEXT NOT NULL COLLATE NOCASE UNIQUE,
                    data_scrap TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT '',
                    created_by TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL DEFAULT '',
                    updated_by TEXT NOT NULL DEFAULT ''
                );
CREATE TABLE financeiro_scrap_settings (
                    brand TEXT PRIMARY KEY,
                    aliquota_icms REAL NOT NULL DEFAULT 0,
                    aliquota_cofins REAL NOT NULL DEFAULT 0,
                    aliquota_pis REAL NOT NULL DEFAULT 0,
                    quote_date TEXT NOT NULL DEFAULT '',
                    usd_brl_rate REAL NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL DEFAULT '',
                    updated_by TEXT NOT NULL DEFAULT ''
                );
CREATE INDEX idx_financeiro_custom_clearance_costs_bl ON financeiro_custom_clearance_costs (bl_hawb);
CREATE INDEX idx_financeiro_custom_clearance_costs_brand_lote ON financeiro_custom_clearance_costs (brand, lote_claim);
CREATE INDEX idx_financeiro_custom_clearance_costs_lote ON financeiro_custom_clearance_costs (lote_claim);
CREATE INDEX idx_financeiro_scrap_items_data ON financeiro_scrap_items(data_scrap);

--  dbfiles/fqe/app.db 
CREATE TABLE bd_estoque_cbus ("id_cbu" TEXT PRIMARY KEY, "part_number" TEXT NOT NULL, "part_name" TEXT, "qtd" INTEGER NOT NULL DEFAULT 0, "data_entrada" TEXT, "endereco" TEXT, "observacao" TEXT);
CREATE TABLE bd_estoque_cbus_enderecos (localizacao_id INTEGER PRIMARY KEY AUTOINCREMENT, "id_cbu" TEXT NOT NULL, "endereco" TEXT NOT NULL DEFAULT '', "quantidade" INTEGER NOT NULL DEFAULT 0, "atualizado_em" TEXT);
CREATE TABLE bd_estoque_cbus_movimentacoes (movimento_id INTEGER PRIMARY KEY AUTOINCREMENT, "id_cbu" TEXT NOT NULL, "tipo" TEXT NOT NULL, "motivo" TEXT, "quantidade" INTEGER NOT NULL DEFAULT 0, "carro" TEXT, "modelo" TEXT, "part_number" TEXT, "part_name" TEXT, "endereco" TEXT, "observacao" TEXT, "data_movimentacao" TEXT, "usuario" TEXT, "endereco_origem" TEXT, "endereco_destino" TEXT);
CREATE TABLE bd_fqe_campanhas (
                    id_campanha TEXT PRIMARY KEY,
                    carro TEXT NOT NULL,
                    versao TEXT NOT NULL,
                    problema TEXT NOT NULL,
                    criado_em TEXT NOT NULL,
                    criado_por TEXT
                );
CREATE TABLE bd_fqe_campanhas_lancamentos (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    id_campanha TEXT NOT NULL,
                    vin TEXT NOT NULL,
                    resultado TEXT NOT NULL,
                    resultado_anterior TEXT,
                    observacao TEXT,
                    lancado_em TEXT NOT NULL,
                    lancado_por TEXT
                );
CREATE TABLE bd_fqe_campanhas_vins (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    id_campanha TEXT NOT NULL,
                    vin TEXT NOT NULL,
                    resultado TEXT NOT NULL DEFAULT '',
                    observacao TEXT,
                    lancado_em TEXT,
                    lancado_por TEXT,
                    UNIQUE (id_campanha, vin)
                );
CREATE TABLE "job_fqe_avatr_cbu" ("part_number" TEXT, "part_name" TEXT, "part_name_eng" TEXT, "qtd_carro" INTEGER, "carro" TEXT, "versao" TEXT, "marca" TEXT);
CREATE TABLE "job_fqe_c655_phev" ("part_number" TEXT, "part_name" TEXT, "part_name_eng" TEXT, "qtd_carro" INTEGER, "carro" TEXT, "versao" TEXT, "marca" TEXT);
CREATE TABLE "job_fqe_m1d_cbu" ("part_number" TEXT, "part_name" TEXT, "part_name_eng" TEXT, "qtd_carro" INTEGER, "carro" TEXT, "versao" TEXT, "marca" TEXT);
CREATE TABLE "job_fqe_master" ("part_number" TEXT, "part_name" TEXT, "part_name_eng" TEXT, "qtd_carro" INTEGER, "carro" TEXT, "versao" TEXT, "marca" TEXT);
CREATE TABLE "job_fqe_t18_fl4phev" ("part_number" TEXT, "part_name" TEXT, "part_name_eng" TEXT, "qtd_carro" INTEGER, "carro" TEXT, "versao" TEXT, "marca" TEXT);
CREATE TABLE "job_fqe_t1e_24lphev" ("part_number" TEXT, "part_name" TEXT, "part_name_eng" TEXT, "qtd_carro" INTEGER, "carro" TEXT, "versao" TEXT, "marca" TEXT);
CREATE TABLE solicitacao_pecas_cbu ("part_number" TEXT, "part_name" TEXT, "part_name_eng" TEXT, "quantidade" INTEGER, "versao" TEXT, "vin_cbu" TEXT, "pedido_no" TEXT, "nota_fiscal" TEXT, "descricao_problema" TEXT, "status_pedido" TEXT, "data_solicitacao" TEXT, "data_chegada_pedido" TEXT, "observacao" TEXT, "model_cbu" TEXT);
CREATE UNIQUE INDEX idx_bd_estoque_cbus_endereco ON bd_estoque_cbus_enderecos (id_cbu, endereco COLLATE NOCASE);
CREATE INDEX idx_bd_estoque_cbus_endereco_busca ON bd_estoque_cbus_enderecos (endereco COLLATE NOCASE);
CREATE UNIQUE INDEX idx_bd_estoque_cbus_id ON bd_estoque_cbus (id_cbu);
CREATE INDEX idx_bd_estoque_cbus_mov_id ON bd_estoque_cbus_movimentacoes (id_cbu, movimento_id);
CREATE INDEX idx_bd_estoque_cbus_part_number ON bd_estoque_cbus (part_number);
CREATE INDEX idx_bd_fqe_campanhas_lancamentos_campanha ON bd_fqe_campanhas_lancamentos(id_campanha, vin);
CREATE INDEX idx_bd_fqe_campanhas_vins_vin ON bd_fqe_campanhas_vins(vin);
CREATE INDEX idx_solicitacao_pecas_cbu_versao
            ON solicitacao_pecas_cbu (versao)
            ;
CREATE INDEX idx_solicitacao_pecas_cbu_vin
            ON solicitacao_pecas_cbu (vin_cbu)
            ;

--  dbfiles/logistica/app.db 
CREATE TABLE "bd_log_lm_melhoria" (row_ID INTEGER PRIMARY KEY AUTOINCREMENT, "BQR" TEXT, "Marca" TEXT, "Tipo" TEXT, "part_number" TEXT, "part_name" TEXT, "Qtde" INTEGER, "causa_raiz" TEXT, "data_email" TEXT, "status_melhoria" TEXT, "resposta_email" TEXT, "acoes_contencao" TEXT, "acoes_definitivas" TEXT, "Observacoes" TEXT, "BreakPoint" TEXT);
CREATE TABLE "bd_log_lm_melhoria_arquivo" (row_ID INTEGER PRIMARY KEY AUTOINCREMENT, "BQR" TEXT, "Marca" TEXT, "Tipo" TEXT, "part_number" TEXT, "part_name" TEXT, "Qtde" INTEGER, "causa_raiz" TEXT, "data_email" TEXT, "status_melhoria" TEXT, "resposta_email" TEXT, "acoes_contencao" TEXT, "acoes_definitivas" TEXT, "Observacoes" TEXT, "BreakPoint" TEXT);
CREATE TABLE "bd_log_lm_reposicao" (row_ID INTEGER PRIMARY KEY AUTOINCREMENT, "BQR" TEXT, "Marca" TEXT, "Tipo" TEXT, "part_number" TEXT, "part_name" TEXT, "Qtde" INTEGER, "DMS" TEXT, "status_dms" TEXT, "Feedback" TEXT);
CREATE TABLE "bd_log_lm_reposicao_arquivo" (row_ID INTEGER PRIMARY KEY AUTOINCREMENT, "BQR" TEXT, "Marca" TEXT, "Tipo" TEXT, "part_number" TEXT, "part_name" TEXT, "Qtde" INTEGER, "DMS" TEXT, "status_dms" TEXT, "Feedback" TEXT);
CREATE TABLE "bd_log_lotescaoa" (lotes TEXT, qtd_lotes INTEGER NOT NULL DEFAULT 0, pedido_carro INTEGER NOT NULL DEFAULT 0, pedido_kits INTEGER NOT NULL DEFAULT 0, navio TEXT, data_etd TEXT, data_eta TEXT, data_montadora TEXT, ctnr_mar INTEGER NOT NULL DEFAULT 0, ctnr_santos INTEGER NOT NULL DEFAULT 0, ctnr_transporte INTEGER NOT NULL DEFAULT 0, ctnr_portoseco INTEGER NOT NULL DEFAULT 0, ctnr_caoa INTEGER NOT NULL DEFAULT 0, ctnr_ttl INTEGER NOT NULL DEFAULT 0, saldo_transito INTEGER NOT NULL DEFAULT 0, observacao TEXT, mudancas_eng TEXT, nacionalizacao TEXT, data_barcode TEXT, triagem_ttl TEXT, prod_body TEXT, prod_paint TEXT, prod_trim TEXT);
CREATE TABLE bd_log_lotescaoa_c655 (lotes TEXT, qtd_lotes INTEGER NOT NULL DEFAULT 0, pedido_carro INTEGER NOT NULL DEFAULT 0, pedido_kits INTEGER NOT NULL DEFAULT 0, navio TEXT, data_etd TEXT, data_eta TEXT, data_montadora TEXT, ctnr_mar INTEGER NOT NULL DEFAULT 0, ctnr_santos INTEGER NOT NULL DEFAULT 0, ctnr_transporte INTEGER NOT NULL DEFAULT 0, ctnr_portoseco INTEGER NOT NULL DEFAULT 0, ctnr_caoa INTEGER NOT NULL DEFAULT 0, ctnr_ttl INTEGER NOT NULL DEFAULT 0, saldo_transito INTEGER NOT NULL DEFAULT 0, observacao TEXT, mudancas_eng TEXT, nacionalizacao TEXT, data_barcode TEXT, triagem_ttl TEXT, prod_body TEXT, prod_paint TEXT, prod_trim TEXT);
CREATE TABLE bd_log_lotescaoa_c928 (lotes TEXT, qtd_lotes INTEGER NOT NULL DEFAULT 0, pedido_carro INTEGER NOT NULL DEFAULT 0, pedido_kits INTEGER NOT NULL DEFAULT 0, navio TEXT, data_etd TEXT, data_eta TEXT, data_montadora TEXT, ctnr_mar INTEGER NOT NULL DEFAULT 0, ctnr_santos INTEGER NOT NULL DEFAULT 0, ctnr_transporte INTEGER NOT NULL DEFAULT 0, ctnr_portoseco INTEGER NOT NULL DEFAULT 0, ctnr_caoa INTEGER NOT NULL DEFAULT 0, ctnr_ttl INTEGER NOT NULL DEFAULT 0, saldo_transito INTEGER NOT NULL DEFAULT 0, observacao TEXT, mudancas_eng TEXT, nacionalizacao TEXT, data_barcode TEXT, triagem_ttl TEXT, prod_body TEXT, prod_paint TEXT, prod_trim TEXT);
CREATE TABLE bd_log_lotescaoa_s202 (lotes TEXT, qtd_lotes INTEGER NOT NULL DEFAULT 0, pedido_carro INTEGER NOT NULL DEFAULT 0, pedido_kits INTEGER NOT NULL DEFAULT 0, navio TEXT, data_etd TEXT, data_eta TEXT, data_montadora TEXT, ctnr_mar INTEGER NOT NULL DEFAULT 0, ctnr_santos INTEGER NOT NULL DEFAULT 0, ctnr_transporte INTEGER NOT NULL DEFAULT 0, ctnr_portoseco INTEGER NOT NULL DEFAULT 0, ctnr_caoa INTEGER NOT NULL DEFAULT 0, ctnr_ttl INTEGER NOT NULL DEFAULT 0, saldo_transito INTEGER NOT NULL DEFAULT 0, observacao TEXT, mudancas_eng TEXT, nacionalizacao TEXT, data_barcode TEXT, triagem_ttl TEXT, prod_body TEXT, prod_paint TEXT, prod_trim TEXT);
CREATE TABLE bd_log_lotescaoa_t18 (lotes TEXT, qtd_lotes INTEGER NOT NULL DEFAULT 0, pedido_carro INTEGER NOT NULL DEFAULT 0, pedido_kits INTEGER NOT NULL DEFAULT 0, navio TEXT, data_etd TEXT, data_eta TEXT, data_montadora TEXT, ctnr_mar INTEGER NOT NULL DEFAULT 0, ctnr_santos INTEGER NOT NULL DEFAULT 0, ctnr_transporte INTEGER NOT NULL DEFAULT 0, ctnr_portoseco INTEGER NOT NULL DEFAULT 0, ctnr_caoa INTEGER NOT NULL DEFAULT 0, ctnr_ttl INTEGER NOT NULL DEFAULT 0, saldo_transito INTEGER NOT NULL DEFAULT 0, observacao TEXT, mudancas_eng TEXT, nacionalizacao TEXT, data_barcode TEXT, triagem_ttl TEXT, prod_body TEXT, prod_paint TEXT, prod_trim TEXT);
CREATE TABLE bd_log_lotescaoa_t19 (lotes TEXT, qtd_lotes INTEGER NOT NULL DEFAULT 0, pedido_carro INTEGER NOT NULL DEFAULT 0, pedido_kits INTEGER NOT NULL DEFAULT 0, navio TEXT, data_etd TEXT, data_eta TEXT, data_montadora TEXT, ctnr_mar INTEGER NOT NULL DEFAULT 0, ctnr_santos INTEGER NOT NULL DEFAULT 0, ctnr_transporte INTEGER NOT NULL DEFAULT 0, ctnr_portoseco INTEGER NOT NULL DEFAULT 0, ctnr_caoa INTEGER NOT NULL DEFAULT 0, ctnr_ttl INTEGER NOT NULL DEFAULT 0, saldo_transito INTEGER NOT NULL DEFAULT 0, observacao TEXT, mudancas_eng TEXT, nacionalizacao TEXT, data_barcode TEXT, triagem_ttl TEXT, prod_body TEXT, prod_paint TEXT, prod_trim TEXT);
CREATE TABLE bd_log_lotescaoa_t1e (lotes TEXT, qtd_lotes INTEGER NOT NULL DEFAULT 0, pedido_carro INTEGER NOT NULL DEFAULT 0, pedido_kits INTEGER NOT NULL DEFAULT 0, navio TEXT, data_etd TEXT, data_eta TEXT, data_montadora TEXT, ctnr_mar INTEGER NOT NULL DEFAULT 0, ctnr_santos INTEGER NOT NULL DEFAULT 0, ctnr_transporte INTEGER NOT NULL DEFAULT 0, ctnr_portoseco INTEGER NOT NULL DEFAULT 0, ctnr_caoa INTEGER NOT NULL DEFAULT 0, ctnr_ttl INTEGER NOT NULL DEFAULT 0, saldo_transito INTEGER NOT NULL DEFAULT 0, observacao TEXT, mudancas_eng TEXT, nacionalizacao TEXT, data_barcode TEXT, triagem_ttl TEXT, prod_body TEXT, prod_paint TEXT, prod_trim TEXT);
CREATE TABLE id_logistica (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        bqr TEXT NOT NULL,
        tipo_id TEXT NOT NULL,
        id_ano INTEGER,
        ano INTEGER,
        data TEXT,
        colaborador TEXT,
        marca TEXT,
        modelo TEXT,
        part_number TEXT,
        part_name TEXT,
        qtde INTEGER,
        lote TEXT,
        lote_case TEXT,
        origem TEXT,
        modo_falha TEXT,
        local_problema TEXT,
        predio TEXT,
        descricao_problema TEXT,
        Titulo_concatenado TEXT,
        created_by TEXT,
        status_registro TEXT,
        cancelado_em TEXT,
        cancelado_por TEXT
    , grupo_falha TEXT);
CREATE TABLE id_logistica_arquivo (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        bqr TEXT NOT NULL,
        tipo_id TEXT NOT NULL,
        id_ano INTEGER,
        ano INTEGER,
        data TEXT,
        colaborador TEXT,
        marca TEXT,
        modelo TEXT,
        part_number TEXT,
        part_name TEXT,
        qtde INTEGER,
        lote TEXT,
        lote_case TEXT,
        origem TEXT,
        modo_falha TEXT,
        local_problema TEXT,
        predio TEXT,
        descricao_problema TEXT,
        Titulo_concatenado TEXT,
        created_by TEXT,
        status_registro TEXT,
        cancelado_em TEXT,
        cancelado_por TEXT
    , grupo_falha TEXT);
CREATE TABLE pendencias_logistica (  bqr TEXT PRIMARY KEY,  tipo_pendencia TEXT,  item_pendencia TEXT,  comentario TEXT,  colaborador TEXT,  status TEXT,  data_abertura TEXT,  data_fechamento TEXT, pendencias_json TEXT);
CREATE TABLE reclamacoes_logistica (
	id INTEGER NOT NULL, 
	external_id VARCHAR(64) NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	description TEXT, 
	system VARCHAR(50) NOT NULL, 
	created_at DATETIME, 
	PRIMARY KEY (id)
);
CREATE TABLE relatorios_status_logistica (
                rid INTEGER PRIMARY KEY,
                generated_at TEXT,
                generated_count INTEGER NOT NULL DEFAULT 0,
                downloaded_at TEXT,
                downloaded_count INTEGER NOT NULL DEFAULT 0
            );
CREATE INDEX idx_bd_log_lotescaoa_c655_data_barcode ON bd_log_lotescaoa_c655 (data_barcode);
CREATE INDEX idx_bd_log_lotescaoa_c655_data_eta ON bd_log_lotescaoa_c655 (data_eta);
CREATE INDEX idx_bd_log_lotescaoa_c655_lotes ON bd_log_lotescaoa_c655 (lotes);
CREATE INDEX idx_bd_log_lotescaoa_c928_data_barcode ON bd_log_lotescaoa_c928 (data_barcode);
CREATE INDEX idx_bd_log_lotescaoa_c928_data_eta ON bd_log_lotescaoa_c928 (data_eta);
CREATE INDEX idx_bd_log_lotescaoa_c928_lotes ON bd_log_lotescaoa_c928 (lotes);
CREATE INDEX idx_bd_log_lotescaoa_data_barcode ON bd_log_lotescaoa (data_barcode);
CREATE INDEX idx_bd_log_lotescaoa_data_eta ON bd_log_lotescaoa (data_eta);
CREATE INDEX idx_bd_log_lotescaoa_lotes ON bd_log_lotescaoa (lotes);
CREATE INDEX idx_bd_log_lotescaoa_s202_data_barcode ON bd_log_lotescaoa_s202 (data_barcode);
CREATE INDEX idx_bd_log_lotescaoa_s202_data_eta ON bd_log_lotescaoa_s202 (data_eta);
CREATE INDEX idx_bd_log_lotescaoa_s202_lotes ON bd_log_lotescaoa_s202 (lotes);
CREATE INDEX idx_bd_log_lotescaoa_t18_data_barcode ON bd_log_lotescaoa_t18 (data_barcode);
CREATE INDEX idx_bd_log_lotescaoa_t18_data_eta ON bd_log_lotescaoa_t18 (data_eta);
CREATE INDEX idx_bd_log_lotescaoa_t18_lotes ON bd_log_lotescaoa_t18 (lotes);
CREATE INDEX idx_bd_log_lotescaoa_t19_data_barcode ON bd_log_lotescaoa_t19 (data_barcode);
CREATE INDEX idx_bd_log_lotescaoa_t19_data_eta ON bd_log_lotescaoa_t19 (data_eta);
CREATE INDEX idx_bd_log_lotescaoa_t19_lotes ON bd_log_lotescaoa_t19 (lotes);
CREATE INDEX idx_bd_log_lotescaoa_t1e_data_barcode ON bd_log_lotescaoa_t1e (data_barcode);
CREATE INDEX idx_bd_log_lotescaoa_t1e_data_eta ON bd_log_lotescaoa_t1e (data_eta);
CREATE INDEX idx_bd_log_lotescaoa_t1e_lotes ON bd_log_lotescaoa_t1e (lotes);
CREATE INDEX ix_reclamacoes_logistica_external_id ON reclamacoes_logistica (external_id);

--  dbfiles/nacionais/app.db 
CREATE TABLE bd_nacionais_rnc_aq (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                rnc_aq      TEXT,
                bqr         TEXT,
                data        TEXT,
                modelo      TEXT,
                fornecedor  TEXT,
                part_number TEXT,
                part_name   TEXT,
                descricao   TEXT,
                colaborador TEXT,
                origem      TEXT,
                modo_falha  TEXT,
                qtd         INTEGER,
                marca       TEXT
            );
CREATE TABLE bd_nacionais_rnc_aq_registro (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                rnc_aq      TEXT UNIQUE,
                qtd_total   INTEGER,
                fornecedor  TEXT,
                part_number TEXT,
                part_name   TEXT,
                defeito     TEXT,
                created_at  TEXT
            );
CREATE TABLE bd_triagem_nacional (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                bqr         TEXT UNIQUE,
                data        TEXT,
                part_number TEXT,
                part_name   TEXT,
                qtd         INTEGER,
                descricao   TEXT,
                marca       TEXT,
                modo_falha  TEXT,
                colaborador TEXT,
                triagem_nac TEXT,
                tipo        TEXT,
                status      TEXT
            );
CREATE TABLE idf_bom_item (
                id INTEGER PRIMARY KEY AUTOINCREMENT, versao_id INTEGER NOT NULL, linha INTEGER, numero TEXT,
                part_number TEXT, descricao TEXT, unidade TEXT, fornecedor TEXT, fornecedor_norm TEXT);
CREATE TABLE idf_bom_qtd (
                item_id INTEGER NOT NULL, versao TEXT NOT NULL, familia TEXT NOT NULL, qtd REAL NOT NULL,
                PRIMARY KEY (item_id, versao));
CREATE TABLE idf_bom_versao (
                id INTEGER PRIMARY KEY AUTOINCREMENT, lote_id INTEGER, vigente_desde TEXT, colunas TEXT, itens INTEGER);
CREATE TABLE idf_fechamento (
                id INTEGER PRIMARY KEY AUTOINCREMENT, ano INTEGER NOT NULL, mes INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'ABERTO', versao_atual INTEGER, criado_em TEXT, criado_por TEXT,
                atualizado_em TEXT, UNIQUE (ano, mes));
CREATE TABLE idf_fechamento_ajuste (
                id INTEGER PRIMARY KEY AUTOINCREMENT, fechamento_id INTEGER NOT NULL, chave TEXT NOT NULL,
                campo TEXT NOT NULL, valor REAL, valor_calculado REAL, justificativa TEXT NOT NULL,
                criado_em TEXT, criado_por TEXT, removido_em TEXT, removido_por TEXT, motivo_remocao TEXT);
CREATE TABLE idf_fechamento_evento (
                id INTEGER PRIMARY KEY AUTOINCREMENT, fechamento_id INTEGER NOT NULL, versao_id INTEGER,
                tipo TEXT NOT NULL, detalhe TEXT, em TEXT, por TEXT);
CREATE TABLE idf_fechamento_item (
                versao_id INTEGER NOT NULL, chave TEXT NOT NULL, nome TEXT, arquivo TEXT, caminho TEXT,
                dados TEXT NOT NULL, celulas TEXT NOT NULL, memoria TEXT, PRIMARY KEY (versao_id, chave));
CREATE TABLE idf_fechamento_versao (
                id INTEGER PRIMARY KEY AUTOINCREMENT, fechamento_id INTEGER NOT NULL, numero INTEGER NOT NULL,
                validado_em TEXT, validado_por TEXT, regra_versao TEXT, entradas TEXT, avisos TEXT, observacao TEXT,
                reaberto_em TEXT, reaberto_por TEXT, motivo_reabertura TEXT,
                comando_gerado_em TEXT, comando_gerado_por TEXT, comando_sha256 TEXT,
                publicado_em TEXT, publicado_por TEXT, manifesto TEXT, UNIQUE (fechamento_id, numero));
CREATE TABLE idf_fornecedor (
                chave TEXT PRIMARY KEY, nome TEXT, arquivo TEXT, caminho TEXT, ativo INTEGER DEFAULT 1,
                lote_id INTEGER, atualizado_em TEXT);
CREATE TABLE idf_fornecedor_alias (
                alias_norm TEXT PRIMARY KEY, alias_exibicao TEXT, fornecedor_chave TEXT NOT NULL,
                criado_em TEXT, criado_por TEXT);
CREATE TABLE idf_fornecedor_cert (
                id INTEGER PRIMARY KEY AUTOINCREMENT, lote_id INTEGER, fornecedor TEXT, fornecedor_norm TEXT,
                nome_fantasia TEXT, tipo TEXT, possui TEXT, informacao TEXT, data_certificacao TEXT, valido_ate TEXT);
CREATE TABLE idf_import_lote (
                id INTEGER PRIMARY KEY AUTOINCREMENT, base TEXT NOT NULL, arquivo TEXT, sha256 TEXT, formato TEXT,
                linhas_lidas INTEGER DEFAULT 0, linhas_aceitas INTEGER DEFAULT 0, linhas_rejeitadas INTEGER DEFAULT 0,
                duplicadas INTEGER DEFAULT 0, avisos TEXT, status TEXT NOT NULL, mensagem TEXT,
                importado_em TEXT, importado_por TEXT);
CREATE TABLE idf_producao_vin (
                vin TEXT PRIMARY KEY, data TEXT NOT NULL, ano INTEGER NOT NULL, mes INTEGER NOT NULL, familia TEXT,
                familia_origem TEXT, produto TEXT, op TEXT, endereco TEXT, arquivo TEXT, lote_id INTEGER,
                atualizado_em TEXT);
CREATE TABLE idf_rnc_frequencia (
                id INTEGER PRIMARY KEY AUTOINCREMENT, lote_id INTEGER, linha INTEGER, rnc_aq TEXT, id_app TEXT,
                data TEXT, ano INTEGER, mes INTEGER, mes_nome TEXT, categoria TEXT, fornecedor TEXT,
                fornecedor_norm TEXT, modelo TEXT, part_number TEXT, part_name TEXT, qtd_reclamada REAL);
CREATE TABLE idf_rnc_registro (
                id INTEGER PRIMARY KEY AUTOINCREMENT, lote_id INTEGER, linha INTEGER, rnc_aq TEXT, id_app TEXT,
                ano_lista INTEGER, data TEXT, ano INTEGER, mes INTEGER, categoria_origem TEXT, categoria TEXT,
                fornecedor TEXT, fornecedor_norm TEXT, modelo TEXT, part_number TEXT, part_name TEXT,
                qtd_reclamada REAL, contencao TEXT, retorno_8d TEXT, status_geral TEXT, status_idf TEXT,
                duplicado INTEGER DEFAULT 0);
CREATE TABLE job_nacionais (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        part_number TEXT,
        part_name TEXT,
        unidade TEXT,
        fornecedor_item TEXT,
        fonte TEXT,
        estrutura_media REAL,
        lote_minimo INTEGER,
        valor_unitario REAL
    );
CREATE INDEX ix_idf_bom_item_versao ON idf_bom_item (versao_id);
CREATE INDEX ix_idf_fechamento_ajuste_ativo ON idf_fechamento_ajuste (fechamento_id, removido_em);
CREATE INDEX ix_idf_fechamento_evento ON idf_fechamento_evento (fechamento_id, id);
CREATE INDEX ix_idf_import_lote_base ON idf_import_lote (base, status, id);
CREATE INDEX ix_idf_producao_vin_periodo ON idf_producao_vin (ano, mes, familia);
CREATE INDEX ix_idf_rnc_frequencia_rnc ON idf_rnc_frequencia (rnc_aq);
CREATE INDEX ix_idf_rnc_registro_periodo ON idf_rnc_registro (ano, mes);
CREATE INDEX ix_idf_rnc_registro_rnc ON idf_rnc_registro (rnc_aq);

--  dbfiles/salvage/app.db 
CREATE TABLE "bd_svg_arquivo" ("bqr" TEXT, "part_numer" TEXT, "Part_name" TEXT, "predio_origem" TEXT, "modelo" TEXT, "data" TEXT, "quantidade" INTEGER, "defeito" TEXT, "status_peca" TEXT, "reparo" TEXT, "tipo_reparo" TEXT, "subcomponente" TEXT, "eficiencia_reparo" REAL, "validacao_final" TEXT, "data_validacao" TEXT, "destino_final" TEXT, "id_svg" TEXT, "marca" TEXT, "carro" TEXT, "versao" TEXT, "foto_etiqueta" TEXT, "foto_peca" TEXT, "created_by" TEXT, "cancelado_em" TEXT, "cancelado_por" TEXT, "colaborador" TEXT, "foto_reparo" TEXT, "validacao1_em" TEXT, "validacao1_por" TEXT, "quantidade_recuperada" INTEGER, "validacao2_em" TEXT, "validacao2_por" TEXT);
CREATE TABLE "bd_svg_registros" ("bqr" TEXT, "part_numer" TEXT, "Part_name" TEXT, "predio_origem" TEXT, "modelo" TEXT, "data" TEXT, "quantidade" INTEGER, "defeito" TEXT, "status_peca" TEXT, "reparo" TEXT, "tipo_reparo" TEXT, "subcomponente" TEXT, "eficiencia_reparo" REAL, "validacao_final" TEXT, "data_validacao" TEXT, "destino_final" TEXT, "id_svg" TEXT, "marca" TEXT, "carro" TEXT, "versao" TEXT, "foto_etiqueta" TEXT, "foto_peca" TEXT, "created_by" TEXT, "cancelado_em" TEXT, "cancelado_por" TEXT, "colaborador" TEXT, "foto_reparo" TEXT, "validacao1_em" TEXT, "validacao1_por" TEXT, "quantidade_recuperada" INTEGER, "validacao2_em" TEXT, "validacao2_por" TEXT);
CREATE TABLE bd_svg_reusable_ids (ano INTEGER NOT NULL, numero INTEGER NOT NULL, liberado_em TEXT NOT NULL, PRIMARY KEY (ano, numero));
CREATE TABLE bd_svg_sequence (ano INTEGER PRIMARY KEY, ultimo_numero INTEGER NOT NULL);
CREATE TABLE reclamacoes_salvage (
	id INTEGER NOT NULL, 
	external_id VARCHAR(64) NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	description TEXT, 
	system VARCHAR(50) NOT NULL, 
	created_at DATETIME, 
	PRIMARY KEY (id)
);
CREATE UNIQUE INDEX "idx_bd_svg_arquivo_id_svg" ON "bd_svg_arquivo" ("id_svg");
CREATE UNIQUE INDEX "idx_bd_svg_registros_id_svg" ON "bd_svg_registros" ("id_svg");
CREATE INDEX ix_reclamacoes_salvage_external_id ON reclamacoes_salvage (external_id);

--  dbfiles/sqe/app.db 
CREATE TABLE "bd_atendimento_linha" ("id" INTEGER PRIMARY KEY AUTOINCREMENT, "colaborador" TEXT, "data" TEXT, "predio" TEXT, "nome_solicitante" TEXT, "peca_inspecionada" TEXT, "resultado_inspecao" TEXT, "tempo_gasto_min" REAL, "usuario" TEXT);
CREATE TABLE bd_atividades_amostrais (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                data TEXT,
                part_number TEXT,
                part_name TEXT,
                predio TEXT,
                qtd TEXT,
                lote TEXT,
                lote_case TEXT,
                tipo TEXT,
                colaborador TEXT
            , qtd_ng TEXT, problema TEXT);
CREATE TABLE bd_cadastro_retr_insp (
                ID INTEGER PRIMARY KEY AUTOINCREMENT,
                Marca TEXT,
                part_number TEXT,
                part_name TEXT,
                problema TEXT,
                code TEXT,
                bqri TEXT
            , display_id TEXT, predio TEXT, modelo TEXT, it_asset_id INTEGER, video_rep_asset_id INTEGER, bp TEXT);
CREATE TABLE bd_cadastros_retr_insp_arquivo (
                ID INTEGER PRIMARY KEY AUTOINCREMENT,
                display_id TEXT,
                Marca TEXT,
                part_number TEXT,
                part_name TEXT,
                problema TEXT,
                code TEXT,
                bqri TEXT,
                archived_at TEXT
            , predio TEXT, modelo TEXT, it_asset_id INTEGER, video_rep_asset_id INTEGER, bp TEXT);
CREATE TABLE bd_campanhas_reparo_inspecao (
                    id_campanha TEXT PRIMARY KEY,
                    qtd_vins INTEGER NOT NULL DEFAULT 0,
                    tempo_vin TEXT NOT NULL,
                    modelo TEXT,
                    qtd_pessoas INTEGER NOT NULL DEFAULT 1,
                    bqri TEXT NOT NULL,
                    part_number TEXT,
                    part_name TEXT,
                    descricao TEXT NOT NULL,
                    data_inicio TEXT NOT NULL,
                    data_fim TEXT
                );
CREATE TABLE bd_galpao_estoque (
                id INTEGER PRIMARY KEY,
                bqr TEXT,
                part_number TEXT,
                part_name TEXT,
                qtde INTEGER,
                tipo TEXT,
                coletado TEXT,
                data_coleta TEXT,
                endereco TEXT,
                obs_transferencia TEXT
            );
CREATE TABLE bd_galpao_idmov (
                id INTEGER PRIMARY KEY,
                bqrmov TEXT NOT NULL UNIQUE,
                part_number TEXT,
                part_name TEXT,
                qtd INTEGER,
                motivo TEXT,
                colaborador TEXT,
                data TEXT
            , tipo TEXT, modelo TEXT, predio TEXT, marca TEXT);
CREATE TABLE bd_galpao_saidas (
                id INTEGER PRIMARY KEY,
                bqr TEXT,
                part_number TEXT,
                part_name TEXT,
                qtde INTEGER,
                tipo_saida TEXT,
                obs TEXT,
                data_saida TEXT,
                endereco TEXT
            , estoque_tipo TEXT, estoque_coletado TEXT, estoque_data_coleta TEXT, estoque_obs_transferencia TEXT, id_estoque INTEGER);
CREATE TABLE bd_input_inspecao (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                data TEXT,
                part_number TEXT,
                part_name TEXT,
                qtd_ok TEXT,
                qtd_ng TEXT,
                qtd_ttl TEXT,
                tempo TEXT,
                prob TEXT,
                code TEXT,
                colaborador TEXT
            , lote TEXT, lote_case TEXT);
CREATE TABLE bd_input_retrabalho (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                data TEXT,
                part_number TEXT,
                part_name TEXT,
                qtd TEXT,
                prob TEXT,
                tempo TEXT,
                code TEXT,
                colaborador TEXT
            , lote TEXT, lote_case TEXT);
CREATE TABLE bd_inputdados_inspecao (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                data TEXT,
                part_number TEXT,
                part_name TEXT,
                qtd_ok TEXT,
                qtd_ng TEXT,
                qtd_ttl TEXT,
                tempo TEXT,
                prob TEXT,
                code TEXT,
                colaborador TEXT,
                lote TEXT,
                lote_case TEXT
            , selected_id TEXT, predio TEXT, modelo TEXT, marca TEXT, created_at_epoch INTEGER);
CREATE TABLE bd_inputdados_retrabalho (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                data TEXT,
                part_number TEXT,
                part_name TEXT,
                qtd TEXT,
                prob TEXT,
                tempo TEXT,
                code TEXT,
                colaborador TEXT,
                lote TEXT,
                lote_case TEXT
            , selected_id TEXT, predio TEXT, modelo TEXT, marca TEXT, created_at_epoch INTEGER);
CREATE TABLE "bd_rotas_atividades_sqe" ("id" INTEGER PRIMARY KEY AUTOINCREMENT, "id_rota" TEXT NOT NULL, "turno" TEXT, "part_number" TEXT, "part_name" TEXT, "modelo" TEXT, "descricao" TEXT, "local" TEXT, "predio" TEXT, "data" TEXT, "data_inicio" TEXT, "data_fim" TEXT, "status" TEXT, "qtd_ok" INTEGER NOT NULL DEFAULT 0, "qtd_ng" INTEGER NOT NULL DEFAULT 0, "observacao" TEXT, "colaborador" TEXT, "tempo_gasto" REAL, "usuario" TEXT);
CREATE TABLE "bd_rotas_registro_sqe" ("id_rota" TEXT PRIMARY KEY, "part_number" TEXT, "part_name" TEXT, "modelo" TEXT, "descricao" TEXT, "predio" TEXT, "arquivada" INTEGER NOT NULL DEFAULT 0, "arquivada_em" TEXT, "arquivada_por" TEXT);
CREATE TABLE "bd_sqe_lm_melhoria" (row_ID INTEGER PRIMARY KEY AUTOINCREMENT, "BQR" TEXT, "Marca" TEXT, "Tipo" TEXT, "part_number" TEXT, "part_name" TEXT, "Qtde" INTEGER, "causa_raiz" TEXT, "data_email" TEXT, "status_melhoria" TEXT, "resposta_email" TEXT, "acoes_contencao" TEXT, "acoes_definitivas" TEXT, "Observacoes" TEXT, "BreakPoint" TEXT);
CREATE TABLE "bd_sqe_lm_melhoria_arquivo" (row_ID INTEGER PRIMARY KEY AUTOINCREMENT, "BQR" TEXT, "Marca" TEXT, "Tipo" TEXT, "part_number" TEXT, "part_name" TEXT, "Qtde" INTEGER, "causa_raiz" TEXT, "data_email" TEXT, "status_melhoria" TEXT, "resposta_email" TEXT, "acoes_contencao" TEXT, "acoes_definitivas" TEXT, "Observacoes" TEXT, "BreakPoint" TEXT, "Lote" TEXT, "Data" TEXT);
CREATE TABLE "bd_sqe_lm_reposicao" (row_ID INTEGER PRIMARY KEY AUTOINCREMENT, "BQR" TEXT, "Marca" TEXT, "Tipo" TEXT, "part_number" TEXT, "part_name" TEXT, "Qtde" INTEGER, "DMS" TEXT, "status_dms" TEXT, "Feedback" TEXT);
CREATE TABLE "bd_sqe_lm_reposicao_arquivo" (row_ID INTEGER PRIMARY KEY AUTOINCREMENT, "BQR" TEXT, "Marca" TEXT, "Tipo" TEXT, "part_number" TEXT, "part_name" TEXT, "Qtde" INTEGER, "DMS" TEXT, "status_dms" TEXT, "Feedback" TEXT);
CREATE TABLE bd_subpartes (part_number TEXT, part_name TEXT, sub_number TEXT, sub_name TEXT, modelo TEXT, marca TEXT);
CREATE TABLE bd_subpartes_estoque (part_number TEXT, part_name TEXT, sub_number TEXT, sub_name TEXT, modelo TEXT, marca TEXT, qtd INTEGER, endereco TEXT, data_entrada TEXT);
CREATE TABLE bd_subpartes_exclusoes (
            part_number TEXT,
            part_name TEXT,
            sub_number TEXT,
            sub_name TEXT,
            modelo TEXT,
            marca TEXT,
            motivo TEXT,
            foto_arquivada TEXT,
            excluido_por TEXT,
            excluido_em TEXT
        );
CREATE TABLE "bd_subpartes_movimentacao" (
                "Tipo" TEXT,
            "Part_Number" TEXT,
            "Part_Name" TEXT,
            "Sub_Number" TEXT,
            "Sub_Name" TEXT,
            "Data" TEXT,
            "endereco" TEXT,
            "Motivo" TEXT,
            "Origem" TEXT,
            "Qtd" INTEGER,
            "Colaborador" TEXT
            , "Pedido_ID" INTEGER);
CREATE TABLE bd_subpartes_pedidos (
            Colaborador TEXT,
            part_number TEXT,
            part_name TEXT,
            sub_number TEXT,
            sub_name TEXT,
            quantidade INTEGER,
            status TEXT,
            historico TEXT,
            solicitante_user TEXT,
            created_at TEXT,
            updated_at TEXT,
            updated_by TEXT
        , qtd_entregue INTEGER);
CREATE TABLE id_ckd (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        bqr TEXT NOT NULL,
        tipo_id TEXT NOT NULL,
        data TEXT,
        colaborador TEXT,
        marca TEXT,
        modelo TEXT,
        part_number TEXT,
        part_name TEXT,
        qtde INTEGER,
        lote TEXT,
        lote_case TEXT,
        origem TEXT,
        grupo_falha TEXT,
        modo_falha TEXT,
        local_problema TEXT,
        descricao_problema TEXT,
        diferenca_okng TEXT,
        impacto TEXT,
        teste_aba TEXT,
        resultado_aba TEXT,
        contencao TEXT,
        reparo TEXT,
        titulo_concatenado TEXT
    , id_ano INTEGER, ano INTEGER, predio TEXT, created_by TEXT, status_registro TEXT, cancelado_em TEXT, cancelado_por TEXT, emitted_at TEXT);
CREATE TABLE id_ckd_arquivo (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        bqr TEXT NOT NULL,
        tipo_id TEXT NOT NULL,
        data TEXT,
        colaborador TEXT,
        marca TEXT,
        modelo TEXT,
        part_number TEXT,
        part_name TEXT,
        qtde INTEGER,
        lote TEXT,
        lote_case TEXT,
        origem TEXT,
        grupo_falha TEXT,
        modo_falha TEXT,
        local_problema TEXT,
        descricao_problema TEXT,
        diferenca_okng TEXT,
        impacto TEXT,
        teste_aba TEXT,
        resultado_aba TEXT,
        contencao TEXT,
        reparo TEXT,
        titulo_concatenado TEXT
    , id_ano INTEGER, ano INTEGER, predio TEXT, created_by TEXT, status_registro TEXT, cancelado_em TEXT, cancelado_por TEXT, emitted_at TEXT);
CREATE TABLE id_ckd_sequence (
        ano INTEGER NOT NULL,
        prefix TEXT NOT NULL,
        last_seq INTEGER NOT NULL DEFAULT 0,
        last_id_ano INTEGER NOT NULL DEFAULT 0,
        updated_at TEXT,
        PRIMARY KEY (ano, prefix)
    );
CREATE TABLE id_subpartes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        "BQR" TEXT NOT NULL,
        "part_number" TEXT,
        "part_name" TEXT,
        "Modelo" TEXT,
        "sub_number" TEXT,
        "sub_name" TEXT,
        "Qtd_Subparte" INTEGER,
        "Lote" TEXT,
        "Motivo" TEXT,
        "Data" TEXT,
        "Marca" TEXT,
        "Colaborador" TEXT
    , id_ano INTEGER, ano INTEGER, created_by TEXT, status_registro TEXT, cancelado_em TEXT, cancelado_por TEXT, emitted_at TEXT);
CREATE TABLE id_subpartes_arquivo (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        "BQR" TEXT NOT NULL,
        "part_number" TEXT,
        "part_name" TEXT,
        "Modelo" TEXT,
        "sub_number" TEXT,
        "sub_name" TEXT,
        "Qtd_Subparte" INTEGER,
        "Lote" TEXT,
        "Motivo" TEXT,
        "Data" TEXT,
        "Marca" TEXT,
        "Colaborador" TEXT
    , id_ano INTEGER, ano INTEGER, created_by TEXT, status_registro TEXT, cancelado_em TEXT, cancelado_por TEXT, emitted_at TEXT);
CREATE TABLE pendencias_sqe (
  bqr TEXT PRIMARY KEY,
  tipo_pendencia TEXT,
  comentario TEXT,
  colaborador TEXT,
  status TEXT,
  data_abertura TEXT,
  data_fechamento TEXT
, item_pendencia TEXT, pendencias_json TEXT);
CREATE TABLE reclamacao_ids (
	id INTEGER NOT NULL, 
	bqr TEXT NOT NULL, 
	bqr_tipo TEXT NOT NULL, 
	data TEXT NOT NULL, 
	fornecedor TEXT NOT NULL, 
	modelo TEXT NOT NULL, 
	part_number TEXT NOT NULL, 
	part_name TEXT NOT NULL, 
	qtde TEXT NOT NULL, 
	lote TEXT NOT NULL, 
	lote_case TEXT, 
	origem TEXT NOT NULL, 
	grupo_falha TEXT NOT NULL, 
	modo_falha TEXT NOT NULL, 
	local_problema TEXT NOT NULL, 
	descricao_problema TEXT NOT NULL, 
	diferenca_okng TEXT NOT NULL, 
	impacto TEXT NOT NULL, 
	teste_aba TEXT NOT NULL, 
	resultado_aba TEXT, 
	contencao TEXT NOT NULL, 
	reparo TEXT NOT NULL, 
	titulo_concatenado TEXT NOT NULL, 
	PRIMARY KEY (id)
);
CREATE TABLE reclamacoes (
	id INTEGER NOT NULL, 
	external_id VARCHAR(64) NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	description TEXT, 
	system VARCHAR(50) NOT NULL, 
	created_at DATETIME, 
	PRIMARY KEY (id)
);
CREATE TABLE registros_takttime (
            code TEXT PRIMARY KEY,
            atividade TEXT,
            atividade_eng TEXT,
            tempo TEXT
        , item TEXT, conteudo TEXT, tipo TEXT);
CREATE TABLE relatorios_status (
                rid INTEGER PRIMARY KEY,
                generated_at TEXT,
                generated_count INTEGER NOT NULL DEFAULT 0,
                downloaded_at TEXT,
                downloaded_count INTEGER NOT NULL DEFAULT 0
            );
CREATE TABLE sqe_operational_assets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                kind TEXT NOT NULL,
                title TEXT NOT NULL DEFAULT '',
                original_name TEXT NOT NULL DEFAULT '',
                stored_name TEXT NOT NULL DEFAULT '',
                relative_path TEXT NOT NULL DEFAULT '',
                mime_type TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT '',
                created_by TEXT NOT NULL DEFAULT ''
            );
CREATE TABLE user (
	id INTEGER NOT NULL, 
	username VARCHAR(80) NOT NULL, 
	password_hash VARCHAR(128) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (username)
);
CREATE INDEX "idx_bd_atendimento_linha_data" ON "bd_atendimento_linha" ("data");
CREATE INDEX idx_bd_campanhas_reparo_inspecao_bqri ON bd_campanhas_reparo_inspecao(bqri);
CREATE INDEX idx_bd_campanhas_reparo_inspecao_inicio ON bd_campanhas_reparo_inspecao(data_inicio);
CREATE UNIQUE INDEX idx_bd_galpao_idmov_bqrmov ON bd_galpao_idmov(bqrmov);
CREATE INDEX idx_bd_galpao_saidas_id_estoque ON bd_galpao_saidas(id_estoque);
CREATE INDEX "idx_bd_rotas_atividades_sqe_data" ON "bd_rotas_atividades_sqe" ("data");
CREATE INDEX "idx_bd_rotas_atividades_sqe_id_rota" ON "bd_rotas_atividades_sqe" ("id_rota");
CREATE INDEX "idx_bd_rotas_atividades_sqe_usuario_fim" ON "bd_rotas_atividades_sqe" ("usuario", "data_fim");
CREATE INDEX idx_inputdados_inspecao_selected_id ON bd_inputdados_inspecao(selected_id);
CREATE INDEX idx_inputdados_retrabalho_selected_id ON bd_inputdados_retrabalho(selected_id);
CREATE INDEX idx_sqe_operational_assets_kind ON sqe_operational_assets(kind);
CREATE INDEX idx_sqe_operational_assets_title ON sqe_operational_assets(title);
CREATE INDEX ix_reclamacoes_external_id ON reclamacoes (external_id);
