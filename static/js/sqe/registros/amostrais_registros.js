(() => {
  const state = {
    items: [],
    page: 1,
    pageSize: 25,
    pages: 1,
    loading: false,
  };

  const isAdmin = document.getElementById('reg-root')?.dataset.isAdmin === 'true';

  document.addEventListener('DOMContentLoaded', () => {
    const search = document.getElementById('reg-search');
    const predio = document.getElementById('reg-predio');
    const dateStart = document.getElementById('reg-date-start');
    const dateEnd = document.getElementById('reg-date-end');
    const turno = document.getElementById('reg-turno');
    const tipo = document.getElementById('reg-tipo');
    const reload = document.getElementById('reg-reload');
    const clear = document.getElementById('reg-clear');
    const exportButton = document.getElementById('reg-export');

    let searchTimer;
    if (search) search.addEventListener('input', () => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(resetPage, 200);
    });
    [predio, dateStart, dateEnd, turno, tipo].forEach(el => el?.addEventListener('change', resetPage));
    if (reload) reload.addEventListener('click', loadData);
    if (clear) clear.addEventListener('click', clearFilters);
    if (exportButton) exportButton.addEventListener('click', exportRows);
    document.getElementById('reg-page-size')?.addEventListener('change', (event) => {
      state.pageSize = Number(event.target.value);
      resetPage();
    });
    ['first', 'prev', 'next', 'last'].forEach(action => {
      document.getElementById(`reg-${action}`)?.addEventListener('click', () => {
        state.page = ({first: 1, prev: state.page - 1, next: state.page + 1, last: state.pages})[action];
        renderRows();
      });
    });
    document.getElementById('reg-page')?.addEventListener('change', event => {
      state.page = Number(event.target.value) || 1;
      renderRows();
    });

    loadData();
  });

  async function loadData() {
    if (state.loading) return;
    state.loading = true;
    document.getElementById('reg-reload').disabled = true;
    const loading = document.getElementById('reg-loading');
    const errorBox = document.getElementById('reg-error');
    const errorText = document.getElementById('reg-error-text');
    toggle(loading, true);
    toggle(errorBox, false);
    try {
      const res = await fetch('/sqe/registros/amostrais/data');
      const js = await res.json();
      if (!res.ok || !js.ok) throw new Error(js.error || 'Falha ao carregar registros.');
      state.items = js.items || [];
      renderRows();
    } catch (err) {
      console.error(err);
      state.items = [];
      renderRows();
      toggle(document.getElementById('reg-empty'), false);
      if (errorText) errorText.textContent = err.message || 'Erro ao carregar.';
      toggle(errorBox, true);
    } finally {
      state.loading = false;
      document.getElementById('reg-reload').disabled = false;
      const exportButton = document.getElementById('reg-export');
      if (exportButton) exportButton.disabled = applyFilters(state.items).length === 0;
      toggle(loading, false);
    }
  }

  function renderRows() {
    const tbody = document.getElementById('reg-tbody');
    const empty = document.getElementById('reg-empty');
    if (!tbody) return;
    tbody.innerHTML = '';
    const filtered = applyFilters(state.items);
    state.pages = Math.max(1, Math.ceil(filtered.length / state.pageSize));
    state.page = Math.max(1, Math.min(state.pages, Math.trunc(state.page)));
    const offset = (state.page - 1) * state.pageSize;
    const end = Math.min(offset + state.pageSize, filtered.length);
    const number = value => value.toLocaleString('pt-BR');
    document.getElementById('reg-count').textContent = filtered.length
      ? `Exibindo ${number(offset + 1)}–${number(end)} de ${number(filtered.length)} registros${filtered.length !== state.items.length ? ` (${number(state.items.length)} no total)` : ''}`
      : '0 registros encontrados';
    const pageInput = document.getElementById('reg-page');
    pageInput.value = state.page;
    pageInput.max = state.pages;
    pageInput.disabled = !filtered.length;
    document.getElementById('reg-page-total').textContent = `de ${number(state.pages)}`;
    document.getElementById('reg-first').disabled = state.page === 1;
    document.getElementById('reg-prev').disabled = state.page === 1;
    document.getElementById('reg-next').disabled = state.page === state.pages;
    document.getElementById('reg-last').disabled = state.page === state.pages;
    const exportButton = document.getElementById('reg-export');
    if (exportButton) exportButton.disabled = state.loading || filtered.length === 0;
    document.querySelector('.reg-table-wrap').scrollTop = 0;
    toggle(empty, filtered.length === 0);
    filtered.slice(offset, end).forEach((r) => {
      const tr = document.createElement('tr');
      const cells = [
        r.seq || '-',
        getTrabalhoLabel(r),
        formatDateBr(r.data_br || r.data),
        r.turno || '-',
        r.part_number || '-',
        r.part_name || '-',
        r.predio || '-',
        r.qtd ?? 0,
        r.qtd_ng ?? 0,
        r.lote || '-',
        r.lote_case || '-',
        r.problema || '-',
        r.tipo || '-',
        r.colaborador || '-',
      ];
      tr.innerHTML = cells
        .map((val, idx) => `<td class="${[5, 11, 13].includes(idx) ? 'reg-long-text' : [7, 8].includes(idx) ? 'reg-number' : 'whitespace-nowrap'}">${idx === 3 ? renderTurnoButton(val) : escapeHtml(val)}</td>`)
        .join('');
      if (isAdmin) {
        const td = document.createElement('td');
        td.className = 'whitespace-nowrap';
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'so-admin btn btn-ghost btn-sm btn-square text-error';
        btn.title = 'Excluir registro';
        btn.setAttribute('aria-label', `Excluir registro ${r.seq || r.id}`);
        btn.innerHTML = '<i class="bi bi-trash" aria-hidden="true"></i>';
        btn.addEventListener('click', () => handleDelete(r.id));
        td.appendChild(btn);
        tr.appendChild(td);
      }
      tbody.appendChild(tr);
    });
  }

  function getTrabalhoLabel(row) {
    const raw = (row?.tipo || row?.trabalho || '').toString().trim().toLowerCase();
    if (!raw || raw === 'amostral') return 'Inspeção';
    if (raw.includes('retrabalho')) return 'Retrabalho';
    if (raw.includes('inspec')) return 'Inspeção';
    return row?.tipo || row?.trabalho || 'Inspeção';
  }

  function applyFilters(items) {
    const q = (document.getElementById('reg-search')?.value || '').trim().toLowerCase();
    const predio = (document.getElementById('reg-predio')?.value || '').trim().toLowerCase();
    const start = (document.getElementById('reg-date-start')?.value || '').trim();
    const end = (document.getElementById('reg-date-end')?.value || '').trim();
    const turno = (document.getElementById('reg-turno')?.value || '').trim().toLowerCase();
    const tipo = (document.getElementById('reg-tipo')?.value || '').trim().toLowerCase();
    return (items || []).filter((r) => {
      if (predio && (r.predio || '').toLowerCase() !== predio) return false;
      if (turno && (r.turno || '').toLowerCase() !== turno) return false;
      if (tipo && getTrabalhoLabel(r).toLowerCase() !== tipo) return false;
      const rowDate = parseDateKey(r.data_br || r.data);
      if (start && (!rowDate || rowDate < start)) return false;
      if (end && (!rowDate || rowDate > end)) return false;
      if (!q) return true;
      return [
        r.part_number,
        r.part_name,
        r.predio,
        r.lote,
        r.lote_case,
        r.tipo,
        r.turno,
        r.colaborador,
        r.problema,
      ]
        .filter(Boolean)
        .some((val) => val.toString().toLowerCase().includes(q));
    });
  }

  function toggle(el, show) {
    if (!el) return;
    el.classList.toggle('hidden', !show);
  }

  function resetPage() {
    state.page = 1;
    renderRows();
  }

  function clearFilters() {
    ['reg-search', 'reg-predio', 'reg-date-start', 'reg-date-end', 'reg-turno', 'reg-tipo'].forEach((id) => {
      const el = document.getElementById(id);
      if (el) el.value = '';
    });
    resetPage();
  }

  async function exportRows() {
    const root = document.getElementById('reg-root');
    const button = document.getElementById('reg-export');
    const exportUrl = root?.dataset.exportUrl;
    if (!exportUrl || !button || button.disabled) return;
    const params = new URLSearchParams({
      search: document.getElementById('reg-search')?.value || '',
      predio: document.getElementById('reg-predio')?.value || '',
      date_start: document.getElementById('reg-date-start')?.value || '',
      date_end: document.getElementById('reg-date-end')?.value || '',
      turno: document.getElementById('reg-turno')?.value || '',
      tipo: document.getElementById('reg-tipo')?.value || '',
    });
    button.disabled = true;
    button.classList.add('loading');
    toggle(document.getElementById('reg-error'), false);
    try {
      const response = await fetch(`${exportUrl}?${params.toString()}`);
      if (!response.ok) {
        const payload = await response.json().catch(() => ({}));
        throw new Error(payload.error || 'Falha ao exportar os registros.');
      }
      const blob = await response.blob();
      const disposition = response.headers.get('content-disposition') || '';
      const match = disposition.match(/filename\*?=(?:UTF-8''|\")?([^\";]+)/i);
      const link = document.createElement('a');
      link.href = URL.createObjectURL(blob);
      link.download = match ? decodeURIComponent(match[1].replace(/\"/g, '')) : 'amostrais_registros.xlsx';
      document.body.appendChild(link);
      link.click();
      const objectUrl = link.href;
      link.remove();
      URL.revokeObjectURL(objectUrl);
    } catch (error) {
      const errorText = document.getElementById('reg-error-text');
      if (errorText) errorText.textContent = error.message || 'Erro ao exportar.';
      toggle(document.getElementById('reg-error'), true);
    } finally {
      button.classList.remove('loading');
      button.disabled = applyFilters(state.items).length === 0;
    }
  }

  function renderTurnoButton(value) {
    const label = String(value || '').trim();
    if (!label || label === '-') return '-';
    return `<button type="button" class="btn btn-xs min-h-0 h-7 px-3 ${turnoButtonClass(label)} cursor-default" tabindex="-1">${escapeHtml(label)}</button>`;
  }

  function turnoButtonClass(value) {
    const label = String(value || '').toLowerCase();
    if (label.includes('1o')) return 'btn-success';
    if (label.includes('2o')) return 'btn-info';
    if (label.includes('3o')) return 'btn-error';
    return 'btn-ghost';
  }

  function parseDateKey(value) {
    const raw = String(value || '').trim();
    if (!raw) return '';

    const br = raw.match(/^(\d{2})\/(\d{2})\/(\d{4})/);
    if (br) return `${br[3]}-${br[2]}-${br[1]}`;

    const iso = raw.match(/^(\d{4})-(\d{2})-(\d{2})/);
    if (iso) return `${iso[1]}-${iso[2]}-${iso[3]}`;

    return '';
  }

  function escapeHtml(value) {
    return String(value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#039;');
  }

  async function handleDelete(id) {
    if (!isAdmin || !id) return;
    const confirmed = await window.confirmDialog('Deseja excluir este registro?');
    if (!confirmed) return;
    const loading = document.getElementById('reg-loading');
    const errorBox = document.getElementById('reg-error');
    const errorText = document.getElementById('reg-error-text');
    toggle(loading, true);
    toggle(errorBox, false);
    try {
      const res = await fetch(`/sqe/registros/amostrais/${id}`, { method: 'DELETE' });
      const js = await res.json();
      if (!res.ok || !js.ok) throw new Error(js.error || 'Falha ao excluir.');
      state.items = state.items.filter((item) => item.id !== id);
      renderRows();
    } catch (err) {
      console.error(err);
      if (errorText) errorText.textContent = err.message || 'Erro ao excluir.';
      toggle(errorBox, true);
    } finally {
      toggle(loading, false);
    }
  }

  function formatDateBr(val) {
    if (!val) return '-';
    const v = String(val);
    if (/\d{2}\/\d{2}\/\d{4}/.test(v)) return v;
    const parts = v.split(' ');
    const datePart = parts[0];
    const timePart = parts[1];
    const [y, m, d] = datePart.split('-');
    if (!y || !m || !d) return v;
    const dateBr = `${d.padStart(2, '0')}/${m.padStart(2, '0')}/${y}`;
    if (timePart) {
      const hhmm = timePart.slice(0, 5);
      return `${dateBr} ${hhmm}`;
    }
    return dateBr;
  }
})();
