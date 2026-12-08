(function () {
  'use strict';
  const root = document.getElementById('aud-inicio');
  if (!root) return;
  const { esc, toast, fmtDate, api } = window.AUD;
  const { linha, barras, num, NOK, PALETA } = window.AUDG;
  const q = (s) => root.querySelector(s);
  const MESES = ['Janeiro', 'Fevereiro', 'Março', 'Abril', 'Maio', 'Junho', 'Julho', 'Agosto', 'Setembro', 'Outubro', 'Novembro', 'Dezembro'];
  const tone = { ABERTA: 'badge-warning', 'EM ANDAMENTO': 'badge-info' };
  const vazio = (t) => `<p class="aud-vazio">${t}</p>`;
  const veiculoUrl = (id) => root.dataset.veiculoUrl.replace('/0', `/${id}`);

  const itemAcao = (a) => `<a class="aud-item" href="${root.dataset.acoesUrl}"><div class="flex justify-between gap-2"><span class="font-semibold">#${a.id} · ${esc(a.peca_nome)}: <span data-livre>${esc(a.defeito_descricao)}</span></span>
    <span class="badge ${tone[a.status] || ''}">${esc(a.status)}</span></div>
    <div class="text-xs opacity-70">${esc(a.barcode)} · ${esc([a.setor, a.estacao].filter(Boolean).join(' · '))}${a.responsavel ? ' · ' + esc(a.responsavel) : ''} · ${a.prazo ? 'prazo ' + fmtDate(a.prazo) : 'sem prazo'} · ${a.aging} dias${a.atrasada ? ' · <span class="text-error">atrasada</span>' : ''}</div></a>`;
  const tile = (href, rotulo, valor, extra = '', cls = '') => `<a class="aud-tile ${cls}" href="${href}"><span>${esc(rotulo)}</span><b>${valor}</b>${extra}</a>`;
  const linhaLado = (href, rotulo, valor) => `<a href="${href}"><span>${esc(rotulo)}</span><b>${valor}</b></a>`;

  function desenhar(d) {
    const hora = new Date().getHours();
    const mes = MESES[d.mes - 1];
    q('[data-mes]').textContent = `${mes} de ${d.ano}`;
    q('[data-saudacao]').textContent = `${hora < 12 ? 'Bom dia' : hora < 18 ? 'Boa tarde' : 'Boa noite'}${root.dataset.nome ? ', ' + root.dataset.nome : ''}`;
    const falta = d.meta_ano ? Math.max(0, d.meta_ano - d.realizados) : null;
    q('[data-meta]').innerHTML = `<div class="aud-meta-topo"><span class="aud-bolha"><i class="bi bi-graph-up" aria-hidden="true"></i></span>
      <div><b>Meta de ${d.ano}</b><span>${d.meta_ano ? `${num((d.realizados / d.meta_ano) * 100, 0)}% da meta · faltam ${falta}` : 'sem meta cadastrada'}</span></div></div>
      ${d.meta_ano ? `<div class="aud-meta-barra"><i style="width:${Math.min(100, (d.realizados / d.meta_ano) * 100)}%"></i></div>` : ''}
      <div class="aud-meta-num"><span>auditorias no ano</span><b>${d.realizados}${d.meta_ano ? ` / ${d.meta_ano}` : ''}</b></div>`;
    q('[data-hero-abertas]').textContent = `${d.auditorias_abertas.length} auditoria(s) aberta(s)`;
    q('[data-hero-resumo]').textContent = `${d.no_mes} no mês · ${d.nok.length} veículo(s) com medição fora do limite`;
    q('[data-tiles]').innerHTML = [
      tile(root.dataset.auditoriasUrl, 'Auditorias abertas', d.auditorias_abertas.length, '', 'escuro'),
      tile(root.dataset.analisesUrl, `Nota média de ${mes}`, d.nota_mes == null ? 'sem dado' : num(d.nota_mes, 0)),
      tile(root.dataset.acoesUrl, 'Ações em aberto', d.acoes_abertas, d.acoes_atrasadas ? `<small class="aud-tag-nok">${d.acoes_atrasadas} atrasadas</small>` : ''),
      tile(root.dataset.acoesUrl, 'Ações concluídas', d.acoes_concluidas),
    ].join('');
    q('[data-linhas]').innerHTML = [
      linhaLado(root.dataset.analisesUrl, 'Auditorias no mês', d.no_mes),
      linhaLado(root.dataset.analisesUrl, 'Acima do teto no ano', d.acima_do_teto),
      linhaLado(root.dataset.analisesUrl, 'Medição fora do limite (30 dias)', d.nok.length),
    ].join('');
    q('[data-abertas]').innerHTML = d.auditorias_abertas.slice(0, 5).map((a) => `<a class="aud-item flex justify-between" href="${veiculoUrl(a.veiculo_id)}">
      <span><b>${esc(a.barcode)}</b> <span class="opacity-70">${esc(a.modelo_codigo)}</span><div class="text-xs opacity-70">${esc(a.numero)} · ${fmtDate(a.data_auditoria)}</div></span>
      <span class="${a.score > a.meta_score ? 'text-error' : ''}">${a.score} pts</span></a>`).join('') || vazio('Nenhuma auditoria aberta.');
    q('[data-atencao]').innerHTML = [
      ...d.atrasadas.map(itemAcao),
      ...d.nok.slice(0, 2).map((n) => `<a class="aud-item" href="${veiculoUrl(n.veiculo_id)}"><div class="flex justify-between gap-2"><b>${esc(n.barcode)}: medição fora do limite</b><span class="badge badge-warning">conferir demérito</span></div><div class="text-xs opacity-70">${n.processos.map(esc).join(', ')}</div></a>`),
    ].join('') || vazio('Nada pendente.');
    q('[data-minhas-caixa]').hidden = !d.tem_setor && !d.minhas.length;
    q('[data-minhas]').innerHTML = d.minhas.map(itemAcao).join('') || vazio('Nenhuma ação aberta para o seu setor/estação ou com o seu nome.');
    q('[data-t-mes]').textContent = `Auditorias por mês em ${d.ano}`;
    q('[data-g-mes]').innerHTML = linha([{ nome: 'Auditorias', valores: d.por_mes }], MESES.slice(0, d.mes).map((m) => m.slice(0, 3)), { min: 0 });
    q('[data-g-score]').innerHTML = barras(d.ultimas.map((u) => ({ rotulo: u.rotulo, valor: u.valor, cor: u.acima ? NOK : PALETA[0] })), { fmt: (x) => num(x, 0) });
  }

  api(root.dataset.api).then(desenhar).catch((err) => toast('error', err.message));
  window.AUD.iniciarIdioma(root);
}());
