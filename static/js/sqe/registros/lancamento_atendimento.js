// Lançamento › Atendimento a Linha: formulário salvo em bd_atendimento_linha.
// Colaborador e data são exibidos somente para conferência; o servidor grava os valores reais.
// Anti-duplicidade: intervalo mínimo entre lançamentos (o servidor também impõe) e confirmação para atendimento idêntico.
(() => {
  const root = document.getElementById('lancamento-root');
  const section = document.getElementById('atendimento-section');
  const openButton = document.getElementById('btn-atendimento');
  if (!root || !section || !openButton) return;

  const url = root.dataset.atendimentoUrl;
  const byId = (id) => document.getElementById(id);
  const els = {
    hero: byId('hero-section'),
    form: byId('atendimento-form'),
    colaborador: byId('atendimento-colaborador'),
    data: byId('atendimento-data'),
    predio: byId('atendimento-predio'),
    resultado: byId('atendimento-resultado'),
    solicitante: byId('atendimento-solicitante'),
    peca: byId('atendimento-peca'),
    tempo: byId('atendimento-tempo'),
    submit: byId('atendimento-submit'),
    last: byId('atendimento-last'),
  };
  const state = { loaded: false, offsetMs: 0, timer: null, saving: false, cooldown: 15, cooldownUntil: 0, cooldownTimer: null };
  const submitHtml = els.submit.innerHTML;

  const toast = (kind, message, ms) => { if (typeof window.showToast === 'function') window.showToast(kind, message, ms); };
  const pad = (n) => String(n).padStart(2, '0');

  function formatNow() {
    const now = new Date(Date.now() + state.offsetMs);
    return `${pad(now.getDate())}/${pad(now.getMonth() + 1)}/${now.getFullYear()} ${pad(now.getHours())}:${pad(now.getMinutes())}`;
  }

  function fillSelect(select, options) {
    const current = select.value;
    select.replaceChildren(new Option('Selecione', ''), ...options.map((value) => new Option(value, value)));
    if (options.includes(current)) select.value = current;
  }

  async function fetchJson(target, options) {
    const response = await fetch(target, { headers: { Accept: 'application/json' }, ...options });
    if (!(response.headers.get('content-type') || '').includes('application/json')) {
      throw new Error(response.redirected || response.status === 401
        ? 'Sessão expirada. Recarregue a página e entre novamente.'
        : `Resposta inesperada do servidor (${response.status}).`);
    }
    const payload = await response.json();
    if (!response.ok || !payload.ok) {
      const error = new Error(payload.error || `Falha na requisição (${response.status}).`);
      error.status = response.status;
      error.data = payload;
      throw error;
    }
    return payload;
  }

  // Botão bloqueado com contagem regressiva até o próximo lançamento permitido.
  function startCooldown(seconds) {
    state.cooldownUntil = Date.now() + Math.max(1, Number(seconds) || state.cooldown) * 1000;
    window.clearInterval(state.cooldownTimer);
    const tick = () => {
      const left = Math.ceil((state.cooldownUntil - Date.now()) / 1000);
      if (left <= 0) {
        window.clearInterval(state.cooldownTimer);
        els.submit.disabled = false;
        els.submit.innerHTML = submitHtml;
        return;
      }
      els.submit.disabled = true;
      els.submit.textContent = `Aguarde ${left} s`;
    };
    tick();
    state.cooldownTimer = window.setInterval(tick, 250);
  }

  const inCooldown = () => Date.now() < state.cooldownUntil;

  async function loadContext() {
    els.colaborador.value = 'Carregando...';
    try {
      const payload = await fetchJson(url);
      // Diferença entre o relógio do servidor (Brasília) e o do aparelho, para o campo Data.
      const server = new Date(String(payload.data).replace(' ', 'T'));
      state.offsetMs = Number.isNaN(server.getTime()) ? 0 : server.getTime() - Date.now();
      els.colaborador.value = payload.colaborador || '—';
      state.cooldown = Number(payload.cooldown_segundos) || state.cooldown;
      fillSelect(els.predio, payload.predios || []);
      fillSelect(els.resultado, payload.resultados || []);
      state.loaded = true;
    } catch (error) {
      els.colaborador.value = '—';
      toast('error', error.message || 'Falha ao carregar o formulário.', 6000);
    }
    els.data.value = formatNow();
  }

  function show(open) {
    section.classList.toggle('hidden', !open);
    els.hero.classList.toggle('hidden', open);
    window.clearInterval(state.timer);
    if (open) {
      state.timer = window.setInterval(() => { els.data.value = formatNow(); }, 15000);
      loadContext().then(() => els.predio.focus());
    }
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function firstInvalid() {
    const checks = [
      [els.predio, 'Selecione o prédio.'],
      [els.solicitante, 'Informe o nome do solicitante.'],
      [els.peca, 'Informe a peça inspecionada.'],
      [els.resultado, 'Selecione o resultado da inspeção.'],
    ];
    for (const [field, message] of checks) {
      if (!field.value.trim()) return [field, message];
    }
    const tempo = Number(String(els.tempo.value).replace(',', '.'));
    if (!(tempo > 0 && tempo <= 1440)) return [els.tempo, 'Informe o tempo gasto em minutos (maior que 0 e até 1440).'];
    return null;
  }

  function formPayload(confirmarDuplicado = false) {
    return {
      predio: els.predio.value,
      nome_solicitante: els.solicitante.value,
      peca_inspecionada: els.peca.value,
      resultado_inspecao: els.resultado.value,
      tempo_gasto_min: els.tempo.value,
      confirmar_duplicado: confirmarDuplicado,
    };
  }

  async function submit(event, confirmarDuplicado = false) {
    event?.preventDefault();
    if (state.saving) return;
    if (inCooldown()) {
      toast('warning', `Aguarde ${Math.ceil((state.cooldownUntil - Date.now()) / 1000)} s para lançar outro atendimento.`, 3000);
      return;
    }
    els.form.querySelectorAll('.input-error, .select-error').forEach((node) => node.classList.remove('input-error', 'select-error'));
    const invalid = firstInvalid();
    if (invalid) {
      const [field, message] = invalid;
      field.classList.add(field.tagName === 'SELECT' ? 'select-error' : 'input-error');
      field.focus();
      toast('warning', message, 4000);
      return;
    }
    state.saving = true;
    els.submit.disabled = true;
    els.submit.classList.add('loading');
    let retryConfirmed = false;
    try {
      const payload = await fetchJson(url, {
        method: 'POST',
        headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
        body: JSON.stringify(formPayload(confirmarDuplicado)),
      });
      const item = payload.item || {};
      toast('success', payload.message || 'Atendimento registrado.');
      els.last.textContent = `Último salvo: ${item.data_display || ''} · ${item.peca_inspecionada || ''} · ${item.resultado_inspecao || ''} · ${item.tempo_gasto_min ?? ''} min`;
      // Mantém o prédio para lançamentos seguidos na mesma área.
      [els.solicitante, els.peca, els.tempo].forEach((field) => { field.value = ''; });
      els.resultado.value = '';
      els.data.value = formatNow();
      els.solicitante.focus();
      startCooldown(state.cooldown);
    } catch (error) {
      const code = error.data?.code;
      if (code === 'cooldown') {
        toast('warning', error.message, 4000);
        startCooldown(error.data.aguarde_segundos);
      } else if (code === 'duplicado') {
        retryConfirmed = typeof window.confirmDialog === 'function'
          && await window.confirmDialog(`${error.message} Registrar mesmo assim como um novo atendimento?`);
      } else {
        toast('error', error.message || 'Falha ao salvar o atendimento.', 7000);
      }
    } finally {
      state.saving = false;
      els.submit.classList.remove('loading');
      if (!inCooldown()) {
        els.submit.disabled = false;
        els.submit.innerHTML = submitHtml;
      }
    }
    if (retryConfirmed) await submit(null, true);
  }

  openButton.addEventListener('click', () => show(true));
  section.addEventListener('click', (event) => {
    if (event.target.closest('[data-atendimento-home]')) { show(false); return; }
    const quick = event.target.closest('[data-atendimento-tempo]');
    if (quick) {
      els.tempo.value = quick.dataset.atendimentoTempo;
      els.tempo.classList.remove('input-error');
    }
  });
  els.form.addEventListener('input', (event) => event.target.classList.remove('input-error', 'select-error'));
  els.form.addEventListener('submit', submit);
})();
