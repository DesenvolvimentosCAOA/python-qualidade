"use strict";

document.addEventListener('DOMContentLoaded', () => {
  const dataEl = document.getElementById('online-data');
  const tableBody = document.querySelector('#online-table tbody');
  const countEl = document.getElementById('online-count');
  const recentCountEl = document.getElementById('online-recent-count');
  const systemCountEl = document.getElementById('online-system-count');
  const updatedEl = document.getElementById('online-updated');
  const statusEl = document.getElementById('online-status');
  const visibleCountEl = document.getElementById('online-visible-count');
  const refreshBtn = document.getElementById('online-refresh');
  const searchInput = document.getElementById('online-search');
  const systemFilter = document.getElementById('online-system-filter');
  const presenceFilter = document.getElementById('online-presence-filter');
  const liveEl = document.getElementById('online-live');
  const liveTextEl = document.getElementById('online-live-text');
  const REFRESH_MS = 10000;

  let cache = [];
  let query = '';
  let selectedSystem = '';
  let selectedPresence = '';
  let timer = null;
  let loading = false;
  if (dataEl && dataEl.dataset.users) {
    try {
      const parsed = JSON.parse(dataEl.dataset.users);
      if (Array.isArray(parsed)) cache = parsed;
    } catch (err) {
      cache = [];
    }
  }

  const escapeHtml = (value) => String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');

  const normalizeText = (value) => String(value ?? '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLocaleLowerCase('pt-BR')
    .trim();

  const padMatricula = (value) => {
    const num = Number(value);
    if (Number.isFinite(num)) {
      return String(Math.max(num, 0)).padStart(7, '0');
    }
    const raw = String(value || '').trim();
    return raw || '-';
  };

  const parseServerDate = (value) => {
    if (!value) return null;
    const raw = String(value).trim();
    if (!raw) return null;

    if (/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/.test(raw)) {
      const [datePart, timePart] = raw.split(' ');
      const [year, month, day] = datePart.split('-').map(Number);
      const [hour, minute, second] = timePart.split(':').map(Number);
      return new Date(year, month - 1, day, hour, minute, second || 0);
    }

    const parsed = new Date(raw);
    if (Number.isNaN(parsed.getTime())) return null;
    return parsed;
  };

  const fmtDate = (value, fallback) => {
    if (fallback) return String(fallback);
    const parsed = parseServerDate(value);
    if (!parsed) return value ? String(value) : '-';
    return parsed.toLocaleString('pt-BR', { hour12: false });
  };

  const fmtElapsed = (seconds, fallbackValue) => {
    const num = Number(seconds);
    let totalSeconds = Number.isFinite(num) && num >= 0 ? Math.round(num) : NaN;

    if (!Number.isFinite(totalSeconds)) {
      const parsed = parseServerDate(fallbackValue);
      if (!parsed) return '-';
      totalSeconds = Math.max(Math.round((Date.now() - parsed.getTime()) / 1000), 0);
    }

    if (totalSeconds <= 3) return 'agora mesmo';
    if (totalSeconds < 60) return `há ${totalSeconds}s`;

    const minutes = Math.floor(totalSeconds / 60);
    const remainingSeconds = totalSeconds % 60;
    if (minutes < 60) {
      return remainingSeconds ? `há ${minutes}min ${remainingSeconds}s` : `há ${minutes}min`;
    }

    const hours = Math.floor(minutes / 60);
    const remainingMinutes = minutes % 60;
    return remainingMinutes ? `há ${hours}h ${remainingMinutes}min` : `há ${hours}h`;
  };

  const resolvePresenceState = (user) => {
    const state = String(user.presenceState || '').trim().toLowerCase();
    if (state) return state;
    const seconds = Number(user.lastAgeSeconds);
    if (Number.isFinite(seconds) && seconds <= 90) return 'online';
    if (Number.isFinite(seconds) && seconds <= 180) return 'recent';
    return 'offline';
  };

  const renderPresenceBadge = (user) => {
    const state = resolvePresenceState(user);
    const label = user.presenceLabel || (state === 'online' ? 'Ativo agora' : state === 'recent' ? 'Atividade recente' : 'Sem sinal');
    const cls = state === 'online'
      ? 'badge-success'
      : state === 'recent'
        ? 'badge-warning'
        : 'badge-ghost';
    return `<span class="badge ${cls} badge-sm whitespace-nowrap">${escapeHtml(label)}</span>`;
  };

  const buildSummary = (list) => {
    if (!Array.isArray(list) || !list.length) {
      return 'Nenhum usuário com atividade nos últimos 3 minutos.';
    }

    const activeCount = list.filter((user) => resolvePresenceState(user) === 'online').length;
    const recentCount = Math.max(list.length - activeCount, 0);

    if (!recentCount) {
      return `${activeCount} usuário(s) ativo(s) agora.`;
    }

    return `${activeCount} ativo(s) agora e ${recentCount} com atividade recente nos últimos 3 minutos.`;
  };

  const normalize = (u) => {
    const nome = u.Nome || u.nome || u.name || u.colaborador || '';
    const matricula = u.Matricula || u.matricula || u.username || '';
    const setor = u.Setor || u.setor || '';
    const cargo = u.Cargo || u.cargo || '';
    const nivel = u.Nivel_User || u.nivel || u.role || '';
    const since = u.since_iso || u.since || u.desde || u.login_at || u.login_time || '';
    const sinceDisplay = u.since_display || '';
    const last = u.last_seen_iso || u.last_seen || u.last_activity || u.updated_at || '';
    const lastDisplay = u.last_seen_display || '';
    const lastAgeSeconds = u.last_seen_age_seconds;
    const presenceState = u.presence_state || u.status || '';
    const presenceLabel = u.presence_label || '';
    const ip = u.ip || u.ip_address || u.origem || u.host || '-';
    const sistema = u.sistema || u.system || '';
    const pagina = u.pagina || u.page || '';
    const caminho = u.caminho || u.path || '';
    return {
      nome,
      matricula,
      setor,
      cargo,
      nivel,
      since,
      sinceDisplay,
      last,
      lastDisplay,
      lastAgeSeconds,
      presenceState,
      presenceLabel,
      ip,
      sistema,
      pagina,
      caminho,
    };
  };

  const populateSystemFilter = (list) => {
    if (!systemFilter) return;
    const systems = [...new Set(list.map((user) => String(user.sistema || '').trim()).filter(Boolean))]
      .sort((a, b) => a.localeCompare(b, 'pt-BR'));
    systemFilter.innerHTML = [
      '<option value="">Todos os sistemas</option>',
      ...systems.map((system) => `<option value="${escapeHtml(system)}">${escapeHtml(system)}</option>`),
    ].join('');
    if (systems.includes(selectedSystem)) systemFilter.value = selectedSystem;
    else selectedSystem = '';
  };

  const render = (allUsers) => {
    if (!tableBody) return '';
    populateSystemFilter(allUsers);
    const queryToken = normalizeText(query);
    const list = allUsers.filter((user) => {
      if (selectedSystem && user.sistema !== selectedSystem) return false;
      if (selectedPresence && resolvePresenceState(user) !== selectedPresence) return false;
      if (!queryToken) return true;
      return normalizeText([
        user.nome, user.matricula, user.setor, user.cargo, user.nivel,
        user.sistema, user.pagina, user.caminho, user.ip,
      ].join(' ')).includes(queryToken);
    });

    tableBody.innerHTML = list.length ? list.map((user) => {
      const system = String(user.sistema || '').trim();
      const page = String(user.pagina || '').trim();
      const path = String(user.caminho || '').trim();
      const state = resolvePresenceState(user);
      const nameParts = String(user.nome || '').trim().split(/\s+/).filter(Boolean);
      const initials = (nameParts.length > 1 ? nameParts[0][0] + nameParts[nameParts.length - 1][0] : (nameParts[0] || '?').slice(0, 2)).toUpperCase();
      return `
        <tr class="hover">
          <td>
            <div class="ust-user">
              <span class="ust-avatar is-${escapeHtml(state)}" aria-hidden="true">${escapeHtml(initials)}</span>
              <div class="min-w-0">
                <div class="ust-user-name" title="${escapeHtml(user.nome || '')}">${escapeHtml(user.nome || '-')}</div>
                <div class="ust-user-id">${escapeHtml(padMatricula(user.matricula))}</div>
              </div>
            </div>
          </td>
          <td>${renderPresenceBadge(user)}<div class="mt-1 ust-muted">${escapeHtml(fmtElapsed(user.lastAgeSeconds, user.last))}</div></td>
          <td>${system
            ? `<span class="badge badge-outline whitespace-nowrap">${escapeHtml(system)}</span>`
            : '<span class="ust-muted">Não informado</span>'}
          </td>
          <td>
            <div class="max-w-60 truncate font-semibold" title="${escapeHtml(page)}">${escapeHtml(page || 'Não informada')}</div>
            ${path ? `<div class="mt-0.5 max-w-60 truncate font-mono text-[0.68rem] text-base-content/45" title="${escapeHtml(path)}">${escapeHtml(path)}</div>` : ''}
          </td>
          <td><div class="max-w-36 truncate" title="${escapeHtml(user.setor || '')}">${escapeHtml(user.setor || '-')}</div></td>
          <td>
            <div class="max-w-44 truncate" title="${escapeHtml(user.cargo || '')}">${escapeHtml(user.cargo || '-')}</div>
            <div class="mt-0.5 ust-muted">${escapeHtml(user.nivel || '-')}</div>
          </td>
          <td class="whitespace-nowrap text-xs">${escapeHtml(fmtDate(user.since, user.sinceDisplay))}</td>
          <td class="whitespace-nowrap text-xs">${escapeHtml(fmtDate(user.last, user.lastDisplay))}</td>
          <td class="font-mono text-xs">${escapeHtml(user.ip || '-')}</td>
        </tr>`;
    }).join('') : `<tr><td colspan="9" class="py-10 text-center text-base-content/55">${allUsers.length
      ? 'Nenhuma sessão encontrada para os filtros informados.'
      : 'Nenhum usuário com atividade nos últimos 3 minutos.'}</td></tr>`;

    const activeCount = allUsers.filter((user) => resolvePresenceState(user) === 'online').length;
    const recentCount = Math.max(allUsers.length - activeCount, 0);
    const systemsInUse = new Set(allUsers.map((user) => String(user.sistema || '').trim()).filter(Boolean)).size;
    if (countEl) countEl.textContent = String(activeCount);
    if (recentCountEl) recentCountEl.textContent = String(recentCount);
    if (systemCountEl) systemCountEl.textContent = String(systemsInUse);
    if (visibleCountEl) visibleCountEl.textContent = `${list.length} de ${allUsers.length} sessões exibidas`;
    if (updatedEl) updatedEl.textContent = new Date().toLocaleTimeString('pt-BR', { hour12: false });
    return buildSummary(allUsers);
  };

  const renderFromCache = () => render(cache.map(normalize));

  const setLive = (mode, text) => {
    liveEl?.classList.toggle('is-paused', mode === 'paused');
    liveEl?.classList.toggle('is-error', mode === 'error');
    if (liveTextEl) liveTextEl.textContent = text;
  };

  const fetchOnline = async () => {
    if (loading) return;
    loading = true;
    refreshBtn?.setAttribute('aria-busy', 'true');
    if (statusEl) statusEl.textContent = 'Atualizando...';
    try {
      const resp = await fetch('/usuarios/api/online', { cache: 'no-store' });
      if (!resp.ok) throw new Error('http');
      const data = await resp.json();
      if (!data || data.ok === false || !Array.isArray(data.items)) throw new Error('payload');
      cache = data.items;
      const summary = renderFromCache();
      if (statusEl) statusEl.textContent = `Atualizado agora. ${summary}`;
      setLive('live', 'Atualização automática a cada 10 s');
    } catch (err) {
      setLive('error', 'Falha na última atualização');
      const summary = renderFromCache();
      if (statusEl) {
        statusEl.textContent = cache.length
          ? `Falha ao atualizar; exibindo os dados mais recentes salvos. ${summary}`
          : 'Endpoint /usuarios/api/online indisponível.';
      }
    } finally {
      loading = false;
      refreshBtn?.removeAttribute('aria-busy');
    }
  };

  const startTimer = () => {
    if (timer) return;
    timer = setInterval(fetchOnline, REFRESH_MS);
  };
  const stopTimer = () => {
    clearInterval(timer);
    timer = null;
  };

  if (refreshBtn) {
    refreshBtn.addEventListener('click', (ev) => {
      ev.preventDefault();
      fetchOnline();
    });
  }

  searchInput?.addEventListener('input', () => {
    query = searchInput.value || '';
    renderFromCache();
  });

  presenceFilter?.addEventListener('click', (event) => {
    const button = event.target.closest('[data-presence]');
    if (!button) return;
    selectedPresence = button.dataset.presence || '';
    presenceFilter.querySelectorAll('[data-presence]').forEach((item) => {
      item.setAttribute('aria-pressed', String(item === button));
    });
    renderFromCache();
  });

  systemFilter?.addEventListener('change', () => {
    selectedSystem = systemFilter.value || '';
    renderFromCache();
  });

  const initialSummary = renderFromCache();
  if (statusEl && initialSummary) statusEl.textContent = initialSummary;
  fetchOnline();
  startTimer();
  // Sem consultas com a aba oculta; ao voltar, atualiza na hora.
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) {
      stopTimer();
      setLive('paused', 'Atualização pausada (aba oculta)');
    } else {
      fetchOnline();
      startTimer();
    }
  });
});
