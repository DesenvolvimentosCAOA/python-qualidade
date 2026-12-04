(() => {
    const root = document.getElementById('sqe-estoque-dashboard-root');
    if (!root) return;

    const dataUrl = String(root.dataset.dataUrl || '').trim();
    const exportUrl = String(root.dataset.exportUrl || '').trim();
    if (!dataUrl) return;

    const elements = {
        statusLine: document.getElementById('estoque-dashboard-status'),
        heroGenerated: document.getElementById('estoque-hero-generated'),
        activeFilterCount: document.getElementById('estoque-active-filter-count'),
        refreshButton: document.getElementById('estoque-dashboard-refresh'),
        exportButton: document.getElementById('estoque-dashboard-export'),
        clearAllButton: document.getElementById('estoque-dashboard-clear-all'),
        clearFiltersButton: document.getElementById('estoque-filter-clear'),
        filterPanel: document.getElementById('estoque-filter-panel'),
        filterPanelToggle: document.getElementById('estoque-filter-panel-toggle'),
        filterPanelToggleLabel: document.getElementById('estoque-filter-panel-toggle-label'),
        filterPanelToggleIcon: document.getElementById('estoque-filter-panel-toggle-icon'),
        carouselTrack: document.getElementById('estoque-carousel-track'),
        carouselPrev: document.getElementById('estoque-carousel-prev'),
        carouselNext: document.getElementById('estoque-carousel-next'),
        carouselCurrent: document.getElementById('estoque-carousel-current'),
        activeFilters: document.getElementById('estoque-active-filters'),
        tbody: document.getElementById('estoque-dashboard-tbody'),
        tableCount: document.getElementById('estoque-table-count'),
        paginationSummary: document.getElementById('estoque-pagination-summary'),
        pageInfo: document.getElementById('estoque-page-info'),
        pagePrev: document.getElementById('estoque-page-prev'),
        pageNext: document.getElementById('estoque-page-next'),
        filterSearch: document.getElementById('estoque-filter-search'),
        filterOrigin: document.getElementById('estoque-filter-origin'),
        filterValidation: document.getElementById('estoque-filter-validation'),
        filterStatusAp: document.getElementById('estoque-filter-status-ap'),
        filterAgingBucket: document.getElementById('estoque-filter-aging-bucket'),
        filterAgingGroup: document.getElementById('estoque-filter-aging-group'),
        filterStatusRegistro: document.getElementById('estoque-filter-status-registro'),
        filterColetado: document.getElementById('estoque-filter-coletado'),
        tableSearch: document.getElementById('estoque-table-search'),
        sortMode: document.getElementById('estoque-sort-mode'),
        pageSize: document.getElementById('estoque-page-size'),
        originChart: document.getElementById('estoque-origin-chart'),
        statusChart: document.getElementById('estoque-status-chart'),
        validationChart: document.getElementById('estoque-validation-chart'),
        agingChart: document.getElementById('estoque-aging-chart'),
        paretoChart: document.getElementById('estoque-pareto-chart'),
        criticalList: document.getElementById('estoque-critical-list'),
        monthlyControls: document.getElementById('estoque-monthly-controls'),
        monthlySummary: document.getElementById('estoque-monthly-summary'),
        disposalChart: document.getElementById('estoque-disposal-chart'),
        disposalBody: document.getElementById('estoque-disposal-tbody'),
        disposalNote: document.getElementById('estoque-disposal-note'),
        disposalMonth: document.getElementById('estoque-disposal-month'),
        disposalReviewBody: document.getElementById('estoque-disposal-review-tbody'),
        disposalEligible: document.getElementById('estoque-disposal-eligible'),
        disposalDone: document.getElementById('estoque-disposal-done'),
        disposalDoneDetail: document.getElementById('estoque-disposal-done-detail'),
        disposalRemaining: document.getElementById('estoque-disposal-remaining'),
        disposalRate: document.getElementById('estoque-disposal-rate'),
        disposalProgress: document.getElementById('estoque-disposal-progress'),
        controlMonth: document.getElementById('estoque-control-month'),
        agingHeatmap: document.getElementById('estoque-aging-heatmap'),
        filterArea: document.getElementById('estoque-filter-area'),
        areaChart: document.getElementById('estoque-area-chart'),
        topPartsBody: document.getElementById('estoque-top-parts-tbody'),
        distUnique: document.getElementById('estoque-dist-unique'),
        distTop3: document.getElementById('estoque-dist-top3'),
        distAreas: document.getElementById('estoque-dist-areas'),
        distNoAddress: document.getElementById('estoque-dist-no-address'),
        monthlyTrendChart: document.getElementById('estoque-monthly-trend-chart'),
        cohortChart: document.getElementById('estoque-cohort-chart'),
        monthPrev: document.getElementById('estoque-month-prev'),
        monthNext: document.getElementById('estoque-month-next'),
        cards: {
            totalIds: document.getElementById('estoque-card-total-ids'),
            totalIdsDetail: document.getElementById('estoque-card-total-ids-detail'),
            totalParts: document.getElementById('estoque-card-total-parts'),
            totalPartsDetail: document.getElementById('estoque-card-total-parts-detail'),
            avgAging: document.getElementById('estoque-card-avg-aging'),
            avgAgingDetail: document.getElementById('estoque-card-avg-aging-detail'),
            critical: document.getElementById('estoque-card-critical'),
            criticalDetail: document.getElementById('estoque-card-critical-detail'),
            pending: document.getElementById('estoque-card-pending'),
            pendingDetail: document.getElementById('estoque-card-pending-detail'),
            cancelled: document.getElementById('estoque-card-cancelled'),
            cancelledDetail: document.getElementById('estoque-card-cancelled-detail'),
        },
        quickCounts: {
            pending: document.getElementById('estoque-quick-count-pending'),
            critical: document.getElementById('estoque-quick-count-critical'),
            cancelled: document.getElementById('estoque-quick-count-cancelled'),
            not_collected: document.getElementById('estoque-quick-count-not-collected'),
            no_origin: document.getElementById('estoque-quick-count-no-origin'),
        },
    };

    const quickButtons = Array.from(root.querySelectorAll('[data-quick-filter]'));
    const carouselDots = Array.from(root.querySelectorAll('[data-carousel-dot]'));
    const carouselSlides = Array.from(root.querySelectorAll('[data-carousel-slide]'));
    const activeQuickFilters = new Set();
    const charts = {
        origin: null,
        status: null,
        validation: null,
        aging: null,
        pareto: null,
        disposal: null,
        cohort: null,
        area: null,
        monthlyTrend: null,
    };
    // Visão lembrada na URL (filtros, atalhos, aba e ordenação).
    const URL_FILTERS = {
        q: 'filterSearch', origem: 'filterOrigin', validacao: 'filterValidation', status_ap: 'filterStatusAp',
        aging: 'filterAgingBucket', grupo: 'filterAgingGroup', registro: 'filterStatusRegistro', coleta: 'filterColetado',
        busca: 'tableSearch', ordem: 'sortMode', itens: 'pageSize', area: 'filterArea',
    };
    let urlStateRestored = false;

    const ORIGIN_ORDER = ['REPOSICAO', 'LOGISTICA', 'SUB-PARTS', 'CHINA', 'COMPONENTE', 'MOVIMENTACAO', 'NACIONAL', 'SEM ORIGEM'];
    const VALIDATION_ORDER = ['Descarte', 'Nao Coletado', 'OK', 'Pendentes SQE', 'Pendentes LOG', 'Pendentes Nacional'];
    const STATUS_AP_ORDER = ['PARA ENVIAR', 'ENVIADO', 'Agreed', 'Return', 'Reject', 'CANCELADO', 'N/A'];
    const AGING_ORDER = ['0 a 30 Dias', '31 a 60 Dias', '61 a 90 Dias', 'Acima de 91 Dias', 'Sem Aging'];
    const QUICK_FILTER_LABELS = {
        pending: 'Pendentes',
        critical: 'Aging acima de 60d',
        cancelled: 'Cancelados',
        not_collected: 'Nao coletados',
        no_origin: 'Sem origem',
    };
    const CAROUSEL_LABELS = [
        'Visao geral',
        'Distribuicao',
        'Controle mensal',
        'Registros',
        'Descarte',
    ];
    const MONTHLY_CONTROL_DEFINITIONS = [
        { key: 'nacional_changan', title: 'Estoque de Pe\u00e7as Nacionais', brand: 'Changan', models: ['UNI-T', 'C928', 'C655'], icon: 'flag', accent: '#2563eb' },
        { key: 'nacional_chery', title: 'Estoque de Pe\u00e7as Nacionais', brand: 'Chery', models: ['T1E', 'T19', 'T18'], icon: 'flag', accent: '#0891b2' },
        { key: 'reposicao_changan', title: 'Estoque de Pe\u00e7as de Reposi\u00e7\u00e3o', brand: 'Changan', models: ['UNI-T', 'C928', 'C655'], icon: 'inventory_2', accent: '#4f46e5' },
        { key: 'reposicao_chery', title: 'Estoque de Pe\u00e7as de Reposi\u00e7\u00e3o', brand: 'Chery', models: ['T1E', 'T19', 'T18'], icon: 'inventory_2', accent: '#0f766e' },
        { key: 'subcomponentes_changan', title: 'Estoque de Subcomponentes', brand: 'Changan', models: ['UNI-T', 'C928', 'C655'], icon: 'account_tree', accent: '#7c3aed' },
        { key: 'subcomponentes_chery', title: 'Estoque de Subcomponentes', brand: 'Chery', models: ['T1E', 'T19', 'T18'], icon: 'account_tree', accent: '#c026d3' },
        { key: 'quarentena_changan', title: 'Controle de Quarentena (Movimenta\u00e7\u00e3o)', brand: 'Changan', models: ['UNI-T', 'C928', 'C655'], icon: 'sync_alt', accent: '#d97706' },
        { key: 'quarentena_chery', title: 'Controle de Quarentena (Movimenta\u00e7\u00e3o)', brand: 'Chery', models: ['T1E', 'T19', 'T18'], icon: 'sync_alt', accent: '#ea580c' },
    ];

    let rawItems = [];
    let disposalMonths = [];
    let filteredItems = [];
    let currentPage = 1;
    let currentCarouselIndex = 0;
    let isFilterPanelCollapsed = false;
    let generatedAtText = '';
    let requestId = 0;
    let selectedControlMonth = currentMonthKey();

    if (elements.controlMonth) {
        elements.controlMonth.value = selectedControlMonth;
    }

    elements.refreshButton?.addEventListener('click', () => {
        loadData();
    });

    elements.exportButton?.addEventListener('click', async () => {
        await exportCurrentView();
    });

    elements.clearAllButton?.addEventListener('click', () => {
        resetFilters();
        currentPage = 1;
        applyState();
    });

    root.querySelector('#estoque-view-critical')?.addEventListener('click', () => {
        activeQuickFilters.clear();
        activeQuickFilters.add('critical');
        if (elements.tableSearch) elements.tableSearch.value = '';
        currentPage = 1;
        applyState();
        setCarouselIndex(3);
        carouselDots[3]?.focus();
    });

    elements.clearFiltersButton?.addEventListener('click', () => {
        resetFilters();
        applyState();
    });

    elements.filterPanelToggle?.addEventListener('click', () => {
        setFilterPanelCollapsed(!isFilterPanelCollapsed);
    });

    const debouncedApplyState = debounce(() => {
        currentPage = 1;
        applyState();
    }, 180);

    [elements.filterSearch, elements.tableSearch].forEach((input) => {
        input?.addEventListener('input', debouncedApplyState);
    });

    [
        elements.filterOrigin,
        elements.filterValidation,
        elements.filterStatusAp,
        elements.filterAgingBucket,
        elements.filterAgingGroup,
        elements.filterStatusRegistro,
        elements.filterColetado,
        elements.filterArea,
        elements.sortMode,
        elements.pageSize,
    ].forEach((control) => {
        control?.addEventListener('change', () => {
            currentPage = 1;
            applyState();
        });
    });

    elements.pagePrev?.addEventListener('click', () => {
        currentPage = Math.max(1, currentPage - 1);
        applyState();
    });

    elements.pageNext?.addEventListener('click', () => {
        currentPage += 1;
        applyState();
    });

    elements.carouselPrev?.addEventListener('click', () => {
        setCarouselIndex(currentCarouselIndex - 1);
    });

    elements.carouselNext?.addEventListener('click', () => {
        setCarouselIndex(currentCarouselIndex + 1);
    });


    elements.controlMonth?.addEventListener('change', () => {
        selectedControlMonth = String(elements.controlMonth?.value || '').trim() || currentMonthKey();
        renderMonthlyControls(rawItems);
    });
    elements.disposalMonth?.addEventListener('change', renderDisposalChart);
    [elements.disposalBody, elements.disposalReviewBody].forEach((body) => {
        const select = (event) => {
            const row = event.target instanceof Element ? event.target.closest('tr[data-month]') : null;
            if (!row || !elements.disposalMonth) return;
            elements.disposalMonth.value = row.dataset.month;
            renderDisposalChart();
        };
        body?.addEventListener('click', select);
        body?.addEventListener('keydown', (event) => {
            if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); select(event); }
        });
    });

    elements.monthPrev?.addEventListener('click', () => {
        stepControlMonth(-1);
    });

    elements.monthNext?.addEventListener('click', () => {
        stepControlMonth(1);
    });


    carouselDots.forEach((button) => {
        button.addEventListener('click', () => {
            const index = Number(button.dataset.carouselDot || 0);
            setCarouselIndex(index);
        });
    });

    window.addEventListener('resize', debounce(() => {
        resizeAllCharts();
    }, 120));
    document.addEventListener('qapp:themechange', () => {
        if (root.dataset.loadState === 'ready') applyState();
    });

    quickButtons.forEach((button) => {
        button.addEventListener('click', () => {
            const key = String(button.dataset.quickFilter || '').trim();
            if (!key) return;
            if (activeQuickFilters.has(key)) {
                activeQuickFilters.delete(key);
            } else {
                activeQuickFilters.add(key);
            }
            currentPage = 1;
            applyState();
        });
    });

    const filterByPart = (row) => {
        if (!(row instanceof HTMLElement) || !elements.filterSearch) return;
        elements.filterSearch.value = row.dataset.partNumber || '';
        currentPage = 1;
        applyState();
    };
    elements.topPartsBody?.addEventListener('click', (event) => filterByPart(event.target instanceof Element ? event.target.closest('[data-part-number]') : null));
    elements.topPartsBody?.addEventListener('keydown', (event) => {
        if (event.key !== 'Enter' && event.key !== ' ') return;
        event.preventDefault();
        filterByPart(event.target instanceof Element ? event.target.closest('[data-part-number]') : null);
    });

    elements.agingHeatmap?.addEventListener('click', (event) => {
        const cell = event.target instanceof Element ? event.target.closest('[data-heat-origin]') : null;
        if (!(cell instanceof HTMLElement)) return;
        const origin = String(cell.dataset.heatOrigin || '');
        const bucket = String(cell.dataset.heatBucket || '');
        if (elements.filterOrigin && Array.from(elements.filterOrigin.options).some((option) => option.value === origin)) {
            elements.filterOrigin.value = origin;
        }
        if (elements.filterAgingBucket && Array.from(elements.filterAgingBucket.options).some((option) => option.value === bucket)) {
            elements.filterAgingBucket.value = bucket;
        }
        currentPage = 1;
        applyState();
        setCarouselIndex(3);
        carouselDots[3]?.focus();
    });

    elements.activeFilters?.addEventListener('click', (event) => {
        const target = event.target;
        if (!(target instanceof Element)) return;

        const quickButton = target.closest('[data-clear-quick]');
        if (quickButton instanceof HTMLElement) {
            const key = String(quickButton.dataset.clearQuick || '').trim();
            activeQuickFilters.delete(key);
            currentPage = 1;
            applyState();
            return;
        }

        const fieldButton = target.closest('[data-clear-filter]');
        if (!(fieldButton instanceof HTMLElement)) return;
        const fieldName = String(fieldButton.dataset.clearFilter || '').trim();
        clearSingleFilter(fieldName);
        currentPage = 1;
        applyState();
    });

    configureTabs(carouselDots, carouselSlides, 'stock-analysis', setCarouselIndex);
    updateCarousel();
    setFilterPanelCollapsed(true);
    loadData();

    async function loadData() {
        const currentRequest = ++requestId;
        setLoadingState(true);

        try {
            const response = await fetch(dataUrl, {
                headers: {
                    'X-Requested-With': 'XMLHttpRequest',
                },
            });
            const payload = await response.json().catch(() => ({}));
            if (!response.ok || payload?.ok === false) {
                throw new Error(payload?.error || 'Falha ao carregar o dashboard de estoque.');
            }
            if (currentRequest !== requestId) return;

            rawItems = Array.isArray(payload.items) ? payload.items : [];
            disposalMonths = Array.isArray(payload.disposal_monthly?.months) ? payload.disposal_monthly.months : [];
            if (elements.disposalMonth) {
                const previous = elements.disposalMonth.value;
                elements.disposalMonth.innerHTML = disposalMonths.slice().reverse().map((row) => `<option value="${escapeHtml(row.month)}">${escapeHtml(formatMonthLabel(row.month))}</option>`).join('');
                elements.disposalMonth.value = disposalMonths.some((row) => row.month === previous) ? previous : disposalMonths.at(-1)?.month || '';
            }
            const unknown = Number(payload.disposal_monthly?.unknown_disposal_qty || 0);
            if (elements.disposalNote) elements.disposalNote.textContent =
                'Elegibilidade estimada: reposicao, Agreed atual, coleta confirmada e mais de 30 dias desde a coleta. Uma peca ainda disponivel pode aparecer em meses consecutivos. O historico nao registra quando o status virou Agreed.' +
                (unknown ? ` ${formatNumber(unknown)} pecas descartadas sem data valida ficaram fora da serie.` : '');
            root.dataset.loadState = 'ready';
            generatedAtText = String(payload.generated_at || payload.summary?.last_update || '').trim();
            setGeneratedAt(generatedAtText);
            populateFilterOptions(rawItems);
            currentPage = 1;
            if (!urlStateRestored) restoreUrlState();
            applyState();
        } catch (error) {
            if (currentRequest !== requestId) return;
            renderError(error);
        } finally {
            if (currentRequest === requestId) {
                setLoadingState(false);
            }
        }
    }

    function applyState() {
        const filters = readFilters();
        const baseItems = rawItems.filter((item) => matchesPrimaryFilters(item, filters));
        updateQuickCounts(baseItems);
        updateQuickButtons();

        const dashboardItems = sortItems(
            baseItems.filter((item) => matchesQuickFilters(item, filters.quickFilters)),
            filters.sortMode
        );
        filteredItems = dashboardItems;

        const tableItems = filterTableItems(dashboardItems, filters.tableSearch);
        const metrics = computeMetrics(dashboardItems);

        renderMonthlyControls(rawItems);
        renderSummary(metrics);
        renderCharts(dashboardItems);
        renderInsights(dashboardItems);
        renderActiveFilters(filters);
        updateActiveFilterCount(filters);
        renderTable(tableItems, dashboardItems.length);
        setStatusLine(metrics, dashboardItems.length, tableItems.length, filters);
        syncUrlState();
    }

    function restoreUrlState() {
        urlStateRestored = true;
        const params = new URLSearchParams(window.location.search);
        Object.entries(URL_FILTERS).forEach(([param, key]) => {
            const control = elements[key];
            const value = params.get(param);
            if (!control || value == null) return;
            if (control.tagName === 'SELECT' && !Array.from(control.options).some((option) => option.value === value)) return;
            control.value = value;
        });
        String(params.get('atalhos') || '').split(',').map((value) => value.trim())
            .filter((value) => QUICK_FILTER_LABELS[value]).forEach((value) => activeQuickFilters.add(value));
        const tab = Number(params.get('aba'));
        if (Number.isInteger(tab) && tab > 0 && tab < carouselSlides.length) setCarouselIndex(tab);
        const hasExtraFilters = ['validacao', 'status_ap', 'aging', 'grupo', 'registro', 'coleta', 'area'].some((param) => params.get(param));
        if (hasExtraFilters) setFilterPanelCollapsed(false);
    }

    function syncUrlState() {
        if (!urlStateRestored) return;
        const params = new URLSearchParams(window.location.search);
        Object.entries(URL_FILTERS).forEach(([param, key]) => {
            const value = String(elements[key]?.value || '').trim();
            const isDefault = (key === 'sortMode' && value === 'aging_desc') || (key === 'pageSize' && value === '50');
            if (value && !isDefault) params.set(param, value); else params.delete(param);
        });
        if (activeQuickFilters.size) params.set('atalhos', Array.from(activeQuickFilters).join(',')); else params.delete('atalhos');
        if (currentCarouselIndex > 0) params.set('aba', String(currentCarouselIndex)); else params.delete('aba');
        const query = params.toString();
        const next = `${window.location.pathname}${query ? `?${query}` : ''}`;
        if (next !== `${window.location.pathname}${window.location.search}`) window.history.replaceState(window.history.state, '', next);
    }

    function readFilters() {
        return {
            search: String(elements.filterSearch?.value || '').trim(),
            origin: String(elements.filterOrigin?.value || '').trim(),
            validation: String(elements.filterValidation?.value || '').trim(),
            statusAp: String(elements.filterStatusAp?.value || '').trim(),
            agingBucket: String(elements.filterAgingBucket?.value || '').trim(),
            agingGroup: String(elements.filterAgingGroup?.value || '').trim(),
            statusRegistro: String(elements.filterStatusRegistro?.value || '').trim(),
            coletado: String(elements.filterColetado?.value || '').trim(),
            area: String(elements.filterArea?.value || '').trim(),
            tableSearch: String(elements.tableSearch?.value || '').trim(),
            sortMode: String(elements.sortMode?.value || 'aging_desc').trim(),
            quickFilters: Array.from(activeQuickFilters),
        };
    }

    function resetFilters() {
        [
            elements.filterSearch,
            elements.filterOrigin,
            elements.filterValidation,
            elements.filterStatusAp,
            elements.filterAgingBucket,
            elements.filterAgingGroup,
            elements.filterStatusRegistro,
            elements.filterColetado,
            elements.filterArea,
            elements.tableSearch,
        ].forEach((control) => {
            if (!control) return;
            control.value = '';
        });

        if (elements.sortMode) elements.sortMode.value = 'aging_desc';
        if (elements.pageSize) elements.pageSize.value = '50';
        activeQuickFilters.clear();
    }

    function clearSingleFilter(fieldName) {
        switch (fieldName) {
            case 'search':
                if (elements.filterSearch) elements.filterSearch.value = '';
                break;
            case 'origin':
                if (elements.filterOrigin) elements.filterOrigin.value = '';
                break;
            case 'validation':
                if (elements.filterValidation) elements.filterValidation.value = '';
                break;
            case 'statusAp':
                if (elements.filterStatusAp) elements.filterStatusAp.value = '';
                break;
            case 'agingBucket':
                if (elements.filterAgingBucket) elements.filterAgingBucket.value = '';
                break;
            case 'agingGroup':
                if (elements.filterAgingGroup) elements.filterAgingGroup.value = '';
                break;
            case 'statusRegistro':
                if (elements.filterStatusRegistro) elements.filterStatusRegistro.value = '';
                break;
            case 'coletado':
                if (elements.filterColetado) elements.filterColetado.value = '';
                break;
            case 'tableSearch':
                if (elements.tableSearch) elements.tableSearch.value = '';
                break;
            case 'area':
                if (elements.filterArea) elements.filterArea.value = '';
                break;
            default:
                break;
        }
    }

    function populateFilterOptions(items) {
        updateSelectOptions(elements.filterOrigin, orderedValues(items.map((item) => item.origem), ORIGIN_ORDER), 'Todas as origens');
        updateSelectOptions(elements.filterValidation, orderedValues(items.map((item) => item.validacao), VALIDATION_ORDER), 'Todas as validacoes');
        updateSelectOptions(elements.filterStatusAp, orderedValues(items.map((item) => item.status_ap), STATUS_AP_ORDER), 'Todos os status');
        updateSelectOptions(elements.filterAgingBucket, orderedValues(items.map((item) => item.aging_bucket), AGING_ORDER), 'Todas as faixas');
        updateSelectOptions(elements.filterAgingGroup, orderedValues(items.map((item) => item.grupo_aging), ["ID's", 'Componentes']), 'Todos os grupos');
        updateSelectOptions(elements.filterStatusRegistro, orderedValues(items.map((item) => item.status_label || item.status_registro), ['Ativo', 'Cancelado']), 'Ativos e cancelados');
        updateSelectOptions(elements.filterColetado, orderedValues(items.map((item) => item.coletado), ['SIM', 'NAO']), 'Todos');
        updateSelectOptions(elements.filterArea, orderedValues(items.map((item) => areaOf(item)), ['Sem endereço']), 'Todas as áreas');
    }

    function updateSelectOptions(select, values, emptyLabel) {
        if (!select) return;
        const previousValue = String(select.value || '').trim();
        const options = [`<option value="">${escapeHtml(emptyLabel)}</option>`];
        values.forEach((value) => {
            const text = String(value || '').trim();
            if (!text) return;
            options.push(`<option value="${escapeHtml(text)}">${escapeHtml(text)}</option>`);
        });
        select.innerHTML = options.join('');
        if (previousValue && values.includes(previousValue)) {
            select.value = previousValue;
        }
    }

    function orderedValues(values, preferredOrder) {
        const normalizedSet = new Set();
        const unique = [];
        values.forEach((value) => {
            const text = String(value || '').trim();
            const normalized = normalizeToken(text);
            if (!text || normalizedSet.has(normalized)) return;
            normalizedSet.add(normalized);
            unique.push(text);
        });

        const ordered = [];
        preferredOrder.forEach((label) => {
            const match = unique.find((value) => normalizeToken(value) === normalizeToken(label));
            if (match) ordered.push(match);
        });

        unique
            .filter((value) => !ordered.includes(value))
            .sort((left, right) => left.localeCompare(right, 'pt-BR', { sensitivity: 'base' }))
            .forEach((value) => ordered.push(value));

        return ordered;
    }

    function matchesPrimaryFilters(item, filters) {
        const searchQuery = normalizeSearch(filters.search);
        if (searchQuery) {
            const haystack = normalizeSearch([
                item.id,
                item.bqr,
                item.origem,
                item.endereco,
                item.part_number,
                item.part_name,
                item.marca,
                item.modelo,
                item.status_ap,
                item.validacao,
                item.aging_bucket,
                item.grupo_aging,
                item.status_label,
                item.updated_at,
            ].join(' '));
            if (!haystack.includes(searchQuery)) {
                return false;
            }
        }
        if (filters.area && areaOf(item) !== filters.area) return false;

        if (filters.origin && normalizeToken(item.origem) !== normalizeToken(filters.origin)) return false;
        if (filters.validation && normalizeToken(item.validacao) !== normalizeToken(filters.validation)) return false;
        if (filters.statusAp && normalizeToken(item.status_ap) !== normalizeToken(filters.statusAp)) return false;
        if (filters.agingBucket && normalizeToken(item.aging_bucket) !== normalizeToken(filters.agingBucket)) return false;
        if (filters.agingGroup && normalizeToken(item.grupo_aging) !== normalizeToken(filters.agingGroup)) return false;
        if (filters.statusRegistro && normalizeToken(item.status_label || item.status_registro) !== normalizeToken(filters.statusRegistro)) return false;
        if (filters.coletado && normalizeToken(item.coletado) !== normalizeToken(filters.coletado)) return false;
        return true;
    }

    function matchesQuickFilters(item, quickFilters) {
        return quickFilters.every((filterKey) => {
            switch (filterKey) {
                case 'pending':
                    return isPending(item);
                case 'critical':
                    return resolveAging(item) >= 61;
                case 'cancelled':
                    return isCancelled(item);
                case 'not_collected':
                    return isNotCollected(item);
                case 'no_origin':
                    return normalizeToken(item.origem) === normalizeToken('SEM ORIGEM');
                default:
                    return true;
            }
        });
    }

    function filterTableItems(items, query) {
        const normalizedQuery = normalizeSearch(query);
        if (!normalizedQuery) return Array.isArray(items) ? items : [];
        return (items || []).filter((item) => {
            const haystack = normalizeSearch([
                item.id,
                item.bqr,
                item.origem,
                item.endereco,
                item.part_number,
                item.part_name,
                item.qtde,
                item.data_coleta,
                item.aging_days,
                item.aging_bucket,
                item.grupo_aging,
                item.status_ap,
                item.validacao,
                item.status_label,
                item.updated_at,
            ].join(' '));
            return haystack.includes(normalizedQuery);
        });
    }

    function sortItems(items, mode) {
        const rows = Array.isArray(items) ? [...items] : [];
        rows.sort((left, right) => compareRows(left, right, mode));
        return rows;
    }

    function compareRows(left, right, mode) {
        const agingLeft = resolveAging(left);
        const agingRight = resolveAging(right);
        const qtyLeft = Number(left?.qtde || 0);
        const qtyRight = Number(right?.qtde || 0);
        const updateLeft = String(left?.updated_sort || '').trim();
        const updateRight = String(right?.updated_sort || '').trim();
        const partLeft = String(left?.part_number || '').trim();
        const partRight = String(right?.part_number || '').trim();
        const originLeft = String(left?.origem || '').trim();
        const originRight = String(right?.origem || '').trim();

        switch (mode) {
            case 'aging_asc':
                return compareNumber(agingLeft, agingRight) || compareText(partLeft, partRight) || compareText(left?.bqr, right?.bqr);
            case 'qty_desc':
                return compareNumber(qtyRight, qtyLeft) || compareNumber(agingRight, agingLeft) || compareText(left?.bqr, right?.bqr);
            case 'qty_asc':
                return compareNumber(qtyLeft, qtyRight) || compareNumber(agingRight, agingLeft) || compareText(left?.bqr, right?.bqr);
            case 'updated_desc':
                return compareText(updateRight, updateLeft) || compareNumber(agingRight, agingLeft) || compareText(left?.bqr, right?.bqr);
            case 'part_number_asc':
                return compareText(partLeft, partRight) || compareNumber(agingRight, agingLeft) || compareText(left?.bqr, right?.bqr);
            case 'origin_asc':
                return compareText(originLeft, originRight) || compareNumber(agingRight, agingLeft) || compareText(left?.bqr, right?.bqr);
            case 'aging_desc':
            default:
                return compareNumber(agingRight, agingLeft) || compareNumber(qtyRight, qtyLeft) || compareText(left?.bqr, right?.bqr);
        }
    }

    function computeMetrics(items) {
        const totalIds = items.length;
        const totalParts = items.reduce((sum, item) => sum + Number(item?.qtde || 0), 0);
        const componentRows = items.filter((item) => normalizeToken(item?.grupo_aging) === normalizeToken('Componentes')).length;
        const okCount = items.filter((item) => normalizeToken(item?.validacao) === normalizeToken('OK')).length;
        const pendingCount = items.filter((item) => isPending(item)).length;
        const notCollectedCount = items.filter((item) => isNotCollected(item)).length;
        const cancelledCount = items.filter((item) => isCancelled(item)).length;
        const agingValues = items
            .map((item) => resolveAging(item))
            .filter((value) => Number.isFinite(value) && value >= 0);
        const avgAging = agingValues.length
            ? agingValues.reduce((sum, value) => sum + value, 0) / agingValues.length
            : null;
        const criticalCount = items.filter((item) => resolveAging(item) >= 61).length;
        const maxAging = agingValues.length ? Math.max(...agingValues) : null;

        return {
            totalIds,
            totalParts,
            componentRows,
            okCount,
            pendingCount,
            notCollectedCount,
            cancelledCount,
            avgAging,
            criticalCount,
            maxAging,
            agingKnown: agingValues.length,
            uniqueParts: new Set(items.map(item => String(item.part_number || '').trim().toUpperCase()).filter(Boolean)).size,
        };
    }

    function renderSummary(metrics) {
        const { cards } = elements;
        if (cards.totalIds) cards.totalIds.textContent = formatNumber(metrics.totalIds);
        if (cards.totalIdsDetail) cards.totalIdsDetail.textContent = `${formatNumber(metrics.okCount)} com validacao OK`;
        if (cards.totalParts) cards.totalParts.textContent = formatNumber(metrics.totalParts);
        if (cards.totalPartsDetail) cards.totalPartsDetail.textContent = `${formatNumber(metrics.uniqueParts || 0)} Part Numbers distintos`;
        if (cards.avgAging) cards.avgAging.textContent = metrics.avgAging == null ? '--' : `${formatNumber(metrics.avgAging)} d`;
        if (cards.avgAgingDetail) cards.avgAgingDetail.textContent = metrics.avgAging == null
            ? 'Sem base de aging'
            : `${formatNumber(metrics.agingKnown || 0)} registros com aging`;
        if (cards.critical) cards.critical.textContent = formatNumber(metrics.criticalCount);
        if (cards.criticalDetail) cards.criticalDetail.textContent = metrics.maxAging == null
            ? 'Maior aging atual: --'
            : `Maior aging atual: ${formatNumber(metrics.maxAging)} dias`;
        if (cards.pending) cards.pending.textContent = formatNumber(metrics.pendingCount);
        if (cards.pendingDetail) cards.pendingDetail.textContent = `${formatNumber(metrics.notCollectedCount)} nao coletados`;
        if (cards.cancelled) cards.cancelled.textContent = formatNumber(metrics.cancelledCount);
        if (cards.cancelledDetail) cards.cancelledDetail.textContent = `${formatPercent(metrics.cancelledCount, metrics.totalIds)} da carteira visivel`;
        const riskSummary = root.querySelector('#estoque-risk-summary');
        const riskShare = root.querySelector('#estoque-risk-share');
        if (riskSummary) riskSummary.textContent = `${formatPercent(metrics.criticalCount, metrics.totalIds)} dos IDs do recorte atual`;
        if (riskShare) riskShare.value = metrics.totalIds ? metrics.criticalCount / metrics.totalIds * 100 : 0;
        root.querySelector('#estoque-view-critical')?.toggleAttribute('disabled', !metrics.criticalCount);
    }

    function controlCategory(key) {
        const prefix = String(key || '').split('_')[0];
        return {
            nacional: { label: 'Nacionais', channel: '--su' },
            reposicao: { label: 'Reposição', channel: '--p' },
            subcomponentes: { label: 'Subcomponentes', channel: '--s' },
            quarentena: { label: 'Quarentena', channel: '--wa' },
        }[prefix] || { label: 'Outros', channel: '--n' };
    }

    function renderMonthlyControls(items) {
        if (!elements.monthlyControls) return;

        const metricsByGroup = new Map(MONTHLY_CONTROL_DEFINITIONS.map((definition) => [definition.key, {
            current: 0,
            input: 0,
            over60: 0,
            ids: 0,
        }]));

        items.forEach((item) => {
            const key = String(item?.control_group || '').trim();
            const metrics = metricsByGroup.get(key);
            if (!metrics) return;
            const quantity = Math.max(Number(item?.qtde || 0), 0);
            metrics.current += quantity;
            metrics.ids += 1;
            if (String(item?.entry_month || '').trim() === selectedControlMonth) {
                metrics.input += quantity;
            }
            if (resolveAging(item) >= 61) {
                metrics.over60 += quantity;
            }
        });

        const icons = { flag: 'bi-flag', inventory_2: 'bi-box-seam', account_tree: 'bi-diagram-3', sync_alt: 'bi-arrow-left-right' };
        let consolidatedNet = 0;
        let consolidatedInput = 0;
        let consolidatedOver60 = 0;
        elements.monthlyControls.innerHTML = MONTHLY_CONTROL_DEFINITIONS.map((definition) => {
            const metrics = metricsByGroup.get(definition.key) || { current: 0, input: 0, over60: 0, ids: 0 };
            const net = Math.max(metrics.current - metrics.over60, 0);
            consolidatedNet += net;
            consolidatedInput += metrics.input;
            consolidatedOver60 += metrics.over60;
            const category = controlCategory(definition.key);
            const share = metrics.current ? Math.round((metrics.over60 / metrics.current) * 100) : 0;
            const modelBadges = definition.models.map((model) => `<span class="stock-control-model">${escapeHtml(model)}</span>`).join('');
            return `
                <article class="stock-monthly-control" style="--control-accent: oklch(var(${category.channel}))">
                  <header class="stock-control-head">
                    <i class="bi ${icons[definition.icon] || 'bi-box'} stock-control-icon" aria-hidden="true"></i>
                    <div class="min-w-0">
                      <p class="stock-control-brand">${escapeHtml(definition.brand)} · ${escapeHtml(category.label)}</p>
                      <h3>${escapeHtml(definition.title)}</h3>
                    </div>
                  </header>
                  <div class="stock-control-models">${modelBadges}</div>
                  <dl class="stock-control-metrics">
                    <div><dt>Total líquido</dt><dd>${formatNumber(net)}</dd></div>
                    <div><dt>Entradas no mês</dt><dd class="is-input">${formatNumber(metrics.input)}</dd></div>
                    <div><dt>Acima de 60d</dt><dd class="is-risk">${formatNumber(metrics.over60)}</dd></div>
                  </dl>
                  <div class="stock-control-share" title="${share}% do saldo acima de 60 dias">
                    <span style="width:${share}%"></span>
                  </div>
                  <p class="stock-control-foot">${formatNumber(metrics.current)} peças em ${formatNumber(metrics.ids)} IDs · ${share}% acima de 60 dias</p>
                </article>
            `;
        }).join('');

        if (elements.monthlySummary) {
            elements.monthlySummary.textContent = `${formatMonthLabel(selectedControlMonth)}: ${formatNumber(consolidatedInput)} entradas | ${formatNumber(consolidatedNet)} pe\u00e7as no total l\u00edquido | ${formatNumber(consolidatedOver60)} acima de 60 dias`;
        }
        renderMonthlyTrend(items);
    }

    function renderMonthlyTrend(items) {
        destroyChart('monthlyTrend');
        if (!elements.monthlyTrendChart) return;
        const [year, month] = currentMonthKey().split('-').map(Number);
        const months = [];
        for (let offset = 11; offset >= 0; offset -= 1) {
            const date = new Date(year, month - 1 - offset, 1);
            months.push(`${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}`);
        }
        const categories = ['nacional', 'reposicao', 'subcomponentes', 'quarentena'];
        const series = new Map(categories.map((category) => [category, months.map(() => 0)]));
        items.forEach((item) => {
            const group = String(item?.control_group || '');
            const category = group.split('_')[0];
            const index = months.indexOf(String(item?.entry_month || ''));
            if (index < 0 || !series.has(category)) return;
            series.get(category)[index] += Math.max(Number(item?.qtde || 0), 0);
        });
        const selectedIndex = months.indexOf(selectedControlMonth);
        charts.monthlyTrend = new Chart(elements.monthlyTrendChart, applyChartTheme({
            type: 'bar',
            data: {
                labels: months.map((key) => formatMonthLabel(key)),
                datasets: categories.map((category) => ({
                    label: controlCategory(category).label,
                    data: series.get(category),
                    backgroundColor: themeColor(controlCategory(category).channel),
                    stack: 'entradas',
                    qappPreserveColors: true,
                })),
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                interaction: { mode: 'index', intersect: false },
                onClick(_event, segments) {
                    const key = months[segments?.[0]?.index];
                    if (!key) return;
                    selectedControlMonth = key;
                    if (elements.controlMonth) elements.controlMonth.value = key;
                    renderMonthlyControls(rawItems);
                },
                plugins: {
                    legend: { position: 'bottom', labels: { usePointStyle: true, boxWidth: 8 } },
                    tooltip: { callbacks: { footer: (entries) => `Total: ${formatNumber(entries.reduce((sum, entry) => sum + Number(entry.parsed.y || 0), 0))} peças` } },
                },
                scales: {
                    x: {
                        stacked: true,
                        grid: { display: false },
                        ticks: {
                            color: (context) => (context.index === selectedIndex ? themeColor('--p') : themeColor('--bc', .6)),
                            font: (context) => ({ weight: context.index === selectedIndex ? '800' : '500' }),
                        },
                    },
                    y: { stacked: true, beginAtZero: true, ticks: { precision: 0 }, grid: { color: gridColor() }, title: { display: true, text: 'Peças' } },
                },
            },
        }));
    }

    function stepControlMonth(offset) {
        const match = String(selectedControlMonth || '').match(/^(\d{4})-(\d{2})$/);
        const base = match
            ? new Date(Number(match[1]), Number(match[2]) - 1, 1)
            : new Date();
        base.setMonth(base.getMonth() + Number(offset || 0));
        selectedControlMonth = `${base.getFullYear()}-${String(base.getMonth() + 1).padStart(2, '0')}`;
        if (elements.controlMonth) elements.controlMonth.value = selectedControlMonth;
        renderMonthlyControls(rawItems);
    }

    function renderCharts(items) {
        renderDistributionInsights(items);
        renderTopParts(items);
        renderAreaChart(items);
        renderAgingHeatmap(items);
        renderCohortChart(items);
        renderOriginChart(items);
        renderStatusChart(items);
        renderValidationChart(items);
        renderAgingChart(items);
        renderParetoChart(items);
        renderDisposalChart();
    }

    function renderDisposalChart() {
        destroyChart('disposal');
        const selected = disposalMonths.find((row) => row.month === elements.disposalMonth?.value) || disposalMonths.at(-1);
        const rate = selected?.execution_pct == null ? '--' : `${Number(selected.execution_pct).toLocaleString('pt-BR', { maximumFractionDigits: 1 })}%`;
        if (elements.disposalEligible) elements.disposalEligible.textContent = selected ? formatNumber(selected.eligible_qty) : '--';
        if (elements.disposalDone) elements.disposalDone.textContent = selected ? formatNumber(selected.discarded_qty) : '--';
        if (elements.disposalDoneDetail) elements.disposalDoneDetail.textContent = selected ? `${formatNumber(selected.eligible_discarded_qty)} elegiveis descartadas` : 'Saidas por descarte';
        if (elements.disposalRemaining) elements.disposalRemaining.textContent = selected ? formatNumber(selected.not_discarded_qty) : '--';
        if (elements.disposalRate) elements.disposalRate.textContent = rate;
        if (elements.disposalProgress) elements.disposalProgress.value = Number(selected?.execution_pct || 0);
        const monthCell = (row) => `<th scope="row">${escapeHtml(formatMonthLabel(row.month))}</th>`;
        const rowClass = (row) => ` data-month="${escapeHtml(row.month)}" tabindex="0"${row.month === selected?.month ? ' class="is-selected"' : ''}`;
        if (elements.disposalBody) elements.disposalBody.innerHTML = disposalMonths.length
            ? disposalMonths.map((row) => `<tr${rowClass(row)}>${monthCell(row)}${['eligible_qty', 'eligible_discarded_qty', 'not_discarded_qty'].map((key) => `<td class="text-right">${formatNumber(row[key] || 0)}</td>`).join('')}<td class="text-right">${row.execution_pct == null ? '--' : `${Number(row.execution_pct).toLocaleString('pt-BR', { maximumFractionDigits: 1 })}%`}</td></tr>`).join('')
            : '<tr><td colspan="5" class="text-center">Sem dados mensais.</td></tr>';
        if (elements.disposalReviewBody) elements.disposalReviewBody.innerHTML = disposalMonths.length
            ? disposalMonths.map((row) => `<tr${rowClass(row)}>${monthCell(row)}<td class="text-right">${formatNumber(row.discarded_qty)}</td><td class="text-right${row.outside_criteria_qty > 0 ? ' stock-disposal-review' : ''}">${formatNumber(row.outside_criteria_qty)}</td></tr>`).join('')
            : '<tr><td colspan="3" class="text-center">Sem dados mensais.</td></tr>';
        if (!elements.disposalChart) return;
        charts.disposal = new Chart(elements.disposalChart, applyChartTheme({
            type: 'bar',
            data: {
                labels: disposalMonths.map((row) => formatMonthLabel(row.month)),
                datasets: [
                    { label: 'Elegiveis (estimativa)', data: disposalMonths.map((row) => row.eligible_qty), backgroundColor: themeColor('--p'), borderRadius: 4 },
                    { label: 'Descartadas', data: disposalMonths.map((row) => row.discarded_qty), backgroundColor: themeColor('--su'), borderRadius: 4 },
                    { type: 'line', label: '% de execução', data: disposalMonths.map((row) => row.execution_pct), yAxisID: 'y1', borderColor: themeColor('--wa'), backgroundColor: themeColor('--wa'), borderWidth: 2, pointRadius: 3, tension: .25, spanGaps: true, qappPreserveColors: true },
                ],
            },
            options: {
                responsive: true, maintainAspectRatio: false,
                onClick(_event, segments) {
                    const month = disposalMonths[segments?.[0]?.index]?.month;
                    if (!month || !elements.disposalMonth) return;
                    elements.disposalMonth.value = month;
                    renderDisposalChart();
                },
                plugins: { legend: { position: 'bottom' } },
                scales: {
                    y: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: gridColor() }, title: { display: true, text: 'Quantidade de pecas' } },
                    y1: { position: 'right', min: 0, max: 100, grid: { drawOnChartArea: false }, ticks: { callback: (value) => `${value}%` }, title: { display: true, text: '% de execução' } },
                    x: { grid: { display: false } },
                },
            },
        }));
    }

    // Área = trecho alfabético do endereço (ex.: 11CAIXA14 -> CAIXA, DESC14/SET26 -> DESC).
    function areaOf(item) {
        const address = String(item?.endereco || '').trim().toUpperCase();
        if (!address) return 'Sem endereço';
        const match = address.normalize('NFD').replace(/[\u0300-\u036f]/g, '').match(/[A-Z]+/);
        return match ? match[0] : 'Outros';
    }

    function partAggregation(items) {
        const aggregation = new Map();
        (items || []).forEach((item) => {
            const partNumber = String(item?.part_number || '').trim();
            if (!partNumber) return;
            const key = normalizeToken(partNumber);
            const entry = aggregation.get(key) || { partNumber, partName: '', quantity: 0, ids: 0, maxAging: -1 };
            entry.quantity += Math.max(Number(item?.qtde || 0), 0);
            entry.ids += 1;
            entry.maxAging = Math.max(entry.maxAging, resolveAging(item));
            const partName = String(item?.part_name || '').trim();
            if (partName.length > entry.partName.length) entry.partName = partName;
            aggregation.set(key, entry);
        });
        return Array.from(aggregation.values())
            .filter((entry) => entry.quantity > 0)
            .sort((left, right) => (right.quantity - left.quantity) || compareText(left.partNumber, right.partNumber));
    }

    function renderDistributionInsights(items) {
        const parts = partAggregation(items);
        const total = parts.reduce((sum, entry) => sum + entry.quantity, 0);
        const top3 = parts.slice(0, 3).reduce((sum, entry) => sum + entry.quantity, 0);
        const areas = new Set(items.map((item) => areaOf(item)).filter((area) => area !== 'Sem endereço'));
        if (elements.distUnique) elements.distUnique.textContent = formatNumber(parts.length);
        if (elements.distTop3) elements.distTop3.textContent = total ? formatPercent(top3, total) : '--';
        if (elements.distAreas) elements.distAreas.textContent = formatNumber(areas.size);
        if (elements.distNoAddress) elements.distNoAddress.textContent = formatNumber(items.filter((item) => areaOf(item) === 'Sem endereço').length);
    }

    function renderTopParts(items) {
        if (!elements.topPartsBody) return;
        const parts = partAggregation(items);
        const total = parts.reduce((sum, entry) => sum + entry.quantity, 0);
        let running = 0;
        elements.topPartsBody.innerHTML = parts.slice(0, 15).map((entry, index) => {
            running += entry.quantity;
            return `
                <tr data-part-number="${escapeHtml(entry.partNumber)}" tabindex="0" title="Filtrar ${escapeHtml(entry.partNumber)}">
                  <td class="stock-rank">${index + 1}</td>
                  <td><p class="font-mono text-xs font-semibold">${escapeHtml(entry.partNumber)}</p><p class="stock-table-model">${escapeHtml(entry.partName || '-')}</p></td>
                  <td class="text-right">${formatNumber(entry.ids)}</td>
                  <td class="text-right font-semibold">${formatNumber(entry.quantity)}</td>
                  <td class="text-right">${total ? formatPercent(running, total) : '--'}</td>
                  <td class="text-right">${entry.maxAging >= 0 ? agingBadge(entry.maxAging) : '--'}</td>
                </tr>`;
        }).join('') || '<tr><td colspan="6" class="stock-empty-cell">Sem Part Numbers no recorte.</td></tr>';
    }

    function renderAreaChart(items) {
        destroyChart('area');
        if (!elements.areaChart) return;
        const counter = new Map();
        items.forEach((item) => {
            const area = areaOf(item);
            const entry = counter.get(area) || { recent: 0, critical: 0, ids: 0 };
            const qty = Math.max(Number(item?.qtde || 0), 0);
            if (resolveAging(item) >= 61) entry.critical += qty; else entry.recent += qty;
            entry.ids += 1;
            counter.set(area, entry);
        });
        const areas = Array.from(counter.entries()).sort((a, b) => (b[1].recent + b[1].critical) - (a[1].recent + a[1].critical));
        const labels = areas.map(([area]) => area);
        charts.area = new Chart(elements.areaChart, applyChartTheme({
            type: 'bar',
            data: {
                labels: labels.length ? labels : ['Sem dados'],
                datasets: [
                    { label: 'Até 60 dias', data: areas.map(([, entry]) => entry.recent), backgroundColor: themeColor('--p'), stack: 'area', qappPreserveColors: true },
                    { label: 'Acima de 60 dias', data: areas.map(([, entry]) => entry.critical), backgroundColor: themeColor('--er'), stack: 'area', qappPreserveColors: true },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                indexAxis: 'y',
                interaction: { mode: 'index', intersect: false },
                onClick(_event, segments) {
                    const area = labels[segments?.[0]?.index];
                    if (!area || !elements.filterArea) return;
                    elements.filterArea.value = elements.filterArea.value === area ? '' : area;
                    currentPage = 1;
                    applyState();
                },
                plugins: {
                    legend: { position: 'bottom', labels: { usePointStyle: true, boxWidth: 8 } },
                    tooltip: { callbacks: { footer: (entries) => {
                        const entry = areas[entries?.[0]?.dataIndex]?.[1];
                        return entry ? `${formatNumber(entry.ids)} IDs · ${formatNumber(entry.recent + entry.critical)} peças` : '';
                    } } },
                },
                scales: {
                    x: { stacked: true, beginAtZero: true, ticks: { precision: 0 }, grid: { color: gridColor() }, title: { display: true, text: 'Peças' } },
                    y: { stacked: true, grid: { display: false } },
                },
            },
        }));
    }

    function agingBadge(days) {
        const value = Number(days);
        if (!Number.isFinite(value) || value < 0) return '<span class="stock-muted">--</span>';
        const tone = value > 90 ? 'error' : value > 60 ? 'warning' : value > 30 ? 'info' : 'neutral';
        return `<span class="stock-aging tone-${tone}">${formatNumber(value)} d</span>`;
    }

    function renderAgingHeatmap(items) {
        if (!elements.agingHeatmap) return;
        const buckets = AGING_ORDER;
        const matrix = new Map();
        items.forEach((item) => {
            const origin = String(item?.origem || 'SEM ORIGEM').trim() || 'SEM ORIGEM';
            const bucket = String(item?.aging_bucket || 'Sem Aging').trim() || 'Sem Aging';
            if (!matrix.has(origin)) matrix.set(origin, new Map());
            const row = matrix.get(origin);
            const cell = row.get(bucket) || { ids: 0, parts: 0 };
            cell.ids += 1;
            cell.parts += Math.max(Number(item?.qtde || 0), 0);
            row.set(bucket, cell);
        });
        const origins = orderedValues(Array.from(matrix.keys()), ORIGIN_ORDER);
        if (!origins.length) {
            elements.agingHeatmap.innerHTML = '<div class="stock-empty">Sem registros no recorte atual.</div>';
            return;
        }
        let max = 0;
        matrix.forEach((row) => row.forEach((cell) => { max = Math.max(max, cell.ids); }));
        const bucketTone = (bucket) => (bucket === 'Acima de 91 Dias' ? '--er' : bucket === '61 a 90 Dias' ? '--wa' : bucket === 'Sem Aging' ? '--bc' : '--p');
        const totals = new Map(buckets.map((bucket) => [bucket, 0]));
        const header = `<div class="stock-heatmap-corner">Origem</div>${buckets.map((bucket) => `<div class="stock-heatmap-head">${escapeHtml(bucket.replace(' Dias', ' d'))}</div>`).join('')}<div class="stock-heatmap-head">Total</div>`;
        const rows = origins.map((origin) => {
            const row = matrix.get(origin);
            let rowTotal = 0;
            const cells = buckets.map((bucket) => {
                const cell = row.get(bucket) || { ids: 0, parts: 0 };
                rowTotal += cell.ids;
                totals.set(bucket, (totals.get(bucket) || 0) + cell.ids);
                if (!cell.ids) return '<div class="stock-heatmap-cell is-empty" aria-hidden="true">·</div>';
                const intensity = Math.max(.12, Math.min(.85, cell.ids / (max || 1)));
                return `<button type="button" class="stock-heatmap-cell" style="--heat: ${themeColor(bucketTone(bucket), intensity)}" data-heat-origin="${escapeHtml(origin)}" data-heat-bucket="${escapeHtml(bucket)}" title="${escapeHtml(origin)} · ${escapeHtml(bucket)}: ${formatNumber(cell.ids)} IDs, ${formatNumber(cell.parts)} peças" aria-label="${escapeHtml(origin)}, ${escapeHtml(bucket)}: ${formatNumber(cell.ids)} IDs"><strong>${formatNumber(cell.ids)}</strong><small>${formatNumber(cell.parts)} pç</small></button>`;
            }).join('');
            return `<div class="stock-heatmap-row-label"><span class="stock-heatmap-dot" style="background:${colorForOrigin(origin, origins.indexOf(origin))}"></span>${escapeHtml(origin)}</div>${cells}<div class="stock-heatmap-total">${formatNumber(rowTotal)}</div>`;
        }).join('');
        const footer = `<div class="stock-heatmap-row-label stock-heatmap-foot">Total</div>${buckets.map((bucket) => `<div class="stock-heatmap-total stock-heatmap-foot">${formatNumber(totals.get(bucket) || 0)}</div>`).join('')}<div class="stock-heatmap-total stock-heatmap-foot">${formatNumber(items.length)}</div>`;
        elements.agingHeatmap.style.setProperty('--heat-cols', String(buckets.length));
        elements.agingHeatmap.innerHTML = header + rows + footer;
    }

    function renderCohortChart(items) {
        destroyChart('cohort');
        if (!elements.cohortChart) return;
        const months = [];
        const current = currentMonthKey();
        const [year, month] = current.split('-').map(Number);
        for (let offset = 11; offset >= 0; offset -= 1) {
            const date = new Date(year, month - 1 - offset, 1);
            months.push(`${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}`);
        }
        const olderKey = 'anteriores';
        const keys = [olderKey, ...months];
        const origins = orderedValues(Array.from(new Set(items.map((item) => item.origem || 'SEM ORIGEM'))), ORIGIN_ORDER);
        const data = new Map(origins.map((origin) => [origin, new Map(keys.map((key) => [key, 0]))]));
        items.forEach((item) => {
            const entry = String(item?.entry_month || '').trim();
            if (!entry) return;
            const key = entry < months[0] ? olderKey : entry;
            const row = data.get(item.origem || 'SEM ORIGEM');
            if (row && row.has(key)) row.set(key, row.get(key) + Math.max(Number(item?.qtde || 0), 0));
        });
        charts.cohort = new Chart(elements.cohortChart, applyChartTheme({
            type: 'bar',
            data: {
                labels: keys.map((key) => (key === olderKey ? 'Anteriores' : formatMonthLabel(key))),
                datasets: origins.map((origin, index) => ({
                    label: origin,
                    data: keys.map((key) => data.get(origin).get(key)),
                    backgroundColor: colorForOrigin(origin, index),
                    stack: 'estoque',
                    qappPreserveColors: true,
                })),
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                interaction: { mode: 'index', intersect: false },
                plugins: {
                    legend: { position: 'bottom', labels: { usePointStyle: true, boxWidth: 8, padding: 14 } },
                    tooltip: {
                        callbacks: {
                            label: (context) => `${context.dataset.label}: ${formatNumber(context.parsed.y || 0)} peças`,
                            footer: (entries) => `Total: ${formatNumber(entries.reduce((sum, entry) => sum + Number(entry.parsed.y || 0), 0))} peças`,
                        },
                    },
                },
                scales: {
                    x: { stacked: true, grid: { display: false } },
                    y: { stacked: true, beginAtZero: true, ticks: { precision: 0 }, grid: { color: gridColor() }, title: { display: true, text: 'Peças em estoque' } },
                },
            },
        }));
    }

    function renderOriginChart(items) {
        const series = buildSeries(items, (item) => item.origem || 'SEM ORIGEM', () => 1, ORIGIN_ORDER);
        renderHorizontalBarChart('origin', elements.originChart, series, {
            filterKind: 'origin',
            unitLabel: "ID's",
            colors: series.labels.map((label, index) => colorForOrigin(label, index)),
        });
    }

    function renderStatusChart(items) {
        const series = buildSeries(items, (item) => item.status_ap || 'N/A', (item) => Number(item.qtde || 0), STATUS_AP_ORDER);
        renderHorizontalBarChart('status', elements.statusChart, series, {
            filterKind: 'statusAp',
            unitLabel: 'pecas',
            colors: series.labels.map((label, index) => colorForStatus(label, index)),
        });
    }

    function renderValidationChart(items) {
        const series = buildSeries(items, (item) => item.validacao || 'OK', (item) => Number(item.qtde || 0), VALIDATION_ORDER);
        renderHorizontalBarChart('validation', elements.validationChart, series, {
            filterKind: 'validation',
            unitLabel: 'pecas',
            colors: series.labels.map((label, index) => colorForValidation(label, index)),
        });
    }

    function renderAgingChart(items) {
        const counters = new Map();
        AGING_ORDER.forEach((label) => counters.set(label, { ids: 0, componentes: 0 }));

        items.forEach((item) => {
            const bucket = String(item?.aging_bucket || 'Sem Aging').trim() || 'Sem Aging';
            if (!counters.has(bucket)) {
                counters.set(bucket, { ids: 0, componentes: 0 });
            }
            const entry = counters.get(bucket);
            if (!entry) return;
            if (normalizeToken(item?.grupo_aging) === normalizeToken('Componentes')) {
                entry.componentes += 1;
            } else {
                entry.ids += 1;
            }
        });

        const labels = Array.from(counters.keys()).filter((label) => {
            const entry = counters.get(label);
            return Boolean(entry) && (entry.ids > 0 || entry.componentes > 0 || label === 'Sem Aging');
        });
        const safeLabels = labels.length ? labels : ['Sem Aging'];
        const idsValues = safeLabels.map((label) => counters.get(label)?.ids || 0);
        const componentValues = safeLabels.map((label) => counters.get(label)?.componentes || 0);

        destroyChart('aging');
        if (!elements.agingChart) return;

        charts.aging = new Chart(elements.agingChart, applyChartTheme({
            type: 'bar',
            data: {
                labels: safeLabels,
                datasets: [
                    {
                        label: "ID's",
                        data: idsValues,
                        backgroundColor: themeColor('--p'),
                        borderRadius: 10,
                    },
                    {
                        label: 'Componentes',
                        data: componentValues,
                        backgroundColor: themeColor('--wa'),
                        borderRadius: 10,
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                interaction: {
                    mode: 'index',
                    intersect: false,
                },
                onClick(_event, elementsAtEvent, chart) {
                    const segment = Array.isArray(elementsAtEvent) ? elementsAtEvent[0] : null;
                    if (!segment) return;
                    const label = chart?.data?.labels?.[segment.index];
                    toggleSelectFilter('agingBucket', label);
                },
                plugins: {
                    legend: {
                        position: 'top',
                        labels: {
                            usePointStyle: true,
                            pointStyle: 'rectRounded',
                            boxWidth: 12,
                            padding: 18,
                        },
                    },
                    tooltip: {
                        callbacks: {
                            label(context) {
                                return `${context.dataset.label}: ${formatNumber(context.parsed.y || context.parsed)} registros`;
                            },
                        },
                    },
                },
                scales: {
                    x: {
                        grid: {
                            display: false,
                        },
                    },
                    y: {
                        beginAtZero: true,
                        stacked: false,
                        grid: {
                            color: gridColor(),
                        },
                        ticks: {
                            precision: 0,
                        },
                    },
                },
            },
        }));
    }

    function renderParetoChart(items) {
        destroyChart('pareto');
        if (!elements.paretoChart) return;

        const aggregation = new Map();
        (items || []).forEach((item) => {
            const partNumber = String(item?.part_number || '').trim();
            if (!partNumber) return;
            const partName = String(item?.part_name || '').trim();
            const quantity = Math.max(Number(item?.qtde || 0), 0);
            const key = normalizeToken(partNumber);
            if (!aggregation.has(key)) {
                aggregation.set(key, { partNumber, partName, quantity: 0, ids: 0 });
            }
            const entry = aggregation.get(key);
            if (!entry) return;
            entry.quantity += quantity;
            entry.ids += 1;
            if (partName.length > entry.partName.length) entry.partName = partName;
        });

        const allRows = Array.from(aggregation.values())
            .filter((entry) => entry.quantity > 0)
            .sort((left, right) => (right.quantity - left.quantity) || compareText(left.partNumber, right.partNumber));
        const totalQuantity = allRows.reduce((sum, entry) => sum + entry.quantity, 0);
        const rows = allRows.slice(0, 12);
        let runningTotal = 0;
        const cumulative = rows.map((entry) => {
            runningTotal += entry.quantity;
            return totalQuantity > 0 ? Number(((runningTotal / totalQuantity) * 100).toFixed(1)) : 0;
        });

        const safeRows = rows.length ? rows : [{ partNumber: 'Sem dados', partName: '', quantity: 0, ids: 0 }];
        const labels = safeRows.map((entry) => entry.partNumber);
        const quantities = safeRows.map((entry) => entry.quantity);
        const safeCumulative = rows.length ? cumulative : [0];
        const maxQuantity = Math.max(...quantities, 0);

        const valueLabelPlugin = {
            id: 'stockParetoValueLabels',
            afterDatasetsDraw(chart) {
                const meta = chart.getDatasetMeta(0);
                const values = chart.data.datasets[0]?.data || [];
                const context = chart.ctx;
                context.save();
                context.fillStyle = getComputedStyle(root).color || '#334155';
                context.font = '600 11px sans-serif';
                context.textAlign = 'center';
                context.textBaseline = 'bottom';
                meta.data.forEach((bar, index) => {
                    const value = Number(values[index] || 0);
                    if (value <= 0) return;
                    context.fillText(formatNumber(value), bar.x, Math.max(bar.y - 6, chart.chartArea.top + 12));
                });
                context.restore();
            },
        };

        charts.pareto = new Chart(elements.paretoChart, applyChartTheme({
            type: 'bar',
            data: {
                labels,
                datasets: [
                    {
                        type: 'bar',
                        label: 'Quantidade',
                        data: quantities,
                        backgroundColor: quantities.map((_value, index) => (
                            index < 3 ? themeColor('--p') : themeColor('--p', .55)
                        )),
                        borderRadius: 7,
                        borderSkipped: false,
                        yAxisID: 'y',
                        order: 2,
                    },
                    {
                        type: 'line',
                        label: '% acumulado',
                        data: safeCumulative,
                        borderColor: themeColor('--er'),
                        backgroundColor: themeColor('--er'),
                        borderWidth: 2,
                        pointRadius: 3,
                        pointHoverRadius: 5,
                        tension: 0.2,
                        yAxisID: 'y1',
                        order: 1,
                    },
                ],
            },
            plugins: [valueLabelPlugin],
            options: {
                responsive: true,
                maintainAspectRatio: false,
                layout: { padding: { top: 18 } },
                interaction: { mode: 'index', intersect: false },
                onClick(_event, elementsAtEvent) {
                    const segment = Array.isArray(elementsAtEvent) ? elementsAtEvent[0] : null;
                    const entry = rows[segment?.index];
                    if (!entry || !elements.filterSearch) return;
                    elements.filterSearch.value = entry.partNumber;
                    currentPage = 1;
                    applyState();
                    notify('info', `Filtro aplicado ao PN ${entry.partNumber}.`);
                },
                plugins: {
                    legend: {
                        position: 'top',
                        labels: { usePointStyle: true, boxWidth: 10, padding: 18 },
                    },
                    tooltip: {
                        callbacks: {
                            title(contexts) {
                                const entry = safeRows[contexts?.[0]?.dataIndex];
                                return [entry?.partNumber || '-', entry?.partName || ''].filter(Boolean);
                            },
                            label(context) {
                                const entry = safeRows[context.dataIndex] || {};
                                if (context.dataset.yAxisID === 'y1') {
                                    return `% acumulado: ${Number(context.parsed.y || 0).toLocaleString('pt-BR')}%`;
                                }
                                return `Quantidade: ${formatNumber(context.parsed.y || 0)} em ${formatNumber(entry.ids || 0)} ID(s)`;
                            },
                        },
                    },
                },
                scales: {
                    x: {
                        grid: { display: false },
                        ticks: { maxRotation: 38, minRotation: 0, autoSkip: false },
                        title: { display: true, text: 'Part Number' },
                    },
                    y: {
                        beginAtZero: true,
                        suggestedMax: maxQuantity > 0 ? maxQuantity * 1.12 : 1,
                        grid: { color: gridColor() },
                        ticks: { precision: 0 },
                        title: { display: true, text: 'Quantidade de pecas' },
                    },
                    y1: {
                        beginAtZero: true,
                        min: 0,
                        max: 100,
                        position: 'right',
                        grid: { drawOnChartArea: false },
                        ticks: { callback: (value) => `${value}%` },
                        title: { display: true, text: '% acumulado' },
                    },
                },
            },
        }));
    }

    function renderHorizontalBarChart(chartKey, canvas, series, options) {
        destroyChart(chartKey);
        if (!canvas) return;

        const labels = series.labels.length ? series.labels : ['Sem dados'];
        const values = series.values.length ? series.values : [0];
        const colors = series.labels.length ? options.colors : [themeColor('--bc', .15)];

        const total = values.reduce((sum, value) => sum + Number(value || 0), 0);
        const valueLabels = {
            id: `stockValueLabels-${chartKey}`,
            afterDatasetsDraw(chart) {
                const meta = chart.getDatasetMeta(0);
                const context = chart.ctx;
                context.save();
                context.fillStyle = themeColor('--bc', .75);
                context.font = '600 11px sans-serif';
                context.textBaseline = 'middle';
                meta.data.forEach((bar, index) => {
                    const value = Number(values[index] || 0);
                    if (!value) return;
                    const text = `${formatNumber(value)} · ${formatPercent(value, total)}`;
                    const width = context.measureText(text).width;
                    const inside = bar.x - chart.chartArea.left > width + 16;
                    context.textAlign = inside ? 'right' : 'left';
                    context.fillStyle = inside ? '#fff' : themeColor('--bc', .75);
                    context.fillText(text, inside ? bar.x - 8 : bar.x + 6, bar.y);
                });
                context.restore();
            },
        };
        charts[chartKey] = new Chart(canvas, applyChartTheme({
            type: 'bar',
            plugins: [valueLabels],
            data: {
                labels,
                datasets: [
                    {
                        data: values,
                        backgroundColor: colors,
                        borderRadius: 12,
                        borderSkipped: false,
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                indexAxis: 'y',
                onClick(_event, elementsAtEvent, chart) {
                    const segment = Array.isArray(elementsAtEvent) ? elementsAtEvent[0] : null;
                    if (!segment) return;
                    const label = chart?.data?.labels?.[segment.index];
                    toggleSelectFilter(options.filterKind, label);
                },
                plugins: {
                    legend: {
                        display: false,
                    },
                    tooltip: {
                        callbacks: {
                            label(context) {
                                return `${context.label}: ${formatNumber(context.parsed.x || context.parsed)} ${options.unitLabel}`;
                            },
                        },
                    },
                },
                scales: {
                    x: {
                        beginAtZero: true,
                        grid: {
                            color: gridColor(),
                        },
                        ticks: {
                            precision: 0,
                        },
                    },
                    y: {
                        grid: {
                            display: false,
                        },
                    },
                },
            },
        }));
    }

    function applyChartTheme(config) {
        const themed = window.QAPPChartTheme ? window.QAPPChartTheme.apply(config) : config;
        // Filtering and switching views should not animate values from zero.
        themed.options = { ...themed.options, animation: false };
        themed.data.datasets.forEach(dataset => {
            if ((dataset.type || themed.type) === 'bar') {
                dataset.borderRadius = 4;
                dataset.maxBarThickness = 38;
            }
        });
        return themed;
    }

    function buildSeries(items, labelGetter, valueGetter, preferredOrder) {
        const counter = new Map();
        items.forEach((item) => {
            const label = String(labelGetter(item) || '').trim() || 'Sem dados';
            const nextValue = Number(valueGetter(item) || 0);
            counter.set(label, (counter.get(label) || 0) + nextValue);
        });

        const orderedLabels = [];
        preferredOrder.forEach((label) => {
            const match = Array.from(counter.keys()).find((value) => normalizeToken(value) === normalizeToken(label));
            if (match && !orderedLabels.includes(match) && Number(counter.get(match) || 0) > 0) {
                orderedLabels.push(match);
            }
        });

        Array.from(counter.keys())
            .filter((label) => !orderedLabels.includes(label) && Number(counter.get(label) || 0) > 0)
            .sort((left, right) => {
                const diff = Number(counter.get(right) || 0) - Number(counter.get(left) || 0);
                return diff || left.localeCompare(right, 'pt-BR', { sensitivity: 'base' });
            })
            .forEach((label) => orderedLabels.push(label));

        return {
            labels: orderedLabels,
            values: orderedLabels.map((label) => Number(counter.get(label) || 0)),
        };
    }

    function renderInsights(items) {
        renderCriticalQueue(items);
    }


    function renderCriticalQueue(items) {
        if (!elements.criticalList) return;
        const rows = items
            .filter((item) => resolveAging(item) >= 61)
            .sort((left, right) => compareRows(left, right, 'aging_desc'))
            .slice(0, 5);

        if (!rows.length) {
            elements.criticalList.innerHTML = '<div class="stock-empty">Nenhum ID acima de 60 dias neste recorte.</div>';
            return;
        }

        elements.criticalList.innerHTML = rows.map((item) => `
            <div class="stock-critical-item">
              <div class="stock-critical-title"><span class="stock-muted">${escapeHtml(item.bqr || item.id || '-')}</span><strong>${formatNumber(resolveAging(item))} d</strong></div>
              <p class="font-semibold">${escapeHtml(item.part_number || '-')}</p>
              <p>${escapeHtml(item.part_name || '-')}</p>
              <p class="stock-muted">${escapeHtml(item.endereco || '-')} · ${formatNumber(item.qtde || 0)} pe\u00e7as · ${escapeHtml(item.status_ap || 'N/A')}</p>
            </div>
        `).join('');
    }

    function renderActiveFilters(filters) {
        if (!elements.activeFilters) return;
        const chips = [];

        pushFilterChip(chips, 'search', 'Busca', filters.search);
        pushFilterChip(chips, 'origin', 'Origem', filters.origin);
        pushFilterChip(chips, 'validation', 'Validacao', filters.validation);
        pushFilterChip(chips, 'statusAp', 'Status AP', filters.statusAp);
        pushFilterChip(chips, 'agingBucket', 'Aging', filters.agingBucket);
        pushFilterChip(chips, 'agingGroup', 'Grupo', filters.agingGroup);
        pushFilterChip(chips, 'statusRegistro', 'Registro', filters.statusRegistro);
        pushFilterChip(chips, 'coletado', 'Coleta', filters.coletado);
        pushFilterChip(chips, 'area', 'Área', filters.area);
        pushFilterChip(chips, 'tableSearch', 'Tabela', filters.tableSearch);

        filters.quickFilters.forEach((key) => {
            const label = QUICK_FILTER_LABELS[key] || key;
            chips.push(`
                <button type="button" class="stock-chip is-quick" data-clear-quick="${escapeHtml(key)}">
                  ${escapeHtml(label)}
                  <i class="bi bi-x-lg text-[10px]"></i>
                </button>
            `);
        });

        if (!chips.length) {
            elements.activeFilters.innerHTML = '';
            return;
        }

        elements.activeFilters.innerHTML = chips.join('');
    }

    function pushFilterChip(target, fieldName, label, value) {
        const text = String(value || '').trim();
        if (!text) return;
        target.push(`
            <button type="button" class="stock-chip" data-clear-filter="${escapeHtml(fieldName)}">
              ${escapeHtml(label)}: ${escapeHtml(text)}
              <i class="bi bi-x-lg text-[10px]"></i>
            </button>
        `);
    }

    function updateActiveFilterCount(filters) {
        if (!elements.activeFilterCount) return;
        const count = [
            filters.search,
            filters.origin,
            filters.validation,
            filters.statusAp,
            filters.agingBucket,
            filters.agingGroup,
            filters.statusRegistro,
            filters.coletado,
            filters.area,
            filters.tableSearch,
            ...filters.quickFilters,
        ].filter((value) => String(value || '').trim()).length;

        elements.activeFilterCount.textContent = formatNumber(count);
        elements.activeFilterCount.setAttribute('aria-label', `${count} filtros ativos`);
        if (elements.clearAllButton) elements.clearAllButton.hidden = count === 0;
    }

    function updateQuickCounts(items) {
        const counters = {
            pending: items.filter((item) => isPending(item)).length,
            critical: items.filter((item) => resolveAging(item) >= 61).length,
            cancelled: items.filter((item) => isCancelled(item)).length,
            not_collected: items.filter((item) => isNotCollected(item)).length,
            no_origin: items.filter((item) => normalizeToken(item?.origem) === normalizeToken('SEM ORIGEM')).length,
        };

        Object.entries(elements.quickCounts).forEach(([key, element]) => {
            if (!element) return;
            element.textContent = formatNumber(counters[key] || 0);
        });
    }

    function updateQuickButtons() {
        quickButtons.forEach((button) => {
            const key = String(button.dataset.quickFilter || '').trim();
            const active = activeQuickFilters.has(key);
            button.classList.toggle('is-active', active);
            button.setAttribute('aria-pressed', String(active));
        });
    }

    function renderTable(items, dashboardTotal) {
        if (!elements.tbody) return;
        const pageSize = resolvePageSize();
        const totalItems = items.length;
        const totalPages = pageSize === 0 ? 1 : Math.max(Math.ceil(totalItems / pageSize), 1);
        currentPage = Math.max(1, Math.min(currentPage, totalPages));

        const startIndex = pageSize === 0 ? 0 : (currentPage - 1) * pageSize;
        const visibleItems = pageSize === 0 ? items : items.slice(startIndex, startIndex + pageSize);

        if (!visibleItems.length) {
            elements.tbody.innerHTML = `
                <tr>
                  <td colspan="13" class="stock-empty-cell">Nenhum registro encontrado para o recorte atual.</td>
                </tr>
            `;
        } else {
            elements.tbody.innerHTML = visibleItems.map((item) => `
                <tr class="${isCancelled(item) ? 'is-cancelled' : resolveAging(item) >= 61 ? 'is-critical' : ''}">
                  <td class="whitespace-nowrap align-top">
                    <div class="space-y-1">
                      <p class="font-mono text-xs font-semibold">${escapeHtml(item.bqr || item.id || '-')}</p>
                      <p class="text-[11px] text-base-content/55">ID ${escapeHtml(item.id || '-')}</p>
                    </div>
                  </td>
                  <td class="align-top">${badge(item.origem || 'SEM ORIGEM', 'origin')}</td>
                  <td class="whitespace-nowrap align-top">${escapeHtml(item.endereco || '-')}</td>
                  <td class="whitespace-nowrap align-top"><p class="font-mono text-xs">${escapeHtml(item.part_number || '-')}</p><p class="stock-table-model">${escapeHtml([item.marca, item.modelo].filter(Boolean).join(' · ') || 'Modelo não informado')}</p></td>
                  <td class="align-top max-w-[280px] truncate" title="${escapeHtml(item.part_name || '')}">${escapeHtml(item.part_name || '-')}</td>
                  <td class="whitespace-nowrap align-top text-right font-semibold">${formatNumber(item.qtde || 0)}</td>
                  <td class="whitespace-nowrap align-top">${escapeHtml(formatDate(item.data_coleta) || '-')}</td>
                  <td class="whitespace-nowrap align-top text-right">${agingBadge(resolveAging(item))}</td>
                  <td class="whitespace-nowrap align-top">${badge(item.grupo_aging || '-', 'group')}</td>
                  <td class="align-top">${badge(item.status_ap || '-', 'status')}</td>
                  <td class="align-top">${badge(item.validacao || '-', 'validation')}</td>
                  <td class="align-top">${badge(item.status_label || item.status_registro || '-', 'record')}</td>
                  <td class="whitespace-nowrap align-top">${escapeHtml(formatDateTime(item.updated_at) || '-')}</td>
                </tr>
            `).join('');
        }

        if (elements.tableCount) {
            elements.tableCount.textContent = `${formatNumber(totalItems)} de ${formatNumber(dashboardTotal)} registros`;
        }

        renderPagination(totalItems, startIndex, visibleItems.length, totalPages);
    }

    function renderPagination(totalItems, startIndex, visibleCount, totalPages) {
        if (elements.paginationSummary) {
            if (!totalItems) {
                elements.paginationSummary.textContent = 'Mostrando 0 de 0 registros';
            } else {
                const start = startIndex + 1;
                const end = startIndex + visibleCount;
                elements.paginationSummary.textContent = `Mostrando ${formatNumber(start)}-${formatNumber(end)} de ${formatNumber(totalItems)} registros`;
            }
        }

        if (elements.pageInfo) {
            elements.pageInfo.textContent = `Pagina ${formatNumber(Math.min(currentPage, totalPages))} de ${formatNumber(totalPages)}`;
        }

        const allMode = resolvePageSize() === 0;
        elements.pagePrev?.toggleAttribute('disabled', !totalItems || allMode || currentPage <= 1);
        elements.pageNext?.toggleAttribute('disabled', !totalItems || allMode || currentPage >= totalPages);
    }

    function resolvePageSize() {
        const rawValue = String(elements.pageSize?.value || '50').trim().toLowerCase();
        if (rawValue === 'all') return 0;
        const numeric = Number(rawValue);
        if (!Number.isFinite(numeric) || numeric <= 0) return 50;
        return numeric;
    }

    function setGeneratedAt(value) {
        if (!elements.heroGenerated) return;
        elements.heroGenerated.textContent = value ? `Base atualizada em ${value}` : 'Aguardando leitura';
    }

    function setStatusLine(metrics, dashboardCount, tableCount, filters) {
        if (!elements.statusLine) return;
        const filterCount = [
            filters.search,
            filters.origin,
            filters.validation,
            filters.statusAp,
            filters.agingBucket,
            filters.agingGroup,
            filters.statusRegistro,
            filters.coletado,
            filters.area,
            filters.tableSearch,
            ...filters.quickFilters,
        ].filter((value) => String(value || '').trim()).length;

        const fragments = [filterCount > 0 ? 'Estoque filtrado' : 'Estoque completo'];
        if (filterCount > 0) {
            fragments.push(`${formatNumber(filterCount)} filtros ativos`);
        }
        elements.statusLine.textContent = fragments.join(' · ');
    }

    function setLoadingState(isLoading) {
        root.setAttribute('aria-busy', String(isLoading));
        elements.refreshButton?.classList.toggle('loading', isLoading);
        elements.refreshButton?.toggleAttribute('disabled', isLoading);
        elements.exportButton?.toggleAttribute('disabled', isLoading);
        elements.clearAllButton?.toggleAttribute('disabled', isLoading);
        if (isLoading && elements.statusLine) {
            elements.statusLine.textContent = 'Atualizando leitura do estoque...';
        }
    }

    function renderError(error) {
        root.dataset.loadState = 'error';
        const message = error instanceof Error ? error.message : 'Falha ao carregar o dashboard.';
        rawItems = [];
        filteredItems = [];
        disposalMonths = [];
        renderDisposalChart();
        if (elements.disposalMonth) elements.disposalMonth.innerHTML = '';
        if (elements.monthlyControls) elements.monthlyControls.innerHTML = '<p class="stock-empty">Dados mensais indisponiveis. Atualize para tentar novamente.</p>';
        if (elements.monthlySummary) elements.monthlySummary.textContent = 'Falha na leitura';
        Object.keys(charts).forEach((key) => destroyChart(key));

        if (elements.statusLine) elements.statusLine.textContent = message;
        if (elements.heroGenerated) elements.heroGenerated.textContent = 'Falha na leitura';
        if (elements.activeFilters) elements.activeFilters.innerHTML = '<span class="text-sm text-error">Nao foi possivel carregar os filtros.</span>';
        if (elements.criticalList) elements.criticalList.innerHTML = `<div class="py-4 text-sm text-error">${escapeHtml(message)}</div>`;
        if (elements.tbody) {
            elements.tbody.innerHTML = `
                <tr>
                  <td colspan="13" class="py-10 text-center text-error">${escapeHtml(message)}</td>
                </tr>
            `;
        }
        renderSummary({
            totalIds: 0,
            okCount: 0,
            totalParts: 0,
            componentRows: 0,
            avgAging: null,
            criticalCount: 0,
            maxAging: null,
            pendingCount: 0,
            notCollectedCount: 0,
            cancelledCount: 0,
        });
        if (elements.tableCount) elements.tableCount.textContent = '0 registros';
        if (elements.paginationSummary) elements.paginationSummary.textContent = 'Mostrando 0 de 0 registros';
        if (elements.pageInfo) elements.pageInfo.textContent = 'Pagina 1 de 1';
    }

    function setFilterPanelCollapsed(isCollapsed) {
        isFilterPanelCollapsed = Boolean(isCollapsed);
        elements.filterPanel?.classList.toggle('hidden', isFilterPanelCollapsed);
        elements.filterPanelToggle?.setAttribute('aria-expanded', isFilterPanelCollapsed ? 'false' : 'true');
        if (elements.filterPanelToggleLabel) {
            elements.filterPanelToggleLabel.textContent = isFilterPanelCollapsed ? 'Mais filtros' : 'Menos filtros';
        }
        if (elements.filterPanelToggleIcon) {
            elements.filterPanelToggleIcon.classList.toggle('bi-chevron-down', isFilterPanelCollapsed);
            elements.filterPanelToggleIcon.classList.toggle('bi-chevron-up', !isFilterPanelCollapsed);
        }
    }

    function setCarouselIndex(nextIndex) {
        if (!carouselSlides.length) return;
        const safeIndex = Math.max(0, Math.min(Number(nextIndex || 0), carouselSlides.length - 1));
        if (safeIndex === currentCarouselIndex) return;
        currentCarouselIndex = safeIndex;
        updateCarousel();
    }

    function configureTabs(buttons, slides, prefix, select) {
        buttons.forEach((button, index) => {
            button.id = `${prefix}-tab-${index}`;
            button.setAttribute('aria-controls', `${prefix}-panel-${index}`);
            slides[index].id = `${prefix}-panel-${index}`;
            slides[index].setAttribute('role', 'tabpanel');
            slides[index].setAttribute('aria-labelledby', button.id);
            button.addEventListener('keydown', (event) => {
                let next;
                if (event.key === 'ArrowRight') next = (index + 1) % buttons.length;
                if (event.key === 'ArrowLeft') next = (index - 1 + buttons.length) % buttons.length;
                if (event.key === 'Home') next = 0;
                if (event.key === 'End') next = buttons.length - 1;
                if (next === undefined) return;
                event.preventDefault();
                select(next);
                buttons[next].focus();
            });
        });
    }

    function updateCarousel() {
        if (elements.carouselTrack) {
            elements.carouselTrack.style.transform = 'none';
        }
        carouselSlides.forEach((slide, index) => {
            slide.hidden = index !== currentCarouselIndex;
            slide.inert = index !== currentCarouselIndex;
        });

        if (elements.carouselCurrent) {
            elements.carouselCurrent.textContent = CAROUSEL_LABELS[currentCarouselIndex] || `Slide ${currentCarouselIndex + 1}`;
        }

        elements.carouselPrev?.toggleAttribute('disabled', currentCarouselIndex <= 0);
        elements.carouselNext?.toggleAttribute('disabled', currentCarouselIndex >= carouselSlides.length - 1);

        carouselDots.forEach((button, index) => {
            const isActive = index === currentCarouselIndex;
            button.classList.toggle('tab-active', isActive);
            button.setAttribute('aria-selected', isActive ? 'true' : 'false');
            button.setAttribute('role', 'tab');
            button.tabIndex = isActive ? 0 : -1;
        });

        window.requestAnimationFrame(() => {
            resizeAllCharts();
        });
        syncUrlState();
    }


    function resizeAllCharts() {
        Object.values(charts).forEach((chart) => {
            if (chart && typeof chart.resize === 'function') {
                chart.resize();
            }
        });
    }

    async function exportCurrentView() {
        const tableItems = filterTableItems(filteredItems, String(elements.tableSearch?.value || '').trim());
        if (!tableItems.length) {
            notify('warning', 'Nao ha dados para exportar na visao atual.');
            return;
        }
        if (!exportUrl) {
            notify('error', 'Rota de exportacao indisponivel.');
            return;
        }

        const filters = readFilters();
        const params = new URLSearchParams();
        const mapping = {
            search: filters.search,
            origin: filters.origin,
            validation: filters.validation,
            status_ap: filters.statusAp,
            aging_bucket: filters.agingBucket,
            aging_group: filters.agingGroup,
            status_registro: filters.statusRegistro,
            coletado: filters.coletado,
            table_search: filters.tableSearch,
            sort: filters.sortMode,
            quick_filters: filters.quickFilters.join(','),
        };
        Object.entries(mapping).forEach(([key, value]) => {
            const text = String(value || '').trim();
            if (text) params.set(key, text);
        });

        elements.exportButton?.toggleAttribute('disabled', true);
        elements.exportButton?.classList.add('loading');
        try {
            const response = await fetch(`${exportUrl}?${params.toString()}`, {
                headers: { 'X-Requested-With': 'XMLHttpRequest' },
            });
            if (!response.ok) {
                const payload = await response.json().catch(() => ({}));
                throw new Error(payload?.error || 'Falha ao gerar o XLSX.');
            }
            const blob = await response.blob();
            const url = URL.createObjectURL(blob);
            const link = document.createElement('a');
            const disposition = String(response.headers.get('content-disposition') || '');
            const fileMatch = disposition.match(/filename\*?=(?:UTF-8''|\")?([^\";]+)/i);
            link.href = url;
            link.download = fileMatch ? decodeURIComponent(fileMatch[1].replace(/\"/g, '')) : `dashboard-estoque-${buildFileStamp()}.xlsx`;
            document.body.appendChild(link);
            link.click();
            link.remove();
            URL.revokeObjectURL(url);
            notify('success', `${formatNumber(tableItems.length)} registros exportados em XLSX.`);
        } catch (error) {
            notify('error', error instanceof Error ? error.message : 'Falha ao exportar XLSX.');
        } finally {
            elements.exportButton?.toggleAttribute('disabled', false);
            elements.exportButton?.classList.remove('loading');
        }
    }

    function toggleSelectFilter(filterKind, label) {
        const text = String(label || '').trim();
        if (!text || text === 'Sem dados') return;

        const mapping = {
            origin: elements.filterOrigin,
            statusAp: elements.filterStatusAp,
            validation: elements.filterValidation,
            agingBucket: elements.filterAgingBucket,
        };

        const select = mapping[filterKind];
        if (!select) return;
        select.value = select.value === text ? '' : text;
        currentPage = 1;
        applyState();
    }

    function destroyChart(chartKey) {
        const chart = charts[chartKey];
        if (chart) {
            chart.destroy();
            charts[chartKey] = null;
        }
    }

    function isPending(item) {
        return normalizeToken(item?.validacao).includes('PENDENTES');
    }

    function isNotCollected(item) {
        return normalizeToken(item?.coletado) !== 'SIM' || normalizeToken(item?.validacao) === normalizeToken('Nao Coletado');
    }

    function isCancelled(item) {
        return normalizeToken(item?.status_label || item?.status_registro) === normalizeToken('Cancelado');
    }

    function resolveAging(item) {
        const numeric = Number(item?.aging_days);
        return Number.isFinite(numeric) ? numeric : -1;
    }

    function compareNumber(left, right) {
        const a = Number.isFinite(Number(left)) ? Number(left) : Number.NEGATIVE_INFINITY;
        const b = Number.isFinite(Number(right)) ? Number(right) : Number.NEGATIVE_INFINITY;
        if (a === b) return 0;
        return a < b ? -1 : 1;
    }

    function compareText(left, right) {
        return String(left || '').localeCompare(String(right || ''), 'pt-BR', { sensitivity: 'base' });
    }

    // Cores derivadas do tema DaisyUI ativo (convertidas para rgb: o Chart.js não lê oklch).
    const themeColorCache = new Map();
    let themeColorKey = '';
    function themeColor(channel, alpha = 1) {
        const theme = document.documentElement.getAttribute('data-theme') || '';
        if (theme !== themeColorKey) {
            themeColorCache.clear();
            themeColorKey = theme;
        }
        const cacheKey = `${channel}|${alpha}`;
        if (themeColorCache.has(cacheKey)) return themeColorCache.get(cacheKey);
        const probe = document.createElement('span');
        probe.style.display = 'none';
        probe.style.color = `oklch(var(${channel}) / ${alpha})`;
        root.appendChild(probe);
        const resolved = getComputedStyle(probe).color;
        probe.remove();
        const canvas = document.createElement('canvas');
        canvas.width = canvas.height = 1;
        const context = canvas.getContext('2d', { willReadFrequently: true });
        context.fillStyle = '#000';
        context.fillStyle = resolved;
        context.fillRect(0, 0, 1, 1);
        const [r, g, b, a] = context.getImageData(0, 0, 1, 1).data;
        const value = `rgba(${r}, ${g}, ${b}, ${Math.round((a / 255) * 100) / 100})`;
        themeColorCache.set(cacheKey, value);
        return value;
    }

    function themeSeries(index) {
        const channels = ['--p', '--in', '--s', '--a', '--wa', '--su', '--er', '--n'];
        return themeColor(channels[index % channels.length], index >= channels.length ? .6 : 1);
    }

    function gridColor() {
        return themeColor('--bc', .12);
    }

    function colorForOrigin(label, index) {
        const token = normalizeToken(label);
        if (token === normalizeToken('REPOSICAO')) return themeColor('--p');
        if (token === normalizeToken('LOGISTICA')) return themeColor('--in');
        if (token === normalizeToken('SUB-PARTS')) return themeColor('--s');
        if (token === normalizeToken('MOVIMENTACAO')) return themeColor('--a');
        if (token === normalizeToken('COMPONENTE')) return themeColor('--wa');
        if (token === normalizeToken('NACIONAL')) return themeColor('--su');
        if (token === normalizeToken('SEM ORIGEM')) return themeColor('--bc', .35);
        return themeSeries(index);
    }

    function colorForStatus(label, index) {
        const token = normalizeToken(label);
        if (token === normalizeToken('AGREED')) return themeColor('--su');
        if (token === normalizeToken('PARA ENVIAR')) return themeColor('--wa');
        if (token === normalizeToken('ENVIADO')) return themeColor('--in');
        if (token === normalizeToken('RETURN')) return themeColor('--s');
        if (token === normalizeToken('REJECT')) return themeColor('--er');
        if (token === normalizeToken('CANCELADO') || token === normalizeToken('N/A')) return themeColor('--bc', .35);
        return themeSeries(index);
    }

    function colorForValidation(label, index) {
        const token = normalizeToken(label);
        if (token === normalizeToken('OK')) return themeColor('--su');
        if (token.includes('PENDENTES')) return themeColor('--er');
        if (token === normalizeToken('Nao Coletado')) return themeColor('--wa');
        if (token === normalizeToken('Descarte')) return themeColor('--bc', .4);
        return themeSeries(index);
    }

    function badge(label, kind) {
        const text = String(label || '-').trim() || '-';
        const normalized = normalizeToken(text);
        const classes = ['badge', 'badge-sm', 'font-semibold', 'border'];

        if (kind === 'validation') {
            if (normalized === normalizeToken('OK')) {
                classes.push('badge-success');
            } else if (normalized.includes('PENDENTES')) {
                classes.push('badge-error');
            } else if (normalized === normalizeToken('Nao Coletado')) {
                classes.push('badge-warning');
            } else if (normalized === normalizeToken('Descarte')) {
                classes.push('badge-neutral');
            } else {
                classes.push('badge-ghost');
            }
        } else if (kind === 'status') {
            if (normalized === normalizeToken('AGREED')) {
                classes.push('badge-success');
            } else if (normalized === normalizeToken('PARA ENVIAR') || normalized === normalizeToken('ENVIADO')) {
                classes.push('badge-warning');
            } else if (normalized === normalizeToken('RETURN')) {
                classes.push('badge-info');
            } else if (normalized === normalizeToken('REJECT') || normalized === normalizeToken('CANCELADO')) {
                classes.push('badge-error');
            } else {
                classes.push('badge-ghost');
            }
        } else if (kind === 'record') {
            if (normalized === normalizeToken('Cancelado')) {
                classes.push('badge-error');
            } else {
                classes.push('badge-success');
            }
        } else if (kind === 'group') {
            classes.push(normalized === normalizeToken('Componentes') ? 'badge-secondary' : 'badge-outline');
        } else {
            classes.push('badge-outline');
        }

        return `<span class="${classes.join(' ')}">${escapeHtml(text)}</span>`;
    }

    function currentMonthKey() {
        const now = new Date();
        return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`;
    }

    function formatMonthLabel(value) {
        const match = String(value || '').match(/^(\d{4})-(\d{2})$/);
        if (!match) return 'M\u00eas n\u00e3o informado';
        const date = new Date(Number(match[1]), Number(match[2]) - 1, 1);
        const label = date.toLocaleDateString('pt-BR', { month: 'long', year: 'numeric' });
        return label.charAt(0).toUpperCase() + label.slice(1);
    }

    function buildFileStamp() {
        const now = new Date();
        const year = now.getFullYear();
        const month = String(now.getMonth() + 1).padStart(2, '0');
        const day = String(now.getDate()).padStart(2, '0');
        const hour = String(now.getHours()).padStart(2, '0');
        const minute = String(now.getMinutes()).padStart(2, '0');
        return `${year}${month}${day}-${hour}${minute}`;
    }

    function csvEscape(value) {
        const text = String(value ?? '');
        if (!/[";\n]/.test(text)) return text;
        return `"${text.replace(/"/g, '""')}"`;
    }

    function notify(kind, message) {
        if (typeof window.showToast === 'function') {
            window.showToast(kind, message);
            return;
        }
        if (kind === 'error') {
            window.alert(message);
        }
    }

    function formatNumber(value) {
        const numeric = Number(value || 0);
        if (!Number.isFinite(numeric)) return '0';
        return Math.round(numeric).toLocaleString('pt-BR');
    }

    function formatPercent(part, total) {
        const numerator = Number(part || 0);
        const denominator = Number(total || 0);
        if (!denominator) return '0%';
        const percentage = (numerator / denominator) * 100;
        return `${percentage.toLocaleString('pt-BR', { maximumFractionDigits: percentage >= 10 ? 0 : 1 })}%`;
    }

    function formatDate(value) {
        const text = String(value || '').trim();
        if (!text) return '';
        const brMatch = text.match(/^(\d{1,2})[/-](\d{1,2})[/-](\d{4})(?:\s.*)?$/);
        if (brMatch) {
            const [, day, month, year] = brMatch;
            return `${day.padStart(2, '0')}/${month.padStart(2, '0')}/${year}`;
        }
        const isoMatch = text.match(/^(\d{4})[/-](\d{2})[/-](\d{2})(?:[T\s].*)?$/);
        if (isoMatch) {
            const [, year, month, day] = isoMatch;
            return `${day}/${month}/${year}`;
        }
        return text;
    }

    function formatDateTime(value) {
        const text = String(value || '').trim();
        if (!text) return '';
        const isoMatch = text.match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}:\d{2}:\d{2})(?:\.\d+)?$/);
        if (isoMatch) {
            const [, year, month, day, time] = isoMatch;
            return `${day}/${month}/${year} ${time}`;
        }
        const dateOnly = formatDate(text);
        return dateOnly || text;
    }

    function escapeHtml(value) {
        return String(value ?? '')
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#39;');
    }

    function normalizeSearch(value) {
        return String(value ?? '')
            .normalize('NFD')
            .replace(/[\u0300-\u036f]/g, '')
            .toLowerCase()
            .trim();
    }

    function normalizeToken(value) {
        return normalizeSearch(value).toUpperCase();
    }

    function debounce(callback, wait) {
        let timer = null;
        return (...args) => {
            window.clearTimeout(timer);
            timer = window.setTimeout(() => callback(...args), wait);
        };
    }
})();
