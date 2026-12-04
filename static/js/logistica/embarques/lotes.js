(() => {
  const root = document.getElementById("log-lotes-root");
  if (!root) return;

  const urls = {
    data: root.dataset.dataUrl,
    save: root.dataset.saveUrl,
    rebuild: root.dataset.rebuildUrl,
    deleteBase: root.dataset.deleteUrl.replace(/0$/, ""),
  };
  const canInteract = root.dataset.canInteract === "true";
  const fields = [
    "lotes",
    "qtd_lotes",
    "pedido_carro",
    "pedido_kits",
    "navio",
    "data_etd",
    "data_eta",
    "data_montadora",
    "ctnr_mar",
    "ctnr_santos",
    "ctnr_transporte",
    "ctnr_portoseco",
    "ctnr_caoa",
    "ctnr_ttl",
    "saldo_transito",
    "observacao",
    "mudancas_eng",
    "nacionalizacao",
    "data_barcode",
    "triagem_ttl",
    "prod_body",
    "prod_paint",
    "prod_trim",
  ];
  const state = { page: 1, pageSize: 20, totalPages: 1, rows: [], loading: false };
  let searchTimer = null;
  let toastTimer = null;

  const $ = (id) => document.getElementById(id);
  const elements = {
    search: $("lotes-search-input"),
    dateFrom: $("lotes-date-from"),
    dateTo: $("lotes-date-to"),
    pageSize: $("lotes-page-size"),
    filters: $("lotes-filters"),
    filterButton: $("lotes-filter-button"),
    newButton: $("lotes-new-button"),
    rebuildButton: $("lotes-rebuild-button"),
    refreshButton: $("lotes-refresh-button"),
    clearFilters: $("lotes-clear-filters"),
    prev: $("lotes-prev"),
    next: $("lotes-next"),
    pageLabel: $("lotes-page-label"),
    resultsLabel: $("lotes-results-label"),
    loading: $("lotes-loading"),
    empty: $("lotes-empty"),
    tableWrap: $("lotes-table-wrap"),
    tableBody: $("lotes-table-body"),
    mobileList: $("lotes-mobile-list"),
    dialog: $("lotes-dialog"),
    dialogTitle: $("lotes-dialog-title"),
    form: $("lotes-form"),
    rowid: $("lotes-rowid"),
    saveButton: $("lotes-save-button"),
    deleteButton: $("lotes-delete-button"),
    toast: $("lotes-toast"),
    toastAlert: $("lotes-toast-alert"),
    toastMessage: $("lotes-toast-message"),
  };

  const escapeHtml = (value) =>
    String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#039;");

  const displayValue = (value) => {
    const text = String(value ?? "").trim();
    return text || "—";
  };

  const formatDate = (value) => {
    const text = String(value ?? "").trim();
    if (!text) return "—";
    const match = text.match(/^(\d{4})-(\d{2})-(\d{2})/);
    return match ? `${match[3]}/${match[2]}/${match[1]}` : text;
  };

  const formatNumber = (value) => Number(value || 0).toLocaleString("pt-BR");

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
    elements.refreshButton.classList.toggle("btn-disabled", loading);
    if (loading) {
      elements.empty.classList.add("hidden");
      elements.tableWrap.classList.add("hidden");
      elements.mobileList.classList.add("hidden");
    }
  };

  const stageCell = (value) => {
    const text = displayValue(value);
    const filled = text !== "—";
    return `<span class="lotes-stage${filled ? " is-filled" : ""}" title="${escapeHtml(text)}"><i class="lotes-stage-dot"></i><span>${escapeHtml(text)}</span></span>`;
  };

  const actionButton = (rowid) =>
    canInteract
      ? `<button class="btn btn-ghost btn-sm btn-square" type="button" data-edit-row="${rowid}" title="Editar lote" aria-label="Editar lote"><span class="material-icons text-[1.05rem]">edit</span></button>`
      : `<button class="btn btn-ghost btn-sm btn-square" type="button" data-view-row="${rowid}" title="Visualizar lote" aria-label="Visualizar lote"><span class="material-icons text-[1.05rem]">visibility</span></button>`;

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

    elements.tableBody.innerHTML = state.rows
      .map(
        (row) => `
          <tr>
            <td><span class="lotes-cell-text" title="${escapeHtml(displayValue(row.lotes))}">${escapeHtml(displayValue(row.lotes))}</span></td>
            <td>${formatNumber(row.qtd_lotes)}</td>
            <td>${formatNumber(row.pedido_carro)}</td>
            <td>${formatNumber(row.pedido_kits)}</td>
            <td><span class="lotes-cell-text" title="${escapeHtml(displayValue(row.navio))}">${escapeHtml(displayValue(row.navio))}</span></td>
            <td>${escapeHtml(formatDate(row.data_etd))}</td>
            <td>${escapeHtml(formatDate(row.data_eta))}</td>
            <td>${escapeHtml(formatDate(row.data_montadora))}</td>
            <td>${formatNumber(row.ctnr_mar)}</td>
            <td>${formatNumber(row.ctnr_santos)}</td>
            <td>${formatNumber(row.ctnr_transporte)}</td>
            <td>${formatNumber(row.ctnr_portoseco)}</td>
            <td>${formatNumber(row.ctnr_caoa)}</td>
            <td>${formatNumber(row.ctnr_ttl)}</td>
            <td>${formatNumber(row.saldo_transito)}</td>
            <td>${escapeHtml(formatDate(row.data_barcode))}</td>
            <td>${stageCell(row.triagem_ttl)}</td>
            <td>${stageCell(row.prod_body)}</td>
            <td>${stageCell(row.prod_paint)}</td>
            <td>${stageCell(row.prod_trim)}</td>
            <td><span class="lotes-cell-text" title="${escapeHtml(displayValue(row.nacionalizacao))}">${escapeHtml(displayValue(row.nacionalizacao))}</span></td>
            <td><span class="lotes-cell-text" title="${escapeHtml(displayValue(row.mudancas_eng))}">${escapeHtml(displayValue(row.mudancas_eng))}</span></td>
            <td><span class="lotes-cell-text" title="${escapeHtml(displayValue(row.observacao))}">${escapeHtml(displayValue(row.observacao))}</span></td>
            <td>${actionButton(row.rowid)}</td>
          </tr>
        `
      )
      .join("");

    elements.mobileList.innerHTML = state.rows
      .map(
        (row) => `
          <article class="lotes-mobile-card">
            <div class="lotes-mobile-head">
              <div><strong>${escapeHtml(displayValue(row.lotes))}</strong><span>${escapeHtml(displayValue(row.navio))} · ETA ${escapeHtml(formatDate(row.data_eta))}</span></div>
              ${actionButton(row.rowid)}
            </div>
            <div class="lotes-mobile-stages">
              <div class="lotes-mobile-stage"><b>Qtd. lotes</b><span>${formatNumber(row.qtd_lotes)}</span></div>
              <div class="lotes-mobile-stage"><b>CTNR CAOA</b><span>${formatNumber(row.ctnr_caoa)}</span></div>
              <div class="lotes-mobile-stage"><b>Saldo trânsito</b><span>${formatNumber(row.saldo_transito)}</span></div>
            </div>
            <div class="lotes-mobile-stages">
              <div class="lotes-mobile-stage"><b>Body</b><span>${escapeHtml(displayValue(row.prod_body))}</span></div>
              <div class="lotes-mobile-stage"><b>Paint</b><span>${escapeHtml(displayValue(row.prod_paint))}</span></div>
              <div class="lotes-mobile-stage"><b>Trim</b><span>${escapeHtml(displayValue(row.prod_trim))}</span></div>
            </div>
            <p class="lotes-mobile-note">${escapeHtml(displayValue(row.observacao))}</p>
          </article>
        `
      )
      .join("");
  };

  const updateSummary = (payload) => {
    const pagination = payload.pagination || {};
    const stats = payload.stats || {};
    state.page = Number(pagination.page || 1);
    state.totalPages = Number(pagination.total_pages || 1);
    $("lotes-kpi-total").textContent = Number(stats.total || 0).toLocaleString("pt-BR");
    $("lotes-kpi-quantity").textContent = Number(stats.qtd_lotes || 0).toLocaleString("pt-BR");
    $("lotes-kpi-caoa").textContent = Number(stats.ctnr_caoa || 0).toLocaleString("pt-BR");
    $("lotes-kpi-transit").textContent = Number(stats.saldo_transito || 0).toLocaleString("pt-BR");
    elements.pageLabel.textContent = `${state.page} / ${state.totalPages}`;
    elements.resultsLabel.textContent = `${Number(pagination.total || 0).toLocaleString("pt-BR")} registro(s) encontrado(s)`;
    elements.prev.disabled = state.page <= 1;
    elements.next.disabled = state.page >= state.totalPages;
  };

  const loadRows = async () => {
    if (state.loading) return;
    setLoading(true);
    const params = new URLSearchParams({
      page: String(state.page),
      page_size: String(state.pageSize),
      q: elements.search.value.trim(),
      date_from: elements.dateFrom.value,
      date_to: elements.dateTo.value,
    });
    try {
      const response = await fetch(`${urls.data}?${params.toString()}`, {
        headers: { Accept: "application/json" },
      });
      const payload = await response.json();
      if (!response.ok || !payload.ok) throw new Error(payload.error || "Não foi possível carregar os lotes.");
      state.rows = payload.rows || [];
      updateSummary(payload);
      renderRows();
    } catch (error) {
      state.rows = [];
      renderRows();
      showToast(error.message || "Falha ao carregar os lotes.", "error");
    } finally {
      setLoading(false);
      renderRows();
    }
  };

  const fieldElement = (field) => $(`lotes-field-${field.replaceAll("_", "-")}`);

  const openDialog = (row = null, readonly = false) => {
    elements.form.reset();
    elements.rowid.value = row?.rowid || "";
    fields.forEach((field) => {
      const input = fieldElement(field);
      if (input) input.value = row?.[field] ?? "";
    });
    elements.dialogTitle.textContent = row ? (readonly ? "Detalhes do lote" : "Editar lote") : "Novo lote";
    elements.deleteButton.classList.toggle("hidden", !row || !canInteract);
    elements.saveButton.classList.toggle("hidden", readonly || !canInteract);
    elements.form.querySelectorAll("input:not([type=hidden]), textarea").forEach((input) => {
      input.disabled = readonly;
    });
    elements.dialog.showModal();
  };

  const findRow = (rowid) => state.rows.find((row) => Number(row.rowid) === Number(rowid));

  const saveRow = async (event) => {
    event.preventDefault();
    if (!canInteract) return;
    const payload = { rowid: elements.rowid.value || null };
    fields.forEach((field) => {
      const input = fieldElement(field);
      payload[field] = input ? input.value.trim() : "";
    });
    elements.saveButton.disabled = true;
    elements.saveButton.innerHTML = '<span class="loading loading-spinner loading-sm"></span>Salvando';
    try {
      const response = await fetch(urls.save, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify(payload),
      });
      const result = await response.json();
      if (!response.ok || !result.ok) throw new Error(result.error || "Não foi possível salvar o lote.");
      elements.dialog.close();
      state.page = 1;
      showToast(result.message || "Lote salvo com sucesso.");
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
    if (!rowid || !canInteract || !window.confirm(`Excluir o lote "${row?.lotes || rowid}"?`)) return;
    elements.deleteButton.disabled = true;
    try {
      const response = await fetch(`${urls.deleteBase}${rowid}`, {
        method: "DELETE",
        headers: { Accept: "application/json" },
      });
      const result = await response.json();
      if (!response.ok || !result.ok) throw new Error(result.error || "Não foi possível excluir o lote.");
      elements.dialog.close();
      showToast(result.message || "Lote removido.");
      await loadRows();
    } catch (error) {
      showToast(error.message || "Falha ao excluir o lote.", "error");
    } finally {
      elements.deleteButton.disabled = false;
    }
  };

  const rebuildMaster = async () => {
    if (!canInteract || !window.confirm("Atualizar a Master com os registros das seis tabelas de modelo? O conteúdo atual da Master será substituído.")) return;
    elements.rebuildButton.disabled = true;
    elements.rebuildButton.innerHTML = '<span class="loading loading-spinner loading-sm"></span>Atualizando';
    try {
      const response = await fetch(urls.rebuild, {
        method: "POST",
        headers: { Accept: "application/json" },
      });
      const result = await response.json();
      if (!response.ok || !result.ok) throw new Error(result.error || "Não foi possível atualizar a Master.");
      state.page = 1;
      showToast(result.message || "Master atualizada com sucesso.");
      await loadRows();
    } catch (error) {
      showToast(error.message || "Falha ao atualizar a Master.", "error");
    } finally {
      elements.rebuildButton.disabled = false;
      elements.rebuildButton.innerHTML = '<span class="material-icons text-[1.1rem]">sync</span>Atualizar Master';
    }
  };

  const handleRowAction = (event) => {
    const button = event.target.closest("[data-edit-row], [data-view-row]");
    if (!button) return;
    const row = findRow(button.dataset.editRow || button.dataset.viewRow);
    if (row) openDialog(row, Boolean(button.dataset.viewRow));
  };

  elements.newButton.classList.toggle("hidden", !canInteract);
  elements.rebuildButton.classList.toggle("hidden", !canInteract);
  elements.newButton.addEventListener("click", () => openDialog());
  elements.rebuildButton.addEventListener("click", rebuildMaster);
  elements.form.addEventListener("submit", saveRow);
  elements.deleteButton.addEventListener("click", deleteRow);
  elements.tableBody.addEventListener("click", handleRowAction);
  elements.mobileList.addEventListener("click", handleRowAction);
  elements.dialog.querySelectorAll("[data-close-dialog]").forEach((button) =>
    button.addEventListener("click", () => elements.dialog.close())
  );
  elements.filterButton.addEventListener("click", () => {
    const willOpen = elements.filters.classList.contains("hidden");
    elements.filters.classList.toggle("hidden", !willOpen);
    elements.filterButton.setAttribute("aria-expanded", String(willOpen));
  });
  elements.clearFilters.addEventListener("click", () => {
    elements.dateFrom.value = "";
    elements.dateTo.value = "";
    elements.pageSize.value = "20";
    state.pageSize = 20;
    state.page = 1;
    loadRows();
  });
  elements.search.addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      state.page = 1;
      loadRows();
    }, 320);
  });
  [elements.dateFrom, elements.dateTo].forEach((input) =>
    input.addEventListener("change", () => {
      state.page = 1;
      loadRows();
    })
  );
  elements.pageSize.addEventListener("change", () => {
    state.pageSize = Number(elements.pageSize.value || 20);
    state.page = 1;
    loadRows();
  });
  elements.prev.addEventListener("click", () => {
    if (state.page > 1) {
      state.page -= 1;
      loadRows();
    }
  });
  elements.next.addEventListener("click", () => {
    if (state.page < state.totalPages) {
      state.page += 1;
      loadRows();
    }
  });
  elements.refreshButton.addEventListener("click", loadRows);

  loadRows();
})();
