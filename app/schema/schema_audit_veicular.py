"""Auditoria (auditoria veicular FAI): veículos, auditorias, defeitos, medições, naked test e plano de ação.

Único lugar onde estas tabelas são criadas/migradas. Portado do AUDIT_FINAL (PostgreSQL) para SQLite: as regras que lá
eram gatilhos (veredito da medição, abertura de ação, fluxo da ação, ciclo da auditoria, histórico) ficam em
`app/services/audit_veicular/regras.py`. Datas e horas ficam em texto ISO no horário de Brasília."""
from __future__ import annotations

from pathlib import Path

from app.db_sqlite import get_conn, get_schema_lock

BIND = 'audit_veicular'
DADOS_INICIAIS = Path(__file__).with_name('audit_veicular_dados.sql')

_TABELAS = """
CREATE TABLE IF NOT EXISTS historico_alteracao (
    id INTEGER PRIMARY KEY AUTOINCREMENT, tabela TEXT NOT NULL, registro_id TEXT NOT NULL, operacao TEXT NOT NULL,
    campo TEXT, antes TEXT, depois TEXT, usuario TEXT, usuario_nome TEXT, quando TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS modelo (codigo TEXT PRIMARY KEY, nome_comercial TEXT NOT NULL, marca TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cor (codigo TEXT PRIMARY KEY, nome TEXT);
CREATE TABLE IF NOT EXISTS departamento (
    codigo TEXT PRIMARY KEY, nome TEXT NOT NULL, teto_score INTEGER NOT NULL,
    tipo TEXT NOT NULL DEFAULT 'interno' CHECK (tipo IN ('interno', 'externo')),
    provisorio INTEGER NOT NULL DEFAULT 0,
    teto_pp1 INTEGER, teto_pp2 INTEGER, teto_pp3 INTEGER,
    setor TEXT, estacao TEXT
);
CREATE TABLE IF NOT EXISTS parametro (
    chave TEXT PRIMARY KEY, valor_num REAL, valor_txt TEXT, descricao TEXT, provisorio INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS meta_anual (
    ano INTEGER PRIMARY KEY, volume_producao INTEGER NOT NULL, taxa_auditoria REAL NOT NULL DEFAULT 0.003
);
CREATE TABLE IF NOT EXISTS caracteristica (
    id INTEGER PRIMARY KEY AUTOINCREMENT, processo TEXT NOT NULL, nome TEXT NOT NULL, unidade TEXT,
    itens TEXT NOT NULL DEFAULT '[]', ordem INTEGER NOT NULL DEFAULT 0, UNIQUE (processo, nome)
);
CREATE TABLE IF NOT EXISTS especificacao (
    id INTEGER PRIMARY KEY AUTOINCREMENT, caracteristica_id INTEGER NOT NULL REFERENCES caracteristica(id),
    modelo_codigo TEXT REFERENCES modelo(codigo), minimo REAL, maximo REAL,
    vigencia_inicio TEXT NOT NULL DEFAULT '2000-01-01', vigencia_fim TEXT, origem TEXT, item TEXT, lado TEXT,
    cor_codigo TEXT REFERENCES cor(codigo), orientacao TEXT CHECK (orientacao IN ('V', 'H')), nominal REAL,
    provisorio INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS peca_catalogo (
    codigo TEXT PRIMARY KEY, nome TEXT NOT NULL,
    regiao TEXT NOT NULL CHECK (regiao IN ('EXTERIOR', 'INTERIOR', 'COFRE DO MOTOR', 'PORTA-MALAS')),
    grupo TEXT, ordem INTEGER NOT NULL DEFAULT 0, ativo INTEGER NOT NULL DEFAULT 1,
    zona INTEGER NOT NULL DEFAULT 2 CHECK (zona BETWEEN 1 AND 16), seq INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS defeito_tipo (
    id INTEGER PRIMARY KEY AUTOINCREMENT, classe TEXT NOT NULL CHECK (classe IN ('APARÊNCIA', 'FUNCIONAL')),
    nome TEXT NOT NULL, ordem INTEGER NOT NULL DEFAULT 0, ativo INTEGER NOT NULL DEFAULT 1,
    provisorio INTEGER NOT NULL DEFAULT 1, UNIQUE (classe, nome)
);
CREATE TABLE IF NOT EXISTS ponto_medicao (
    id INTEGER PRIMARY KEY AUTOINCREMENT, processo TEXT NOT NULL, codigo TEXT NOT NULL, nome TEXT NOT NULL, grupo TEXT,
    x REAL, y REAL, espelhar INTEGER NOT NULL DEFAULT 0, orientacao TEXT CHECK (orientacao IN ('V', 'H')),
    ordem INTEGER NOT NULL DEFAULT 0, ativo INTEGER NOT NULL DEFAULT 1, provisorio INTEGER NOT NULL DEFAULT 0,
    UNIQUE (processo, codigo)
);
CREATE TABLE IF NOT EXISTS ponto_posicao (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ponto_id INTEGER NOT NULL REFERENCES ponto_medicao(id),
    modelo_codigo TEXT NOT NULL REFERENCES modelo(codigo), x REAL NOT NULL, y REAL NOT NULL, UNIQUE (ponto_id, modelo_codigo)
);
CREATE TABLE IF NOT EXISTS veiculo (
    id INTEGER PRIMARY KEY AUTOINCREMENT, barcode TEXT NOT NULL UNIQUE, vin TEXT,
    modelo_codigo TEXT NOT NULL REFERENCES modelo(codigo), cor_codigo TEXT REFERENCES cor(codigo),
    fase TEXT NOT NULL DEFAULT 'SOP' CHECK (fase IN ('PP1', 'PP2', 'PP3', 'SOP')),
    ativo INTEGER NOT NULL DEFAULT 1, criado_em TEXT NOT NULL DEFAULT '', criado_por TEXT
);
CREATE TABLE IF NOT EXISTS auditoria (
    id INTEGER PRIMARY KEY AUTOINCREMENT, veiculo_id INTEGER NOT NULL REFERENCES veiculo(id),
    data_auditoria TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'ABERTA' CHECK (status IN ('ABERTA', 'FECHADA')),
    observacao TEXT, reaberta INTEGER NOT NULL DEFAULT 0, fechada_em TEXT, fecha_em TEXT,
    ativo INTEGER NOT NULL DEFAULT 1, criado_em TEXT NOT NULL DEFAULT '', criado_por TEXT
);
CREATE TABLE IF NOT EXISTS defeito (
    id INTEGER PRIMARY KEY AUTOINCREMENT, auditoria_id INTEGER NOT NULL REFERENCES auditoria(id), posicao TEXT,
    peca TEXT NOT NULL, descricao TEXT NOT NULL, score INTEGER NOT NULL CHECK (score >= 0),
    departamento_codigo TEXT NOT NULL REFERENCES departamento(codigo), nota TEXT, foto_caminho TEXT,
    ativo INTEGER NOT NULL DEFAULT 1, criado_em TEXT NOT NULL DEFAULT '', criado_por TEXT,
    classe TEXT CHECK (classe IN ('APARÊNCIA', 'FUNCIONAL')), tipo_id INTEGER REFERENCES defeito_tipo(id),
    peca_codigo TEXT REFERENCES peca_catalogo(codigo), ponto_x REAL, ponto_y REAL, ponto_z REAL,
    turno TEXT, responsavel_matricula INTEGER, responsavel_nome TEXT, qualidade_matricula INTEGER, qualidade_nome TEXT
);
CREATE TABLE IF NOT EXISTS sessao_medicao (
    id INTEGER PRIMARY KEY AUTOINCREMENT, veiculo_id INTEGER NOT NULL REFERENCES veiculo(id), processo TEXT NOT NULL,
    data_medicao TEXT NOT NULL DEFAULT '', remedicao INTEGER NOT NULL DEFAULT 0, origem TEXT NOT NULL DEFAULT 'digitado',
    ativo INTEGER NOT NULL DEFAULT 1, criado_por TEXT
);
CREATE TABLE IF NOT EXISTS medicao (
    id INTEGER PRIMARY KEY AUTOINCREMENT, sessao_id INTEGER NOT NULL REFERENCES sessao_medicao(id),
    caracteristica_id INTEGER NOT NULL REFERENCES caracteristica(id), item TEXT, valor REAL NOT NULL,
    minimo REAL, maximo REAL, resultado TEXT, especificacao_id INTEGER REFERENCES especificacao(id), lado TEXT, nominal REAL
);
CREATE TABLE IF NOT EXISTS naked_test (
    id INTEGER PRIMARY KEY AUTOINCREMENT, veiculo_id INTEGER NOT NULL REFERENCES veiculo(id), data TEXT NOT NULL,
    problema TEXT NOT NULL, criticidade TEXT NOT NULL, ativo INTEGER NOT NULL DEFAULT 1,
    criado_em TEXT NOT NULL DEFAULT '', criado_por TEXT
);
CREATE TABLE IF NOT EXISTS acao (
    id INTEGER PRIMARY KEY AUTOINCREMENT, defeito_id INTEGER NOT NULL REFERENCES defeito(id),
    tipo TEXT CHECK (tipo IN ('CONTENÇÃO', 'DEFINITIVA')), descricao TEXT,
    s INTEGER CHECK (s BETWEEN 1 AND 10), o INTEGER CHECK (o BETWEEN 1 AND 10), d INTEGER CHECK (d BETWEEN 1 AND 10),
    rpn INTEGER, responsavel TEXT, prazo TEXT,
    responsavel_matricula INTEGER, qualidade_matricula INTEGER, qualidade_nome TEXT,
    status TEXT NOT NULL DEFAULT 'ABERTA' CHECK (status IN ('ABERTA', 'EM ANDAMENTO', 'CONCLUÍDA')),
    requer_validacao INTEGER NOT NULL DEFAULT 0, evidencia TEXT, contencao TEXT, evidencia_arquivo TEXT,
    evidencia_arquivos TEXT NOT NULL DEFAULT '[]', criado_em TEXT NOT NULL DEFAULT '', concluido_em TEXT, validado_em TEXT
);
CREATE TABLE IF NOT EXISTS acao_evento (
    id INTEGER PRIMARY KEY AUTOINCREMENT, acao_id INTEGER NOT NULL REFERENCES acao(id), tipo TEXT NOT NULL,
    de TEXT, para TEXT, comentario TEXT, usuario TEXT, usuario_nome TEXT, quando TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS rascunho_defeito (
    id INTEGER PRIMARY KEY AUTOINCREMENT, auditoria_id INTEGER NOT NULL REFERENCES auditoria(id), texto TEXT NOT NULL,
    peca_codigo TEXT, classe TEXT, tipo_id INTEGER,
    status TEXT NOT NULL DEFAULT 'PENDENTE' CHECK (status IN ('PENDENTE', 'COMPLETO', 'DESCARTADO', 'EXPIRADO')),
    defeito_id INTEGER REFERENCES defeito(id), criado_em TEXT NOT NULL DEFAULT '', criado_por TEXT
);
CREATE TABLE IF NOT EXISTS traducao_cache (
    id INTEGER PRIMARY KEY AUTOINCREMENT, texto TEXT NOT NULL, idioma TEXT NOT NULL CHECK (idioma IN ('pt', 'en', 'zh')),
    traduzido TEXT, criado_em TEXT NOT NULL DEFAULT '', UNIQUE (texto, idioma)
);
CREATE INDEX IF NOT EXISTS idx_hist_tabela_registro ON historico_alteracao(tabela, registro_id);
CREATE INDEX IF NOT EXISTS idx_especificacao_caracteristica ON especificacao(caracteristica_id);
CREATE INDEX IF NOT EXISTS idx_auditoria_veiculo ON auditoria(veiculo_id);
CREATE INDEX IF NOT EXISTS idx_defeito_auditoria ON defeito(auditoria_id);
CREATE INDEX IF NOT EXISTS idx_acao_defeito ON acao(defeito_id);
CREATE INDEX IF NOT EXISTS idx_acao_evento_acao ON acao_evento(acao_id);
CREATE INDEX IF NOT EXISTS idx_sessao_veiculo ON sessao_medicao(veiculo_id);
CREATE INDEX IF NOT EXISTS idx_medicao_sessao ON medicao(sessao_id);
CREATE INDEX IF NOT EXISTS idx_naked_veiculo ON naked_test(veiculo_id);
CREATE INDEX IF NOT EXISTS idx_rascunho_auditoria ON rascunho_defeito(auditoria_id, status);
"""

