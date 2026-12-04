(function(){
  const fallout = {
    text: '#3df57a',
    textStrong: '#b8ffce',
    muted: '#25a855',
    grid: 'rgba(77, 255, 136, .16)',
    panel: '#020a04',
    panelRaised: '#05150a',
    border: '#1f8a46',
    // Fósforo em tons distintos + âmbar/laranja para atenção e erro (ordem semântica mantida).
    series: ['#4dff88', '#9dff4d', '#ffb641', '#4dffc3', '#25a855', '#ff9148', '#ff6a4d'],
  };

  function currentTheme(){
    return String(document.documentElement.getAttribute('data-theme') || 'light').toLowerCase();
  }

  function isFallout(){
    return currentTheme() === 'fallout';
  }

  function normalize(value){
    return String(value || '')
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .trim()
      .toLowerCase();
  }

  function semanticColor(label, index){
    const token = normalize(label);
    if (/conclu|tratad|aprovad|produ[cç][aã]o|ok\b|baixo/.test(token)) return fallout.series[0];
    if (/valid|enviad|andamento|moderad/.test(token)) return fallout.series[3];
    if (/improced|pendente|fase|phase|atrasad|alto/.test(token)) return fallout.series[2];
    if (/problema|aten[cç][aã]o|warning/.test(token)) return fallout.series[1];
    if (/sem trat|reprov|critico|crítico|erro|falha|ng\b|cancel/.test(token)) return fallout.series[6];
    if (/n[aã]o aval|sem dado|outro|obsolet/.test(token)) return fallout.series[4];
    return fallout.series[index % fallout.series.length];
  }

  function rgba(hex, alpha){
    const value = String(hex || '').replace('#', '');
    if (!/^[0-9a-f]{6}$/i.test(value)) return hex;
    const number = Number.parseInt(value, 16);
    return `rgba(${(number >> 16) & 255}, ${(number >> 8) & 255}, ${number & 255}, ${alpha})`;
  }

  function styleDataset(dataset, datasetIndex, labels, chartType){
    if (!dataset || dataset.qappPreserveColors) return;
    const type = dataset.type || chartType || 'bar';
    const label = dataset.label || '';
    const primary = semanticColor(label, datasetIndex);
    const isCircular = type === 'doughnut' || type === 'pie' || type === 'polarArea';
    const isLine = type === 'line';
    if (isCircular) {
      const values = Array.isArray(dataset.data) ? dataset.data : [];
      dataset.backgroundColor = values.map((_value, index) => semanticColor(labels[index], index));
      dataset.borderColor = fallout.panel;
      dataset.hoverBorderColor = fallout.textStrong;
      dataset.borderWidth = 2;
      return;
    }
    dataset.backgroundColor = isLine ? rgba(primary, .16) : rgba(primary, .74);
    dataset.borderColor = primary;
    dataset.pointBackgroundColor = fallout.panel;
    dataset.pointBorderColor = primary;
    dataset.pointHoverBackgroundColor = fallout.textStrong;
    dataset.pointHoverBorderColor = primary;
    if (isLine) dataset.borderWidth = Math.max(2, Number(dataset.borderWidth || 0));
  }

  function styleScale(scale){
    if (!scale) return;
    scale.ticks = { ...(scale.ticks || {}), color: fallout.muted };
    scale.grid = { ...(scale.grid || {}), color: scale.grid?.display === false ? scale.grid.color : fallout.grid };
    scale.border = { ...(scale.border || {}), color: fallout.border };
    if (scale.title) scale.title = { ...scale.title, color: fallout.text };
  }

  function apply(config){
    if (!config || !isFallout()) return config;
    config.options = config.options || {};
    config.options.color = fallout.text;
    config.options.animation = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
      ? false
      : { duration: 260 };
    config.options.plugins = config.options.plugins || {};
    const legend = config.options.plugins.legend || {};
    legend.labels = {
      ...(legend.labels || {}),
      color: fallout.text,
      font: { family: 'Share Tech Mono, Consolas, monospace', size: 11, ...(legend.labels?.font || {}) },
    };
    config.options.plugins.legend = legend;
    config.options.plugins.tooltip = {
      ...(config.options.plugins.tooltip || {}),
      backgroundColor: fallout.panel,
      titleColor: fallout.textStrong,
      bodyColor: fallout.text,
      borderColor: fallout.border,
      borderWidth: 1,
      titleFont: { family: 'Share Tech Mono, Consolas, monospace', ...(config.options.plugins.tooltip?.titleFont || {}) },
      bodyFont: { family: 'Share Tech Mono, Consolas, monospace', ...(config.options.plugins.tooltip?.bodyFont || {}) },
    };
    Object.values(config.options.scales || {}).forEach(styleScale);
    const labels = config.data?.labels || [];
    (config.data?.datasets || []).forEach((dataset, index) => styleDataset(dataset, index, labels, config.type));
    return config;
  }

  window.QAPPChartTheme = {
    apply,
    currentTheme,
    isFallout,
    palette: fallout,
    semanticColor,
  };
})();
