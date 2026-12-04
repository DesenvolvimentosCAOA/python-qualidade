"""Motor de Detecção de reincidências e anomalias de qualidade (Testes DEV).

Somente leitura. Une as ocorrências de:
  - SQE atual (id_ckd) e legado (id_ckd_arquivo) — BQRs de reposição/melhoria;
  - Impacto Manufatura (BD_Impacto_Master) e Paradas de Linha (bd_impacto_paradas_linha);
e as melhorias (bd_sqe_lm_melhoria[_arquivo]) para avaliar se ações anteriores funcionaram.

Duas funções principais:
  - analyze(): dada uma ocorrência (um BQR existente ou dados digitados), encontra ocorrências
    parecidas com nota 0-100 explicada por fatores (PN, família do PN, modo de falha, descrição,
    modelo, local, lote, recência) e classifica cada uma.
  - detect_alerts(): varre uma janela recente e aponta reincidências, picos anormais (Poisson),
    lotes repetidos e ações concluídas que não impediram novas ocorrências.
"""
from __future__ import annotations

import math
import os
import re
import threading
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Iterable

from app.db_sqlite import get_conn, get_db_path

SOURCE_SQE = 'SQE'
SOURCE_SQE_LEGADO = 'SQE legado'
SOURCE_IMPACTO = 'Impacto Manufatura'
SOURCE_PARADA = 'Parada de Linha'
SOURCE_GROUPS = {
    'sqe': {SOURCE_SQE, SOURCE_SQE_LEGADO},
    'impacto': {SOURCE_IMPACTO},
    'paradas': {SOURCE_PARADA},
}

# Pesos dos fatores de similaridade (somam 100).
WEIGHTS = {
    'pn': 35,          # mesmo Part Number (ou 'familia', com peso menor, quando só a base coincide)
    'modo': 20,        # mesmo modo de falha
    'descricao': 20,   # descrição parecida (TF-IDF, cosseno)
    'modelo': 8,
    'local': 7,
    'lote': 5,
    'recencia': 5,     # decai com meia-vida de RECENCY_HALF_LIFE_DAYS
}
FAMILY_WEIGHT = 20
RECENCY_HALF_LIFE_DAYS = 365
DESCRIPTION_SIMILAR = 0.35   # cosseno a partir do qual a descrição conta como "parecida"
MIN_MATCH_SCORE = 25
MAX_MATCHES = 30
FACTOR_LABELS = {
    'pn': 'Part Number', 'familia': 'Família do PN', 'modo': 'Modo de falha', 'descricao': 'Descrição',
    'modelo': 'Modelo', 'local': 'Local / estação', 'lote': 'Lote', 'recencia': 'Recência',
}
MATCH_KINDS = {
    'reincidencia': 'Reincidência',
    'mesmo_pn_outra_falha': 'Mesmo PN, outra falha',
    'falha_semelhante': 'Falha semelhante em outra peça',
    'relacionado': 'Relacionado',
}
STOPWORDS = {
    'A', 'O', 'AS', 'OS', 'DE', 'DA', 'DO', 'DAS', 'DOS', 'E', 'EM', 'NA', 'NO', 'NAS', 'NOS', 'COM', 'SEM', 'PARA',
    'POR', 'UM', 'UMA', 'UNS', 'UMAS', 'AO', 'AOS', 'QUE', 'SE', 'OU', 'PELA', 'PELO', 'ENTRE', 'APOS', 'ATE', 'SOBRE',
    'PECA', 'PECAS', 'ITEM', 'FOI', 'ESTA', 'ESTAVA', 'COMO', 'MAIS', 'MUITO', 'TAMBEM', 'SENDO', 'POSSUI', 'APRESENTA',
    'APRESENTANDO', 'IDENTIFICADO', 'IDENTIFICADA', 'VERIFICADO', 'VERIFICADA', 'THE', 'AND', 'WITH', 'PART', 'PARTS', 'OF',
}
INVALID_TEXT = {'', '-', 'N A', 'NA', 'NAN', 'NONE', 'NULL', 'CANCELADO', 'N A N A'}


# ---------------------------------------------------------------------------------------------- normalização

def norm_text(value: Any) -> str:
    raw = str(value or '').strip().upper()
    if not raw:
        return ''
    ascii_text = unicodedata.normalize('NFKD', raw).encode('ascii', 'ignore').decode('ascii')
    cleaned = re.sub(r'\s+', ' ', re.sub(r'[^A-Z0-9]+', ' ', ascii_text)).strip()
    return '' if cleaned in INVALID_TEXT else cleaned