# Visões (o aplicativo lê por elas). Horário de Brasília = UTC-3, sem horário de verão.
_VISOES = """
DROP VIEW IF EXISTS v_auditoria;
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

DROP VIEW IF EXISTS v_defeito;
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

DROP VIEW IF EXISTS v_acao;
CREATE VIEW v_acao AS
SELECT ac.id, ac.defeito_id, ac.tipo, ac.descricao, ac.s, ac.o, ac.d, ac.rpn, dep.setor, dep.estacao, ac.responsavel, ac.responsavel_matricula, ac.qualidade_matricula, ac.qualidade_nome, d.turno, ac.prazo,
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
  LEFT JOIN peca_catalogo pc ON pc.codigo = d.peca_codigo
  LEFT JOIN departamento dep ON dep.codigo = d.departamento_codigo;

DROP VIEW IF EXISTS v_medicao;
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

DROP VIEW IF EXISTS v_naked;
CREATE VIEW v_naked AS
SELECT n.id, n.veiculo_id, n.data, n.problema, n.criticidade, n.criado_em, v.barcode, v.modelo_codigo, m.marca
  FROM naked_test n
  JOIN veiculo v ON v.id = n.veiculo_id
  JOIN modelo m ON m.codigo = v.modelo_codigo
 WHERE n.ativo = 1;
"""


