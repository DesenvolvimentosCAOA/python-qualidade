(() => {
  const root = document.getElementById('maritime-tracker');
  if (!root) return;

  if (window.lucide) window.lucide.createIcons();

  const els = {
    form: document.getElementById('maritime-search-form'),
    query: document.getElementById('maritime-query'),
    searchButton: document.getElementById('maritime-search-button'),
    feedback: document.getElementById('maritime-feedback'),
    empty: document.getElementById('maritime-map-empty'),
    result: document.getElementById('maritime-result'),
    close: document.getElementById('maritime-result-close'),
    fit: document.getElementById('maritime-fit-route'),
    center: document.getElementById('maritime-center-vessel'),
    kind: document.getElementById('maritime-result-kind'),
    title: document.getElementById('maritime-result-title'),
    subtitle: document.getElementById('maritime-result-subtitle'),
    status: document.getElementById('maritime-result-status'),
    source: document.getElementById('maritime-result-source'),
    speed: document.getElementById('maritime-speed'),
    course: document.getElementById('maritime-course'),
    updated: document.getElementById('maritime-updated'),
    origin: document.getElementById('maritime-origin'),
    destination: document.getElementById('maritime-destination'),
    vesselName: document.getElementById('maritime-vessel-name'),
    vesselId: document.getElementById('maritime-vessel-id'),
    progressWrap: document.getElementById('maritime-progress-wrap'),
    progressValue: document.getElementById('maritime-progress-value'),
    progressBar: document.getElementById('maritime-progress-bar'),
    eventsWrap: document.getElementById('maritime-events-wrap'),
    events: document.getElementById('maritime-events'),
    coordinate: document.getElementById('maritime-coordinate'),
  };

  const state = { map: null, layers: [], position: null, bounds: null, activeQuery: '' };
  const safe = (value) => String(value ?? '').replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;').replaceAll("'", '&#039;');
  const text = (value, fallback = '-') => String(value ?? '').trim() || fallback;
  const validCoordinate = (point) => Number.isFinite(Number(point?.latitude)) && Number.isFinite(Number(point?.longitude));
  const pointTuple = (point) => [Number(point.latitude), Number(point.longitude)];

  const initMap = () => {
    if (!window.L) {
      showFeedback('O mapa não pôde ser carregado. Verifique a conexão com o serviço cartográfico.', 'error');
      return;
    }
    state.map = L.map('maritime-map', { zoomControl: false, minZoom: 2, worldCopyJump: true }).setView([-16, -27], 3);
    L.control.zoom({ position: 'bottomleft' }).addTo(state.map);
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 18,
      attribution: '&copy; OpenStreetMap contributors',
    }).addTo(state.map);
    state.map.on('mousemove', (event) => {
      els.coordinate.textContent = `${event.latlng.lat.toFixed(3)}, ${event.latlng.lng.toFixed(3)}`;
    });
  };

  const showFeedback = (message = '', type = 'info') => {
    els.feedback.hidden = !message;
    els.feedback.className = `maritime-feedback is-${type}`;
    els.feedback.textContent = message;
  };

  const setLoading = (loading) => {
    els.searchButton.disabled = loading;
    els.searchButton.querySelector('span').textContent = loading ? 'Buscando' : 'Rastrear';
  };

  const clearLayers = () => {
    if (!state.map) return;
    state.layers.forEach((layer) => state.map.removeLayer(layer));
    state.layers = [];
    state.position = null;
    state.bounds = null;
  };

  const formatDate = (value) => {
    if (!value) return '-';
    const parsed = new Date(value);
    if (Number.isNaN(parsed.getTime())) return text(value);
    return new Intl.DateTimeFormat('pt-BR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }).format(parsed);
  };

  const shipIcon = (course) => L.divIcon({
    className: 'maritime-marker',
    html: `<svg style="--course:${Number(course || 0)}deg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M12 2 4 20l8-4 8 4Z"/><path d="M12 2v14"/></svg>`,
    iconSize: [42, 42],
    iconAnchor: [21, 21],
  });
  const portIcon = () => L.divIcon({ className: 'maritime-port-marker', iconSize: [12, 12], iconAnchor: [6, 6] });

  const plotTracking = (data) => {
    if (!state.map) return;
    clearLayers();
    const route = Array.isArray(data.route) ? data.route.filter(validCoordinate) : [];
    const routePoints = route.map(pointTuple);
    if (routePoints.length > 1) {
      const line = L.polyline(routePoints, { color: '#138aa3', weight: 3, opacity: .75, dashArray: '7 8' }).addTo(state.map);
      state.layers.push(line);
    }
    route.forEach((point) => {
      if (data.position && Number(point.latitude) === Number(data.position.latitude) && Number(point.longitude) === Number(data.position.longitude)) return;
      const marker = L.marker(pointTuple(point), { icon: portIcon(), title: text(point.name) }).addTo(state.map).bindTooltip(text(point.name));
      state.layers.push(marker);
    });
    if (validCoordinate(data.position)) {
      state.position = pointTuple(data.position);
      const marker = L.marker(state.position, { icon: shipIcon(data.course), title: text(data.vessel?.name || data.title) })
        .addTo(state.map)
        .bindTooltip(`<b>${safe(data.vessel?.name || data.title)}</b><br>${safe(data.status)}`, { direction: 'top', offset: [0, -18] });
      state.layers.push(marker);
    }
    const allPoints = [...routePoints];
    if (state.position) allPoints.push(state.position);
    if (allPoints.length > 1) {
      state.bounds = L.latLngBounds(allPoints);
      state.map.fitBounds(state.bounds, { padding: [55, 55], maxZoom: 7 });
    } else if (state.position) {
      state.map.flyTo(state.position, 6, { duration: .8 });
    }
  };

  const renderEvents = (events = []) => {
    els.eventsWrap.hidden = !events.length;
    els.events.innerHTML = events.map((event) => `
      <article class="${event.actual ? 'is-actual' : ''}">
        <span></span>
        <div><b>${safe(event.label)}</b><span>${safe([event.location, formatDate(event.date)].filter((part) => part && part !== '-').join(' · '))}</span></div>
      </article>`).join('');
  };

  const renderResult = (data) => {
    els.empty.hidden = true;
    els.result.hidden = false;
    els.kind.textContent = data.kind === 'container' ? 'CONTÊINER' : 'NAVIO';
    els.title.textContent = text(data.title || data.identifier);
    els.subtitle.textContent = text(data.subtitle);
    els.status.textContent = text(data.status);
    els.source.textContent = `${data.demo ? 'DEMO · ' : ''}${text(data.source)}`;
    els.speed.textContent = data.speed === 0 || data.speed ? Number(data.speed).toLocaleString('pt-BR', { maximumFractionDigits: 1 }) : '-';
    els.course.textContent = data.course === 0 || data.course ? `${Math.round(Number(data.course))}°` : '-';
    els.updated.textContent = formatDate(data.updated_at);
    els.origin.textContent = text(data.origin?.name);
    els.destination.textContent = text(data.destination?.name);
    els.vesselName.textContent = text(data.vessel?.name);
    els.vesselId.textContent = `IMO ${text(data.vessel?.imo)} · MMSI ${text(data.vessel?.mmsi)}`;
    const progress = Math.max(0, Math.min(100, Number(data.progress || 0)));
    els.progressWrap.hidden = data.kind !== 'container' || !progress;
    els.progressValue.textContent = `${Math.round(progress)}%`;
    els.progressBar.style.width = `${progress}%`;
    renderEvents(Array.isArray(data.events) ? data.events : []);
    plotTracking(data);
  };

  const track = async ({ query = '', demo = '' } = {}) => {
    setLoading(true);
    showFeedback('');
    const url = new URL(root.dataset.trackUrl, window.location.origin);
    if (demo) url.searchParams.set('demo', demo);
    else url.searchParams.set('q', query);
    state.activeQuery = query;
    try {
      const response = await fetch(url, { headers: { Accept: 'application/json' } });
      const payload = await response.json();
      if (!response.ok || !payload.ok) throw new Error(payload.error || 'Não foi possível localizar este identificador.');
      if (payload.pending) {
        els.result.hidden = true;
        showFeedback(payload.message || 'Consulta em processamento.', 'info');
        return;
      }
      renderResult(payload);
      if (payload.demo) showFeedback('Dados demonstrativos. Configure o provedor para consultar posições reais.', 'info');
    } catch (error) {
      showFeedback(error.message || 'Falha ao consultar o rastreamento.', 'error');
    } finally {
      setLoading(false);
    }
  };

  els.form.addEventListener('submit', (event) => {
    event.preventDefault();
    const query = els.query.value.trim().toUpperCase();
    if (!query) {
      showFeedback('Informe um número IMO, MMSI ou de contêiner.', 'error');
      els.query.focus();
      return;
    }
    track({ query });
  });
  els.query.addEventListener('input', () => { els.query.value = els.query.value.toUpperCase(); });
  document.querySelectorAll('[data-maritime-demo]').forEach((button) => button.addEventListener('click', () => {
    els.query.value = button.dataset.maritimeDemo === 'container' ? 'DEMO-CONTAINER' : 'IMO 9876543';
    track({ demo: button.dataset.maritimeDemo });
  }));
  els.close.addEventListener('click', () => { els.result.hidden = true; });
  els.fit.addEventListener('click', () => { if (state.map && state.bounds) state.map.fitBounds(state.bounds, { padding: [55, 55], maxZoom: 7 }); });
  els.center.addEventListener('click', () => { if (state.map && state.position) state.map.flyTo(state.position, Math.max(state.map.getZoom(), 6), { duration: .7 }); });

  initMap();
})();
