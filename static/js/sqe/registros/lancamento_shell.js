// Barra de fluxo do Lançamento: mostra modo, etapa e seleção atuais.
// Somente observa as seções controladas por lancamento.js e lancamento_rotas.js (sem alterar sua lógica).
(() => {
  const root = document.getElementById('lancamento-root');
  const bar = document.getElementById('lc-flowbar');
  if (!root || !bar) return;

  const byId = (id) => document.getElementById(id);
  const els = {
    hero: byId('hero-section'), mode: byId('lc-flow-mode'), title: byId('lc-flow-title'), chips: byId('lc-flow-chips'),
    steps: byId('lc-flow-steps'), home: byId('lc-flow-home'),
    retrabalho: byId('btn-retrabalho'), inspecao: byId('btn-inspecao'),
    predio: byId('predio-section'), brand: byId('brand-section'), cards: byId('cards-section'), form: byId('form-section'),
    rotas: byId('rotas-section'), detail: byId('rota-detail-section'), andamento: byId('rotas-andamento-section'),
    cardsPredio: byId('cards-predio'), cardsBrand: byId('cards-brand'),
  };
  const visible = (node) => Boolean(node) && !node.classList.contains('hidden');
  const MODES = {
    retrabalho: { label: 'Retrabalho', icon: 'build', tone: 'badge-primary' },
    inspecao: { label: 'Inspeção', icon: 'assignment_turned_in', tone: 'badge-neutral' },
    rotas: { label: 'Rotas', icon: 'alt_route', tone: 'badge-info' },
  };
  const STEP_TITLES = ['Selecione o prédio', 'Selecione a marca', 'Escolha um ID', 'Lançar registro'];

  // Só escreve quando muda: escrever o mesmo class também dispara o MutationObserver.
  function toggle(node, name, on) {
    if (node && node.classList.contains(name) !== on) node.classList.toggle(name, on);
  }

  function chip(text) {
    const node = document.createElement('span');
    node.className = 'badge badge-outline';
    node.textContent = text;
    return node;
  }

  function update() {
    if (visible(els.hero)) {
      toggle(bar, 'hidden', true);
      return;
    }
    let mode = '';
    let title = '';
    let step = -1;
    if (visible(els.rotas) || visible(els.detail) || visible(els.andamento)) {
      mode = 'rotas';
      if (visible(els.andamento)) title = 'Rotas em andamento';
      else if (visible(els.detail)) title = 'Dados da rota';
      else title = 'Selecione a rota';
    } else {
      mode = els.inspecao?.classList.contains('btn-active') ? 'inspecao' : 'retrabalho';
      if (visible(els.form)) step = 3;
      else if (visible(els.cards)) step = 2;
      else if (visible(els.brand)) step = 1;
      else if (visible(els.predio)) step = 0;
      title = STEP_TITLES[step] || '';
    }
    // Telas de rotas já têm título e Voltar próprios: a barra só acompanha Retrabalho/Inspeção.
    if (mode === 'rotas' || step < 0) {
      toggle(bar, 'hidden', true);
      return;
    }
    const meta = MODES[mode];
    const modeClass = `badge badge-lg gap-1 font-semibold ${meta.tone}`;
    if (els.mode.className !== modeClass) els.mode.className = modeClass;
    if (els.mode.dataset.mode !== mode) {
      els.mode.dataset.mode = mode;
      els.mode.innerHTML = '<span class="material-icons text-base" aria-hidden="true"></span><span></span>';
      els.mode.firstElementChild.textContent = meta.icon;
      els.mode.lastElementChild.textContent = meta.label;
    }
    if (els.title.textContent !== title) els.title.textContent = title;

    const chipTexts = mode === 'rotas' || step <= 0 ? [] : [els.cardsPredio, els.cardsBrand]
      .map((node) => (node?.textContent || '').trim())
      .filter(Boolean);
    if (els.chips.dataset.value !== chipTexts.join('|')) {
      els.chips.dataset.value = chipTexts.join('|');
      els.chips.replaceChildren(...chipTexts.map(chip));
    }
    toggle(els.steps, 'hidden', mode === 'rotas');
    els.steps.querySelectorAll('[data-flow-step]').forEach((node) => {
      toggle(node, 'step-primary', Number(node.dataset.flowStep) <= step);
    });
    toggle(bar, 'hidden', false);
  }

  // O botão Início também tem [data-rotas-home]: lancamento_rotas.js fecha as telas de rotas.
  els.home.addEventListener('click', () => {
    if (typeof window.lancamentoResetToStart === 'function') window.lancamentoResetToStart();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  });

  let scheduled = false;
  const observer = new MutationObserver(() => {
    if (scheduled) return;
    scheduled = true;
    window.requestAnimationFrame(() => { scheduled = false; update(); });
  });
  observer.observe(root, { subtree: true, attributes: true, attributeFilter: ['class'] });
  update();
})();
