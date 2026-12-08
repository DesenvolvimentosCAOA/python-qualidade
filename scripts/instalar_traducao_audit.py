"""Instala os modelos de tradução da Auditoria em instance/audit_veicular_modelos/traducao (uma vez em cada computador).

    python scripts/instalar_traducao_audit.py                 usa wheelhouse/modelos/traducao se estiver lá; senão baixa (cerca de 280 MB)
    python scripts/instalar_traducao_audit.py C:\pasta        usa os .argosmodel já baixados nessa pasta

Depois disso a tradução funciona sem internet. Cada pacote é conferido pelo SHA-256, e dele só saem
os arquivos de dados listados em ARQUIVOS. Os .pt que vêm junto (formato que pode executar código ao
ser aberto) não são extraídos.

Modelos OPUS-MT (J. Tiedemann e S. Thottingal), licença CC-BY 4.0, empacotados pelo Argos Translate.
"""
import hashlib
import os
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DESTINO = Path(os.environ.get("QAPP_AUDIT_TRADUCAO_DIR") or ROOT / "instance" / "audit_veicular_modelos" / "traducao")
WHEELHOUSE = ROOT / "wheelhouse" / "modelos" / "traducao"
ENDERECO = "https://argos-net.com/v1/translate-{}-1_9.argosmodel"
# par de idiomas aqui: (nome no pacote, SHA-256 do pacote)
MODELOS = {
    "pt-en": ("pb_en", "578e9c504595ac85f8e8e0b31e4f53c84e38e7638db8c3c8df384d05eac2671b"),
    "en-pt": ("en_pb", "1d1cd5e9540c6b38c258bed002a42d3b311b8a189acb74feaa311ef30d175c5b"),
    "zh-en": ("zh_en", "62e7af5a3a48b530e47b7b3e5c78c2de79073ecd815750d2bf3ab35b4a67da2d"),
    "en-zh": ("en_zh", "433e7c4f034d87fbe2353161e05f18646d7999452f801a4e1f0378522b9850ab"),
}
ARQUIVOS = {  # nome dentro do pacote -> nome gravado
    "model/model.bin": "model.bin",
    "model/config.json": "config.json",
    "model/shared_vocabulary.json": "shared_vocabulary.json",
    "sentencepiece.model": "sentencepiece.model",
    "README.md": "CREDITOS.md",
}


def sha256(arquivo):
    h = hashlib.sha256()
    with open(arquivo, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def instalar(par, pacote):
    nome, esperado = MODELOS[par]
    if sha256(pacote) != esperado:
        raise SystemExit(f"{pacote.name}: o conteúdo não confere com o esperado. Nada foi instalado deste pacote.")
    pasta = DESTINO / par
    pasta.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(pacote) as z:
        for interno, gravado in ARQUIVOS.items():
            with z.open(f"translate-{nome}-1_9/{interno}") as origem, open(pasta / gravado, "wb") as saida:
                shutil.copyfileobj(origem, saida)
    print(f"{par}: instalado")


def main():
    local = Path(sys.argv[1]) if len(sys.argv) > 1 else (WHEELHOUSE if all((WHEELHOUSE / f"{n}.argosmodel").is_file() for n, _ in MODELOS.values()) else None)
    for par, (nome, _) in MODELOS.items():
        if local:
            instalar(par, local / f"{nome}.argosmodel")
            continue
        with tempfile.TemporaryDirectory() as tmp:
            pacote = Path(tmp) / f"{nome}.argosmodel"
            print(f"{par}: baixando...")
            pedido = urllib.request.Request(ENDERECO.format(nome), headers={"User-Agent": "curl/8"})   # o servidor recusa o agente padrão do Python
            with urllib.request.urlopen(pedido) as resposta, open(pacote, "wb") as saida:
                shutil.copyfileobj(resposta, saida)
            instalar(par, pacote)


if __name__ == "__main__":
    main()
