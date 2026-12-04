"""SQE > Registros > Campanhas foi transferida para o FQE (Campanhas: Cadastrar, Lançar Dados e Histórico).

O endereço antigo redireciona para o histórico do FQE. A tabela antiga `bd_campanhas_reparo_inspecao`
(banco SQE) não é alterada; o código anterior está arquivado em D:\\Backup_QAPP\\remocoes\\campanhas_sqe_*.
"""
from flask import redirect, url_for

from app.routes import bp, login_required


@bp.get('/sqe/registros/campanhas')
@login_required
def sq_registros_campanhas():
    return redirect(url_for('main.fqe_campanhas_historico'))
