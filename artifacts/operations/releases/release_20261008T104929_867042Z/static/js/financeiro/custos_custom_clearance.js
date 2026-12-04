"use strict";

(() => {
  const root = document.getElementById("custom-clearance-root");
  if (!root) return;

  const urls = {
    data: root.dataset.dataUrl || "",
    costs: root.dataset.costsUrl || "",
    dollarRate: root.dataset.dollarRateUrl || "",
  };
  const costFields = [
    ["tax_ii", "Tax-II", "TAXES (Impostos) - II"],
    ["tax_antidumping", "Tax-Antidumping", "TAXES - Antidumping"],
    ["tax_siscomex_di", "Tax-Siscomex DI", "TAXES (Impostos) - SISCOMEX (DI)"],
    ["clearance_dta", "Clearance-DTA", "CLEARANCE EXPENSES - Forwarding agent SP - (Despachante DTA)"],
    ["clearance_cargo_agent", "Clearance-Cargo Agent", "CLEARANCE EXPENSES - Cargo agent service (Servico agente de carga)"],
    ["clearance_di", "Clearance-DI", "CLEARANCE EXPENSES - Forwarding agent GO - (Despachante DI)"],
    ["clearance_capatazia", "Clearance - Capatazia", "CLEARANCE EXPENSES - CAPATAZIA"],
    ["storage_di", "Storage-DI", "STORAGE (Armazenagem DI)"],
    ["frete_santos_ps", "Frete Santos-PS", "FREIGHT (Frete DTA) - Freight from Santos to Porto Seco"],
    ["frete_ps_caoa", "Frete PS-CAOA", "FREIGHT (Frete Puxada) - Freight from Porto Seco to CAOA"],
  ];

  const els = {
    tabs: [...document.querySelectorAll("[data-clearance-tab]")],
    brandTabs: [...document.querySelectorAll("[data-clearance-brand]")],
    refresh: document.getElementById("clearance-refresh"),
    newCost: document.getElementById("clearance-new-cost"),
    search: document.getElementById("clearance-search"),
    clearSearch: document.getElementById("clearance-clear-search"),
    feedback: document.getElementById("clearance-feedback"),
    loading: document.getElementById("clearance-loading"),
    content: document.getElementById("clearance-content"),
    dollarPanel: document.getElementById("clearance-dollar-panel"),
    dollarDate: document.getElementById("clearance-dollar-date"),
    dollarRate: document.getElementById("clearance-dollar-rate"),
    dollarHistory: document.getElementById("clearance-dollar-history"),
    saveDollar: document.getElementById("clearance-save-dollar"),
    statRecords: document.getElementById("clearance-stat-records"),
    statClaims: document.getElementById("clearance-stat-claims"),
    statBrl: document.getElementById("clearance-stat-brl"),
    statUsd: document.getElementById("clearance-stat-usd"),
    statRate: document.getElementById("clearance-stat-rate"),
    tableTitle: document.getElementById("clearance-table-title"),
    tableContext: document.getElementById("clearance-table-context"),
    tableCount: document.getElementById("clearance-table-count"),
    claimControl: document.getElementById("clearance-claim-control"),
    claimSelect: document.getElementById("clearance-claim-select"),
    tableWrap: document.getElementById("clearance-table-wrap"),
    table: document.getElementById("clearance-table-head")?.closest("table"),
    tableHead: document.getElementById("clearance-table-head"),
    tableBody: document.getElementById("clearance-table-body"),
    empty: document.getElementById("clearance-empty"),
    modal: document.getElementById("clearance-cost-modal"),
    form: document.getElementById("clearance-cost-form"),
    modalTitle: document.getElementById("clearance-modal-title"),
    saveCost: document.getElementById("clearance-save-cost"),
    formTotalBrl: document.getElementById("clearance-form-total-brl"),
    formTotalUsd: document.getElementById("clearance-form-total-usd"),
    formRate: document.getElementById("clearance-form-rate"),
  };

  const state = {
    tab: "debit",
    brand: "CHERY",
    payload: null,
    query: "",
    quoteDate: "",
    claimKey: "",
    editingId: null,
    loading: false,
  };

  const numberFormat = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 0 });
  const brlFormat = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL", minimumFractionDigits: 2 });
  const usdFormat = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "USD", minimumFractionDigits: 2 });

  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#039;");
  }

  function normalize(value) {
    return String(value ?? "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
  }

  function fmtBrl(value) { return brlFormat.format(Number(value || 0)); }
  function fmtUsd(value) { return usdFormat.format(Number(value || 0)); }
  function fmtNumber(value) { return numberFormat.format(Number(value || 0)); }
  function fmtRate(value) { return Number(value || 0).toLocaleString("pt-BR", { minimumFractionDigits: 4, maximumFractionDigits: 4 }); }

  function formatDate(value) {
    const match = String(value || "").match(/^(\d{4})-(\d{2})-(\d{2})$/);
    return match ? `${match[3]}/${match[2]}/${match[1]}` : String(value || "-");
  }

  function todayIso() {
    const now = new Date();
    return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  }

  function setFeedback(message = "", type = "error") {
    if (!message) {
      els.feedback.className = "alert hidden";
      els.feedback.textContent = "";
      return;
    }
    const tone = type === "success" ? "alert-success" : type === "warning" ? "alert-warning" : "alert-error";
    els.feedback.className = `alert ${tone}`;
    els.feedback.innerHTML = `<i class="bi ${type === "success" ? "bi-check-circle" : "bi-exclamation-triangle"}"></i><span>${escapeHtml(message)}</span>`;
  }

  function setBusy(button, busy, label = "Salvando") {
    if (!button.dataset.originalHtml) button.dataset.originalHtml = button.innerHTML;
    button.disabled = busy;
    button.innerHTML = busy ? `<span class="loading loading-spinner loading-xs"></span>${escapeHtml(label)}` : button.dataset.originalHtml;
  }

  async function requestJson(url, options = {}) {
    const response = await fetch(url, {
      credentials: "same-origin",
      ...options,
      headers: { Accept: "application/json", "Content-Type": "application/json", ...(options.headers || {}) },
    });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok || payload.ok === false) throw new Error(payload.error || "Não foi possível concluir a operação.");
    return payload;
  }

  function selectedRate() {
    return Number(state.payload?.selected_quote?.rate || 0);
  }

  function renderSummary() {
    const summary = state.payload?.summary_by_brand?.[state.brand] || {};
    els.statRecords.textContent = fmtNumber(summary.records);
    els.statClaims.textContent = fmtNumber(summary.claims);
    els.statBrl.textContent = fmtBrl(summary.total_brl);
    els.statUsd.textContent = fmtUsd(summary.total_usd);
    const quote = state.payload?.selected_quote;
    els.statRate.textContent = quote
      ? `1 USD = ${fmtBrl(quote.rate)} · ${formatDate(quote.date)}`
      : "Cadastre uma cotação";
  }

  function renderQuotes() {
    const quotes = state.payload?.dollar_quotes || [];
    const selected = state.payload?.selected_quote || null;
    if (selected?.date) state.quoteDate = selected.date;
    els.dollarHistory.innerHTML = quotes.length
      ? quotes.map((quote) => `<option value="${escapeHtml(quote.date)}">${escapeHtml(formatDate(quote.date))} · 1 USD = ${escapeHtml(fmtBrl(quote.rate))}</option>`).join("")
      : '<option value="">Nenhuma cotação salva</option>';
    els.dollarHistory.value = selected?.date || "";
    els.dollarDate.value = selected?.date || state.quoteDate || todayIso();
    els.dollarRate.value = selected ? Number(selected.rate).toFixed(4) : "";
  }

  function filteredCostRows() {
    const source = state.payload?.items;
    const rows = (Array.isArray(source) ? source : []).filter((row) => row.brand === state.brand);
    const query = normalize(state.query);
    if (!query) return rows;
    return rows.filter((row) => normalize(`${row.lote_claim || ""} ${row.bl_hawb || ""}`).includes(query));
  }

  function debitClaimGroups() {
    const rate = selectedRate();
    const groups = new Map();
    filteredCostRows().forEach((row) => {
      const claim = String(row.lote_claim || "SEM LOTE").trim() || "SEM LOTE";
      const key = normalize(claim);
      if (!groups.has(key)) {
        groups.set(key, {
          key,
          lote_claim: claim,
          bl_hawb: new Set(),
          entries: 0,
          total_brl: 0,
          total_usd: 0,
          costs: Object.fromEntries(costFields.map(([field]) => [field, 0])),
        });
      }
      const group = groups.get(key);
      if (row.bl_hawb) group.bl_hawb.add(String(row.bl_hawb).trim());
      group.entries += 1;
      costFields.forEach(([field]) => { group.costs[field] += Number(row[field] || 0); });
      group.total_brl += Number(row.total_brl || 0);
    });
    return [...groups.values()]
      .map((group) => ({
        ...group,
        bl_hawb: [...group.bl_hawb].filter(Boolean).join(", ") || "-",
        total_usd: rate > 0 ? group.total_brl / rate : 0,
      }))
      .sort((a, b) => a.lote_claim.localeCompare(b.lote_claim, "pt-BR", { numeric: true }));
  }

  function fmtDebitUsd(value) {
    return `USD ${Number(value || 0).toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  }

  function moneyCell(value, currency = "BRL", strong = false) {
    return `<span class="${strong ? "font-black" : "font-semibold"} tabular-nums ${currency === "USD" ? "text-primary" : "text-success"}">${escapeHtml(currency === "USD" ? fmtUsd(value) : fmtBrl(value))}</span>`;
  }

  function renderClaimSelector(groups) {
    const debit = state.tab === "debit";
    els.claimControl.classList.toggle("hidden", !debit || groups.length === 0);
    if (!debit || groups.length === 0) {
      state.claimKey = "";
      els.claimSelect.innerHTML = "";
      return null;
    }
    if (!groups.some((group) => group.key === state.claimKey)) state.claimKey = groups[0].key;
    els.claimSelect.innerHTML = groups.map((group) => (
      `<option value="${escapeHtml(group.key)}">${escapeHtml(group.lote_claim)} · ${fmtNumber(group.entries)} registro${group.entries === 1 ? "" : "s"}</option>`
    )).join("");
    els.claimSelect.value = state.claimKey;
    return groups.find((group) => group.key === state.claimKey) || groups[0];
  }

  function renderDebitNote() {
    const groups = debitClaimGroups();
    const group = renderClaimSelector(groups);
    const rate = selectedRate();
    els.tableTitle.textContent = "Debit Note";
    els.tableContext.textContent = `${state.brand === "CHERY" ? "Chery" : "Changan"} · Documento por Lote Claim`;
    els.tableCount.textContent = `${fmtNumber(groups.length)} Debit Note${groups.length === 1 ? "" : "s"}`;
    els.table.className = "clearance-debit-table w-full min-w-[1050px]";
    els.tableHead.className = "";
    els.tableHead.innerHTML = "<tr><th class=\"w-[50%]\">DESCRIPTION</th><th class=\"w-[20%]\">VALUE</th><th class=\"w-[15%]\">VALUE (R$)</th><th class=\"w-[15%]\">Conversion rate</th></tr>";

    if (!group) {
      els.tableBody.innerHTML = "";
      return false;
    }

    const rateCell = rate > 0
      ? `<div class="flex items-center justify-between gap-4 font-black"><span>R$</span><span>${escapeHtml(fmtRate(rate))}</span></div><p class="mt-2 text-[10px] font-semibold text-base-content/55">1 USD em BRL</p>`
      : '<span class="text-base-content/55">Sem cotacao</span>';
    const costRows = costFields.map(([field, , debitDescription]) => {
      const brl = Number(group.costs[field] || 0);
      const usd = rate > 0 ? brl / rate : 0;
      return `<tr><td>${escapeHtml(debitDescription)}</td><td class="clearance-debit-value">${rate > 0 ? escapeHtml(fmtDebitUsd(usd)) : "-"}</td><td class="clearance-debit-value">${escapeHtml(fmtBrl(brl))}</td></tr>`;
    }).join("");

    els.tableBody.innerHTML = `
      <tr class="clearance-debit-intro">
        <td>
          <p class="max-w-3xl font-medium leading-relaxed">Refund referring to the customs clearance of importing parts under warranty for replacement due to quality problems in the batch:</p>
          <div class="mt-4 flex flex-wrap gap-2">
            <span class="badge badge-outline">Lote Claim: ${escapeHtml(group.lote_claim)}</span>
            <span class="badge badge-outline">BL-HAWB: ${escapeHtml(group.bl_hawb)}</span>
            <span class="badge badge-outline">${fmtNumber(group.entries)} registro${group.entries === 1 ? "" : "s"}</span>
          </div>
        </td>
        <td class="clearance-debit-value">-</td>
        <td class="clearance-debit-value">-</td>
        <td class="clearance-debit-rate" rowspan="${costFields.length + 2}">${rateCell}</td>
      </tr>
      ${costRows}
      <tr class="clearance-debit-amount">
        <td class="text-center">AMOUNT</td>
        <td class="clearance-debit-value">${rate > 0 ? escapeHtml(fmtDebitUsd(group.total_usd)) : "-"}</td>
        <td class="clearance-debit-value">${escapeHtml(fmtBrl(group.total_brl))}</td>
      </tr>`;
    return true;
  }

  function renderCostsTable() {
    const rows = filteredCostRows();
    els.claimControl.classList.add("hidden");
    els.tableTitle.textContent = "Custos";
    els.tableContext.textContent = `${state.brand === "CHERY" ? "Chery" : "Changan"} · Base manual de despesas aduaneiras`;
    els.tableCount.textContent = `${fmtNumber(rows.length)} registro${rows.length === 1 ? "" : "s"}`;
    els.table.className = "table table-sm table-zebra w-full min-w-max";
    els.tableHead.className = "sticky top-0 z-10 bg-base-200";
    const headers = ["Acoes", "Lote Claim", "BL-HAWB", ...costFields.map(([, label]) => label), "Total", "Total (USD)"];
    els.tableHead.innerHTML = `<tr>${headers.map((header) => `<th>${escapeHtml(header)}</th>`).join("")}</tr>`;
    els.tableBody.innerHTML = rows.map((row) => `<tr><td><div class="join"><button type="button" class="btn btn-ghost btn-xs join-item tooltip" data-clearance-edit="${row.id}" data-tip="Editar"><i class="bi bi-pencil"></i></button><button type="button" class="btn btn-ghost btn-xs join-item text-error tooltip" data-clearance-delete="${row.id}" data-tip="Excluir"><i class="bi bi-trash"></i></button></div></td><td><span class="font-mono font-bold text-primary whitespace-nowrap">${escapeHtml(row.lote_claim || "-")}</span></td><td><span class="whitespace-nowrap">${escapeHtml(row.bl_hawb || "-")}</span></td>${costFields.map(([field]) => `<td>${moneyCell(row[field])}</td>`).join("")}<td>${moneyCell(row.total_brl, "BRL", true)}</td><td>${selectedRate() > 0 ? moneyCell(row.total_usd, "USD", true) : '<span class="text-base-content/45">-</span>'}</td></tr>`).join("");
    return rows.length > 0;
  }

  function renderTable() {
    const hasRows = state.tab === "debit" ? renderDebitNote() : renderCostsTable();
    const empty = !hasRows;
    els.tableWrap.classList.toggle("hidden", empty);
    els.empty.classList.toggle("hidden", !empty);
    els.empty.classList.toggle("grid", empty);
  }

  function render() {
    const debit = state.tab === "debit";
    els.tabs.forEach((tab) => {
      const active = tab.dataset.clearanceTab === state.tab;
      tab.classList.toggle("tab-active", active);
      tab.setAttribute("aria-selected", String(active));
    });
    els.newCost.classList.toggle("hidden", debit);
    els.dollarPanel.classList.toggle("hidden", !debit);
    els.brandTabs.forEach((tab) => {
      const active = tab.dataset.clearanceBrand === state.brand;
      tab.classList.toggle("btn-primary", active);
      tab.classList.toggle("btn-ghost", !active);
      tab.setAttribute("aria-selected", String(active));
    });
    renderSummary();
    renderQuotes();
    renderTable();
  }

  async function loadData() {
    if (state.loading) return;
    state.loading = true;
    setFeedback();
    els.loading.classList.remove("hidden");
    els.content.classList.add("hidden");
    els.refresh.disabled = true;
    try {
      const url = new URL(urls.data, window.location.origin);
      if (state.quoteDate) url.searchParams.set("quote_date", state.quoteDate);
      state.payload = await requestJson(url.toString());
      render();
      els.loading.classList.add("hidden");
      els.content.classList.remove("hidden");
    } catch (error) {
      els.loading.classList.add("hidden");
      setFeedback(error.message);
    } finally {
      state.loading = false;
      els.refresh.disabled = false;
    }
  }

  function updateFormTotals() {
    const totalBrl = [...els.form.querySelectorAll("[data-clearance-money]")]
      .reduce((sum, input) => sum + Math.max(0, Number(input.value || 0)), 0);
    const rate = selectedRate();
    els.formTotalBrl.textContent = fmtBrl(totalBrl);
    els.formTotalUsd.textContent = rate > 0 ? fmtUsd(totalBrl / rate) : fmtUsd(0);
    els.formRate.textContent = rate > 0 ? `1 USD = ${fmtBrl(rate)}` : "Sem cotação selecionada";
  }

  function openCostModal(row = null) {
    state.editingId = row?.id || null;
    els.form.reset();
    els.modalTitle.textContent = row ? "Editar custo" : "Novo custo";
    els.form.elements.brand.value = row?.brand || state.brand;
    els.form.elements.lote_claim.value = row?.lote_claim || "";
    els.form.elements.bl_hawb.value = row?.bl_hawb || "";
    costFields.forEach(([field]) => { els.form.elements[field].value = Number(row?.[field] || 0).toFixed(2); });
    updateFormTotals();
    els.modal.showModal();
  }

  async function saveCost(event) {
    event.preventDefault();
    const payload = {
      brand: els.form.elements.brand.value,
      lote_claim: els.form.elements.lote_claim.value.trim(),
      bl_hawb: els.form.elements.bl_hawb.value.trim(),
    };
    costFields.forEach(([field]) => { payload[field] = Number(els.form.elements[field].value || 0); });
    const url = state.editingId ? `${urls.costs}/${state.editingId}` : urls.costs;
    setBusy(els.saveCost, true);
    try {
      const result = await requestJson(url, { method: state.editingId ? "PUT" : "POST", body: JSON.stringify(payload) });
      els.modal.close();
      await loadData();
      setFeedback(result.message, "success");
    } catch (error) {
      setFeedback(error.message);
    } finally {
      setBusy(els.saveCost, false);
    }
  }

  async function deleteCost(id) {
    const row = state.payload?.items?.find((item) => Number(item.id) === Number(id));
    if (!row || !window.confirm(`Excluir o custo do lote ${row.lote_claim}?`)) return;
    try {
      const result = await requestJson(`${urls.costs}/${id}`, { method: "DELETE" });
      await loadData();
      setFeedback(result.message, "success");
    } catch (error) {
      setFeedback(error.message);
    }
  }

  async function saveDollarRate() {
    const quoteDate = els.dollarDate.value || "";
    const rate = Number(els.dollarRate.value || 0);
    if (!quoteDate || !Number.isFinite(rate) || rate <= 0) {
      setFeedback("Informe a data e uma cotação válida.");
      return;
    }
    setBusy(els.saveDollar, true);
    try {
      const result = await requestJson(urls.dollarRate, { method: "PUT", body: JSON.stringify({ quote_date: quoteDate, usd_brl_rate: rate }) });
      state.quoteDate = result.quote?.date || quoteDate;
      await loadData();
      setFeedback(result.message, "success");
    } catch (error) {
      setFeedback(error.message);
    } finally {
      setBusy(els.saveDollar, false);
    }
  }

  els.tabs.forEach((tab) => tab.addEventListener("click", () => { state.tab = tab.dataset.clearanceTab; render(); }));
  els.brandTabs.forEach((tab) => tab.addEventListener("click", () => { state.brand = tab.dataset.clearanceBrand; state.claimKey = ""; render(); }));
  els.refresh.addEventListener("click", loadData);
  els.newCost.addEventListener("click", () => openCostModal());
  els.search.addEventListener("input", () => { state.query = els.search.value; renderTable(); });
  els.clearSearch.addEventListener("click", () => { els.search.value = ""; state.query = ""; renderTable(); });
  els.claimSelect.addEventListener("change", () => { state.claimKey = els.claimSelect.value; renderTable(); });
  els.dollarHistory.addEventListener("change", () => { if (els.dollarHistory.value) { state.quoteDate = els.dollarHistory.value; loadData(); } });
  els.saveDollar.addEventListener("click", saveDollarRate);
  els.form.addEventListener("submit", saveCost);
  els.form.addEventListener("input", (event) => { if (event.target.matches("[data-clearance-money]")) updateFormTotals(); });
  document.querySelectorAll("[data-clearance-close]").forEach((button) => button.addEventListener("click", () => els.modal.close()));
  els.tableBody.addEventListener("click", (event) => {
    const edit = event.target.closest("[data-clearance-edit]");
    const remove = event.target.closest("[data-clearance-delete]");
    if (edit) openCostModal(state.payload?.items?.find((item) => Number(item.id) === Number(edit.dataset.clearanceEdit)) || null);
    if (remove) deleteCost(remove.dataset.clearanceDelete);
  });

  loadData();
})();
