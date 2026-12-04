(() => {
  const root = document.getElementById('controle-root');
  if (!root) return;

  const viewSelect = document.getElementById('view-select');
  const viewDash = document.getElementById('view-dashboard');
  const btns = Array.from(document.querySelectorAll('[data-tipo]'));
  const btnBack = document.getElementById('btn-back');
  const periodLabel = document.getElementById('activity-period-label');
  const cardTotal = document.getElementById('card-total');
  const cardPecas = document.getElementById('card-pecas');
  const cardHoras = document.getElementById('card-horas');
  const cardDia = document.getElementById('card-dia');
  const cardDiaLabel = document.getElementById('card-dia-label');
  const cardPecasDia = document.getElementById('card-pecas-dia');
  const cardPecasDiaLabel = document.getElementById('card-pecas-dia-label');
  const cardAvg = document.getElementById('card-avg');
  const cardProductivity = document.getElementById('card-productivity');
  const cardPiecesId = document.getElementById('card-pieces-id');
  const startInput = document.getElementById('filter-start');
  const endInput = document.getElementById('filter-end');
  const monthSelect = document.getElementById('filter-month');
  const yearSelect = document.getElementById('filter-year');
  const predioSelect = document.getElementById('filter-predio');
  const modeloSelect = document.getElementById('filter-modelo');
  const marcaSelect = document.getElementById('filter-marca');
  const turnoSelect = document.getElementById('filter-turno');
  const searchInput = document.getElementById('filter-search');
  const qtdFieldSelect = document.getElementById('filter-qtd-field');
  const inspecaoFilters = Array.from(document.querySelectorAll('.js-inspecao-filter'));
  const btnFilter = document.getElementById('filter-apply');
  const btnClear = document.getElementById('filter-clear');
  const btnExport = document.getElementById('filter-export');
  const btnRefresh = document.getElementById('activity-refresh');
  const tableBody = document.getElementById('activity-table-body');
  const tableCount = document.getElementById('activity-table-count');
  const loading = document.getElementById('dash-loading');
  const errorBox = document.getElementById('dash-error');
  const errorText = document.getElementById('dash-error-text');
  const paretoSection = document.getElementById('pareto-section');
  const paretoEmpty = document.getElementById('pareto-empty');
  const paretoChartWrap = document.getElementById('pareto-chart-wrap');
  const filterToggle = document.getElementById('filter-toggle');
  const filterPanel = document.getElementById('filter-panel');
  const filterCount = document.getElementById('filter-count');

  let currentTipo = null;
  let chartDia = null;
  let chartSemana = null;
  let chartPart = null;
  let chartTurno = null;
  let chartHorasPeca = null;
  let chartPareto = null;
  let lastData = null;
  let fetchSequence = 0;
  const brandOrder = ['Chery', 'Changan', 'Nacional'];
  const doughnutTotalPlugin = {
    id: 'doughnutTotal',
    afterDraw(chart, _args, options) {
      if (!options?.display) return;
      const arc = chart.getDatasetMeta(0).data[0];
      if (!arc) return;
      const { ctx } = chart;
      const total = chart.data.datasets[0].data.reduce((sum, value) => sum + Number(value || 0), 0);
      ctx.save();
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillStyle = options.color;
      ctx.font = '700 22px system-ui, sans-serif';
      ctx.fillText(formatNumber(total), arc.x, arc.y - 7);
      ctx.font = '12px system-ui, sans-serif';
      ctx.fillText('peças', arc.x, arc.y + 17);
      ctx.restore();
    },
  };

  const rootStylesTarget = document.documentElement;
  const themeObserver = new MutationObserver(() => {
    if (lastData && currentTipo) renderCharts(lastData);
  });
  themeObserver.observe(rootStylesTarget, { attributes: true, attributeFilter: ['data-theme'] });

  btns.forEach((button) => button.addEventListener('click', () => selectActivityType(button.dataset.tipo)));

  if (btnBack) btnBack.addEventListener('click', () => {
    currentTipo = null;
    syncInspecaoFiltersVisibility();
    showDash(false);
  });

  filterToggle?.addEventListener('click', () => {
    const willOpen = filterPanel?.classList.contains('hidden');
    filterPanel?.classList.toggle('hidden', !willOpen);
    filterToggle.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
  });

  if (window.matchMedia('(max-width: 639px)').matches) {
    filterPanel?.classList.add('hidden');
    filterToggle?.setAttribute('aria-expanded', 'false');
  }

  if (btnFilter) btnFilter.addEventListener('click', () => fetchData());
  if (btnRefresh) btnRefresh.addEventListener('click', () => fetchData());
  if (monthSelect) monthSelect.addEventListener('change', () => fetchData());
  if (yearSelect) yearSelect.addEventListener('change', () => fetchData());
  if (predioSelect) predioSelect.addEventListener('change', () => fetchData());
  if (modeloSelect) modeloSelect.addEventListener('change', () => fetchData());
  if (marcaSelect) marcaSelect.addEventListener('change', () => fetchData());
  if (turnoSelect) turnoSelect.addEventListener('change', () => fetchData());
  if (searchInput) {
    searchInput.addEventListener('keydown', (event) => {
      if (event.key === 'Enter') {
        event.preventDefault();
        fetchData();
      }
    });
  }
  if (qtdFieldSelect) qtdFieldSelect.addEventListener('change', () => fetchData());
  if (btnExport) btnExport.addEventListener('click', handleExport);
  if (btnClear) btnClear.addEventListener('click', () => {
    if (startInput) startInput.value = '';
    if (endInput) endInput.value = '';
    if (monthSelect) monthSelect.value = '';
    if (yearSelect) yearSelect.value = '';
    if (predioSelect) predioSelect.value = '';
    if (modeloSelect) modeloSelect.value = '';
    if (marcaSelect) marcaSelect.value = '';
    if (turnoSelect) turnoSelect.value = '';
    if (searchInput) searchInput.value = '';
    if (qtdFieldSelect) qtdFieldSelect.value = '';
    fetchData();
  });

  selectActivityType('retrabalho');

  function selectActivityType(tipo) {
    const normalized = tipo === 'inspecao' ? 'inspecao' : 'retrabalho';
    if (currentTipo === normalized && lastData) return;
    currentTipo = normalized;
    btns.forEach((button) => {
      const active = button.dataset.tipo === normalized;
      button.classList.toggle('btn-primary', active);
      button.classList.toggle('btn-ghost', !active);
      button.setAttribute('aria-pressed', active ? 'true' : 'false');
    });
    syncInspecaoFiltersVisibility();
    showDash(true);
    fetchData();
  }

  function syncInspecaoFiltersVisibility() {
    const isInspecao = currentTipo === 'inspecao';
    inspecaoFilters.forEach((element) => element.classList.toggle('hidden', !isInspecao));
    if (!isInspecao) {
      if (qtdFieldSelect) qtdFieldSelect.value = '';
    }
  }

  function showDash(flag) {
    viewSelect?.classList.toggle('hidden', flag);
    viewDash?.classList.toggle('hidden', !flag);
  }

  async function fetchData() {
    if (!currentTipo) return;
    const requestId = ++fetchSequence;
    toggleError('');
    toggleLoading(true);
    try {
      const baseParams = new URLSearchParams({ tipo: currentTipo });
      const s = startInput?.value || '';
      const e = endInput?.value || '';
      const month = monthSelect?.value || '';
      const year = yearSelect?.value || '';
      const p = predioSelect?.value || '';
      const m = modeloSelect?.value || '';
      const brand = marcaSelect?.value || '';
      const turno = turnoSelect?.value || '';
      const search = (searchInput?.value || '').trim();
      const qtdField = (qtdFieldSelect?.value || '').trim();
      if (s) baseParams.set('start', s);
      if (e) baseParams.set('end', e);
      if (month) baseParams.set('month', month);
      if (year) baseParams.set('year', year);
      if (p) baseParams.set('predio', p);

      const params = new URLSearchParams(baseParams);
      if (m) params.set('modelo', m);
      if (brand) params.set('marca', brand);
      if (turno) params.set('turno', turno);
      if (search) params.set('search', search);
      if (currentTipo === 'inspecao') {
        if (qtdField) params.set('qtd_field', qtdField);
      }

      const js = await requestData(params);
      if (requestId !== fetchSequence) return;
      let optionsSource = js;
      if (m || brand) {
        try {
          optionsSource = await requestData(baseParams);
        } catch {
          optionsSource = js;
        }
      }
      if (requestId !== fetchSequence) return;

      populatePredios(js.predios || [], p);
      populateYears(js.years || [], year);
      populateModeloMarca(optionsSource, m, brand);
      renderSummary(js);
      renderCharts(js);
      renderRecentRows(js);
      updateFilterSummary();
    } catch (err) {
      if (requestId !== fetchSequence) return;
      console.error(err);
      toggleError(err.message || 'Erro ao carregar');
    } finally {
      if (requestId === fetchSequence) toggleLoading(false);
    }
  }

  async function requestData(params) {
    const res = await fetch(`/sqe/dashboards/controle-atividades/data?${params.toString()}`);
    const js = await res.json();
    if (!res.ok || !js.ok) throw new Error(js.error || 'Falha ao carregar');
    return js;
  }

  function buildCurrentParams() {
    if (!currentTipo) return null;
    const params = new URLSearchParams({ tipo: currentTipo });
    const s = startInput?.value || '';
    const e = endInput?.value || '';
    const month = monthSelect?.value || '';
    const year = yearSelect?.value || '';
    const p = predioSelect?.value || '';
    const m = modeloSelect?.value || '';
    const brand = marcaSelect?.value || '';
    const turno = turnoSelect?.value || '';
    const search = (searchInput?.value || '').trim();
    const qtdField = (qtdFieldSelect?.value || '').trim();

    if (s) params.set('start', s);
    if (e) params.set('end', e);
    if (month) params.set('month', month);
    if (year) params.set('year', year);
    if (p) params.set('predio', p);
    if (m) params.set('modelo', m);
    if (brand) params.set('marca', brand);
    if (turno) params.set('turno', turno);
    if (search) params.set('search', search);
    if (currentTipo === 'inspecao' && qtdField) params.set('qtd_field', qtdField);
    return params;
  }

  async function handleExport() {
    const params = buildCurrentParams();
    if (!params) {
      alert('Selecione Retrabalho ou Inspeção antes de exportar.');
      return;
    }

    if (btnExport) btnExport.disabled = true;
    try {
      const res = await fetch(`/sqe/dashboards/controle-atividades/export?${params.toString()}`, { method: 'GET' });
      if (!res.ok) {
        let message = 'Falha ao exportar XLSX.';
        try {
          const payload = await res.json();
          message = payload.error || message;
        } catch {}
        throw new Error(message);
      }
      const blob = await res.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `controle_atividades_${currentTipo}.xlsx`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      console.error(err);
      alert(err.message || 'Erro ao exportar XLSX.');
    } finally {
      if (btnExport) btnExport.disabled = false;
    }
  }

  function renderSummary(data) {
    const totalIds = Number(data.total || 0);
    const totalPieces = Number(data.total_pecas || 0);
    const totalSeconds = Number(data.total_segundos ?? ((Number(data.total_horas) || 0) * 3600));
    const totalHours = totalSeconds / 3600;
    cardTotal.textContent = formatNumber(totalIds);
    if (cardPecas) cardPecas.textContent = formatNumber(totalPieces);
    if (cardHoras) {
      cardHoras.textContent = `${formatDecimal(totalHours)} h`;
      cardHoras.title = formatDuration(totalSeconds);
    }
    if (cardDia) cardDia.textContent = formatNumber(data.total_dia);
    if (cardDiaLabel) cardDiaLabel.textContent = 'Hoje';
    if (cardPecasDia) cardPecasDia.textContent = formatNumber(data.total_pecas_dia);
    if (cardPecasDiaLabel) cardPecasDiaLabel.textContent = 'Hoje';
    cardAvg.textContent = formatDecimal(data.avg_daily);
    if (cardPiecesId) cardPiecesId.textContent = formatDecimal(totalIds ? totalPieces / totalIds : 0);
    if (cardProductivity) cardProductivity.textContent = formatDecimal(totalHours ? totalPieces / totalHours : 0);
  }

  function renderRecentRows(data) {
    if (!tableBody) return;
    const rows = data.recent_rows || [];
    if (tableCount) tableCount.textContent = `${formatNumber(rows.length)} de ${formatNumber(data.total)} registros`;
    tableBody.innerHTML = rows.length ? rows.map((row) => `
      <tr>
        <td class="whitespace-nowrap">${escapeHtml(row.data || '-')}</td>
        <td class="font-semibold whitespace-nowrap">${escapeHtml(row.id || '-')}</td>
        <td><span class="block max-w-64 truncate font-semibold" title="${escapeHtml(row.part_name || '')}">${escapeHtml(row.part_name || '-')}</span><span class="text-xs text-base-content/55">${escapeHtml(row.part_number || '-')}</span></td>
        <td>${escapeHtml(row.modelo || '-')}</td>
        <td>${escapeHtml(row.predio || '-')}</td>
        <td class="whitespace-nowrap">${escapeHtml(row.turno || '-')}</td>
        <td class="text-right font-semibold">${formatNumber(row.qtd)}</td>
        <td class="whitespace-nowrap">${escapeHtml(row.tempo || '-')}</td>
      </tr>
    `).join('') : '<tr><td colspan="8" class="py-8 text-center text-base-content/55">Nenhum registro no recorte selecionado.</td></tr>';
  }

  function updateFilterSummary() {
    const values = [
      startInput?.value,
      endInput?.value,
      monthSelect?.value,
      yearSelect?.value,
      predioSelect?.value,
      modeloSelect?.value,
      marcaSelect?.value,
      turnoSelect?.value,
      searchInput?.value?.trim(),
      currentTipo === 'inspecao' ? qtdFieldSelect?.value : '',
    ].filter(Boolean);
    if (filterCount) {
      filterCount.textContent = String(values.length);
      filterCount.classList.toggle('hidden', values.length === 0);
    }
    if (periodLabel) {
      const start = startInput?.value ? startInput.value.split('-').reverse().join('/') : '';
      const end = endInput?.value ? endInput.value.split('-').reverse().join('/') : '';
      const dateScope = start || end ? `${start || 'Início'} - ${end || 'Hoje'}` : '';
      periodLabel.textContent = dateScope || (values.length ? `${values.length} ${values.length === 1 ? 'filtro' : 'filtros'}` : 'Todo o período');
    }
  }

  function populatePredios(list, current) {
    if (!predioSelect) return;
    const options = ['<option value="">Prédio (todos)</option>'];
    (list || []).forEach((p) => {
      const val = String(p || '').trim();
      if (!val) return;
      options.push(`<option value="${val}">${val}</option>`);
    });
    predioSelect.innerHTML = options.join('');
    if (current) predioSelect.value = current;
  }

  function populateModeloMarca(data, currentModelo, currentMarca){
    const modelos = new Set();
    const marcas = new Set();
    const normalizeBrand = (value) => {
      const raw = String(value || '').trim();
      if (!raw) return '';
      const upper = raw.toUpperCase();
      if (upper === 'CHERY') return 'Chery';
      if (upper === 'CHANGAN') return 'Changan';
      if (upper === 'NACIONAL') return 'Nacional';
      return raw;
    };
    const collect = (arr=[]) => arr.forEach((item)=>{
      if (item?.modelo) modelos.add(String(item.modelo).trim());
      const normalizedBrand = normalizeBrand(item?.marca);
      if (normalizedBrand) marcas.add(normalizedBrand);
    });
    (data.brands || []).forEach((item) => {
      const normalizedBrand = normalizeBrand(item);
      if (normalizedBrand) marcas.add(normalizedBrand);
    });
    collect(data.part_counts || []);
    collect(data.per_day_details || []);
    collect(data.per_week_details || []);
    if (currentModelo) modelos.add(String(currentModelo).trim());
    if (currentMarca) marcas.add(normalizeBrand(currentMarca));
    brandOrder.forEach((brand) => marcas.add(brand));

    if (modeloSelect){
      const opts = ['<option value="">Modelo (todos)</option>'];
      Array.from(modelos).filter(Boolean).sort().forEach(m => opts.push(`<option value="${m}">${m}</option>`));
      modeloSelect.innerHTML = opts.join('');
      if (currentModelo) modeloSelect.value = currentModelo;
    }
    if (marcaSelect){
      const sortedBrands = [
        ...brandOrder.filter((brand) => marcas.has(brand)),
        ...Array.from(marcas).filter(Boolean).filter((brand) => !brandOrder.includes(brand)).sort((a, b) => a.localeCompare(b, 'pt-BR')),
      ];
      const opts = ['<option value="">Todos</option>'];
      sortedBrands.forEach(m => opts.push(`<option value="${m}">${m}</option>`));
      marcaSelect.innerHTML = opts.join('');
      if (currentMarca) marcaSelect.value = currentMarca;
    }
  }

  function renderCharts(data) {
    lastData = data;
    const palette = getChartPalette();
    const vectorMode = palette.vector === true;
    const chartUnitLabel = data.chart_unit_label || 'Registros';
    const recentDays = (data.per_day || []).slice(0, 30).reverse();
    const perDayRaw = recentDays.map((d) => d.dia);
    const labelsDia = recentDays.map((d) => d.dia_br || d.dia);
    const valuesDia = recentDays.map((d) => d.qtd);
    const trendDia = buildTrend(valuesDia);
    const perDayDetails = new Map();
    (data.per_day_details || []).forEach((item) => {
      if (!item?.dia) return;
      const list = perDayDetails.get(item.dia) || [];
      list.push(item);
      perDayDetails.set(item.dia, list);
    });
    const ctxDia = document.getElementById('chart-dia');
    if (chartDia) chartDia.destroy();
    if (ctxDia) {
      chartDia = new Chart(ctxDia, {
        type: 'bar',
        data: {
          labels: labelsDia,
          datasets: [
            {
              label: `${chartUnitLabel} por dia`,
              data: valuesDia,
              backgroundColor: vectorMode ? 'rgba(0,0,0,0)' : palette.barPrimary,
              borderColor: palette.barPrimary,
              borderWidth: vectorMode ? 1 : 0,
              borderRadius: 4,
              maxBarThickness: 24,
            },
            { label: 'Tendência', data: trendDia, type: 'line', borderColor: palette.trend, backgroundColor: 'transparent', tension: 0.3, pointRadius: 0, pointStyle: 'line', borderWidth: 2, borderDash: [6,3], order: 99 },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          scales: {
            x: { ticks: { color: palette.textMuted, maxTicksLimit: 9, maxRotation: 0, autoSkip: true }, grid: { display: false } },
            y: { beginAtZero: true, ticks: { color: palette.textMuted, precision: 0 }, grid: { color: palette.grid, lineWidth: vectorMode ? 0.6 : 1 } },
          },
          plugins: {
            legend: { labels: { color: palette.text, usePointStyle: true, boxWidth: 18 } },
            tooltip: {
              backgroundColor: palette.tooltipBg,
              titleColor: palette.text,
              bodyColor: palette.text,
              borderColor: palette.gridStrong,
              borderWidth: 1,
              callbacks: {
                label: (ctx) => {
                  const diaKey = perDayRaw[ctx.dataIndex];
                  const details = perDayDetails.get(diaKey) || [];
                  const lines = details.map((d) => {
                    const id = d.id || '-';
                    const name = d.part_name || '-';
                    const qty = d.qtd ?? 0;
                    const turno = d.turno ? ` · ${d.turno}` : '';
                    return `ID ${id} · ${name}${turno} · ${qty}`;
                  });
                  return [ctx.formattedValue, ...lines];
                },
              },
            },
          },
        },
      });
    }

    const perWeekRaw = (data.per_week || []).map((d) => d.semana).reverse();
    const labelsSemana = (data.per_week || []).map((d) => d.semana_br || d.semana).reverse();
    const valuesSemana = (data.per_week || []).map((d) => d.qtd).reverse();
    const trendSemana = buildTrend(valuesSemana);
    const perWeekDetails = new Map();
    (data.per_week_details || []).forEach((item) => {
      if (!item?.semana) return;
      const list = perWeekDetails.get(item.semana) || [];
      list.push(item);
      perWeekDetails.set(item.semana, list);
    });
    const ctxSemana = document.getElementById('chart-semana');
    if (chartSemana) chartSemana.destroy();
    if (ctxSemana) {
      chartSemana = new Chart(ctxSemana, {
        type: 'bar',
        data: {
          labels: labelsSemana,
          datasets: [
            {
              label: `${chartUnitLabel} por semana`,
              data: valuesSemana,
              backgroundColor: vectorMode ? 'rgba(0,0,0,0)' : palette.barSecondary,
              borderColor: palette.barSecondary,
              borderWidth: vectorMode ? 1 : 0,
              borderRadius: 4,
              maxBarThickness: 32,
            },
            { label: 'Tendência', data: trendSemana, type: 'line', borderColor: palette.trend, backgroundColor: 'transparent', tension: 0.3, pointRadius: 0, pointStyle: 'line', borderWidth: 2, borderDash: [6,3], order: 99 },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          scales: {
            x: { ticks: { color: palette.textMuted, maxTicksLimit: 8, maxRotation: 0, autoSkip: true }, grid: { display: false } },
            y: { beginAtZero: true, ticks: { color: palette.textMuted, precision: 0 }, grid: { color: palette.grid, lineWidth: vectorMode ? 0.6 : 1 } },
          },
          plugins: {
            legend: { labels: { color: palette.text, usePointStyle: true, boxWidth: 18 } },
            tooltip: {
              backgroundColor: palette.tooltipBg,
              titleColor: palette.text,
              bodyColor: palette.text,
              borderColor: palette.gridStrong,
              borderWidth: 1,
              callbacks: {
                label: (ctx) => {
                  const weekKey = perWeekRaw[ctx.dataIndex];
                  const details = perWeekDetails.get(weekKey) || [];
                  const lines = details.map((d) => {
                    const id = d.id || '-';
                    const name = d.part_name || '-';
                    const qty = d.qtd ?? 0;
                    const turno = d.turno ? ` · ${d.turno}` : '';
                    return `ID ${id} · ${name}${turno} · ${qty}`;
                  });
                  return [ctx.formattedValue, ...lines];
                },
              },
            },
          },
        },
      });
    }

    const ctxPart = document.getElementById('chart-part');
    if (chartPart) chartPart.destroy();
    if (ctxPart) {
      const partData = (data.part_counts || []).slice(0, 10);
      const labelsPart = partData.map((p) => {
        const label = String(p.part_number || p.part_name || 'Sem peça');
        return label.length > 20 ? `${label.slice(0, 19)}…` : label;
      });
      const valuesPart = partData.map((p) => Number(p.qtd || 0));
      chartPart = new Chart(ctxPart, {
        type: 'bar',
        data: {
          labels: labelsPart,
          datasets: [
            {
              label: chartUnitLabel,
              data: valuesPart,
              backgroundColor: valuesPart.map((_, i) => vectorMode ? 'transparent' : (i < 3 ? palette.barPrimary : palette.barSecondary)),
              borderColor: valuesPart.map((_, i) => i < 3 ? palette.barPrimary : palette.barSecondary),
              borderWidth: vectorMode ? 1 : 0,
              borderRadius: 4,
              maxBarThickness: 26,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          indexAxis: 'y',
          scales: {
            x: { beginAtZero: true, ticks: { color: palette.textMuted, precision: 0 }, grid: { color: palette.grid } },
            y: { ticks: { color: palette.textMuted, autoSkip: false }, grid: { display: false } },
          },
          plugins: {
            legend: { display: false },
            tooltip: {
              backgroundColor: palette.tooltipBg,
              titleColor: palette.text,
              bodyColor: palette.text,
              borderColor: palette.gridStrong,
              borderWidth: 1,
              callbacks: {
                title: (items) => {
                  const detail = partData[items?.[0]?.dataIndex] || {};
                  return [detail.part_name || 'Sem peça', detail.part_number || '', detail.modelo || ''].filter(Boolean).join(' | ');
                },
                label: (ctx) => {
                  const val = Number(ctx.parsed.x || 0);
                  const total = valuesPart.reduce((a, b) => a + b, 0) || 1;
                  const pct = ((val / total) * 100).toFixed(1);
                  if (currentTipo === 'inspecao') {
                    const detail = partData[ctx.dataIndex] || {};
                    const qtdTotal = Number(detail.qtd_total ?? detail.qtd ?? 0);
                    const qtdOk = Number(detail.qtd_ok ?? 0);
                    const qtdNg = Number(detail.qtd_ng ?? 0);
                    const failureRate = qtdTotal > 0 ? ((qtdNg / qtdTotal) * 100) : 0;

                    return [
                      `${chartUnitLabel}: ${val} (${pct}%)`,
                      `Total: ${qtdTotal}`,
                      `OK: ${qtdOk}`,
                      `NG: ${qtdNg}`,
                      `Taxa de falha: ${failureRate.toFixed(2)}%`,
                    ];
                  }
                  return `${val} (${pct}%)`;
                },
              },
            },
          },
        },
      });
    }

    const ctxTurno = document.getElementById('chart-turno');
    if (chartTurno) chartTurno.destroy();
    if (ctxTurno) {
      const turnoData = data.turno_counts || [];
      const labelsTurno = turnoData.map((item) => item.turno || 'Sem turno');
      const valuesTurno = turnoData.map((item) => Number(item.qtd || 0));
      chartTurno = new Chart(ctxTurno, {
        type: 'doughnut',
        plugins: [doughnutTotalPlugin],
        data: {
          labels: labelsTurno,
          datasets: [
            {
              label: 'Peças por turno',
              data: valuesTurno,
              backgroundColor: labelsTurno.map((label) => turnoColor(label, palette)),
              borderColor: palette.border,
              borderWidth: vectorMode ? 0.8 : 1,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          cutout: '64%',
          plugins: {
            doughnutTotal: {
              display: true,
              color: palette.text,
            },
            tooltip: {
              backgroundColor: palette.tooltipBg,
              titleColor: palette.text,
              bodyColor: palette.text,
              borderColor: palette.gridStrong,
              borderWidth: 1,
              callbacks: {
                label: (ctx) => {
                  const val = Number(ctx.parsed || 0);
                  const total = valuesTurno.reduce((a, b) => a + b, 0) || 1;
                  const pct = ((val / total) * 100).toFixed(1);
                  return `${val} peças (${pct}%)`;
                },
              },
            },
            legend: {
              position: 'bottom',
              labels: { color: palette.text, boxWidth: 10, padding: 18, usePointStyle: true },
            },
          },
        },
      });
    }

    renderHoursByPartChart(data, palette, vectorMode);
    renderParetoChart(data, palette, vectorMode);
  }

  function populateYears(list, current) {
    if (!yearSelect) return;
    const options = ['<option value="">Todos</option>'];
    (list || []).forEach((year) => {
      const val = String(year || '').trim();
      if (!val) return;
      options.push(`<option value="${escapeHtml(val)}">${escapeHtml(val)}</option>`);
    });
    yearSelect.innerHTML = options.join('');
    if (current) yearSelect.value = current;
  }

  function renderHoursByPartChart(data, palette, vectorMode) {
    const ctxHoras = document.getElementById('chart-horas-peca');
    if (chartHorasPeca) {
      chartHorasPeca.destroy();
      chartHorasPeca = null;
    }
    if (!ctxHoras) return;

    const hoursData = (data.horas_por_peca || []).slice(0, 10);
    const labels = hoursData.map((item) => formatPartLabel(item));
    const values = hoursData.map((item) => Number(item.segundos || 0));
    if (!values.some((value) => value > 0)) return;

    chartHorasPeca = new Chart(ctxHoras, {
      type: 'bar',
      data: {
        labels,
        datasets: [
          {
            label: 'Horas por peça',
            data: values,
            backgroundColor: vectorMode ? 'rgba(0,0,0,0)' : palette.barSecondary,
            borderColor: palette.barSecondary,
            borderWidth: vectorMode ? 1 : 0,
            borderRadius: 6,
            maxBarThickness: 28,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        indexAxis: 'y',
        scales: {
          x: {
            beginAtZero: true,
            ticks: {
              color: palette.textMuted,
              maxTicksLimit: 5,
              callback: (value) => `${formatNumber(Number(value) / 3600)} h`,
            },
            grid: { color: palette.grid, lineWidth: vectorMode ? 0.6 : 1 },
            title: {
              display: true,
              text: 'Horas',
              color: palette.textMuted,
            },
          },
          y: {
            ticks: { color: palette.textMuted },
            grid: { color: palette.grid, lineWidth: vectorMode ? 0.6 : 1 },
          },
        },
        plugins: {
          legend: { labels: { color: palette.text, usePointStyle: true, boxWidth: 18 } },
          tooltip: {
            backgroundColor: palette.tooltipBg,
            titleColor: palette.text,
            bodyColor: palette.text,
            borderColor: palette.gridStrong,
            borderWidth: 1,
            callbacks: {
              title: (items) => {
                const index = items?.[0]?.dataIndex ?? -1;
                const detail = hoursData[index] || {};
                return detail.part_name || detail.part_number || 'Sem peça';
              },
              label: (ctx) => {
                const detail = hoursData[ctx.dataIndex] || {};
                return [
                  `Horas: ${formatDuration(ctx.parsed.x || 0)}`,
                  `PN: ${detail.part_number || '-'}`,
                  `Modelo: ${detail.modelo || '-'}`,
                ];
              },
            },
          },
        },
      },
    });
  }

  function renderParetoChart(data, palette, vectorMode) {
    const ctxPareto = document.getElementById('chart-pareto');
    const paretoData = (data.inspection_pareto || []).slice();
    const shouldShowSection = currentTipo === 'inspecao';

    if (chartPareto) {
      chartPareto.destroy();
      chartPareto = null;
    }

    paretoSection?.classList.toggle('hidden', !shouldShowSection);
    if (!shouldShowSection) return;

    const hasData = paretoData.length > 0;
    paretoEmpty?.classList.toggle('hidden', hasData);
    paretoChartWrap?.classList.toggle('hidden', !hasData);
    if (!hasData || !ctxPareto) return;

    const labelsPareto = paretoData.map((item) => formatParetoLabel(item));
    const valuesPareto = paretoData.map((item) => Number(item.failure_rate_pct || 0));
    const cumulativePareto = buildCumulativePercent(valuesPareto);

    chartPareto = new Chart(ctxPareto, {
      type: 'bar',
      data: {
        labels: labelsPareto,
        datasets: [
          {
            label: 'Taxa de falha (%)',
            data: valuesPareto,
            backgroundColor: vectorMode ? 'rgba(0,0,0,0)' : palette.barPrimary,
            borderColor: palette.barPrimary,
            borderWidth: vectorMode ? 1 : 0,
            yAxisID: 'y',
          },
          {
            label: 'Acumulado (%)',
            data: cumulativePareto,
            type: 'line',
            yAxisID: 'y1',
            borderColor: palette.trend,
            backgroundColor: 'transparent',
            tension: 0.25,
            pointRadius: 3,
            pointHoverRadius: 4,
            borderWidth: 2,
            order: 99,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: 'index', intersect: false },
        scales: {
          x: {
            ticks: {
              color: palette.textMuted,
              maxRotation: 40,
              minRotation: 0,
            },
            grid: { color: palette.grid, lineWidth: vectorMode ? 0.6 : 1 },
          },
          y: {
            beginAtZero: true,
            ticks: {
              color: palette.textMuted,
              callback: (value) => `${value}%`,
            },
            grid: { color: palette.grid, lineWidth: vectorMode ? 0.6 : 1 },
            title: {
              display: true,
              text: 'Taxa de falha (%)',
              color: palette.textMuted,
            },
          },
          y1: {
            beginAtZero: true,
            position: 'right',
            min: 0,
            max: 100,
            ticks: {
              color: palette.textMuted,
              callback: (value) => `${value}%`,
            },
            grid: { drawOnChartArea: false, color: palette.grid, lineWidth: vectorMode ? 0.6 : 1 },
            title: {
              display: true,
              text: 'Acumulado (%)',
              color: palette.textMuted,
            },
          },
        },
        plugins: {
          tooltip: {
            backgroundColor: palette.tooltipBg,
            titleColor: palette.text,
            bodyColor: palette.text,
            borderColor: palette.gridStrong,
            borderWidth: 1,
            callbacks: {
              title: (items) => {
                const index = items?.[0]?.dataIndex ?? -1;
                const detail = paretoData[index] || {};
                const baseLabel = detail.part_name || detail.part_number || 'Sem peça';
                return detail.modelo ? `${baseLabel} | ${detail.modelo}` : baseLabel;
              },
              label: (ctx) => {
                const detail = paretoData[ctx.dataIndex] || {};
                if (ctx.dataset.yAxisID === 'y1') {
                  return `Acumulado: ${Number(ctx.parsed.y || 0).toFixed(1)}%`;
                }
                const value = Number(ctx.parsed.y || 0);
                return [
                  `Taxa de falha: ${value.toFixed(2)}%`,
                  `PN: ${detail.part_number || '-'}`,
                  `Total: ${Number(detail.qtd_total || 0)}`,
                  `OK: ${Number(detail.qtd_ok || 0)}`,
                  `NG: ${Number(detail.qtd_ng || 0)}`,
                ];
              },
            },
          },
          legend: {
            labels: { color: palette.text, boxWidth: 12, usePointStyle: true },
          },
        },
      },
    });
  }

  function toggleLoading(flag) {
    loading?.classList.toggle('hidden', !flag);
  }

  function toggleError(msg) {
    if (!errorBox) return;
    if (!msg) {
      errorBox.classList.add('hidden');
      errorText.textContent = '';
      return;
    }
    errorText.textContent = msg;
    errorBox.classList.remove('hidden');
  }

  function getChartPalette(){
    const theme = (document.documentElement.getAttribute('data-theme') || 'light').toLowerCase();

    if (theme === 'fallout') {
      return {
        text: '#88ff9d',
        textMuted: '#70dd87',
        border: 'rgba(56, 205, 98, 0.5)',
        grid: 'rgba(90, 245, 130, 0.18)',
        gridStrong: 'rgba(90, 245, 130, 0.35)',
        tooltipBg: 'rgba(6, 18, 10, 0.98)',
        barPrimary: '#78ff92',
        barSecondary: '#4ee070',
        trend: '#a4ffb7',
        pieA: '#7aff95',
        pieB: '#66ee83',
        pieC: '#54d875',
        pieD: '#42bf63',
        pieE: '#35a352',
        vector: true,
      };
    }

    if (theme === 'light') {
      return {
        text: '#1e303b',
        textMuted: '#637684',
        border: 'rgba(139, 160, 170, 0.46)',
        grid: 'rgba(139, 160, 170, 0.18)',
        gridStrong: 'rgba(105, 128, 140, 0.34)',
        tooltipBg: 'rgba(255, 255, 255, 0.96)',
        barPrimary: '#346185',
        barSecondary: '#25856b',
        trend: '#bd792e',
        pieA: '#346185',
        pieB: '#25856b',
        pieC: '#bd792e',
        pieD: '#7377a6',
        pieE: '#087f88',
      };
    }

    if (theme === 'dark') {
      return {
        text: '#e5e7eb',
        textMuted: '#94a3b8',
        border: 'rgba(71, 85, 105, 0.7)',
        grid: 'rgba(148, 163, 184, 0.20)',
        gridStrong: 'rgba(148, 163, 184, 0.35)',
        tooltipBg: 'rgba(15, 23, 42, 0.96)',
        barPrimary: '#60a5fa',
        barSecondary: '#34d399',
        trend: '#f87171',
        pieA: '#60a5fa',
        pieB: '#34d399',
        pieC: '#fbbf24',
        pieD: '#a78bfa',
        pieE: '#22d3ee',
      };
    }

    if (theme === 'retro') {
      return {
        text: '#3f2a1d',
        textMuted: '#6b4f3d',
        border: 'rgba(148, 113, 88, 0.55)',
        grid: 'rgba(148, 113, 88, 0.22)',
        gridStrong: 'rgba(127, 85, 57, 0.35)',
        tooltipBg: 'rgba(255, 244, 221, 0.97)',
        barPrimary: '#7c4d2d',
        barSecondary: '#a36a3d',
        trend: '#b42318',
        pieA: '#7c4d2d',
        pieB: '#a36a3d',
        pieC: '#d97706',
        pieD: '#0f766e',
        pieE: '#4d7c0f',
      };
    }

    if (theme === 'synthwave') {
      return {
        text: '#f5e9ff',
        textMuted: '#d8b4fe',
        border: 'rgba(168, 85, 247, 0.55)',
        grid: 'rgba(196, 181, 253, 0.22)',
        gridStrong: 'rgba(217, 70, 239, 0.35)',
        tooltipBg: 'rgba(46, 16, 101, 0.95)',
        barPrimary: '#c084fc',
        barSecondary: '#22d3ee',
        trend: '#fb7185',
        pieA: '#c084fc',
        pieB: '#22d3ee',
        pieC: '#f472b6',
        pieD: '#facc15',
        pieE: '#34d399',
      };
    }

    if (theme === 'cyberpunk') {
      return {
        text: '#f2f0d7',
        textMuted: '#aeb3bd',
        border: 'rgba(0, 240, 255, 0.45)',
        grid: 'rgba(0, 240, 255, 0.12)',
        gridStrong: 'rgba(252, 238, 10, 0.28)',
        tooltipBg: 'rgba(13, 15, 22, 0.97)',
        barPrimary: '#fcee0a',
        barSecondary: '#00f0ff',
        trend: '#ff2a6d',
        pieA: '#fcee0a',
        pieB: '#00f0ff',
        pieC: '#ff2a6d',
        pieD: '#a855f7',
        pieE: '#20d878',
      };
    }

    if (theme === 'steinsgate') {
      return {
        text: '#e7e1d7',
        textMuted: '#a59e94',
        border: 'rgba(213, 138, 54, 0.42)',
        grid: 'rgba(213, 138, 54, 0.12)',
        gridStrong: 'rgba(121, 182, 138, 0.26)',
        tooltipBg: 'rgba(16, 19, 21, 0.97)',
        barPrimary: '#d58a36',
        barSecondary: '#79b68a',
        trend: '#b02a3d',
        pieA: '#d58a36',
        pieB: '#79b68a',
        pieC: '#b02a3d',
        pieD: '#67a9b5',
        pieE: '#eba94a',
      };
    }

    return {
      text: '#e5e7eb',
      textMuted: '#9ca3af',
      border: 'rgba(100, 116, 139, 0.5)',
      grid: 'rgba(148, 163, 184, 0.18)',
      gridStrong: 'rgba(148, 163, 184, 0.32)',
      tooltipBg: 'rgba(15, 23, 42, 0.96)',
      barPrimary: '#60a5fa',
      barSecondary: '#34d399',
      trend: '#f87171',
      pieA: '#60a5fa',
      pieB: '#34d399',
      pieC: '#fbbf24',
      pieD: '#a78bfa',
      pieE: '#4ade80',
    };
  }

  function turnoColor(value, palette) {
    const label = String(value || '').toLowerCase();
    if (label.includes('1o')) return palette.pieB;
    if (label.includes('2o')) return palette.pieA;
    if (label.includes('3o')) return palette.pieC;
    return palette.textMuted;
  }

  function formatParetoLabel(item) {
    const name = String(item?.part_name || '').trim();
    const partNumber = String(item?.part_number || '').trim();
    const label = name || partNumber || 'Sem pe\u00e7a';
    return label.length > 32 ? `${label.slice(0, 29)}...` : label;
  }

  function formatPartLabel(item) {
    const pn = String(item?.part_number || '').trim();
    const name = String(item?.part_name || '').trim();
    return pn || name || 'Sem peça';
  }

  function buildCumulativePercent(values) {
    const totals = (values || []).map((value) => Number(value) || 0);
    const grandTotal = totals.reduce((acc, value) => acc + value, 0);
    if (!grandTotal) return totals.map(() => 0);
    let running = 0;
    return totals.map((value) => {
      running += value;
      return Number(((running / grandTotal) * 100).toFixed(2));
    });
  }

  function buildTrend(values){
    if (!Array.isArray(values) || values.length === 0) return [];
    const n = values.length;
    const xs = values.map((_, i) => i + 1);
    const sumX = xs.reduce((a,b)=>a+b,0);
    const sumY = values.reduce((a,b)=>a+(Number(b)||0),0);
    const sumXY = values.reduce((a,b,i)=>a + ((i+1)*(Number(b)||0)),0);
    const sumXX = xs.reduce((a,b)=>a + b*b,0);
    const denom = (n * sumXX) - (sumX * sumX);
    const slope = denom === 0 ? 0 : ((n * sumXY) - (sumX * sumY)) / denom;
    const intercept = (sumY - slope * sumX) / n;
    return xs.map(x => Number((slope * x + intercept).toFixed(2)));
  }

  function formatDuration(value) {
    const totalSeconds = Math.max(0, Math.round(Number(value || 0)));
    if (!Number.isFinite(totalSeconds)) return '---';
    const hours = Math.floor(totalSeconds / 3600);
    const minutes = Math.floor((totalSeconds % 3600) / 60);
    const seconds = totalSeconds % 60;
    return `${String(hours).padStart(3, '0')}:${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`;
  }

  function formatNumber(value) {
    const numeric = Number(value || 0);
    return Number.isFinite(numeric) ? Math.round(numeric).toLocaleString('pt-BR') : '0';
  }

  function formatDecimal(value) {
    const numeric = Number(value || 0);
    return Number.isFinite(numeric)
      ? numeric.toLocaleString('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 1 })
      : '0,0';
  }

  function escapeHtml(value) {
    return String(value ?? '').replace(/[&<>"']/g, (char) => ({
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      '"': '&quot;',
      "'": '&#39;',
    }[char]));
  }
})();
