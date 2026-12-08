"""Instala o modelo de reconhecimento de voz (Whisper small) para a Auditoria, em instance/audit_veicular_modelos/voz/small (uma vez em cada computador).

    python scripts/instalar_voz_audit.py                 usa wheelhouse/modelos/voz/small se estiver lá; senão baixa (cerca de 485 MB)
    python scripts/instalar_voz_audit.py C:\\pasta        usa os arquivos já baixados nessa pasta

Depois disso a transcrição funciona sem internet e o áudio nunca sai deste computador. Cada arquivo é
baixado de um commit fixo do repositório Systran/faster-whisper-small e conferido pelo SHA-256; se algum
não conferir, nada é instalado. O modelo é o Whisper small da OpenAI (licença MIT) convertido para o
CTranslate2 pela Systran.
"""
import hashlib
import os
import shutil
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DESTINO = Path(os.environ.get("QAPP_AUDIT_VOZ_DIR") or ROOT / "instance" / "audit_veicular_modelos" / "voz" / "small")
WHEELHOUSE = ROOT / "wheelhouse" / "modelos" / "voz" / "small"
ENDERECO = "https://huggingface.co/Systran/faster-whisper-small/resolve/536b0662742c02347bc0e980a01041f333bce120/{}"
ARQUIVOS = {  # nome -> SHA-256
    "config.json": "b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828",
    "tokenizer.json": "fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab",
    "vocabulary.txt": "34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913",
    "model.bin": "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671",
}


def sha256(arquivo):
    h = hashlib.sha256()
    with open(arquivo, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def main():
    local = Path(sys.argv[1]) if len(sys.argv) > 1 else (WHEELHOUSE if all((WHEELHOUSE / n).is_file() for n in ARQUIVOS) else None)
    with tempfile.TemporaryDirectory() as tmp:
        prontos = {}
        for nome, esperado in ARQUIVOS.items():
            if local:
                origem = local / nome
            else:
                origem = Path(tmp) / nome
                print(f"{nome}: baixando...")
                urllib.request.urlretrieve(ENDERECO.format(nome), origem)
            if sha256(origem) != esperado:
                raise SystemExit(f"{nome}: o conteúdo não confere com o esperado. Nada foi instalado.")
            prontos[nome] = origem
        DESTINO.mkdir(parents=True, exist_ok=True)
        for nome, origem in prontos.items():
            shutil.copyfile(origem, DESTINO / nome)
    print("Modelo de voz instalado em", DESTINO)


if __name__ == "__main__":
    main()