# Cada departamento aponta para o setor e a estação do cadastro de usuários do QAPP (editável em Auditoria › Cadastros › Departamentos).
# Semeado uma única vez (marca `_mapa_departamentos` em `parametro`); depois quem manda é o cadastro.
MAPA_PADRAO = {'D1': ('LOGISTICA', ''), 'D2': ('BODY SHOP', 'BODY'), 'D3': ('PAINT SHOP', 'PAINT'), 'D4': ('SMALL PARTS', ''),
               'D5': ('TRIM SHOP', 'TRIM'), 'D6': ('FAI/PDI', 'FAI'), 'QC': ('QUALIDADE QC', '')}


def _colunas(conn) -> None:
    """Colunas acrescentadas depois da primeira versão (bancos já criados)."""
    for tabela, coluna, tipo in (('departamento', 'setor', 'TEXT'), ('departamento', 'estacao', 'TEXT'), ('acao', 'responsavel_matricula', 'INTEGER'),
                                  ('acao', 'qualidade_matricula', 'INTEGER'), ('acao', 'qualidade_nome', 'TEXT'), ('defeito', 'turno', 'TEXT'),
                                  ('defeito', 'responsavel_matricula', 'INTEGER'), ('defeito', 'responsavel_nome', 'TEXT'),
                                  ('defeito', 'qualidade_matricula', 'INTEGER'), ('defeito', 'qualidade_nome', 'TEXT')):
        if coluna not in {r[1] for r in conn.execute(f'PRAGMA table_info({tabela})')}:
            conn.execute(f'ALTER TABLE {tabela} ADD COLUMN {coluna} {tipo}')      # nomes fixos do código
    if 'qualidade_estacao' in {r[1] for r in conn.execute('PRAGMA table_info(departamento)')}:       # coluna que existiu por pouco tempo
        conn.execute('ALTER TABLE departamento DROP COLUMN qualidade_estacao')
    for tabela in ('departamento', 'acao'):          # o grupo responsável saiu: vale o setor e a estação do departamento
        if 'grupo_responsavel' in {r[1] for r in conn.execute(f'PRAGMA table_info({tabela})')}:
            conn.execute('DROP VIEW IF EXISTS v_acao')                       # a visão antiga lê a coluna; é recriada logo depois
            conn.execute(f'ALTER TABLE {tabela} DROP COLUMN grupo_responsavel')


