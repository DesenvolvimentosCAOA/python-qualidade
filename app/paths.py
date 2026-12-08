"""
Caminhos fixos do QAPP, rotas atribuem estes valores a nomes proprios. 
Ordem: variável QAPP_DATA_DIR > chave QAPP_DATA_DIR do perfil config/operations.<ambiente>.json > D:\\ (padrão servidor).
As variáveis específicas de cada pasta (QAPP_SQE_EVIDENCE_DIR) vale acima.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

APP_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(APP_DIR)
DBFILES_DIR = os.path.join(ROOT, 'dbfiles')

SQE_DB = os.path.join(DBFILES_DIR, 'sqe', 'app.db')
LOGISTICA_DB = os.path.join(DBFILES_DIR, 'logistica', 'app.db')
BANCO_DADOS_DB = os.path.join(DBFILES_DIR, 'banco_dados', 'app.db')
CORE_DB = os.path.join(DBFILES_DIR, 'core', 'app.db')

XLSX_TEMPLATE_DIR = os.path.join(ROOT, 'assets', 'xlsx')
ETIQUETA_TEMPLATE = Path(ROOT) / 'assets' / 'xlsm' / 'EtiquetaG6.xlsm'
CHAMADOS_ANEXOS_DIR = os.path.join(ROOT, 'instance', 'chamados_anexos')
AUDIT_VEICULAR_FOTOS_DIR = os.path.join(ROOT, 'instance', 'audit_veicular_fotos')   # fotos de defeito e anexos das ações
AUDIT_VEICULAR_TRADUCAO_DIR = os.path.join(ROOT, 'instance', 'audit_veicular_modelos', 'traducao')   # modelos OPUS-MT (opcional)
AUDIT_VEICULAR_VOZ_DIR = os.path.join(ROOT, 'instance', 'audit_veicular_modelos', 'voz', 'small')   # modelo Whisper (opcional)
WHATSAPP_DIR = os.path.join(ROOT, 'whatsapp')   # ponte Node (Baileys), iniciada pelo run.py
WHATSAPP_SESSAO_DIR = os.path.join(ROOT, 'instance', 'whatsapp')   # sessão pareada por ambiente: <dir>/<ambiente>
IDF_EXECUTOR_VBA = os.path.join(ROOT, 'scripts', 'vba', 'IDF_QAPP_Executor.bas')
MAPA_BASE_JSON = Path(APP_DIR) / 'routes' / 'testes_dev_mapa_base.json'


def _data_dir() -> str:
    
    valor = os.environ.get('QAPP_DATA_DIR', '').strip()
    if not valor:
        ambiente = os.environ.get('QAPP_ENV') or os.environ.get('FLASK_ENV') or 'development'
        perfil = os.environ.get('QAPP_OPERATIONS_CONFIG') or os.path.join(ROOT, 'config', f'operations.{ambiente}.json')
        try:
            with open(perfil, encoding='utf-8') as arquivo:
                lido = json.load(arquivo).get('QAPP_DATA_DIR')
            valor = lido.strip() if isinstance(lido, str) else ''
        except (OSError, ValueError, AttributeError):
            valor = ''
    valor = valor or 'D:\\'
    if re.fullmatch(r'[A-Za-z]:', valor):          
        valor += '\\'
    return valor


DATA_DIR = _data_dir()
SQE_EVIDENCE_DIR = os.path.join(DATA_DIR, 'Evidências', 'SQE')
LOG_EVIDENCE_DIR = os.path.join(DATA_DIR, 'Evidências', 'LOG')
SALVAGE_PHOTO_DIR = os.path.join(DATA_DIR, 'Salvage', 'Registros de Peças')
SUBPART_PHOTO_DIR = os.path.join(DATA_DIR, 'Cadastros', 'Componente')
OPERATIONAL_ASSET_DIR = os.path.join(DATA_DIR, 'Arquivo', 'Registro de Atividades')