def norm_pn(value: Any) -> str:
    """PN comparável: maiúsculo, sem espaços, pontos ou traços."""
    raw = unicodedata.normalize('NFKD', str(value or '').upper()).encode('ascii', 'ignore').decode('ascii')
    cleaned = re.sub(r'[^A-Z0-9]', '', raw)
    return '' if cleaned in {'NA', 'NAN', 'NONE', 'NULL'} else cleaned


def pn_family(pn: str) -> str:
    """Base do PN sem o sufixo de revisão em letras (ex.: 401001958AAABK -> 401001958)."""
    base = re.sub(r'[A-Z]+$', '', pn or '')
    return base if len(base) >= 6 and any(ch.isdigit() for ch in base) else ''


def tokens(text: Any) -> list[str]:
    return [tok for tok in norm_text(text).split() if tok not in STOPWORDS and (len(tok) >= 3 or tok.isdigit())]


def parse_date(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    raw = str(value or '').strip()
    match = re.match(r'^(\d{1,4})[-/.](\d{1,2})[-/.](\d{1,4})', raw)
    if not match:
        return None
    a, b, c = match.groups()
    try:
        parsed = date(int(a), int(b), int(c)) if len(a) == 4 else date(int(c), int(b), int(a))
    except ValueError:
        return None
    return parsed if 2000 <= parsed.year <= 2100 else None


def _number(value: Any, default: float = 1.0) -> float:
    try:
        return max(0.0, float(str(value).replace(',', '.')))
    except (TypeError, ValueError):
        return default


# ---------------------------------------------------------------------------------------------- carga

@dataclass
class Occurrence:
    key: str
    source: str
    bqr: str
    date: date | None
    part_number: str
    part_name: str
    modo_falha: str
    descricao: str
    modelo: str
    lote: str
    local: str
    qtde: float
    tipo: str = ''
    pn: str = ''
    family: str = ''
    modo: str = ''
    modelo_n: str = ''
    local_n: str = ''
    lote_n: str = ''
    tokens: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.pn = norm_pn(self.part_number)
        self.family = pn_family(self.pn)
        self.modo = norm_text(self.modo_falha)
        self.modelo_n = norm_text(self.modelo)
        self.local_n = norm_text(self.local)
        lote = norm_text(self.lote)
        self.lote_n = '' if len(lote.replace(' ', '')) < 3 else lote
        self.tokens = tokens(self.descricao)

    def public(self) -> dict:
        return {
            'key': self.key, 'source': self.source, 'bqr': self.bqr,
            'data': self.date.strftime('%d/%m/%Y') if self.date else '',
            'part_number': self.part_number, 'part_name': self.part_name, 'modo_falha': self.modo_falha,
            'descricao': self.descricao, 'modelo': self.modelo, 'lote': self.lote, 'local': self.local,
            'qtde': self.qtde, 'tipo': self.tipo,
        }


def _table_exists(conn, name: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def _columns(conn, name: str) -> set[str]:
    return {row[1] for row in conn.execute(f'PRAGMA table_info("{name}")')}


def _load_sqe(conn) -> list[Occurrence]:
    items: list[Occurrence] = []
    for table, source in (('id_ckd', SOURCE_SQE), ('id_ckd_arquivo', SOURCE_SQE_LEGADO)):
        if not _table_exists(conn, table):
            continue
        cols = _columns(conn, table)
        pick = lambda col: f'"{col}"' if col in cols else "''"  # noqa: E731
        rows = conn.execute(
            f'''SELECT id, {pick('bqr')}, {pick('data')}, {pick('part_number')}, {pick('part_name')}, {pick('modo_falha')},
                       {pick('descricao_problema')}, {pick('modelo')}, {pick('lote')}, {pick('local_problema')},
                       {pick('qtde')}, {pick('tipo_id')}, {pick('status_registro')}
                  FROM "{table}"'''
        ).fetchall()
        for row in rows:
            (rid, bqr, data, pn, name, modo, desc, modelo, lote, local, qtde, tipo, status) = tuple(row)
            # Texto bruto: norm_text trata "Cancelado" como vazio de propósito (modo de falha inválido).
            if any('CANCEL' in str(value or '').upper() for value in (status, tipo, modo)):
                continue
            items.append(Occurrence(f'{table}:{rid}', source, str(bqr or '').strip(), parse_date(data), str(pn or '').strip(),
                                    str(name or '').strip(), str(modo or '').strip(), str(desc or '').strip(),
                                    str(modelo or '').strip(), str(lote or '').strip(), str(local or '').strip(),
                                    _number(qtde), str(tipo or '').strip()))
    return items


def _load_manufacturing(conn) -> list[Occurrence]:
    items: list[Occurrence] = []
    if _table_exists(conn, 'BD_Impacto_Master'):
        cols = _columns(conn, 'BD_Impacto_Master')
        pick = lambda col: f'"{col}"' if col in cols else "''"  # noqa: E731
        name_expr = f'COALESCE(NULLIF({pick("Part Name")}, \'\'), {pick("Peça")})'
        rows = conn.execute(
            f'''SELECT rowid, {pick('BQR')}, {pick('Data')}, {pick('Part Number')}, {name_expr}, {pick('Problema')},
                       {pick('Versão')}, {pick('Modelo')}, {pick('Estação')}, {pick('Origem')}
                  FROM "BD_Impacto_Master"'''
        ).fetchall()
        for rid, bqr, data, pn, name, problema, versao, modelo, estacao, origem in (tuple(r) for r in rows):
            items.append(Occurrence(f'impacto:{rid}', SOURCE_IMPACTO, str(bqr or '').strip(), parse_date(data),
                                    str(pn or '').strip(), str(name or '').strip(), str(problema or '').strip(),
                                    str(problema or '').strip(), str(versao or modelo or '').strip(), '',
                                    str(estacao or origem or '').strip(), 1.0, 'Impacto'))
    if _table_exists(conn, 'bd_impacto_paradas_linha'):
        cols = _columns(conn, 'bd_impacto_paradas_linha')
        pick = lambda col: f'"{col}"' if col in cols else "''"  # noqa: E731
        rows = conn.execute(
            f'''SELECT rowid, {pick('BQR')}, {pick('Data')}, {pick('Part_Number')}, {pick('Part_Name')}, {pick('Categoria')},
                       {pick('Descricao')}, {pick('Modelo')}, {pick('Estacao')}, {pick('Linha')}
                  FROM "bd_impacto_paradas_linha"'''
        ).fetchall()
        for rid, bqr, data, pn, name, categoria, desc, modelo, estacao, linha in (tuple(r) for r in rows):
            items.append(Occurrence(f'parada:{rid}', SOURCE_PARADA, str(bqr or '').strip(), parse_date(data),
                                    str(pn or '').strip(), str(name or '').strip(), str(categoria or '').strip(),
                                    str(desc or '').strip(), str(modelo or '').strip(), '',
                                    str(estacao or linha or '').strip(), 1.0, 'Parada'))
    return items


def _load_improvements(conn) -> dict[str, dict]:
    """Melhorias por BQR normalizado (a versão atual vence a do arquivo)."""
    result: dict[str, dict] = {}
    for table in ('bd_sqe_lm_melhoria_arquivo', 'bd_sqe_lm_melhoria'):
        if not _table_exists(conn, table):
            continue
        cols = _columns(conn, table)
        pick = lambda col: f'"{col}"' if col in cols else "''"  # noqa: E731
        rows = conn.execute(
            f'''SELECT {pick('BQR')}, {pick('Causa Raiz')}, {pick('Acoes Contencao')}, {pick('Acoes Definitivas')},
                       {pick('Status Melhoria')}, {pick('Data Email')}, {pick('BreakPoint')}
                  FROM "{table}"'''
        ).fetchall()
        for bqr, causa, contencao, definitivas, status, data_email, breakpoint in (tuple(r) for r in rows):
            key = norm_text(bqr)
            if not key:
                continue
            result[key] = {
                'bqr': str(bqr or '').strip(), 'causa_raiz': str(causa or '').strip(),
                'acoes_contencao': str(contencao or '').strip(), 'acoes_definitivas': str(definitivas or '').strip(),
                'status': str(status or '').strip(), 'concluida': 'CONCLU' in norm_text(status),
                'data': parse_date(data_email), 'breakpoint': str(breakpoint or '').strip(),
            }
    return result


# ---------------------------------------------------------------------------------------------- índice

class DetectionIndex:
    def __init__(self, occurrences: list[Occurrence], improvements: dict[str, dict]):
        self.occurrences = occurrences
        self.improvements = improvements
        self.by_key = {occ.key: occ for occ in occurrences}
        self.by_bqr: dict[str, list[Occurrence]] = defaultdict(list)
        self.by_pn: dict[str, list[Occurrence]] = defaultdict(list)
        self.by_family: dict[str, list[Occurrence]] = defaultdict(list)
        self.by_modo: dict[str, list[Occurrence]] = defaultdict(list)
        self.by_token: dict[str, list[Occurrence]] = defaultdict(list)
        document_frequency: Counter = Counter()
        for occ in occurrences:
            if occ.bqr:
                self.by_bqr[norm_text(occ.bqr)].append(occ)
            if occ.pn:
                self.by_pn[occ.pn].append(occ)
            if occ.family:
                self.by_family[occ.family].append(occ)
            if occ.modo:
                self.by_modo[occ.modo].append(occ)
            for tok in set(occ.tokens):
                self.by_token[tok].append(occ)
                document_frequency[tok] += 1
        total = max(1, len(occurrences))
        self.idf = {tok: math.log((1 + total) / (1 + freq)) + 1 for tok, freq in document_frequency.items()}
        self.vectors: dict[str, tuple[dict[str, float], float]] = {}
        for occ in occurrences:
            self.vectors[occ.key] = self.vector(occ.tokens)
        self.modos = sorted({occ.modo_falha.strip() for occ in occurrences
                             if occ.source in SOURCE_GROUPS['sqe'] and occ.modo}, key=str.upper)
        dated = [occ.date for occ in occurrences if occ.date]
        self.date_range = (min(dated), max(dated)) if dated else (None, None)

    def vector(self, toks: Iterable[str]) -> tuple[dict[str, float], float]:
        counts = Counter(toks)
        weights = {tok: count * self.idf.get(tok, 1.0) for tok, count in counts.items()}
        return weights, math.sqrt(sum(w * w for w in weights.values()))

    def cosine(self, query_vector: tuple[dict[str, float], float], occ: Occurrence) -> float:
        q_weights, q_norm = query_vector
        o_weights, o_norm = self.vectors.get(occ.key) or self.vector(occ.tokens)
        if not q_norm or not o_norm:
            return 0.0
        dot = sum(weight * o_weights.get(tok, 0.0) for tok, weight in q_weights.items())
        return dot / (q_norm * o_norm)

    def stats(self) -> dict:
        per_source = Counter(occ.source for occ in self.occurrences)
        start, end = self.date_range
        return {
            'total': len(self.occurrences),
            'por_fonte': dict(per_source),
            'part_numbers': len(self.by_pn),
            'melhorias': len(self.improvements),
            'periodo': {'de': start.strftime('%d/%m/%Y') if start else '', 'ate': end.strftime('%d/%m/%Y') if end else ''},
            'modos_falha': self.modos,
        }


_CACHE: dict[str, Any] = {'signature': None, 'index': None}
_CACHE_LOCK = threading.Lock()


def _signature() -> tuple:
    parts = []
    for bind in ('sqe', 'banco_dados'):
        try:
            stat = os.stat(get_db_path(bind))
            parts.append((bind, stat.st_mtime_ns, stat.st_size))
        except OSError:
            parts.append((bind, 0, 0))
    return tuple(parts)


def build_index() -> DetectionIndex:
    occurrences: list[Occurrence] = []
    improvements: dict[str, dict] = {}
    conn = get_conn('sqe')
    try:
        occurrences.extend(_load_sqe(conn))
        improvements = _load_improvements(conn)
    finally:
        conn.close()
    conn = get_conn('banco_dados')
    try:
        occurrences.extend(_load_manufacturing(conn))
    finally:
        conn.close()
    return DetectionIndex(occurrences, improvements)


def get_index() -> DetectionIndex:
    """Índice em memória, refeito só quando os bancos mudam (mtime/tamanho)."""
    signature = _signature()
    if _CACHE['signature'] == signature and _CACHE['index'] is not None:
        return _CACHE['index']
    with _CACHE_LOCK:
        if _CACHE['signature'] != signature or _CACHE['index'] is None:
            _CACHE['index'] = build_index()
            _CACHE['signature'] = signature
        return _CACHE['index']


# ---------------------------------------------------------------------------------------------- análise

def search(index: DetectionIndex, text: str, limit: int = 15) -> list[dict]:
    """Ocorrências por BQR ou PN (prefixo/trecho), mais recentes primeiro; SQE antes das demais fontes."""
    q_bqr, q_pn = norm_text(text), norm_pn(text)
    if len(q_pn) < 3:
        return []
    hits = []
    for occ in index.occurrences:
        bqr_n = norm_text(occ.bqr)
        if (q_bqr and q_bqr == bqr_n) or (q_pn and q_pn in occ.pn) or (q_bqr and len(q_bqr) >= 4 and q_bqr in bqr_n):
            exact = q_bqr == bqr_n or q_pn == occ.pn
            hits.append((exact, occ.source in SOURCE_GROUPS['sqe'], occ.date or date.min, occ))
    hits.sort(key=lambda item: item[:3], reverse=True)
    return [item[3].public() for item in hits[:limit]]


def query_from_payload(index: DetectionIndex, payload: dict) -> tuple[Occurrence | None, str]:
    """Consulta a partir de um BQR existente (key ou bqr) ou de campos digitados."""
    key = str(payload.get('key') or '').strip()
    if key and key in index.by_key:
        return index.by_key[key], ''
    bqr = norm_text(payload.get('bqr'))
    if bqr:
        found = index.by_bqr.get(bqr) or []
        if not found:
            return None, 'BQR não encontrado na base do motor.'
        found = sorted(found, key=lambda occ: (occ.source in SOURCE_GROUPS['sqe'], occ.date or date.min), reverse=True)
        return found[0], ''
    part_number = str(payload.get('part_number') or '').strip()
    descricao = str(payload.get('descricao') or '').strip()
    modo = str(payload.get('modo_falha') or '').strip()
    if not norm_pn(part_number) and not tokens(descricao) and not norm_text(modo):
        return None, 'Informe um BQR, ou ao menos Part Number, modo de falha ou descrição.'
    occ = Occurrence('consulta', 'Consulta', '', parse_date(payload.get('data')) or date.today(), part_number,
                     str(payload.get('part_name') or '').strip(), modo, descricao, str(payload.get('modelo') or '').strip(),
                     str(payload.get('lote') or '').strip(), str(payload.get('local') or '').strip(),
                     _number(payload.get('qtde'), 1.0))
    return occ, ''


def _candidates(index: DetectionIndex, query: Occurrence) -> set[str]:
    keys: set[str] = set()
    for bucket in (index.by_pn.get(query.pn, []), index.by_family.get(query.family, []) if query.family else [],
                   index.by_modo.get(query.modo, []) if query.modo else []):
        keys.update(occ.key for occ in bucket)
    # Tokens raros da descrição (os 6 de maior IDF) puxam candidatos de outros PNs.
    rare = sorted(set(query.tokens), key=lambda tok: index.idf.get(tok, 0), reverse=True)[:6]
    for tok in rare:
        bucket = index.by_token.get(tok, [])
        if len(bucket) <= 4000:
            keys.update(occ.key for occ in bucket)
    keys.discard(query.key)
    return keys


def score_pair(index: DetectionIndex, query: Occurrence, occ: Occurrence, query_vector=None) -> dict:
    factors: dict[str, float] = {}
    if query.pn and occ.pn == query.pn:
        factors['pn'] = WEIGHTS['pn']
    elif query.family and occ.family == query.family:
        factors['familia'] = FAMILY_WEIGHT
    if query.modo and occ.modo == query.modo:
        factors['modo'] = WEIGHTS['modo']
    cosine = index.cosine(query_vector or index.vector(query.tokens), occ) if query.tokens else 0.0
    if cosine > 0.05:
        factors['descricao'] = round(WEIGHTS['descricao'] * min(1.0, cosine), 1)
    if query.modelo_n and occ.modelo_n and (query.modelo_n == occ.modelo_n
                                            or query.modelo_n in occ.modelo_n or occ.modelo_n in query.modelo_n):
        factors['modelo'] = WEIGHTS['modelo']
    if query.local_n and occ.local_n == query.local_n:
        factors['local'] = WEIGHTS['local']
    if query.lote_n and occ.lote_n == query.lote_n:
        factors['lote'] = WEIGHTS['lote']
    if occ.date:
        reference = query.date or date.today()
        age = abs((reference - occ.date).days)
        factors['recencia'] = round(WEIGHTS['recencia'] * 0.5 ** (age / RECENCY_HALF_LIFE_DAYS), 1)
    score = round(min(100.0, sum(factors.values())))
    same_part = 'pn' in factors or 'familia' in factors
    similar_failure = 'modo' in factors or cosine >= DESCRIPTION_SIMILAR
    if same_part and similar_failure:
        kind = 'reincidencia'
    elif same_part:
        kind = 'mesmo_pn_outra_falha'
    elif similar_failure and ('modo' in factors and (cosine >= DESCRIPTION_SIMILAR or 'modelo' in factors or 'local' in factors)):
        kind = 'falha_semelhante'
    else:
        kind = 'relacionado'
    return {'score': score, 'factors': factors, 'cosine': round(cosine, 3), 'kind': kind}


EFFICACY_LABELS = {
    'eficaz': 'Sem reincidência após a conclusão',
    'ineficaz': 'Voltou a ocorrer após a conclusão',
    'improcedente': 'Melhoria improcedente',
    'em_andamento': 'Melhoria em andamento',
    'sem_data': 'Concluída sem data registrada',
}


def _efficacy(improvement: dict, occurrences_after: list) -> str:
    if 'IMPROCED' in norm_text(improvement.get('status')):
        return 'improcedente'
    if not improvement.get('concluida'):
        return 'em_andamento'
    if not improvement.get('data'):
        return 'sem_data'
    return 'ineficaz' if occurrences_after else 'eficaz'


def _improvement_for(index: DetectionIndex, occ: Occurrence) -> dict | None:
    return index.improvements.get(norm_text(occ.bqr)) if occ.bqr else None


def analyze(index: DetectionIndex, query: Occurrence, feedback: dict[str, str] | None = None) -> dict:
    feedback = feedback or {}
    query_vector = index.vector(query.tokens)
    matches = []
    for key in _candidates(index, query):
        occ = index.by_key[key]
        if query.bqr and norm_text(occ.bqr) == norm_text(query.bqr):
            continue  # o próprio BQR em outra fonte não é "ocorrência anterior"
        result = score_pair(index, query, occ, query_vector)
        verdict = feedback.get(occ.key)
        if verdict == 'nao_reincidencia' and result['kind'] == 'reincidencia':
            result['kind'] = 'relacionado'
        if result['score'] < MIN_MATCH_SCORE and verdict != 'reincidencia':
            continue
        matches.append((result, occ, verdict))
    matches.sort(key=lambda item: (item[2] == 'reincidencia', item[0]['score'], item[1].date or date.min), reverse=True)

    recurrences = [occ for result, occ, _v in matches if result['kind'] == 'reincidencia']
    before = [occ for occ in recurrences if occ.date and (not query.date or occ.date <= query.date)]
    dates = sorted(occ.date for occ in recurrences if occ.date)
    reference = query.date or date.today()
    last_before = max((occ.date for occ in before), default=None)

    # Ações anteriores (melhorias dos BQRs reincidentes) e se elas seguraram o problema.
    actions = []
    seen = set()
    for occ in sorted(recurrences + ([query] if query.bqr else []), key=lambda o: o.date or date.min, reverse=True):
        improvement = _improvement_for(index, occ)
        if not improvement or improvement['bqr'] in seen:
            continue
        seen.add(improvement['bqr'])
        after = [o for o in recurrences + [query] if improvement['data'] and o.date and o.date > improvement['data']
                 and norm_text(o.bqr) != norm_text(improvement['bqr'])]
        efficacy = _efficacy(improvement, after)
        actions.append({
            **{k: v for k, v in improvement.items() if k != 'data'},
            'data': improvement['data'].strftime('%d/%m/%Y') if improvement['data'] else '',
            'eficacia': efficacy,
            'eficacia_label': EFFICACY_LABELS[efficacy],
            'ocorrencias_depois': len(after),
        })
        if len(actions) >= 6:
            break

    if recurrences:
        verdict_label = 'Reincidência detectada'
        level = 'alta' if len(recurrences) >= 3 or any(a['eficacia'] == 'ineficaz' for a in actions) else 'media'
    elif any(result['kind'] == 'falha_semelhante' for result, _o, _v in matches):
        verdict_label, level = 'Falha semelhante em outras peças', 'media'
    elif matches:
        verdict_label, level = 'Sem reincidência — apenas ocorrências relacionadas', 'baixa'
    else:
        verdict_label, level = 'Primeira ocorrência conhecida', 'baixa'

    return {
        'query': query.public(),
        'verdict': {'label': verdict_label, 'level': level},
        'summary': {
            'reincidencias': len(recurrences),
            'mesmo_pn_total': len(index.by_pn.get(query.pn, [])) - (1 if query.key in index.by_key else 0) if query.pn else 0,
            'primeira': dates[0].strftime('%d/%m/%Y') if dates else '',
            'ultima_antes': last_before.strftime('%d/%m/%Y') if last_before else '',
            'dias_desde_ultima': (reference - last_before).days if last_before else None,
            'qtde_total': round(sum(occ.qtde for occ in recurrences)),
            'lotes': len({occ.lote_n for occ in recurrences if occ.lote_n}),
            'fontes': dict(Counter(occ.source for occ in recurrences)),
            'candidatos_avaliados': len(matches),
        },
        'actions': actions,
        'matches': [
            {**occ.public(), 'score': result['score'], 'kind': result['kind'], 'kind_label': MATCH_KINDS[result['kind']],
             'factors': [{'key': k, 'label': FACTOR_LABELS[k], 'points': v} for k, v in result['factors'].items() if v],
             'cosine': result['cosine'], 'feedback': verdict or '',
             'melhoria': _public_improvement(_improvement_for(index, occ))}
            for result, occ, verdict in matches[:MAX_MATCHES]
        ],
        'weights': WEIGHTS,
    }


def _public_improvement(improvement: dict | None) -> dict | None:
    if not improvement:
        return None
    return {**{k: v for k, v in improvement.items() if k != 'data'},
            'data': improvement['data'].strftime('%d/%m/%Y') if improvement['data'] else ''}


# ---------------------------------------------------------------------------------------------- alertas

def poisson_tail(n: int, lam: float) -> float:
    """P(X >= n) para X ~ Poisson(lam)."""
    if n <= 0:
        return 1.0
    if lam <= 0:
        return 0.0
    term = math.exp(-lam)
    cumulative = term
    for k in range(1, n):
        term *= lam / k
        cumulative += term
    return max(0.0, 1.0 - cumulative)


def _level(severity: float) -> str:
    return 'alta' if severity >= 70 else 'media' if severity >= 40 else 'baixa'


def detect_alerts(index: DetectionIndex, *, today: date | None = None, window_days: int = 30,
                  baseline_days: int = 180, sources: set[str] | None = None) -> dict:
    today = today or date.today()
    start = today - timedelta(days=window_days - 1)
    base_start = start - timedelta(days=baseline_days)
    pool = [occ for occ in index.occurrences if occ.date and occ.pn and (not sources or occ.source in sources)]
    window = [occ for occ in pool if start <= occ.date <= today]
    baseline = [occ for occ in pool if base_start <= occ.date < start]

    by_pn_window: dict[str, list[Occurrence]] = defaultdict(list)
    for occ in window:
        by_pn_window[occ.pn].append(occ)
    base_count = Counter(occ.pn for occ in baseline)

    alerts = []

    def add(kind, label, pn_occ, items, severity, detail, extra=None):
        items = sorted(items, key=lambda occ: occ.date or date.min, reverse=True)
        alerts.append({
            'id': f'{kind}:{pn_occ.pn}:{items[0].modo or items[0].lote_n or ""}',
            'tipo': kind, 'tipo_label': label, 'nivel': _level(severity), 'severidade': round(severity),
            'part_number': pn_occ.part_number, 'part_name': pn_occ.part_name, 'detalhe': detail,
            'ocorrencias': len(items), 'qtde': round(sum(occ.qtde for occ in items)),
            'ultima': items[0].date.strftime('%d/%m/%Y'),
            'bqrs': [occ.public() for occ in items[:12]],
            **(extra or {}),
        })

    for pn, items in by_pn_window.items():
        sample = items[0]
        # 1) Reincidência: mesmo PN + mesmo modo de falha 2+ vezes na janela.
        by_modo: dict[str, list[Occurrence]] = defaultdict(list)
        for occ in items:
            if occ.modo:
                by_modo[occ.modo].append(occ)
        for modo, group in by_modo.items():
            if len(group) >= 2:
                severity = min(100, 30 + 12 * (len(group) - 2) + min(15, sum(o.qtde for o in group) / 10))
                add('reincidencia', 'Reincidência', sample, group, severity,
                    f'{len(group)} ocorrências de "{group[0].modo_falha}" em {window_days} dias.', {'modo_falha': group[0].modo_falha})
        # 2) Pico anormal: bem acima do ritmo dos {baseline_days} dias anteriores (Poisson).
        expected = base_count.get(pn, 0) * window_days / baseline_days
        n = len(items)
        if n >= 3:
            p_value = poisson_tail(n, max(expected, 0.1))
            if p_value < 0.01 and n >= 2 * expected + 1:
                severity = min(100, 35 + 6 * math.log10(1 / max(p_value, 1e-15)))
                add('pico', 'Aumento anormal', sample, items, severity,
                    f'{n} ocorrências em {window_days} dias; o esperado pelo histórico era ~{expected:.1f}.',
                    {'esperado': round(expected, 1), 'p_valor': p_value})
        # 3) Mesmo lote: o mesmo PN e lote aparecendo 2+ vezes na janela.
        by_lote: dict[str, list[Occurrence]] = defaultdict(list)
        for occ in items:
            if occ.lote_n:
                by_lote[occ.lote_n].append(occ)
        for lote, group in by_lote.items():
            if len(group) >= 2:
                add('lote', 'Lote repetido', sample, group, min(100, 35 + 12 * (len(group) - 2)),
                    f'Lote {group[0].lote} com {len(group)} ocorrências na janela.', {'lote': group[0].lote})

    # 4) Ação ineficaz: melhoria concluída do PN e o PN voltou a ocorrer depois dela (dentro da janela).
    concluded_by_pn: dict[str, dict] = {}
    for improvement in index.improvements.values():
        if not (improvement['concluida'] and improvement['data']):
            continue
        for occ in index.by_bqr.get(norm_text(improvement['bqr']), []):
            if occ.pn and (not concluded_by_pn.get(occ.pn) or improvement['data'] > concluded_by_pn[occ.pn]['data']):
                concluded_by_pn[occ.pn] = improvement
    for pn, improvement in concluded_by_pn.items():
        after = [occ for occ in by_pn_window.get(pn, []) if occ.date > improvement['data']
                 and norm_text(occ.bqr) != norm_text(improvement['bqr'])]
        if after:
            add('acao_ineficaz', 'Ação não segurou', after[0], after, min(100, 55 + 8 * (len(after) - 1)),
                f'{len(after)} ocorrência(s) após a melhoria {improvement["bqr"]} concluída em '
                f'{improvement["data"].strftime("%d/%m/%Y")}.',
                {'melhoria': _public_improvement(improvement)})

    # Um card por PN: sinais juntos; cada sinal extra soma 5 pontos à severidade do mais forte.
    groups: dict[str, dict] = {}
    for alert in sorted(alerts, key=lambda a: -a['severidade']):
        pn = norm_pn(alert['part_number'])
        group = groups.get(pn)
        if group is None:
            group = groups[pn] = {
                'part_number': alert['part_number'], 'part_name': alert['part_name'], 'sinais': [],
                'severidade': alert['severidade'], '_bqrs': {},
            }
        group['sinais'].append({k: v for k, v in alert.items() if k not in ('bqrs', 'part_number', 'part_name')})
        for item in alert['bqrs']:
            group['_bqrs'].setdefault(item['key'], item)
    order = {'alta': 0, 'media': 1, 'baixa': 2}
    grouped = []
    for group in groups.values():
        severity = min(100, group['severidade'] + 5 * (len(group['sinais']) - 1))
        items = sorted(group.pop('_bqrs').values(), key=lambda item: parse_date(item['data']) or date.min, reverse=True)
        window_items = by_pn_window.get(norm_pn(group['part_number']), [])
        grouped.append({
            **group, 'severidade': round(severity), 'nivel': _level(severity),
            'ocorrencias': len(window_items), 'qtde': round(sum(occ.qtde for occ in window_items)),
            'ultima': items[0]['data'] if items else '', 'bqrs': items[:15],
            'tipos': sorted({sinal['tipo'] for sinal in group['sinais']}),
        })
    grouped.sort(key=lambda g: (order[g['nivel']], -g['severidade'], -g['ocorrencias']))
    return {
        'janela': {'dias': window_days, 'de': start.strftime('%d/%m/%Y'), 'ate': today.strftime('%d/%m/%Y'),
                   'base_dias': baseline_days},
        'ocorrencias_na_janela': len(window),
        'grupos': grouped,
        'totais': dict(Counter(alert['tipo'] for alert in alerts)),
        'niveis': dict(Counter(group['nivel'] for group in grouped)),
    }
