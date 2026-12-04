(() => {
  const root = document.getElementById("model-lotes-root");
  if (!root) return;

  const models = JSON.parse(document.getElementById("model-lotes-options")?.textContent || "[]");
  const modelMap = new Map(models.map((item) => [item.key, item]));
  const urls = {
    data: root.dataset.dataUrl,
    save: root.dataset.saveUrl,
    export: root.dataset.exportUrl,
    import: root.dataset.importUrl,
    deleteTemplate: root.dataset.deleteUrl,
  };
  const canInteract = root.dataset.canInteract === "true";
  const fields = [
    "lotes", "qtd_lotes", "pedido_carro", "pedido_kits", "navio",
    "data_etd", "data_eta", "data_montadora", "ctnr_mar", "ctnr_santos",
    "ctnr_transporte", "ctnr_portoseco", "ctnr_caoa", "ctnr_ttl",
    "saldo_transito", "observacao", "mudancas_eng", "nacionalizacao",
    "data_barcode", "triagem_ttl", "prod_body", "prod_paint", "prod_trim",
  ];
  const state = { model: null, page: 1, pageSize: 20, totalPages: 1, rows: [], loading: false };
  let searchTimer = null;
  let toastTimer = null;

  const $ = (id) => document.getElementById(id);
  const elements = {
    selection: $("model-selection-screen"), management: $("model-management-screen"),
    back: $("model-back-button"), switcher: $("model-switcher"), newButton: $("model-new-button"),
    exportButton: $("model-export-button"), importButton: $("model-import-button"), importFile: $("model-import-file"),
    currentBrand: $("model-current-brand"), currentTitle: $("model-current-title"), currentTable: $("model-current-table"),
    search: $("model-search-input"), dateFrom: $("model-date-from"), dateTo: $("model-date-to"),
    pageSize: $("model-page-size"), filterButton: $("model-filter-button"), filters: $("model-filters"),
    clearFilters: $("model-clear-filters"), refresh: $("model-refresh-button"),
    prev: $("model-prev"), next: $("model-next"), pageLabel: $("model-page-label"), results: $("model-results-label"),
    loading: $("model-loading"), empty: $("model-empty"), tableWrap: $("model-table-wrap"),
    tableBody: $("model-table-body"), mobileList: $("model-mobile-list"),
    dialog: $("model-dialog"), dialogTitle: $("model-dialog-title"), dialogEyebrow: $("model-dialog-eyebrow"),
    form: $("model-form"), rowid: $("model-rowid"), saveButton: $("model-save-button"), deleteButton: $("model-delete-button"),
    toast: $("model-toast"), toastAlert: $("model-toast-alert"), toastMessage: $("model-toast-message"),
  };

  const escapeHtml = (value) => String(value ?? "").replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#039;");
  const displayValue = (value) => String(value ?? "").trim() || "—";
  const formatNumber = (value) => Number(value || 0).toLocaleString("pt-BR");
  const formatDate = (value) => {
    const text = String(value ?? "").trim();
    const match = text.match(/^(\d{4})-(\d{2})-(\d{2})/);
    return match ? `${match[3]}/${match[2]}/${match[1]}` : (text || "—");
  };
  const fieldElement = (field) => $(`model-field-${field.replaceAll("_", "-")}`);
  const currentModel = () => modelMap.get(state.model);

  const showToast = (message, type = "success") => {
    clearTimeout(toastTimer);
    elements.toastMessage.textContent = message;
    elements.toastAlert.className = `alert ${type === "error" ? "alert-error" : "alert-success"}`;
    elements.toast.classList.remove("hidden");
    toastTimer = setTimeout(() => elements.toast.classList.add("hidden"), 4200);
  };

  const setLoading = (loading) => {
    state.loading = loading;
    elements.loading.classList.toggle("hidden", !loading);
    if (loading) {
      elements.empty.classList.add("hidden");
      elements.tableWrap.classList.add("hidden");
      elements.mobileList.classList.add("hidden");
    }
  };

  const actionButton = (rowid) => canInteract
    ? `<button class="btn btn-ghost btn-sm btn-square" type="button" data-edit-row="${rowid}" title="Editar"><span class="material-icons text-[1rem]">edit</span></button>`
    : `<button class="btn btn-ghost btn-sm btn-square" type="button" data-view-row="${rowid}" title="Visualizar"><span class="material-icons text-[1rem]">visibility</span></button>`;

  const renderRows = () => {
    const hasRows = state.rows.length > 0;
    elements.empty.classList.toggle("hidden", hasRows);
    elements.tableWrap.classList.toggle("hidden", !hasRows);
    elements.mobileList.classList.toggle("hidden", !hasRows);
    if (!hasRows) {
      elements.tableBody.innerHTML = "";
      elements.mobileList.innerHTML = "";
      return;
    }
    elements.tableBody.innerHTML = state.rows.map((row) => `
      <tr>
        <td><strong>${escapeHtml(displayValue(row.lotes))}</strong></td>
        <td>${formatNumber(row.qtd_lotes)}</td><td>${escapeHtml(displayValue(row.navio))}</td>
        <td>${escapeHtml(formatDate(row.data_etd))}</td><td>${escapeHtml(formatDate(row.data_eta))}</td>
        <td>${formatNumber(row.pedido_carro)}</td><td>${formatNumber(row.pedido_kits)}</td>
        <td>${formatNumber(row.ctnr_ttl)}</td><td>${formatNumber(row.ctnr_caoa)}</td><td>${formatNumber(row.saldo_transito)}</td>
        <td>${escapeHtml(formatDate(row.data_barcode))}</td><td>${escapeHtml(displayValue(row.prod_body))}</td>
        <td>${escapeHtml(displayValue(row.prod_paint))}</td><td>${escapeHtml(displayValue(row.prod_trim))}</td>
        <td>${actionButton(row.rowid)}</td>
      </tr>`).join("");
    elements.mobileList.innerHTML = state.rows.map((row) => `
      <article class="model-mobile-card">
        <div class="model-mobile-head"><div><strong>${escapeHtml(displayValue(row.lotes))}</strong><span>${escapeHtml(displayValue(row.navio))} · ETA ${escapeHtml(formatDate(row.data_eta))}</span></div>${actionButton(row.rowid)}</div>
        <div class="model-mobile-metrics"><div><b>Qtd. lotes</b><span>${formatNumber(row.qtd_lotes)}</span></div><div><b>CTNR CAOA</b><span>${formatNumber(row.ctnr_caoa)}</span></div><div><b>Saldo</b><span>${formatNumber(row.saldo_transito)}</span></div></div>
      </article>`).join("");
  };

  const updateSummary = (payload) => {
    const pagination = payload.pagination || {};
    const stats = payload.stats || {};
    state.page = Number(pagination.page || 1);
    state.totalPages = Number(pagination.total_pages || 1);
    $("model-kpi-total").textContent = formatNumber(stats.total);
    $("model-kpi-quantity").textContent = formatNumber(stats.qtd_lotes);
    $("model-kpi-caoa").textContent = formatNumber(stats.ctnr_caoa);
    $("model-kpi-transit").textContent = formatNumber(stats.saldo_transito);
    elements.pageLabel.textContent = `${state.page} / ${state.totalPages}`;
    elements.results.textContent = `${formatNumber(pagination.total)} registro(s) em ${currentModel()?.table || ""}`;
    elements.prev.disabled = state.page <= 1;
    elements.next.disabled = state.page >= state.totalPages;
    const count = document.querySelector(`[data-model-count="${state.model}"]`);
    if (count) count.textContent = formatNumber(pagination.total);
  };

  const loadRows = async () => {
    if (!state.model || state.loading) return;
    setLoading(true);
    const params = new URLSearchParams({ modelo: state.model, page: state.page, page_size: state.pageSize, q: elements.search.value.trim(), date_from: elements.dateFrom.value, date_to: elements.dateTo.value });
    try {
      const response = await fetch(`${urls.data}?${params}`);
      const payload = await response.json();
      if (!response.ok || !payload.ok) throw new Error(payload.error || "Não foi possível carregar os lotes.");
      state.rows = payload.rows || [];
      updateSummary(payload);
    } catch (error) {
      state.rows = [];
      showToast(error.message || "Falha ao carregar os lotes.", "error");
    } finally {
      setLoading(false);
      renderRows();
    }
  };

  const renderSwitcher = () => {
    elements.switcher.innerHTML = models.map((model) => `<button type="button" data-switch-model="${model.key}" class="${model.key === state.model ? "is-active" : ""}">${escapeHtml(model.label)}</button>`).join("");
  };

  const selectModel = async (key) => {
    const model = modelMap.get(key);
    if (!model) return;
    state.model = key;
    state.page = 1;
    state.rows = [];
    elements.selection.classList.add("hidden");
    elements.management.classList.remove("hidden");
    elements.currentBrand.textContent = model.brand.toUpperCase();
    elements.currentTitle.textContent = `Lotes ${model.label}`;
    elements.currentTable.textContent = model.table;
    renderSwitcher();
    history.replaceState(null, "", `#${key}`);
    await loadRows();
  };

  const showSelection = () => {
    state.model = null;
    elements.management.classList.add("hidden");
    elements.selection.classList.remove("hidden");
    history.replaceState(null, "", location.pathname + location.search);
  };

  const openDialog = (row = null, readonly = false) => {
    const model = currentModel();
    if (!model) return;
    elements.form.reset();
    elements.rowid.value = row?.rowid || "";
    fields.forEach((field) => { const input = fieldElement(field); if (input) input.value = row?.[field] ?? ""; });
    elements.dialogEyebrow.textContent = `${model.brand} · ${model.label}`.toUpperCase();
    elements.dialogTitle.textContent = row ? (readonly ? "Detalhes do lote" : "Editar lote") : "Novo lote";
    elements.deleteButton.classList.toggle("hidden", !row || !canInteract);
    elements.saveButton.classList.toggle("hidden", readonly || !canInteract);
    elements.form.querySelectorAll("input:not([type=hidden]), textarea").forEach((input) => { input.disabled = readonly; });
    elements.dialog.showModal();
  };

  const findRow = (rowid) => state.rows.find((row) => Number(row.rowid) === Number(rowid));
  const handleRowAction = (event) => {
    const button = event.target.closest("[data-edit-row], [data-view-row]");
    if (!button) return;
    const row = findRow(button.dataset.editRow || button.dataset.viewRow);
    if (row) openDialog(row, Boolean(button.dataset.viewRow));
  };

  const saveRow = async (event) => {
    event.preventDefault();
    if (!canInteract || !state.model) return;
    const payload = { modelo: state.model, rowid: elements.rowid.value || null };
    fields.forEach((field) => { const input = fieldElement(field); payload[field] = input?.value?.trim() || ""; });
    elements.saveButton.disabled = true;
    elements.saveButton.innerHTML = '<span class="loading loading-spinner loading-sm"></span>Salvando';
    try {
      const response = await fetch(urls.save, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
      const result = await response.json();
      if (!response.ok || !result.ok) throw new Error(result.error || "Não foi possível salvar o lote.");
      elements.dialog.close();
      state.page = 1;
      showToast(`${result.message} Master atualizada.`);
      await loadRows();
    } catch (error) {
      showToast(error.message || "Falha ao salvar o lote.", "error");
    } finally {
      elements.saveButton.disabled = false;
      elements.saveButton.innerHTML = '<span class="material-icons text-[1.05rem]">save</span>Salvar';
    }
  };

  const deleteRow = async () => {
    const rowid = Number(elements.rowid.value || 0);
    const row = findRow(rowid);
    if (!rowid || !state.model || !window.confirm(`Excluir o lote "${row?.lotes || rowid}"?`)) return;
    const url = urls.deleteTemplate.replace("__MODEL__", encodeURIComponent(state.model)).replace(/0$/, String(rowid));
    elements.deleteButton.disabled = true;
    try {
      const response = await fetch(url, { method: "DELETE" });
      const result = await response.json();
      if (!response.ok || !result.ok) throw new Error(result.error || "Não foi possível excluir o lote.");
      elements.dialog.close();
      showToast(result.message || "Registro removido.");
      await loadRows();
    } catch (error) {
      showToast(error.message || "Falha ao excluir o lote.", "error");
    } finally { elements.deleteButton.disabled = false; }
  };

  const exportWorkbook = () => {
    if (!state.model) return;
    const params = new URLSearchParams({ modelo: state.model });
    window.location.assign(`${urls.export}?${params}`);
  };

  const importWorkbook = async () => {
    if (!canInteract || !state.model) return;
    const file = elements.importFile.files?.[0];
    if (!file) return;
    const formData = new FormData();
    formData.append("modelo", state.model);
    formData.append("file", file);
    elements.importButton.disabled = true;
    elements.importButton.innerHTML = '<span class="loading loading-spinner loading-sm"></span><span><b>Importando...</b><small>Aguarde a leitura da planilha</small></span>';
    try {
      const response = await fetch(urls.import, { method: "POST", body: formData });
      const result = await response.json();
      if (!response.ok || !result.ok) throw new Error(result.error || "Não foi possível importar a planilha.");
      state.page = 1;
      showToast(`${result.message} Master atualizada.`);
      await loadRows();
    } catch (error) {
      showToast(error.message || "Falha ao importar a planilha.", "error");
    } finally {
      elements.importFile.value = "";
      elements.importButton.disabled = false;
      elements.importButton.innerHTML = '<span class="material-icons">upload_file</span><span><b>Importar XLSX</b><small>Inserir ou atualizar lotes</small></span>';
    }
  };

  const loadModelCounts = () => Promise.all(models.map(async (model) => {
    try {
      const response = await fetch(`${urls.data}?modelo=${encodeURIComponent(model.key)}&page=1&page_size=10`);
      const payload = await response.json();
      const target = document.querySelector(`[data-model-count="${model.key}"]`);
      if (target && payload.ok) target.textContent = formatNumber(payload.pagination?.total);
    } catch (_) { /* Contadores são informativos e não bloqueiam a página. */ }
  }));

  document.querySelectorAll("[data-model-key]").forEach((button) => button.addEventListener("click", () => selectModel(button.dataset.modelKey)));
  elements.switcher.addEventListener("click", (event) => { const button = event.target.closest("[data-switch-model]"); if (button) selectModel(button.dataset.switchModel); });
  elements.back.addEventListener("click", showSelection);
  elements.newButton.classList.toggle("hidden", !canInteract);
  elements.importButton.closest("li").classList.toggle("hidden", !canInteract);
  elements.newButton.addEventListener("click", () => openDialog());
  elements.exportButton.addEventListener("click", exportWorkbook);
  elements.importButton.addEventListener("click", () => elements.importFile.click());
  elements.importFile.addEventListener("change", importWorkbook);
  elements.form.addEventListener("submit", saveRow);
  elements.deleteButton.addEventListener("click", deleteRow);
  elements.tableBody.addEventListener("click", handleRowAction);
  elements.mobileList.addEventListener("click", handleRowAction);
  elements.dialog.querySelectorAll("[data-close-model-dialog]").forEach((button) => button.addEventListener("click", () => elements.dialog.close()));
  elements.filterButton.addEventListener("click", () => { const open = elements.filters.classList.contains("hidden"); elements.filters.classList.toggle("hidden", !open); elements.filterButton.setAttribute("aria-expanded", String(open)); });
  elements.clearFilters.addEventListener("click", () => { elements.dateFrom.value = ""; elements.dateTo.value = ""; elements.pageSize.value = "20"; state.pageSize = 20; state.page = 1; loadRows(); });
  elements.search.addEventListener("input", () => { clearTimeout(searchTimer); searchTimer = setTimeout(() => { state.page = 1; loadRows(); }, 320); });
  [elements.dateFrom, elements.dateTo].forEach((input) => input.addEventListener("change", () => { state.page = 1; loadRows(); }));
  elements.pageSize.addEventListener("change", () => { state.pageSize = Number(elements.pageSize.value || 20); state.page = 1; loadRows(); });
  elements.prev.addEventListener("click", () => { if (state.page > 1) { state.page -= 1; loadRows(); } });
  elements.next.addEventListener("click", () => { if (state.page < state.totalPages) { state.page += 1; loadRows(); } });
  elements.refresh.addEventListener("click", loadRows);

  loadModelCounts();
  const initialModel = location.hash.replace("#", "").toLowerCase();
  if (modelMap.has(initialModel)) selectModel(initialModel);
})();
