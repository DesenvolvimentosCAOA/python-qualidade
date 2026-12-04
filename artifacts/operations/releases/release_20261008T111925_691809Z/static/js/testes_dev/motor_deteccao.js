document.addEventListener('DOMContentLoaded', () => {
  const root = document.getElementById('pn-kpi');
  if (!root) return;

  const endpoint = root.dataset.kpiUrl || '';
  const detailsEndpoint = root.dataset.detailsUrl || '';
  const loading = document.getElementById('pn-kpi-loading');
  const errorState = document.getElementById('pn-kpi-error');
  const errorMessage = document.getElementById('pn-kpi-error-message');
  const dashboard = document.getElementById('pn-kpi-dashboard');
  const refreshButton = document.getElementById('pn-kpi-refresh');
  const grid = document.getElementById('pn-kpi-grid');
  const gridSummary = document.getElementById('pn-kpi-grid-summary');
  const loadMoreButton = document.getElementById('pn-kpi-load-more');
  const viewButtons = Array.from(document.querySelectorAll('[data-pn-view]'));
  const detailModal = document.getElementById('pn-detail-modal');
  const detailTitle = document.getElementById('pn-detail-title');
  const detailSubtitle = document.getElementById('pn-detail-subtitle');
  const detailOverview = document.getElementById('pn-detail-overview');
  const detailLoading = document.getElementById('pn-detail-loading');
  const detailError = document.getElementById('pn-detail-error');
  const detailErrorMessage = document.getElementById('pn-detail-error-message');
  const detailContent = document.getElementById('pn-detail-content');
  const detailTabs = document.getElementById('pn-detail-tabs');
  const detailStage = document.getElementById('pn-detail-stage');
  const detailPosition = document.getElementById('pn-detail-position');
  const detailPrevButtons = [
    document.getElementById('pn-detail-prev'),
    document.getElementById('pn-detail-footer-prev'),
  ].filter(Boolean);
  const detailNextButtons = [
    document.getElementById('pn-detail-next'),
    document.getElementById('pn-detail-footer-next'),
  ].filter(Boolean);

  const state = {
    data: null,
    view: 'general',
    visible: 18,
    pageSize: 18,
    loading: false,
    detailData: null,
    detailIndex: 0,
    detailCache: new Map(),
    detailRequest: null,
    detailTrigger: null,
  };

  const detailConfig = {
    replacement: { icon: 'bi-box-seam', tone: 'is-purple' },
    improvement: { icon: 'bi-lightbulb', tone: 'is-green' },
    sqe: { icon: 'bi-clipboard2-pulse', tone: 'is-blue' },
    impact: { icon: 'bi-buildings', tone: 'is-yellow' },
    stops: { icon: 'bi-stopwatch', tone: 'is-red' },
  };

  function escapeHtml(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function formatNumber(value) {
    const number = Number(value);
    return Number.isFinite(number)
      ? number.toLocaleString('pt-BR', { maximumFractionDigits: 0 })
      : '0';
  }

  function formatDuration(value) {
    const totalSeconds = Math.max(0, Math.round(Number(value) || 0));
    const hours = Math.floor(totalSeconds / 3600);
    const minutes = Math.floor((totalSeconds % 3600) / 60);
    if (hours) return `${formatNumber(hours)}h ${String(minutes).padStart(2, '0')}min`;
    if (minutes) return `${minutes}min`;
    return `${totalSeconds}s`;
  }

  function formatDetailDate(value) {
    const raw = String(value || '').trim();
    const match = raw.match(/^(\d{4})-(\d{2})-(\d{2})(?:[T\s](.*))?$/);
    if (!match) return raw || '-';
    const suffix = match[4] ? ` ${match[4].replace(/Z$/, '')}` : '';
    return `${match[3]}/${match[2]}/${match[1]}${suffix}`;
  }

  function detailField(label, value, className = '') {
    const normalized = String(value == null ? '' : value).trim();
    if (!normalized) return '';
    return `
      <div class="pn-detail-field ${className}">
        <span>${escapeHtml(label)}</span>
        <strong title="${escapeHtml(normalized)}">${escapeHtml(normalized)}</strong>
      </div>
    `;
  }

  function detailLongField(label, value) {
    const normalized = String(value == null ? '' : value).trim();
    if (!normalized) return '';
    return `
      <div class="pn-detail-long-field">
        <span>${escapeHtml(label)}</span>
        <p>${escapeHtml(normalized)}</p>
      </div>
    `;
  }

  function detailBadge(value, tone = '') {
    const normalized = String(value || '').trim();
    if (!normalized) return '';
    return `<span class="pn-detail-badge ${tone}">${escapeHtml(normalized)}</span>`;
  }

  function detailRecordTemplate(groupKey, record, index) {
    let title = record.bqr || `Registro #${record.id || index + 1}`;
    let subtitle = '';
    let badges = '';
    let fields = '';
    let longFields = '';

    if (groupKey === 'replacement') {
      subtitle = record.type || 'Solicitação de reposição';
      badges = detailBadge(record.status || 'Sem status', 'is-purple');
      fields = [
        detailField('Quantidade', formatNumber(record.quantity)),
        detailField('DMS', record.dms || '-'),
        detailField('Status DMS', record.status || '-'),
      ].join('');
      longFields = detailLongField('Feedback', record.feedback);
    } else if (groupKey === 'improvement') {
      subtitle = formatDetailDate(record.date);
      badges = [
        detailBadge(record.scope, record.scope === 'Atual' ? 'is-green' : 'is-gray'),
        detailBadge(record.status || 'Sem status', 'is-green'),
      ].join('');
      fields = [
        detailField('Quantidade', formatNumber(record.quantity)),
        detailField('Break Point', record.breakpoint || '-'),
        detailField('Tipo', record.type || '-'),
      ].join('');
      longFields = [
        detailLongField('Causa raiz', record.root_cause),
        detailLongField('Ações de contenção', record.containment_actions),
        detailLongField('Ações definitivas', record.definitive_actions),
        detailLongField('Observações', record.notes),
      ].join('');
    } else if (groupKey === 'sqe') {
      subtitle = [formatDetailDate(record.date), record.model].filter((item) => item && item !== '-').join(' · ');
      badges = detailBadge(record.status || 'Ativo', 'is-blue');
      fields = [
        detailField('Quantidade', formatNumber(record.quantity)),
        detailField('Lote', record.batch || '-'),
        detailField('Prédio', record.building || '-'),
        detailField('Grupo de falha', record.failure_group || '-'),
        detailField('Modo de falha', record.failure_mode || '-'),
      ].join('');
      longFields = detailLongField('Descrição do problema', record.problem);
    } else if (groupKey === 'impact') {
      subtitle = [record.origin, formatDetailDate(record.date)].filter((item) => item && item !== '-').join(' · ');
      badges = detailBadge(record.status || 'Não avaliado', 'is-yellow');
      fields = [
        detailField('Versão', record.version || record.model || '-'),
        detailField('Barreira', record.barrier || '-'),
        detailField('Estação', record.station || '-'),
        detailField('Turno', record.shift || '-'),
        detailField('Criticidade', record.criticality || '-'),
        detailField('Posição', record.position || '-'),
        detailField('BP', record.breakpoint || '-'),
      ].join('');
      longFields = detailLongField('Problema', record.problem);
    } else {
      subtitle = [formatDetailDate(record.date), record.time].filter((item) => item && item !== '-').join(' · ');
      badges = detailBadge(record.status || record.record_status || 'Não avaliado', 'is-red');
      fields = [
        detailField('Tempo', record.duration || formatDuration(record.duration_seconds)),
        detailField('Modelo', record.model || '-'),
        detailField('Linha', record.line || '-'),
        detailField('Estação', record.station || '-'),
        detailField('Turno', record.shift || '-'),
        detailField('Responsável', record.responsible || '-'),
        detailField('Líder', record.leader || '-'),
        detailField('BP', record.breakpoint || '-'),
      ].join('');
      longFields = detailLongField('Descrição da parada', record.problem);
    }

    return `
      <article class="pn-detail-record">
        <header>
          <div>
            <span>VÍNCULO ${String(index + 1).padStart(2, '0')}</span>
            <h4>${escapeHtml(title)}</h4>
            ${subtitle ? `<small>${escapeHtml(subtitle)}</small>` : ''}
          </div>
          <div class="pn-detail-record__badges">${badges}</div>
        </header>
        ${fields ? `<div class="pn-detail-record__fields">${fields}</div>` : ''}
        ${longFields ? `<div class="pn-detail-record__long">${longFields}</div>` : ''}
      </article>
    `;
  }

  function setText(id, value) {
    const element = document.getElementById(id);
    if (element) element.textContent = value;
  }

  function setLoading(isLoading) {
    state.loading = isLoading;
    if (loading) loading.hidden = !isLoading;
    if (dashboard && isLoading) dashboard.hidden = true;
    if (errorState && isLoading) errorState.hidden = true;
    if (refreshButton) {
      refreshButton.disabled = isLoading;
      refreshButton.classList.toggle('is-loading', isLoading);
    }
  }

  function renderTotals(totals = {}) {
    setText('pn-total-parts', formatNumber(totals.part_numbers));
    setText('pn-total-replacement-bqrs', formatNumber(totals.reposicao_bqrs));
    setText('pn-total-replacement-quantity', formatNumber(totals.reposicao_qtde));
    setText('pn-total-sqe', formatNumber(totals.sqe_ocorrencias));
    setText('pn-total-improvements', formatNumber(totals.melhoria_bqrs));
    setText('pn-total-improvement-rate', `${formatNumber(totals.melhoria_concluida_pct)}%`);
    setText(
      'pn-total-improvement-scope',
      `${formatNumber(totals.melhoria_atual)} atual / ${formatNumber(totals.melhoria_legado)} legado`,
    );
    setText('pn-total-impacts', formatNumber(totals.impactos));
    setText('pn-total-impact-rate', `${formatNumber(totals.impacto_avaliado_pct)}%`);
    setText('pn-total-stops', formatNumber(totals.paradas));
    setText('pn-total-stop-hours', formatDuration(totals.parada_seconds));
  }

  function leaderValue(item, mode) {
    if (mode === 'replacement') return Number(item.reposicao_qtde || 0);
    if (mode === 'improvement') return Number(item.melhoria_bqrs || 0);
    if (mode === 'impact') return Number(item.impactos || 0);
    return Number(item.parada_seconds || 0);
  }

  function leaderLabel(item, mode) {
    if (mode === 'replacement') {
      return `${formatNumber(item.reposicao_qtde)} peças · ${formatNumber(item.reposicao_bqrs)} BQR`;
    }
    if (mode === 'improvement') {
      return `${formatNumber(item.melhoria_bqrs)} melhorias · ${formatNumber(item.melhoria_concluida_pct)}% concluídas`;
    }
    if (mode === 'impact') {
      return `${formatNumber(item.impactos)} impactos · ${formatNumber(item.impacto_avaliado_pct)}% avaliados`;
    }
    return `${formatDuration(item.parada_seconds)} · ${formatNumber(item.paradas)} parada(s)`;
  }

  function renderLeaders(targetId, items = [], mode) {
    const target = document.getElementById(targetId);
    if (!target) return;
    const filtered = items.filter((item) => leaderValue(item, mode) > 0);
    const maximum = Math.max(1, ...filtered.map((item) => leaderValue(item, mode)));
    if (!filtered.length) {
      target.innerHTML = '<p class="pn-kpi-empty">Nenhum dado disponível nesta fonte.</p>';
      return;
    }
    target.innerHTML = filtered.map((item, index) => {
      const width = Math.max(4, leaderValue(item, mode) / maximum * 100);
      return `
        <div class="pn-kpi-leader">
          <span class="pn-kpi-leader__rank">${index + 1}</span>
          <div class="pn-kpi-leader__content">
            <div>
              <strong title="${escapeHtml(item.part_number)}">${escapeHtml(item.part_number)}</strong>
              <b>${escapeHtml(leaderLabel(item, mode))}</b>
            </div>
            <p title="${escapeHtml(item.part_name || '')}">${escapeHtml(item.part_name || 'Part Name não informado')}</p>
            <span class="pn-kpi-leader__bar"><i style="width:${width}%"></i></span>
          </div>
        </div>
      `;
    }).join('');
  }

  function filteredItems() {
    const items = Array.isArray(state.data?.items) ? [...state.data.items] : [];
    if (state.view === 'replacement') {
      return items
        .filter((item) => Number(item.reposicao_qtde || 0) > 0)
        .sort((a, b) => (b.reposicao_qtde - a.reposicao_qtde) || (b.reposicao_bqrs - a.reposicao_bqrs));
    }
    if (state.view === 'improvement') {
      return items
        .filter((item) => Number(item.melhoria_bqrs || 0) > 0)
        .sort((a, b) => (b.melhoria_bqrs - a.melhoria_bqrs) || (b.melhoria_qtde - a.melhoria_qtde));
    }
    if (state.view === 'impact') {
      return items
        .filter((item) => Number(item.impactos || 0) > 0)
        .sort((a, b) => (b.impactos - a.impactos) || (b.impactos_avaliados - a.impactos_avaliados));
    }
    if (state.view === 'stops') {
      return items
        .filter((item) => Number(item.parada_seconds || 0) > 0)
        .sort((a, b) => (b.parada_seconds - a.parada_seconds) || (b.paradas - a.paradas));
    }
    return items.sort(
      (a, b) => (b.total_eventos - a.total_eventos)
        || (b.reposicao_qtde - a.reposicao_qtde)
        || (b.sqe_ocorrencias - a.sqe_ocorrencias),
    );
  }

  function maxima(items) {
    return {
      replacement: Math.max(1, ...items.map((item) => Number(item.reposicao_qtde || 0))),
      improvement: Math.max(1, ...items.map((item) => Number(item.melhoria_bqrs || 0))),
      impact: Math.max(1, ...items.map((item) => Number(item.impactos || 0))),
      stops: Math.max(1, ...items.map((item) => Number(item.parada_seconds || 0))),
    };
  }

  function metricBar(label, value, percentage, className) {
    return `
      <div class="pn-kpi-card__bar">
        <div><span>${escapeHtml(label)}</span><strong>${escapeHtml(value)}</strong></div>
        <b><i class="${className}" style="width:${Math.max(0, Math.min(100, percentage))}%"></i></b>
      </div>
    `;
  }

  function renderCard(item, maximum) {
    const replacementPercent = Number(item.reposicao_qtde || 0) / maximum.replacement * 100;
    const improvementPercent = Number(item.melhoria_bqrs || 0) / maximum.improvement * 100;
    const impactPercent = Number(item.impactos || 0) / maximum.impact * 100;
    const stopPercent = Number(item.parada_seconds || 0) / maximum.stops * 100;
    const hasActivity = Number(item.total_eventos || 0) > 0;
    return `
      <article
        class="pn-kpi-card ${hasActivity ? '' : 'is-muted'}"
        role="button"
        tabindex="0"
        data-part-number="${escapeHtml(item.part_number)}"
        aria-label="Abrir vínculos do Part Number ${escapeHtml(item.part_number)}"
      >
        <header>
          <div>
            <span>PART NUMBER</span>
            <h3 title="${escapeHtml(item.part_number)}">${escapeHtml(item.part_number)}</h3>
          </div>
          ${item.brand ? `<b>${escapeHtml(item.brand)}</b>` : ''}
        </header>
        <p title="${escapeHtml(item.part_name || '')}">${escapeHtml(item.part_name || 'Part Name não informado')}</p>

        <div class="pn-kpi-card__metrics">
          <div>
            <span>BQRs reposição</span>
            <strong>${formatNumber(item.reposicao_bqrs)}</strong>
          </div>
          <div>
            <span>Peças solicitadas</span>
            <strong>${formatNumber(item.reposicao_qtde)}</strong>
          </div>
          <div>
            <span>Melhorias</span>
            <strong>${formatNumber(item.melhoria_bqrs)}</strong>
          </div>
          <div>
            <span>Impactos</span>
            <strong>${formatNumber(item.impactos)}</strong>
          </div>
          <div>
            <span>Paradas</span>
            <strong>${formatNumber(item.paradas)}</strong>
          </div>
        </div>

        <div class="pn-kpi-card__comparison">
          ${metricBar('Reposição', formatNumber(item.reposicao_qtde), replacementPercent, 'is-purple')}
          ${metricBar(
            'Melhoria',
            `${formatNumber(item.melhoria_bqrs)} BQR · ${formatNumber(item.melhoria_qtde)} peças`,
            improvementPercent,
            'is-green',
          )}
          ${metricBar('Impacto', formatNumber(item.impactos), impactPercent, 'is-yellow')}
          ${metricBar('Paradas', formatDuration(item.parada_seconds), stopPercent, 'is-red')}
        </div>

        <footer>
          <span><i class="bi bi-clipboard2-check"></i>${formatNumber(item.sqe_ocorrencias)} registro(s) SQE</span>
          <span title="${formatNumber(item.melhoria_atual)} atual / ${formatNumber(item.melhoria_legado)} legado">
            <i class="bi bi-lightbulb"></i>${formatNumber(item.melhoria_concluida_pct)}% melhorias concluídas
          </span>
          <span><i class="bi bi-check2-circle"></i>${formatNumber(item.impacto_avaliado_pct)}% impactos avaliados</span>
        </footer>
      </article>
    `;
  }

  function renderGrid() {
    if (!grid || !state.data) return;
    const items = filteredItems();
    const maximum = maxima(state.data.items || []);
    const visibleItems = items.slice(0, state.visible);
    grid.innerHTML = visibleItems.map((item) => renderCard(item, maximum)).join('');
    if (!visibleItems.length) {
      grid.innerHTML = '<div class="pn-kpi-empty pn-kpi-empty--grid">Nenhum Part Number possui dados para esta visão.</div>';
    }
    if (gridSummary) {
      gridSummary.textContent = `Exibindo ${formatNumber(visibleItems.length)} de ${formatNumber(items.length)} Part Numbers nesta visão.`;
    }
    if (loadMoreButton) {
      loadMoreButton.hidden = state.visible >= items.length;
    }
  }

  function setDetailState(mode) {
    if (detailLoading) detailLoading.hidden = mode !== 'loading';
    if (detailError) detailError.hidden = mode !== 'error';
    if (detailContent) detailContent.hidden = mode !== 'content';
    if (detailOverview) detailOverview.hidden = mode !== 'content';
  }

  function renderDetailOverview(data) {
    if (!detailOverview) return;
    detailOverview.innerHTML = `
      <div>
        <span>VÍNCULOS ENCONTRADOS</span>
        <strong>${formatNumber(data.total_links)}</strong>
      </div>
      ${(data.slides || []).map((slide) => `
        <div>
          <span>${escapeHtml(slide.label)}</span>
          <strong>${formatNumber(slide.total)}</strong>
        </div>
      `).join('')}
    `;
  }

  function renderDetailSlide() {
    const slides = state.detailData?.slides || [];
    if (!slides.length || !detailStage) return;
    state.detailIndex = Math.max(0, Math.min(slides.length - 1, state.detailIndex));
    const slide = slides[state.detailIndex];
    const config = detailConfig[slide.key] || { icon: 'bi-link-45deg', tone: '' };

    if (detailTabs) {
      detailTabs.innerHTML = slides.map((item, index) => {
        const itemConfig = detailConfig[item.key] || { icon: 'bi-link-45deg' };
        return `
          <button
            type="button"
            class="${index === state.detailIndex ? 'is-active' : ''}"
            data-detail-index="${index}"
            aria-pressed="${index === state.detailIndex ? 'true' : 'false'}"
          >
            <i class="bi ${itemConfig.icon}"></i>
            <span>${escapeHtml(item.label)}</span>
            <b>${formatNumber(item.total)}</b>
          </button>
        `;
      }).join('');
    }

    detailStage.innerHTML = `
      <section class="pn-detail-slide ${config.tone}">
        <header class="pn-detail-slide__heading">
          <span><i class="bi ${config.icon}"></i></span>
          <div>
            <p>FONTE ${state.detailIndex + 1} DE ${slides.length}</p>
            <h3>${escapeHtml(slide.label)}</h3>
            <small>${escapeHtml(slide.description || '')}</small>
          </div>
          <strong>${formatNumber(slide.total)} registro(s)</strong>
        </header>
        <div class="pn-detail-records">
          ${(slide.records || []).map((record, index) => detailRecordTemplate(slide.key, record, index)).join('')}
        </div>
      </section>
    `;
    if (detailPosition) {
      detailPosition.textContent = `${state.detailIndex + 1} de ${slides.length} · ${slide.label}`;
    }
    [...detailPrevButtons, ...detailNextButtons].forEach((button) => {
      button.disabled = slides.length < 2;
    });
    detailStage.scrollTop = 0;
  }

  function moveDetailSlide(direction) {
    const slides = state.detailData?.slides || [];
    if (slides.length < 2) return;
    state.detailIndex = (state.detailIndex + direction + slides.length) % slides.length;
    renderDetailSlide();
  }

  function closePartDetails() {
    if (!detailModal || detailModal.hidden) return;
    detailModal.hidden = true;
    document.body.classList.remove('pn-detail-open');
    state.detailRequest?.abort();
    state.detailRequest = null;
    state.detailTrigger?.focus();
  }

  async function openPartDetails(partNumber, trigger) {
    if (!detailModal || !detailsEndpoint || !partNumber) return;
    state.detailRequest?.abort();
    state.detailRequest = null;
    state.detailTrigger = trigger || null;
    state.detailIndex = 0;
    state.detailData = null;
    if (detailTitle) detailTitle.textContent = partNumber;
    if (detailSubtitle) detailSubtitle.textContent = 'Buscando registros vinculados';
    detailModal.hidden = false;
    document.body.classList.add('pn-detail-open');
    setDetailState('loading');
    document.getElementById('pn-detail-close')?.focus();

    let requestController = null;
    try {
      let data = state.detailCache.get(partNumber);
      if (!data) {
        requestController = new AbortController();
        state.detailRequest = requestController;
        const url = new URL(detailsEndpoint, window.location.origin);
        url.searchParams.set('part_number', partNumber);
        const response = await fetch(url, {
          credentials: 'same-origin',
          headers: { Accept: 'application/json' },
          signal: requestController.signal,
        });
        data = await response.json().catch(() => ({}));
        if (!response.ok || !data.ok) {
          throw new Error(data.error || 'Falha ao localizar os registros deste PN.');
        }
        state.detailCache.set(partNumber, data);
      }
      state.detailData = data;
      if (detailTitle) detailTitle.textContent = data.part_number || partNumber;
      if (detailSubtitle) {
        detailSubtitle.textContent = [
          data.part_name || 'Part Name não informado',
          data.brand,
        ].filter(Boolean).join(' · ');
      }
      renderDetailOverview(data);
      if (!(data.slides || []).length) {
        throw new Error('Nenhum vínculo foi encontrado para este Part Number.');
      }
      renderDetailSlide();
      setDetailState('content');
    } catch (error) {
      if (error.name === 'AbortError') return;
      if (detailErrorMessage) detailErrorMessage.textContent = error.message || 'Falha ao carregar os vínculos.';
      setDetailState('error');
    } finally {
      if (state.detailRequest === requestController) state.detailRequest = null;
    }
  }

  function renderDashboard(data) {
    state.data = data;
    setText('pn-kpi-generated-at', `${data.generated_at || '-'} · ${formatNumber(data.elapsed_ms)} ms`);
    renderTotals(data.totals);
    renderLeaders('pn-leaders-replacement', data.leaders?.reposicao, 'replacement');
    renderLeaders('pn-leaders-improvement', data.leaders?.melhoria, 'improvement');
    renderLeaders('pn-leaders-impact', data.leaders?.impacto, 'impact');
    renderLeaders('pn-leaders-stops', data.leaders?.paradas, 'stops');
    renderGrid();
    if (dashboard) dashboard.hidden = false;
  }

  async function loadDashboard() {
    if (!endpoint || state.loading) return;
    setLoading(true);
    try {
      const response = await fetch(endpoint, {
        credentials: 'same-origin',
        headers: { Accept: 'application/json' },
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok || !data.ok) throw new Error(data.error || 'Falha ao consolidar os indicadores.');
      renderDashboard(data);
    } catch (error) {
      if (errorMessage) errorMessage.textContent = error.message || 'Falha ao consolidar os indicadores.';
      if (errorState) errorState.hidden = false;
    } finally {
      setLoading(false);
      if (state.data && dashboard) dashboard.hidden = false;
    }
  }

  viewButtons.forEach((button) => {
    button.addEventListener('click', () => {
      state.view = button.dataset.pnView || 'general';
      state.visible = state.pageSize;
      viewButtons.forEach((item) => item.classList.toggle('is-active', item === button));
      renderGrid();
      document.querySelector('.pn-kpi-portfolio')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
  });

  loadMoreButton?.addEventListener('click', () => {
    state.visible += state.pageSize;
    renderGrid();
  });
  refreshButton?.addEventListener('click', loadDashboard);

  grid?.addEventListener('click', (event) => {
    const card = event.target.closest('[data-part-number]');
    if (card) openPartDetails(card.dataset.partNumber, card);
  });
  grid?.addEventListener('keydown', (event) => {
    if (!['Enter', ' '].includes(event.key)) return;
    const card = event.target.closest('[data-part-number]');
    if (!card) return;
    event.preventDefault();
    openPartDetails(card.dataset.partNumber, card);
  });
  document.querySelectorAll('[data-pn-detail-close]').forEach((button) => {
    button.addEventListener('click', closePartDetails);
  });
  detailTabs?.addEventListener('click', (event) => {
    const button = event.target.closest('[data-detail-index]');
    if (!button) return;
    state.detailIndex = Number(button.dataset.detailIndex) || 0;
    renderDetailSlide();
  });
  detailPrevButtons.forEach((button) => button.addEventListener('click', () => moveDetailSlide(-1)));
  detailNextButtons.forEach((button) => button.addEventListener('click', () => moveDetailSlide(1)));

  let detailTouchStart = 0;
  detailStage?.addEventListener('touchstart', (event) => {
    detailTouchStart = event.changedTouches[0]?.clientX || 0;
  }, { passive: true });
  detailStage?.addEventListener('touchend', (event) => {
    const distance = (event.changedTouches[0]?.clientX || 0) - detailTouchStart;
    if (Math.abs(distance) > 55) moveDetailSlide(distance > 0 ? -1 : 1);
  }, { passive: true });
  document.addEventListener('keydown', (event) => {
    if (!detailModal || detailModal.hidden) return;
    if (event.key === 'Escape') closePartDetails();
    if (event.key === 'ArrowLeft') moveDetailSlide(-1);
    if (event.key === 'ArrowRight') moveDetailSlide(1);
  });

  loadDashboard();
});