def _mapa(conn) -> None:
    if conn.execute("SELECT 1 FROM parametro WHERE chave = '_mapa_departamentos'").fetchone() is None:
        for codigo, (setor, estacao) in MAPA_PADRAO.items():
            conn.execute('UPDATE departamento SET setor = ?, estacao = ? WHERE codigo = ? AND setor IS NULL AND estacao IS NULL', (setor, estacao, codigo))
        conn.execute("INSERT INTO parametro (chave, valor_num, descricao) VALUES ('_mapa_departamentos', 1, 'Mapa padrão departamento → setor/estação já aplicado')")


def ensure_audit_veicular(get_conn=get_conn) -> None:
    """Idempotente: cria o que falta e carrega os cadastros iniciais só se o banco ainda não tem modelos."""
    with get_schema_lock(BIND):
        conn = get_conn(BIND)
        try:
            conn.executescript(_TABELAS)
            _colunas(conn)
            conn.executescript(_VISOES)
            if conn.execute('SELECT 1 FROM modelo LIMIT 1').fetchone() is None:
                conn.executescript('BEGIN;\n' + DADOS_INICIAIS.read_text(encoding='utf-8') + '\nCOMMIT;')
            _mapa(conn)
            conn.commit()
        finally:
            conn.close()


def ensure_all() -> None:
    ensure_audit_veicular()
