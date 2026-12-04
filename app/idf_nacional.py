"""Nacionais › Fechamento IDF: bases do IDF nacional (Fase 1: importação e conferência).

Reproduz a leitura do motor atual (Z:\\D-NACIONAIS\\Planilha de fechamento do IDF, Fechamento do IDF.xlsm + VBA):
- Base identificada pelo cabeçalho, não pelo nome do arquivo. CSV em UTF-8, UTF-8 BOM, UTF-16 ou cp1252, com ';' ou ',';
  XLSX com cabeçalho em qualquer uma das 20 primeiras linhas.
- Registro e Frequência da Master List Nacional, cadastro de fornecedores e BOM são exportações completas: cada
  importação substitui o conjunto anterior. A BOM guarda versões (o fechamento futuro usa a BOM do mês).
- Veículos produzidos são cumulativos: VIN único, somente o ponto final (LIBERAÇÃO FINAL ou, nos relatórios até
  set/2026, KEEPER FINAL SUV) quando o arquivo traz Endereço; família pelo texto do Produto (TIGGO 8→T1A,
  TIGGO 7→T1E, TIGGO 5X→T19, UNI-T→UNI-T, CS75→C928). Se o mesmo VIN aparecer mais de uma vez, vale a data mais antiga.
- Status p/ IDF (Power Query): 2- Contenção ≠ Done → Não Respondido; 3 - Retorno de 8D ≠ Done → Em Andamento;
  senão Concluído. RNC/AQ2 repetido fica marcado como duplicado; vale a primeira linha, como no Power Query.
- Do cadastro de fornecedores entram somente nome e certificações (ISG); contatos, e-mails e telefones são descartados.

Somente o bind nacionais é alterado. Cálculo do fechamento fica para a Fase 2.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import threading
import unicodedata
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from typing import Any, Iterable

from app.db_sqlite import get_conn, get_schema_lock

BIND = 'nacionais'
FAMILIAS = ('T19', 'T1E', 'T1A', 'UNI-T', 'C928')
FAMILIA_MARCA = {'T19': 'CHERY', 'T1E': 'CHERY', 'T1A': 'CHERY', 'UNI-T': 'CHANGAN', 'C928': 'CHANGAN'}
# Ordem importa: o primeiro texto encontrado no Produto define a família (mesma ordem do Power Query).
PRODUTO_FAMILIA = (('TIGGO 8', 'T1A'), ('TIGGO 7', 'T1E'), ('TIGGO 5X', 'T19'), ('UNI-T', 'UNI-T'), ('CS75', 'C928'),
                   # CS55 não está na BOM nem no IDF; só fica identificado (aparece em "Outras", não em "sem família").
                   ('CS55', 'C655'))
# Ponto final de produção no relatório de movimentação. Os relatórios até set/2026 usam "KEEPER FINAL SUV"
# (o CSV tratado de jan–out/2026 do processo atual foi gerado a partir deles); os seguintes, "LIBERAÇÃO FINAL".
ENDERECOS_FINAIS = {'LIBERACAO FINAL', 'KEEPER FINAL SUV'}
MESES = ('Janeiro', 'Fevereiro', 'Março', 'Abril', 'Maio', 'Junho', 'Julho', 'Agosto', 'Setembro', 'Outubro',
         'Novembro', 'Dezembro')

BASES = {
    'registro': {'label': 'Master List - Registro (RNC/AQ)', 'modo': 'substitui'},
    'frequencia': {'label': 'Master List - Frequência', 'modo': 'substitui'},
    'producao': {'label': 'Veículos produzidos', 'modo': 'acumula'},
    'bom': {'label': 'Bill of Materials (BOM)', 'modo': 'versiona'},
    'lista_idf': {'label': 'Lista das planilhas IDF (carteira)', 'modo': 'substitui'},
    'fornecedor': {'label': 'Cadastro de fornecedores (certificações)', 'modo': 'substitui'},
}
SNAPSHOT_TABLES = {'registro': 'idf_rnc_registro', 'frequencia': 'idf_rnc_frequencia', 'fornecedor': 'idf_fornecedor_cert',
                   'lista_idf': 'idf_fornecedor'}
REDUCTION_RATIO = 0.8  # Substituir por um arquivo com menos de 80% das linhas atuais exige confirmação.
MAX_FILE_BYTES = 40 * 1024 * 1024
MAX_WARNINGS = 30
HEADER_SCAN_ROWS = 20

_IMPORT_LOCK = threading.Lock()


# ------------------------------------------------------------------------------------------- normalização

def hkey(value: Any) -> str:
    """Chave de comparação: sem acento, maiúscula, só letras/dígitos separados por um espaço."""
    text = unicodedata.normalize('NFKD', str(value if value is not None else ''))
    text = ''.join(ch for ch in text if not unicodedata.combining(ch)).upper()
    return re.sub(r'[^A-Z0-9]+', ' ', text).strip()


def text(value: Any) -> str:
    if value is None:
        return ''
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return ' '.join(str(value).split())


def parse_number(value: Any) -> float | None:
    if value is None or value == '':
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    raw = str(value).strip().replace(' ', '')
    if not raw:
        return None
    if ',' in raw and '.' in raw:
        raw = raw.replace('.', '').replace(',', '.')
    elif ',' in raw:
        raw = raw.replace(',', '.')
    try:
        return float(raw)
    except ValueError:
        return None


def parse_date(value: Any) -> date | None:
    if value is None or value == '':
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        serial = float(value)
        return date(1899, 12, 30) + timedelta(days=int(serial)) if 20000 <= serial <= 80000 else None
    raw = str(value).strip()
    if re.fullmatch(r'\d{5}(\.0+)?', raw):
        return parse_date(float(raw))
    for fmt in ('%d/%m/%Y', '%d/%m/%Y %H:%M', '%d/%m/%Y %H:%M:%S', '%Y-%m-%d', '%Y-%m-%d %H:%M:%S', '%Y-%m-%dT%H:%M:%S',
                '%d/%m/%y'):
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    return None


def familia_do_produto(*values: Any) -> str:
    """Família de fábrica pelo texto do produto/modelo (regra do Power Query). '' quando não identificada."""
    for value in values:
        upper = text(value).upper()
        if not upper:
            continue
        if upper in FAMILIAS:
            return upper
        for needle, familia in PRODUTO_FAMILIA:
            if needle in upper:
                return familia
    return ''


def familia_da_coluna_bom(header: str) -> str:
    key = hkey(header)
    for prefix, familia in (('T19', 'T19'), ('T1E', 'T1E'), ('T1A', 'T1A'), ('UNI T', 'UNI-T'), ('C928', 'C928')):
        if key == prefix or key.startswith(prefix + ' '):
            return familia
    return ''


def categoria_normalizada(value: Any) -> str:
    key = hkey(value)
    if 'ALERTA' in key:
        return 'AQ'
    if key.startswith('RNC'):
        return 'RNC'
    return 'OUTRO' if key else ''


def status_idf(contencao: Any, retorno_8d: Any) -> str:
    if hkey(contencao) != 'DONE':
        return 'Não Respondido'
    if hkey(retorno_8d) != 'DONE':
        return 'Em Andamento'
    return 'Concluído'


def resolver_fornecedor(nome: Any, carteira: Iterable[str], aliases: dict[str, str]) -> tuple[str, str]:
    """(chave da carteira, tipo) para um nome de fornecedor de qualquer base.

    tipo: 'alias' (correspondência manual; chave vazia = marcado como fora da carteira), 'exato', 'auto' (a chave
    aparece como palavras inteiras no nome, sem ambiguidade) ou '' quando não há correspondência.
    """
    key = hkey(nome)
    if not key:
        return '', ''
    if key in aliases:
        return aliases[key], 'alias'
    keys = set(carteira)
    if key in keys:
        return key, 'exato'
    padded = f' {key} '
    candidates = [item for item in keys if item and f' {item} ' in padded]
    if not candidates:
        return '', ''
    candidates.sort(key=len, reverse=True)
    if len(candidates) > 1 and len(candidates[0]) == len(candidates[1]):
        return '', ''
    return candidates[0], 'auto'


# ------------------------------------------------------------------------------------------------ schema

def ensure_idf_tables() -> None:
    with get_schema_lock(BIND):
        conn = get_conn(BIND)
        try:
            conn.executescript('''
            CREATE TABLE IF NOT EXISTS idf_import_lote (
                id INTEGER PRIMARY KEY AUTOINCREMENT, base TEXT NOT NULL, arquivo TEXT, sha256 TEXT, formato TEXT,
                linhas_lidas INTEGER DEFAULT 0, linhas_aceitas INTEGER DEFAULT 0, linhas_rejeitadas INTEGER DEFAULT 0,
                duplicadas INTEGER DEFAULT 0, avisos TEXT, status TEXT NOT NULL, mensagem TEXT,
                importado_em TEXT, importado_por TEXT);
            CREATE INDEX IF NOT EXISTS ix_idf_import_lote_base ON idf_import_lote (base, status, id);

            CREATE TABLE IF NOT EXISTS idf_rnc_registro (
                id INTEGER PRIMARY KEY AUTOINCREMENT, lote_id INTEGER, linha INTEGER, rnc_aq TEXT, id_app TEXT,
                ano_lista INTEGER, data TEXT, ano INTEGER, mes INTEGER, categoria_origem TEXT, categoria TEXT,
                fornecedor TEXT, fornecedor_norm TEXT, modelo TEXT, part_number TEXT, part_name TEXT,
                qtd_reclamada REAL, contencao TEXT, retorno_8d TEXT, status_geral TEXT, status_idf TEXT,
                duplicado INTEGER DEFAULT 0);
            CREATE INDEX IF NOT EXISTS ix_idf_rnc_registro_periodo ON idf_rnc_registro (ano, mes);
            CREATE INDEX IF NOT EXISTS ix_idf_rnc_registro_rnc ON idf_rnc_registro (rnc_aq);

            CREATE TABLE IF NOT EXISTS idf_rnc_frequencia (
                id INTEGER PRIMARY KEY AUTOINCREMENT, lote_id INTEGER, linha INTEGER, rnc_aq TEXT, id_app TEXT,
                data TEXT, ano INTEGER, mes INTEGER, mes_nome TEXT, categoria TEXT, fornecedor TEXT,
                fornecedor_norm TEXT, modelo TEXT, part_number TEXT, part_name TEXT, qtd_reclamada REAL);
            CREATE INDEX IF NOT EXISTS ix_idf_rnc_frequencia_rnc ON idf_rnc_frequencia (rnc_aq);

            CREATE TABLE IF NOT EXISTS idf_producao_vin (
                vin TEXT PRIMARY KEY, data TEXT NOT NULL, ano INTEGER NOT NULL, mes INTEGER NOT NULL, familia TEXT,
                familia_origem TEXT, produto TEXT, op TEXT, endereco TEXT, arquivo TEXT, lote_id INTEGER,
                atualizado_em TEXT);
            CREATE INDEX IF NOT EXISTS ix_idf_producao_vin_periodo ON idf_producao_vin (ano, mes, familia);

            CREATE TABLE IF NOT EXISTS idf_bom_versao (
                id INTEGER PRIMARY KEY AUTOINCREMENT, lote_id INTEGER, vigente_desde TEXT, colunas TEXT, itens INTEGER);
            CREATE TABLE IF NOT EXISTS idf_bom_item (
                id INTEGER PRIMARY KEY AUTOINCREMENT, versao_id INTEGER NOT NULL, linha INTEGER, numero TEXT,
                part_number TEXT, descricao TEXT, unidade TEXT, fornecedor TEXT, fornecedor_norm TEXT);
            CREATE INDEX IF NOT EXISTS ix_idf_bom_item_versao ON idf_bom_item (versao_id);
            CREATE TABLE IF NOT EXISTS idf_bom_qtd (
                item_id INTEGER NOT NULL, versao TEXT NOT NULL, familia TEXT NOT NULL, qtd REAL NOT NULL,
                PRIMARY KEY (item_id, versao));

            CREATE TABLE IF NOT EXISTS idf_fornecedor (
                chave TEXT PRIMARY KEY, nome TEXT, arquivo TEXT, caminho TEXT, ativo INTEGER DEFAULT 1,
                lote_id INTEGER, atualizado_em TEXT);
            CREATE TABLE IF NOT EXISTS idf_fornecedor_alias (
                alias_norm TEXT PRIMARY KEY, alias_exibicao TEXT, fornecedor_chave TEXT NOT NULL,
                criado_em TEXT, criado_por TEXT);
            CREATE TABLE IF NOT EXISTS idf_fornecedor_cert (
                id INTEGER PRIMARY KEY AUTOINCREMENT, lote_id INTEGER, fornecedor TEXT, fornecedor_norm TEXT,
                nome_fantasia TEXT, tipo TEXT, possui TEXT, informacao TEXT, data_certificacao TEXT, valido_ate TEXT);
            ''')
            conn.commit()
        finally:
            conn.close()


# ----------------------------------------------------------------------------------------- leitura bruta

SIGNATURES = (
    # (base, cabeçalhos obrigatórios, cabeçalhos que não podem existir). A ordem resolve sobreposições.
    ('frequencia', {'RNC AQ2', 'FORNECEDOR', 'DATA', 'QTT RECLAMADA', 'QTT REPOSTA'}, set()),
    ('registro', {'RNC AQ2', 'FORNECEDOR', 'DATA', 'ANO', '2 CONTECAO', '3 RETORNO DE 8D EM ATRASO'}, set()),
    ('bom', {'COMPONENTE', 'DESCRICAO COMPONENTE', 'FORNECEDOR'}, set()),
    ('lista_idf', {'FORNECEDOR', 'ARQUIVO', 'CAMINHO'}, set()),
    ('fornecedor', {'FORNECEDOR', 'NOME FANTASIA', '1 CERTIFICACAO IATF 16949'}, set()),
    ('producao', {'VIN', 'DATA'}, set()),
)


def detect_base(header: list[Any]) -> str:
    keys = {hkey(item) for item in header if text(item)}
    for base, required, forbidden in SIGNATURES:
        if required <= keys and not (forbidden & keys):
            if base == 'producao' and not ({'PRODUTO', 'MODELO FABRI', 'FAMILIA', 'MODELO'} & keys):
                continue
            return base
    return ''


def decode_bytes(content: bytes) -> str:
    if content[:2] in (b'\xff\xfe', b'\xfe\xff'):
        return content.decode('utf-16')
    if content[:3] == b'\xef\xbb\xbf':
        return content[3:].decode('utf-8')
    try:
        return content.decode('utf-8')
    except UnicodeDecodeError:
        return content.decode('cp1252')


def _csv_rows(content: bytes) -> list[list[str]]:
    decoded = decode_bytes(content)
    first = decoded.split('\n', 1)[0]
    delimiter = ';' if first.count(';') >= first.count(',') else ','
    return list(csv.reader(io.StringIO(decoded, newline=''), delimiter=delimiter))


def read_table(filename: str, content: bytes) -> tuple[str, list[str], list[list[Any]], int, str]:
    """(base, cabeçalho, linhas de dados, número da linha do cabeçalho, formato)."""
    lower = filename.lower()
    if lower.endswith(('.csv', '.txt')):
        rows = _csv_rows(content)
        for index, row in enumerate(rows[:HEADER_SCAN_ROWS]):
            base = detect_base(row)
            if base:
                return base, [text(item) for item in row], rows[index + 1:], index + 1, 'csv'
        return '', [], [], 0, 'csv'
    if lower.endswith(('.xlsx', '.xlsm')):
        from openpyxl import load_workbook
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        try:
            for sheet in workbook.worksheets:
                iterator = sheet.iter_rows(values_only=True)
                for index, row in enumerate(iterator):
                    if index >= HEADER_SCAN_ROWS:
                        break
                    base = detect_base(list(row))
                    if base:
                        header = [text(item) for item in row]
                        return base, header, [list(item) for item in iterator], index + 1, f'xlsx:{sheet.title}'
        finally:
            workbook.close()
        return '', [], [], 0, 'xlsx'
    raise ValueError('Formato não suportado. Envie CSV ou XLSX.')


class _Row:
    """Acesso por cabeçalho normalizado (o primeiro com aquele nome vence, como no Power Query)."""

    def __init__(self, header: list[str]):
        self.index: dict[str, int] = {}
        for position, name in enumerate(header):
            key = hkey(name)
            if key and key not in self.index:
                self.index[key] = position

    def has(self, *keys: str) -> bool:
        return all(key in self.index for key in keys)

    def get(self, row: list[Any], key: str) -> Any:
        position = self.index.get(key)
        return row[position] if position is not None and position < len(row) else None


def _blank(row: list[Any]) -> bool:
    return not any(text(item) for item in row)


# ------------------------------------------------------------------------------------------------ parsers

def parse_registro(header: list[str], rows: list[list[Any]], first_line: int) -> dict:
    cols = _Row(header)
    category_key = 'CATEGORIA DA RECLAMACAO' if cols.has('CATEGORIA DA RECLAMACAO') else 'CATEGORIA'
    records, warnings = [], []
    seen: set[str] = set()
    rejected = duplicated = 0
    unknown_categories: Counter = Counter()
    for offset, row in enumerate(rows):
        if _blank(row):
            continue
        line = first_line + offset + 1
        rnc = text(cols.get(row, 'RNC AQ2'))
        day = parse_date(cols.get(row, 'DATA'))
        if not rnc:
            rejected += 1
            _warn(warnings, f'Linha {line}: sem RNC/AQ2, ignorada.')
            continue
        if day is None:
            _warn(warnings, f'Linha {line} ({rnc}): data inválida ou vazia; fica fora dos meses.')
        is_dup = rnc.upper() in seen
        seen.add(rnc.upper())
        if is_dup:
            duplicated += 1
            _warn(warnings, f'Linha {line}: {rnc} repetido; vale a primeira linha (como no Power Query).')
        category_raw = text(cols.get(row, category_key))
        category = categoria_normalizada(category_raw)
        if category == 'OUTRO':
            unknown_categories[category_raw] += 1
        contencao = text(cols.get(row, '2 CONTECAO'))
        retorno = text(cols.get(row, '3 RETORNO DE 8D EM ATRASO'))
        ano_lista = parse_number(cols.get(row, 'ANO'))
        records.append({
            'linha': line, 'rnc_aq': rnc, 'id_app': text(cols.get(row, 'ID APP')),
            'ano_lista': int(ano_lista) if ano_lista else None,
            'data': day.isoformat() if day else None, 'ano': day.year if day else None, 'mes': day.month if day else None,
            'categoria_origem': category_raw, 'categoria': category,
            'fornecedor': text(cols.get(row, 'FORNECEDOR')), 'fornecedor_norm': hkey(cols.get(row, 'FORNECEDOR')),
            'modelo': text(cols.get(row, 'MODELO')), 'part_number': text(cols.get(row, 'PART NUMBER')),
            'part_name': text(cols.get(row, 'PART NAME')), 'qtd_reclamada': parse_number(cols.get(row, 'QTT RECLAMADA')),
            'contencao': contencao, 'retorno_8d': retorno, 'status_geral': text(cols.get(row, 'STATUS GERAL')),
            'status_idf': status_idf(contencao, retorno), 'duplicado': 1 if is_dup else 0,
        })
    for value, count in unknown_categories.most_common():
        _warn(warnings, f'Categoria não reconhecida como RNC/AQ: "{value or "(vazia)"}" em {count} linha(s).')
    return {'records': records, 'rejected': rejected, 'duplicated': duplicated, 'warnings': warnings}


def parse_frequencia(header: list[str], rows: list[list[Any]], first_line: int) -> dict:
    cols = _Row(header)
    category_key = 'CATEGORIA DA RECLAMACAO' if cols.has('CATEGORIA DA RECLAMACAO') else 'CATEGORIA'
    records, warnings = [], []
    rejected = 0
    for offset, row in enumerate(rows):
        if _blank(row):
            continue
        line = first_line + offset + 1
        rnc = text(cols.get(row, 'RNC AQ2'))
        if not rnc:
            rejected += 1
            _warn(warnings, f'Linha {line}: sem RNC/AQ2, ignorada.')
            continue
        day = parse_date(cols.get(row, 'DATA'))
        records.append({
            'linha': line, 'rnc_aq': rnc, 'id_app': text(cols.get(row, 'ID APP')),
            'data': day.isoformat() if day else None, 'ano': day.year if day else None, 'mes': day.month if day else None,
            'mes_nome': text(cols.get(row, 'MES')), 'categoria': categoria_normalizada(cols.get(row, category_key)),
            'fornecedor': text(cols.get(row, 'FORNECEDOR')), 'fornecedor_norm': hkey(cols.get(row, 'FORNECEDOR')),
            'modelo': text(cols.get(row, 'MODELO')), 'part_number': text(cols.get(row, 'PART NUMBER')),
            'part_name': text(cols.get(row, 'PART NAME')), 'qtd_reclamada': parse_number(cols.get(row, 'QTT RECLAMADA')),
        })
    return {'records': records, 'rejected': rejected, 'duplicated': 0, 'warnings': warnings}


def parse_producao(header: list[str], rows: list[list[Any]], first_line: int, filename: str = '') -> dict:
    cols = _Row(header)
    has_address = cols.has('ENDERECO')
    by_vin: dict[str, dict] = {}
    warnings: list[str] = []
    rejected = skipped_address = duplicated = 0
    no_family: Counter = Counter()
    skipped_names: Counter = Counter()
    if not has_address:
        _warn(warnings, 'Arquivo sem coluna Endereço: considerado já tratado (somente ponto final de produção).')
    for offset, row in enumerate(rows):
        if _blank(row):
            continue
        line = first_line + offset + 1
        vin = text(cols.get(row, 'VIN')).upper()
        if not vin or vin == 'VIN':
            rejected += 1
            continue
        address = text(cols.get(row, 'ENDERECO'))
        if has_address and hkey(address) not in ENDERECOS_FINAIS:
            skipped_address += 1
            skipped_names[address or '(vazio)'] += 1
            continue
        day = parse_date(cols.get(row, 'DATA'))
        if day is None:
            rejected += 1
            _warn(warnings, f'Linha {line} ({vin}): data inválida, ignorada.')
            continue
        produto = text(cols.get(row, 'PRODUTO'))
        familia = familia_do_produto(produto, cols.get(row, 'MODELO FABRI'), cols.get(row, 'MODELO'))
        origem = 'produto' if familia else ''
        if not familia:
            informed = text(cols.get(row, 'FAMILIA')).upper()
            if informed and hkey(informed) not in ('NAO IDENTIFICADO', ''):
                familia, origem = informed, 'arquivo'
            else:
                no_family[produto or '(sem produto)'] += 1
        record = {'vin': vin, 'data': day.isoformat(), 'ano': day.year, 'mes': day.month, 'familia': familia,
                  'familia_origem': origem, 'produto': produto, 'op': text(cols.get(row, 'OP')),
                  'endereco': address or 'LIBERAÇÃO FINAL', 'arquivo': filename}
        current = by_vin.get(vin)
        if current:
            duplicated += 1
            if record['data'] < current['data']:
                by_vin[vin] = record
        else:
            by_vin[vin] = record
    if skipped_address:
        sample = ', '.join(f'{name} ({count})' for name, count in skipped_names.most_common(5))
        _warn(warnings, f'{skipped_address} linha(s) fora do ponto final (LIBERAÇÃO FINAL / KEEPER FINAL SUV) '
                        f'ignoradas. Endereços: {sample}.')
    total_no_family = sum(no_family.values())
    if total_no_family:
        sample = ', '.join(f'{name} ({count})' for name, count in no_family.most_common(5))
        _warn(warnings, f'{total_no_family} VIN(s) sem família identificada. Ex.: {sample}.')
    return {'records': list(by_vin.values()), 'rejected': rejected, 'duplicated': duplicated, 'warnings': warnings,
            'skipped': skipped_address}


BOM_STOP_HEADERS = {'QTDS PCS CHERY', 'CHANGAN'}


def parse_bom(header: list[str], rows: list[list[Any]], first_line: int) -> dict:
    cols = _Row(header)
    warnings: list[str] = []
    supplier_pos = cols.index['FORNECEDOR']
    version_cols: list[tuple[int, str, str]] = []
    for position in range(supplier_pos + 1, len(header)):
        name = header[position]
        key = hkey(name)
        if not key:
            continue
        if key in BOM_STOP_HEADERS:
            break
        familia = familia_da_coluna_bom(name)
        if not familia:
            _warn(warnings, f'Coluna "{name}" não corresponde a uma família (T19, T1E, T1A, UNI-T, C928); ignorada.')
            continue
        if any(name == existing for _, existing, _ in version_cols):
            break  # Colunas repetidas depois do bloco de versões são totais calculados na planilha.
        version_cols.append((position, name, familia))
    if not version_cols:
        raise ValueError('BOM sem colunas de versão reconhecidas (T19…, T1E…, T1A…, UNI-T, C928).')
    items = []
    rejected = 0
    seen: Counter = Counter()
    for offset, row in enumerate(rows):
        if _blank(row):
            continue
        line = first_line + offset + 1
        pn = text(cols.get(row, 'COMPONENTE'))
        if not pn:
            rejected += 1
            continue
        supplier = text(cols.get(row, 'FORNECEDOR'))
        if not supplier:
            _warn(warnings, f'Linha {line} ({pn}): sem fornecedor.')
        quantities = {}
        for position, name, familia in version_cols:
            value = parse_number(row[position] if position < len(row) else None)
            if value:
                quantities[name] = (familia, value)
        seen[(pn.upper(), hkey(supplier))] += 1
        items.append({'linha': line, 'numero': text(cols.get(row, 'N')), 'part_number': pn,
                      'descricao': text(cols.get(row, 'DESCRICAO COMPONENTE')), 'unidade': text(cols.get(row, 'UNID')),
                      'fornecedor': supplier, 'fornecedor_norm': hkey(supplier), 'qtd': quantities})
    duplicated = sum(count - 1 for count in seen.values() if count > 1)
    if duplicated:
        _warn(warnings, f'{duplicated} linha(s) com Part Number e fornecedor repetidos (mantidas, como na planilha).')
    return {'records': items, 'rejected': rejected, 'duplicated': duplicated, 'warnings': warnings,
            'colunas': {name: familia for _, name, familia in version_cols}}


def parse_lista_idf(header: list[str], rows: list[list[Any]], first_line: int) -> dict:
    cols = _Row(header)
    records, warnings = {}, []
    rejected = duplicated = 0
    for offset, row in enumerate(rows):
        if _blank(row):
            continue
        name = text(cols.get(row, 'FORNECEDOR'))
        key = hkey(name)
        if not key:
            rejected += 1
            continue
        if key in records:
            duplicated += 1
            _warn(warnings, f'Fornecedor "{name}" repetido na lista; vale a primeira linha.')
            continue
        records[key] = {'chave': key, 'nome': name, 'arquivo': text(cols.get(row, 'ARQUIVO')),
                        'caminho': text(cols.get(row, 'CAMINHO'))}
    return {'records': list(records.values()), 'rejected': rejected, 'duplicated': duplicated, 'warnings': warnings}


CERT_COLUMNS = (('1 CERTIFICACAO IATF 16949', 'IATF 16949'), ('2 CERTIFICACAO ISO 9001', 'ISO 9001'),
                ('3 CERTIFICACAO ISO 14001', 'ISO 14001'), ('4 OUTRA CERTIFICACAO', 'Outra'),
                ('5 OUTRA CERTIFICACAO', 'Outra'))


def _sim_nao(value: str) -> str:
    key = hkey(value)
    if key.startswith('SIM'):
        return 'SIM'
    if key.startswith('NAO') or key.startswith('NO '):
        return 'NAO'
    return ''


def parse_fornecedor(header: list[str], rows: list[list[Any]], first_line: int) -> dict:
    cols = _Row(header)
    positions = [(cols.index[key], tipo) for key, tipo in CERT_COLUMNS if key in cols.index]
    records, warnings = [], []
    rejected = 0
    for offset, row in enumerate(rows):
        if _blank(row):
            continue
        supplier = text(cols.get(row, 'FORNECEDOR'))
        if not supplier:
            rejected += 1
            continue
        fantasia = text(cols.get(row, 'NOME FANTASIA'))
        before = len(records)
        for position, tipo in positions:
            def cell(delta: int) -> Any:
                return row[position + delta] if position + delta < len(row) else None
            info = text(cell(0))
            started = parse_date(cell(1))
            valid = parse_date(cell(2))
            if tipo == 'Outra':
                possui = 'NAO' if _sim_nao(info) == 'NAO' else ('SIM' if info else '')
            else:
                possui = _sim_nao(info)
            if not (info or started or valid):
                continue
            records.append({'fornecedor': supplier, 'fornecedor_norm': hkey(supplier), 'nome_fantasia': fantasia,
                            'tipo': tipo if tipo != 'Outra' or not info or possui == 'NAO' else f'Outra: {info}'[:120],
                            'possui': possui, 'informacao': info[:200],
                            'data_certificacao': started.isoformat() if started else None,
                            'valido_ate': valid.isoformat() if valid else None})
        if len(records) == before:  # registra a presença no cadastro mesmo sem certificação informada
            records.append({'fornecedor': supplier, 'fornecedor_norm': hkey(supplier), 'nome_fantasia': fantasia,
                            'tipo': '', 'possui': '', 'informacao': '', 'data_certificacao': None, 'valido_ate': None})
    return {'records': records, 'rejected': rejected, 'duplicated': 0, 'warnings': warnings}


def _warn(warnings: list[str], message: str) -> None:
    if len(warnings) < MAX_WARNINGS:
        warnings.append(message)
    elif len(warnings) == MAX_WARNINGS:
        warnings.append('Outros avisos omitidos.')


# ------------------------------------------------------------------------------------------------- gravação

def _current_rows(conn, base: str) -> int:
    if base == 'lista_idf':
        return conn.execute('SELECT COUNT(*) FROM idf_fornecedor WHERE ativo = 1').fetchone()[0]
    if base == 'bom':
        row = conn.execute('SELECT itens FROM idf_bom_versao ORDER BY id DESC LIMIT 1').fetchone()
        return int(row[0]) if row else 0
    if base in SNAPSHOT_TABLES:
        return conn.execute(f'SELECT COUNT(*) FROM {SNAPSHOT_TABLES[base]}').fetchone()[0]
    return 0


def _latest_ok_sha(conn, base: str) -> str:
    row = conn.execute("SELECT sha256 FROM idf_import_lote WHERE base = ? AND status = 'ok' ORDER BY id DESC LIMIT 1",
                       (base,)).fetchone()
    return row[0] if row else ''


def _insert_lote(conn, base: str, filename: str, digest: str, formato: str, parsed: dict | None, status: str,
                 message: str, user: str, now: str, read: int = 0) -> int:
    parsed = parsed or {}
    cursor = conn.execute(
        '''INSERT INTO idf_import_lote (base, arquivo, sha256, formato, linhas_lidas, linhas_aceitas, linhas_rejeitadas,
               duplicadas, avisos, status, mensagem, importado_em, importado_por) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)''',
        (base, filename, digest, formato, read, len(parsed.get('records') or []), parsed.get('rejected', 0),
         parsed.get('duplicated', 0), json.dumps(parsed.get('warnings') or [], ensure_ascii=False), status, message,
         now, user))
    return cursor.lastrowid


def _write(conn, base: str, parsed: dict, lote_id: int, now: str) -> dict:
    records = parsed['records']
    if base == 'registro':
        conn.execute('DELETE FROM idf_rnc_registro')
        fields = ('linha', 'rnc_aq', 'id_app', 'ano_lista', 'data', 'ano', 'mes', 'categoria_origem', 'categoria',
                  'fornecedor', 'fornecedor_norm', 'modelo', 'part_number', 'part_name', 'qtd_reclamada', 'contencao',
                  'retorno_8d', 'status_geral', 'status_idf', 'duplicado')
        _insert_many(conn, 'idf_rnc_registro', fields, records, lote_id)
        return {}
    if base == 'frequencia':
        conn.execute('DELETE FROM idf_rnc_frequencia')
        fields = ('linha', 'rnc_aq', 'id_app', 'data', 'ano', 'mes', 'mes_nome', 'categoria', 'fornecedor',
                  'fornecedor_norm', 'modelo', 'part_number', 'part_name', 'qtd_reclamada')
        _insert_many(conn, 'idf_rnc_frequencia', fields, records, lote_id)
        return {}
    if base == 'fornecedor':
        conn.execute('DELETE FROM idf_fornecedor_cert')
        fields = ('fornecedor', 'fornecedor_norm', 'nome_fantasia', 'tipo', 'possui', 'informacao', 'data_certificacao',
                  'valido_ate')
        _insert_many(conn, 'idf_fornecedor_cert', fields, records, lote_id)
        return {}
    if base == 'lista_idf':
        conn.execute('UPDATE idf_fornecedor SET ativo = 0')
        conn.executemany(
            '''INSERT INTO idf_fornecedor (chave, nome, arquivo, caminho, ativo, lote_id, atualizado_em)
               VALUES (?,?,?,?,1,?,?) ON CONFLICT(chave) DO UPDATE SET nome=excluded.nome, arquivo=excluded.arquivo,
               caminho=excluded.caminho, ativo=1, lote_id=excluded.lote_id, atualizado_em=excluded.atualizado_em''',
            [(item['chave'], item['nome'], item['arquivo'], item['caminho'], lote_id, now) for item in records])
        return {}
    if base == 'bom':
        cursor = conn.execute('INSERT INTO idf_bom_versao (lote_id, vigente_desde, colunas, itens) VALUES (?,?,?,?)',
                              (lote_id, now[:10], json.dumps(parsed['colunas'], ensure_ascii=False), len(records)))
        version_id = cursor.lastrowid
        for item in records:
            item_id = conn.execute(
                '''INSERT INTO idf_bom_item (versao_id, linha, numero, part_number, descricao, unidade, fornecedor,
                       fornecedor_norm) VALUES (?,?,?,?,?,?,?,?)''',
                (version_id, item['linha'], item['numero'], item['part_number'], item['descricao'], item['unidade'],
                 item['fornecedor'], item['fornecedor_norm'])).lastrowid
            conn.executemany('INSERT INTO idf_bom_qtd (item_id, versao, familia, qtd) VALUES (?,?,?,?)',
                             [(item_id, name, familia, qtd) for name, (familia, qtd) in item['qtd'].items()])
        return {'versao_id': version_id}
    if base == 'producao':
        existing = {row[0]: row[1] for row in conn.execute('SELECT vin, data FROM idf_producao_vin')}
        inserted = updated = kept = 0
        rows = []
        for item in records:
            current = existing.get(item['vin'])
            if current is None:
                inserted += 1
            elif item['data'] < current:
                updated += 1
            else:
                kept += 1
                continue
            rows.append((item['vin'], item['data'], item['ano'], item['mes'], item['familia'], item['familia_origem'],
                         item['produto'], item['op'], item['endereco'], item['arquivo'], lote_id, now))
        conn.executemany(
            '''INSERT INTO idf_producao_vin (vin, data, ano, mes, familia, familia_origem, produto, op, endereco,
                   arquivo, lote_id, atualizado_em) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(vin) DO UPDATE SET data=excluded.data, ano=excluded.ano, mes=excluded.mes,
                   familia=excluded.familia, familia_origem=excluded.familia_origem, produto=excluded.produto,
                   op=excluded.op, endereco=excluded.endereco, arquivo=excluded.arquivo, lote_id=excluded.lote_id,
                   atualizado_em=excluded.atualizado_em''', rows)
        if updated:
            _warn(parsed['warnings'], f'{updated} VIN(s) já existentes receberam data de liberação anterior.')
        return {'novos': inserted, 'atualizados': updated, 'mantidos': kept}
    raise ValueError(f'Base desconhecida: {base}')


def _insert_many(conn, table: str, fields: tuple[str, ...], records: list[dict], lote_id: int) -> None:
    columns = ('lote_id',) + fields
    sql = f'INSERT INTO {table} ({", ".join(columns)}) VALUES ({", ".join("?" for _ in columns)})'
    conn.executemany(sql, [(lote_id,) + tuple(item.get(field) for field in fields) for item in records])


PARSERS = {'registro': parse_registro, 'frequencia': parse_frequencia, 'bom': parse_bom, 'lista_idf': parse_lista_idf,
           'fornecedor': parse_fornecedor}


def importar_arquivo(filename: str, content: bytes, user: str, now: str, confirmar_reducao: bool = False) -> dict:
    """Importa um arquivo. status: ok, ignorado (idêntico ao último), confirmar (redução grande) ou erro."""
    result = {'arquivo': filename, 'base': '', 'base_label': '', 'status': 'erro', 'mensagem': '', 'avisos': [],
              'linhas_lidas': 0, 'linhas_aceitas': 0, 'linhas_rejeitadas': 0, 'duplicadas': 0}
    if len(content) > MAX_FILE_BYTES:
        result['mensagem'] = 'Arquivo acima de 40 MB.'
        return result
    if not content:
        result['mensagem'] = 'Arquivo vazio.'
        return result
    ensure_idf_tables()
    digest = hashlib.sha256(content).hexdigest()
    try:
        base, header, rows, header_line, formato = read_table(filename, content)
    except Exception as exc:  # arquivo corrompido, XLSX protegido etc.
        result['mensagem'] = f'Não foi possível ler o arquivo: {exc}'
        return result
    if not base:
        result['mensagem'] = 'Cabeçalho não reconhecido como nenhuma base do IDF.'
        return result
    result.update(base=base, base_label=BASES[base]['label'])
    read = sum(1 for row in rows if not _blank(row))
    result['linhas_lidas'] = read
    with _IMPORT_LOCK:
        conn = get_conn(BIND)
        try:
            if _latest_ok_sha(conn, base) == digest:
                result.update(status='ignorado', mensagem='Arquivo idêntico à última importação desta base.')
                return result
            try:
                if base == 'producao':
                    parsed = parse_producao(header, rows, header_line, filename)
                else:
                    parsed = PARSERS[base](header, rows, header_line)
            except Exception as exc:
                result['mensagem'] = f'Erro ao interpretar: {exc}'
                conn.execute('BEGIN IMMEDIATE')
                _insert_lote(conn, base, filename, digest, formato, None, 'erro', result['mensagem'], user, now, read)
                conn.commit()
                return result
            result.update(linhas_aceitas=len(parsed['records']), linhas_rejeitadas=parsed['rejected'],
                          duplicadas=parsed['duplicated'])
            if not parsed['records']:
                result.update(mensagem='Nenhuma linha válida; nada foi alterado.', avisos=parsed['warnings'])
                return result
            current = _current_rows(conn, base)
            if (BASES[base]['modo'] != 'acumula' and current and not confirmar_reducao
                    and len(parsed['records']) < current * REDUCTION_RATIO):
                result.update(status='confirmar', avisos=parsed['warnings'], linhas_atuais=current,
                              mensagem=f'O arquivo tem {len(parsed["records"])} linha(s) e a base atual tem {current}. '
                                       'Confirme para substituir.')
                return result
            conn.execute('BEGIN IMMEDIATE')
            try:
                lote_id = _insert_lote(conn, base, filename, digest, formato, parsed, 'ok', '', user, now, read)
                extra = _write(conn, base, parsed, lote_id, now)
                conn.execute('UPDATE idf_import_lote SET avisos = ? WHERE id = ?',
                             (json.dumps(parsed['warnings'], ensure_ascii=False), lote_id))
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            result.update(status='ok', lote_id=lote_id, avisos=parsed['warnings'], detalhes=extra,
                          mensagem=_success_message(base, parsed, extra))
            return result
        finally:
            conn.close()


def _success_message(base: str, parsed: dict, extra: dict) -> str:
    count = len(parsed['records'])
    if base == 'producao':
        return (f'{count} VIN(s) lidos: {extra.get("novos", 0)} novos, {extra.get("atualizados", 0)} atualizados, '
                f'{extra.get("mantidos", 0)} já existentes.')
    if base == 'bom':
        return f'Nova versão da BOM com {count} item(ns).'
    return f'{count} linha(s) importadas; a base anterior foi substituída.'


# ------------------------------------------------------------------------------------------- consulta

def load_aliases(conn) -> dict[str, str]:
    return {row[0]: row[1] for row in conn.execute('SELECT alias_norm, fornecedor_chave FROM idf_fornecedor_alias')}


FORA_DA_CARTEIRA = '__NENHUM__'


def salvar_alias(alias: str, fornecedor_chave: str, user: str, now: str) -> None:
    """Grava a correspondência manual de um nome para a carteira.

    fornecedor_chave vazio remove a correspondência manual (volta à automática); FORA_DA_CARTEIRA grava que o nome
    não pertence a nenhum fornecedor da carteira (anula uma correspondência automática errada).
    """
    ensure_idf_tables()
    alias_key = hkey(alias)
    if not alias_key:
        raise ValueError('Nome de fornecedor vazio.')
    conn = get_conn(BIND)
    try:
        if fornecedor_chave == FORA_DA_CARTEIRA:
            conn.execute(
                '''INSERT INTO idf_fornecedor_alias (alias_norm, alias_exibicao, fornecedor_chave, criado_em, criado_por)
                   VALUES (?,?,'',?,?) ON CONFLICT(alias_norm) DO UPDATE SET alias_exibicao=excluded.alias_exibicao,
                   fornecedor_chave='', criado_em=excluded.criado_em, criado_por=excluded.criado_por''',
                (alias_key, text(alias), now, user))
        elif fornecedor_chave:
            exists = conn.execute('SELECT 1 FROM idf_fornecedor WHERE chave = ? AND ativo = 1',
                                  (fornecedor_chave,)).fetchone()
            if not exists:
                raise ValueError('Fornecedor não está na carteira ativa.')
            conn.execute(
                '''INSERT INTO idf_fornecedor_alias (alias_norm, alias_exibicao, fornecedor_chave, criado_em, criado_por)
                   VALUES (?,?,?,?,?) ON CONFLICT(alias_norm) DO UPDATE SET alias_exibicao=excluded.alias_exibicao,
                   fornecedor_chave=excluded.fornecedor_chave, criado_em=excluded.criado_em,
                   criado_por=excluded.criado_por''', (alias_key, text(alias), fornecedor_chave, now, user))
        else:
            conn.execute('DELETE FROM idf_fornecedor_alias WHERE alias_norm = ?', (alias_key,))
        conn.commit()
    finally:
        conn.close()


def _latest_lotes(conn) -> dict[str, dict]:
    latest = {}
    for row in conn.execute("""SELECT * FROM idf_import_lote WHERE id IN (
            SELECT MAX(id) FROM idf_import_lote WHERE status = 'ok' GROUP BY base)"""):
        latest[row['base']] = {'arquivo': row['arquivo'], 'importado_em': row['importado_em'],
                               'importado_por': row['importado_por'], 'linhas_aceitas': row['linhas_aceitas'],
                               'avisos': json.loads(row['avisos'] or '[]')}
    return latest


def resumo_bases(ano: int) -> dict:
    """Situação das bases, produção mensal do ano, carteira e correspondência de fornecedores."""
    ensure_idf_tables()
    conn = get_conn(BIND)
    try:
        latest = _latest_lotes(conn)
        carteira = [dict(row) for row in conn.execute(
            'SELECT chave, nome, arquivo FROM idf_fornecedor WHERE ativo = 1 ORDER BY nome COLLATE NOCASE')]
        keys = [item['chave'] for item in carteira]
        aliases = load_aliases(conn)

        registro = conn.execute(f'''SELECT COUNT(*) total, SUM(duplicado) dup,
                SUM(CASE WHEN ano = ? AND duplicado = 0 THEN 1 ELSE 0 END) ano_total,
                SUM(CASE WHEN ano = ? AND duplicado = 0 AND categoria = 'RNC' THEN 1 ELSE 0 END) rnc,
                SUM(CASE WHEN ano = ? AND duplicado = 0 AND categoria = 'AQ' THEN 1 ELSE 0 END) aq,
                SUM(CASE WHEN data IS NULL THEN 1 ELSE 0 END) sem_data FROM idf_rnc_registro''', (ano, ano, ano)).fetchone()
        status_rows = conn.execute('''SELECT status_idf, COUNT(*) FROM idf_rnc_registro
                WHERE ano = ? AND duplicado = 0 AND categoria = 'RNC' GROUP BY status_idf''', (ano,)).fetchall()
        frequencia = conn.execute('''SELECT COUNT(*), COALESCE(SUM(qtd_reclamada), 0),
                SUM(CASE WHEN ano = ? THEN 1 ELSE 0 END) FROM idf_rnc_frequencia''', (ano,)).fetchone()
        producao = conn.execute('''SELECT COUNT(*), SUM(CASE WHEN ano = ? THEN 1 ELSE 0 END), MAX(data),
                SUM(CASE WHEN ano = ? AND COALESCE(familia, '') = '' THEN 1 ELSE 0 END) FROM idf_producao_vin''',
                                (ano, ano)).fetchone()
        bom = conn.execute('SELECT id, vigente_desde, colunas, itens FROM idf_bom_versao ORDER BY id DESC LIMIT 1').fetchone()
        bom_suppliers: Counter = Counter()
        if bom:
            for row in conn.execute('SELECT fornecedor FROM idf_bom_item WHERE versao_id = ?', (bom['id'],)):
                bom_suppliers[row[0] or ''] += 1
        cert_count = conn.execute('SELECT COUNT(DISTINCT fornecedor_norm) FROM idf_fornecedor_cert').fetchone()[0]

        grid = {month: {familia: 0 for familia in FAMILIAS} | {'outras': 0} for month in range(1, 13)}
        for month, familia, count in conn.execute(
                'SELECT mes, COALESCE(familia, \'\'), COUNT(*) FROM idf_producao_vin WHERE ano = ? GROUP BY mes, familia',
                (ano,)):
            grid[month][familia if familia in FAMILIAS else 'outras'] += count
        producao_mensal = []
        for month in range(1, 13):
            row = grid[month]
            producao_mensal.append({'mes': month, 'nome': MESES[month - 1], **row,
                                    'chery': sum(row[f] for f in FAMILIAS if FAMILIA_MARCA[f] == 'CHERY'),
                                    'changan': sum(row[f] for f in FAMILIAS if FAMILIA_MARCA[f] == 'CHANGAN'),
                                    'total': sum(row.values())})

        names: dict[str, dict] = {}

        def collect(base: str, name: str, count: int) -> None:
            key = hkey(name)
            if not key:
                return
            entry = names.setdefault(key, {'nome': text(name), 'bases': Counter()})
            entry['bases'][base] += count

        for name, count in conn.execute('''SELECT fornecedor, COUNT(*) FROM idf_rnc_registro WHERE ano = ?
                                           AND duplicado = 0 GROUP BY fornecedor''', (ano,)):
            collect('registro', name, count)
        for name, count in conn.execute('SELECT fornecedor, COUNT(*) FROM idf_rnc_frequencia WHERE ano = ? GROUP BY fornecedor',
                                        (ano,)):
            collect('frequencia', name, count)
        for name, count in bom_suppliers.items():
            collect('bom', name, count)
        for name, count in conn.execute('SELECT fornecedor, COUNT(*) FROM idf_fornecedor_cert GROUP BY fornecedor'):
            collect('fornecedor', name, count)

        correspondencias = []
        per_supplier: dict[str, Counter] = defaultdict(Counter)
        for key, entry in names.items():
            chave, tipo = resolver_fornecedor(entry['nome'], keys, aliases)
            if chave:
                per_supplier[chave].update(entry['bases'])
            if tipo != 'exato':
                correspondencias.append({'nome': entry['nome'], 'chave': chave, 'tipo': tipo,
                                         'bases': dict(entry['bases']), 'alias_manual': key in aliases})
        correspondencias.sort(key=lambda item: (item['tipo'] != '', item['tipo'], item['nome'].upper()))

        cert_by_supplier: dict[str, list[str]] = defaultdict(list)
        for name, tipo, possui, valid in conn.execute(
                "SELECT fornecedor, tipo, possui, valido_ate FROM idf_fornecedor_cert WHERE possui = 'SIM'"):
            chave, _ = resolver_fornecedor(name, keys, aliases)
            if chave and tipo in ('IATF 16949', 'ISO 9001', 'ISO 14001'):
                cert_by_supplier[chave].append(tipo)
        for item in carteira:
            bases = per_supplier.get(item['chave'], Counter())
            item.update(itens_bom=bases.get('bom', 0), rnc_ano=bases.get('registro', 0),
                        certificacoes=sorted(set(cert_by_supplier.get(item['chave'], []))),
                        no_cadastro=bool(bases.get('fornecedor')))

        lotes = [{'id': row['id'], 'base': row['base'], 'base_label': BASES.get(row['base'], {}).get('label', row['base']),
                  'arquivo': row['arquivo'], 'status': row['status'], 'mensagem': row['mensagem'],
                  'linhas_aceitas': row['linhas_aceitas'], 'linhas_rejeitadas': row['linhas_rejeitadas'],
                  'duplicadas': row['duplicadas'], 'avisos': json.loads(row['avisos'] or '[]'),
                  'importado_em': row['importado_em'], 'importado_por': row['importado_por']}
                 for row in conn.execute('SELECT * FROM idf_import_lote ORDER BY id DESC LIMIT 40')]
        anos = sorted({int(row[0]) for row in conn.execute(
            'SELECT DISTINCT ano FROM idf_producao_vin UNION SELECT DISTINCT ano FROM idf_rnc_registro') if row[0]},
            reverse=True)
    finally:
        conn.close()

    def base_info(base: str, **stats) -> dict:
        return {'base': base, 'label': BASES[base]['label'], 'modo': BASES[base]['modo'],
                'ultima': latest.get(base), **stats}

    return {
        'ano': ano,
        'anos': anos,
        'bases': [
            base_info('registro', linhas=registro['total'] or 0, duplicadas=registro['dup'] or 0,
                      ano_total=registro['ano_total'] or 0, rnc=registro['rnc'] or 0, aq=registro['aq'] or 0,
                      sem_data=registro['sem_data'] or 0, status={row[0]: row[1] for row in status_rows}),
            base_info('frequencia', linhas=frequencia[0] or 0, qtd_total=frequencia[1] or 0, ano_total=frequencia[2] or 0),
            base_info('producao', linhas=producao[0] or 0, ano_total=producao[1] or 0, ultima_data=producao[2],
                      sem_familia=producao[3] or 0),
            base_info('bom', linhas=bom['itens'] if bom else 0, vigente_desde=bom['vigente_desde'] if bom else None,
                      # Lista (não dict): o JSON da resposta não pode reordenar as versões.
                      colunas=list(json.loads(bom['colunas']).items()) if bom else [],
                      fornecedores=len({hkey(name) for name in bom_suppliers if hkey(name)})),
            base_info('lista_idf', linhas=len(carteira)),
            base_info('fornecedor', linhas=cert_count),
        ],
        'producao_mensal': producao_mensal,
        'carteira': carteira,
        'correspondencias': correspondencias,
        'lotes': lotes,
    }
