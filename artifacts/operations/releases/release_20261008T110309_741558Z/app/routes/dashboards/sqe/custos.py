# app/routes/dashboards/sqe/custos.py
from flask import Blueprint, render_template

bp = Blueprint('dashboard_sqe_custos', __name__, url_prefix='/dashboards/sqe/custos')

@bp.route('/')
def custos():
    return render_template('dashboards/sqe/custos.html')
