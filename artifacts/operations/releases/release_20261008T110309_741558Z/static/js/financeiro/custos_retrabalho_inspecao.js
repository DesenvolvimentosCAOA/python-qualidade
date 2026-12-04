"use strict";

(() => {
  const root = document.getElementById("non-quality-costs-root");
  if (!root) return;

  const urls = {
    data: root.dataset.dataUrl || "",
    rate: root.dataset.rateUrl || "",
    dollarRate: root.dataset.dollarRateUrl || "",
  };

  const els = {
    period: document.getElementById("cost-period"),
    refresh: document.getElementById("cost-refresh"),
    search: document.getElementById("cost-search"),
    brandTabs: document.getElementById("cost-brand-tabs"),
    feedback: document.getElementById("cost-feedback"),
    loading: document.getElementById("cost-loading"),
    content: document.getElementById("cost-content"),
    ratePanel: document.getElementById("cost-rate-panel"),
    rateTitle: document.getElementById("cost-rate-title"),
    rateInput: document.getElementById("cost-standard-rate"),
    rateSave: document.getElementById("cost-save-rate"),
    dollarPanel: document.getElementById("cost-dollar-panel"),
    dollarDate: document.getElementById("cost-dollar-date"),
    dollarRate: document.getElementById("cost-dollar-rate"),
    dollarHistory: document.getElementById("cost-dollar-history"),
    dollarSave: document.getElementById("cost-save-dollar"),
    tableTitle: document.getElementById("cost-table-title"),
    tableContext: document.getElementById("cost-table-context"),
    tableCount: document.getElementById("cost-table-count"),
    tableWrap: document.getElementById("cost-table-wrap"),
    tableHead: document.getElementById("cost-table-head"),
    tableBody: document.getElementById("cost-table-body"),
    empty: document.getElementById("cost-empty"),
    statBqri: document.getElementById("cost-stat-bqri"),
    statRework: document.getElementById("cost-stat-rework"),
    statInspection: document.getElementById("cost-stat-inspection"),
    statTotal: document.getElementById("cost-stat-total"),
    statTotalBrl: document.getElementById("cost-stat-total-brl"),
  };

  const state = {
    payload: null,
    tab: "debit",
    brand: "CHERY",
    period: "",
    quoteDate: "",
    query: "",
    loading: false,
  };

  const tabMeta = {
    debit: { title: "Debit Note", source: "debit_note" },
    rework: { title: "Rework Costs", source: "rework" },
    inspection: { title: "Inspection Costs", source: "inspection" },
    database: { title: "Database Inspection and Rework", source: "database" },
  };

  const numberFormat = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 2 });
  const usdFormat = new Intl.NumberFormat("pt-BR", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
  });
  const brlFormat = new Intl.NumberFormat("pt-BR", {
    style: "currency",
    currency: "BRL",
    minimumFractionDigits: 2,
  });

  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  }

  function normalize(value) {
    return String(value ?? "")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase()
      .trim();
  }

  function fmtNumber(value) {
    return numberFormat.format(Number(value || 0));
  }

  function fmtUsd(value) {
    return usdFormat.format(Number(value || 0));
  }

  function fmtBrl(value) {
    return brlFormat.format(Number(value || 0));
  }

  function fmtRate(value) {
    return Number(value || 0).toLocaleString("pt-BR", {
      minimumFractionDigits: 4,
      maximumFractionDigits: 4,
    });
  }

  function todayIso() {
    const now = new Date();
    const offset = now.getTimezoneOffset();
    return new Date(now.getTime() - offset * 60000).toISOString().slice(0, 10);
  }

  function formatDate(value) {
    const match = String(value || "").match(/^(\d{4})-(\d{2})-(\d{2})$/);
    return match ? `${match[3]}/${match[2]}/${match[1]}` : String(value || "-");
  }

  function showFeedback(message, type = "error") {
    if (!els.feedback) return;
    if (!message) {
      els.feedback.className = "hidden alert";
      els.feedback.textContent = "";
      return;
    }
    const tone = type === "success" ? "alert-success" : type === "warning" ? "alert-warning" : "alert-error";
    els.feedback.className = `alert ${tone}`;
    els.feedback.textContent = message;
  }

  async function requestJson(url, options = {}) {
    const response = await fetch(url, {
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok || payload.ok === false) {
      throw new Error(payload.error || "Não foi possível carregar os custos.");
    }
    return payload;
  }

  function selectedBrandData() {
    return state.payload?.data?.[state.brand] || {
      rates: { rework: 0, inspection: 0 },
      debit_note: [],
      rework: [],
      inspection: [],
      database: [],
      summary: {},
    };
  }

  function renderPeriods() {
    if (!els.period || !state.payload) return;
    const current = state.period;
    els.period.innerHTML = [
      '<option value="">Geral (todos os períodos)</option>',
      ...(state.payload.periods || []).map((period) => (
        `<option value="${escapeHtml(period.value)}">${escapeHtml(period.label)}</option>`
      )),
    ].join("");
    els.period.value = current;
  }

  function renderBrandTabs() {
    if (!els.brandTabs || !state.payload) return;
    const brands = Array.isArray(state.payload.brands) ? state.payload.brands : [];
    if (!brands.includes(state.brand)) state.brand = brands[0] || "CHERY";
    els.brandTabs.innerHTML = brands.map((brand) => `
      <button
        type="button"
        class="btn btn-sm btn-outline brand-tab ${brand === state.brand ? "is-active" : ""}"
        role="tab"
        aria-selected="${brand === state.brand ? "true" : "false"}"
        data-cost-brand="${escapeHtml(brand)}"
      >
        ${escapeHtml(brand)}
      </button>
    `).join("");
  }

  function renderSummary() {
    const summary = selectedBrandData().summary || {};
    if (els.statBqri) els.statBqri.textContent = fmtNumber(summary.bqri_count);
    if (els.statRework) els.statRework.textContent = fmtUsd(summary.rework_cost);
    if (els.statInspection) els.statInspection.textContent = fmtUsd(summary.inspection_cost);
    if (els.statTotal) els.statTotal.textContent = fmtUsd(summary.total_cost);
    const selectedQuote = state.payload?.selected_quote;
    const showBrl = state.tab === "debit" && selectedQuote && Number(selectedQuote.rate) > 0;
    if (els.statTotalBrl) {
      els.statTotalBrl.classList.toggle("hidden", !showBrl);
      els.statTotalBrl.textContent = showBrl
        ? `${fmtBrl(summary.total_cost_brl)} na cotação de ${formatDate(selectedQuote.date)}`
        : "";
    }
  }

  function renderRatePanel() {
    const isCostTab = state.tab === "rework" || state.tab === "inspection";
    els.ratePanel?.classList.toggle("hidden", !isCostTab);
    if (!isCostTab) return;
    const brandData = selectedBrandData();
    const rate = Number(brandData.rates?.[state.tab] || 0);
    if (els.rateTitle) {
      els.rateTitle.textContent = `${state.tab === "rework" ? "Rework" : "Inspection"} Standard Cost · ${state.brand}`;
    }
    if (els.rateInput) els.rateInput.value = rate.toFixed(2);
  }

  function renderDollarPanel() {
    const isDebitTab = state.tab === "debit";
    els.dollarPanel?.classList.toggle("hidden", !isDebitTab);
    if (!isDebitTab || !state.payload) return;

    const quotes = Array.isArray(state.payload.dollar_quotes) ? state.payload.dollar_quotes : [];
    const selected = state.payload.selected_quote || null;
    if (selected?.date) state.quoteDate = selected.date;

    if (els.dollarHistory) {
      els.dollarHistory.innerHTML = quotes.length
        ? quotes.map((quote) => (
          `<option value="${escapeHtml(quote.date)}">${escapeHtml(formatDate(quote.date))} · 1 USD = ${escapeHtml(fmtBrl(quote.rate))}</option>`
        )).join("")
        : '<option value="">Nenhuma cotação salva</option>';
      els.dollarHistory.value = selected?.date || "";
    }
    if (els.dollarDate) els.dollarDate.value = selected?.date || state.quoteDate || todayIso();
    if (els.dollarRate) els.dollarRate.value = selected ? Number(selected.rate).toFixed(4) : "";
  }

  function searchableRows(rows) {
    const query = normalize(state.query);
    if (!query) return rows;
    return rows.filter((row) => normalize([
      row.id,
      row.part_number,
      row.part_name,
      row.model,
      row.vehicle,
      row.period,
      row.issue,
      row.bqri,
      row.code,
      row.type,
    ].join(" ")).includes(query));
  }

  function quantityCell(value) {
    return `<span class="font-semibold tabular-nums">${escapeHtml(fmtNumber(value))}</span>`;
  }

  function moneyCell(value, strong = false, currency = "USD") {
    const formatted = currency === "BRL" ? fmtBrl(value) : fmtUsd(value);
    return `<span class="non-quality-money ${strong ? "font-black" : "font-semibold"}">${escapeHtml(formatted)}</span>`;
  }

  function textCell(value, className = "") {
    const text = String(value ?? "").trim() || "-";
    return `<span class="${className}" title="${escapeHtml(text)}">${escapeHtml(text)}</span>`;
  }

  function tableDefinition() {
    if (state.tab === "debit") {
      return [
        ["Vehicle", (row) => textCell(row.vehicle, "font-semibold")],
        ["Period", (row) => textCell(row.period, "whitespace-nowrap")],
        ["BQRI Qty", (row) => quantityCell(row.bqri_count)],
        ["TTL Qty Reworked", (row) => quantityCell(row.ttl_reworked)],
        ["TTL Inspected", (row) => quantityCell(row.ttl_inspected)],
        ["TTL NG Found", (row) => quantityCell(row.ttl_ng_found)],
        ["Rework Cost (USD)", (row) => moneyCell(row.rework_cost)],
        ["Inspection Cost (USD)", (row) => moneyCell(row.inspection_cost)],
        ["Debit Note (USD)", (row) => moneyCell(row.total_cost, true)],
        ["Exchange Rate", (row) => row.exchange_rate > 0 ? textCell(`1 USD = R$ ${fmtRate(row.exchange_rate)}`, "whitespace-nowrap") : textCell("-")],
        ["Debit Note (BRL)", (row) => row.exchange_rate > 0 ? moneyCell(row.total_cost_brl, true, "BRL") : textCell("-")],
      ];
    }

    const commonStart = [
      ["ID", (row) => textCell(row.id, "non-quality-mono font-bold text-primary whitespace-nowrap")],
      ["Part Number", (row) => textCell(row.part_number, "non-quality-mono font-semibold whitespace-nowrap")],
      ["Part Name", (row) => textCell(row.part_name, "block min-w-48 max-w-72")],
      ["Model", (row) => textCell(row.model, "whitespace-nowrap")],
      ["Period", (row) => textCell(row.period, "whitespace-nowrap")],
      ["Issue", (row) => textCell(row.issue, "block min-w-56 max-w-96 line-clamp-3")],
      ["BQRI", (row) => textCell(row.bqri, "non-quality-mono font-bold whitespace-nowrap")],
      ["Code", (row) => textCell(row.code, "non-quality-mono whitespace-nowrap")],
    ];
    const commonEnd = [
      ["Code Time", (row) => textCell(row.code_time, "non-quality-mono whitespace-nowrap")],
      ["Total Time", (row) => textCell(row.total_time, "non-quality-mono font-bold whitespace-nowrap")],
      ["Standard Cost (USD/h)", (row) => moneyCell(row.standard_cost)],
      ["Total Cost (USD)", (row) => moneyCell(row.total_cost, true)],
    ];

    if (state.tab === "rework") {
      return [...commonStart, ["TTL Qty Reworked", (row) => quantityCell(row.ttl_reworked)], ...commonEnd];
    }
    if (state.tab === "inspection") {
      return [
        ...commonStart,
        ["TTL Inspected", (row) => quantityCell(row.ttl_inspected)],
        ["TTL NG Found", (row) => quantityCell(row.ttl_ng_found)],
        ...commonEnd,
      ];
    }
    return [
      ["Type", (row) => `<span class="badge badge-sm ${row.type === "rework" ? "badge-warning" : "badge-info"}">${row.type === "rework" ? "Rework" : "Inspection"}</span>`],
      ...commonStart,
      ["TTL Qty", (row) => quantityCell(row.type === "rework" ? row.ttl_reworked : row.ttl_inspected)],
      ["TTL NG", (row) => quantityCell(row.ttl_ng_found)],
      ...commonEnd,
      ["Launches", (row) => quantityCell(row.launch_count)],
    ];
  }

  function renderTable() {
    const meta = tabMeta[state.tab];
    const brandData = selectedBrandData();
    const rows = searchableRows(Array.isArray(brandData[meta.source]) ? brandData[meta.source] : []);
    const columns = tableDefinition();
    if (els.tableTitle) els.tableTitle.textContent = meta.title;
    if (els.tableContext) {
      const periodLabel = els.period?.selectedOptions?.[0]?.textContent || "Geral (todos os períodos)";
      els.tableContext.textContent = `${state.brand} · ${periodLabel}`;
    }
    if (els.tableCount) els.tableCount.textContent = `${fmtNumber(rows.length)} registro${rows.length === 1 ? "" : "s"}`;
    if (els.tableHead) {
      els.tableHead.innerHTML = `<tr>${columns.map(([label]) => `<th>${escapeHtml(label)}</th>`).join("")}</tr>`;
    }
    if (els.tableBody) {
      els.tableBody.innerHTML = rows.map((row) => (
        `<tr>${columns.map(([, render]) => `<td>${render(row)}</td>`).join("")}</tr>`
      )).join("");
    }
    const empty = rows.length === 0;
    els.tableWrap?.classList.toggle("hidden", empty);
    els.empty?.classList.toggle("hidden", !empty);
    els.empty?.classList.toggle("grid", empty);
  }

  function render() {
    renderBrandTabs();
    renderSummary();
    renderRatePanel();
    renderDollarPanel();
    renderTable();
  }

  async function loadData({ preservePeriods = false } = {}) {
    if (!urls.data || state.loading) return;
    state.loading = true;
    showFeedback("");
    els.loading?.classList.remove("hidden");
    els.content?.classList.add("hidden");
    if (els.refresh) els.refresh.disabled = true;
    try {
      const url = new URL(urls.data, window.location.origin);
      if (state.period) url.searchParams.set("period", state.period);
      if (state.quoteDate) url.searchParams.set("quote_date", state.quoteDate);
      state.payload = await requestJson(url.toString());
      if (state.payload.selected_quote?.date) state.quoteDate = state.payload.selected_quote.date;
      if (!preservePeriods) renderPeriods();
      render();
      els.loading?.classList.add("hidden");
      els.content?.classList.remove("hidden");
    } catch (error) {
      els.loading?.classList.add("hidden");
      showFeedback(error.message || "Falha ao consolidar os custos.");
    } finally {
      state.loading = false;
      if (els.refresh) els.refresh.disabled = false;
    }
  }

  async function saveRate() {
    if (!urls.rate || !els.rateInput || !(state.tab === "rework" || state.tab === "inspection")) return;
    const value = Number(els.rateInput.value);
    if (!Number.isFinite(value) || value < 0) {
      showFeedback("Informe um custo padrão válido.");
      els.rateInput.focus();
      return;
    }
    els.rateSave.disabled = true;
    els.rateSave.classList.add("loading");
    showFeedback("");
    try {
      const result = await requestJson(urls.rate, {
        method: "PUT",
        body: JSON.stringify({ brand: state.brand, cost_type: state.tab, standard_cost: value }),
      });
      if (window.showToast) window.showToast("success", result.message || "Custo padrão atualizado.");
      await loadData({ preservePeriods: true });
    } catch (error) {
      showFeedback(error.message || "Não foi possível salvar o custo padrão.");
    } finally {
      els.rateSave.disabled = false;
      els.rateSave.classList.remove("loading");
    }
  }

  async function saveDollarRate() {
    if (!urls.dollarRate || !els.dollarDate || !els.dollarRate) return;
    const quoteDate = els.dollarDate.value || "";
    const rate = Number(els.dollarRate.value);
    if (!quoteDate) {
      showFeedback("Informe a data da cotação.");
      els.dollarDate.focus();
      return;
    }
    if (!Number.isFinite(rate) || rate <= 0) {
      showFeedback("Informe uma cotação válida e maior que zero.");
      els.dollarRate.focus();
      return;
    }

    els.dollarSave.disabled = true;
    els.dollarSave.classList.add("loading");
    showFeedback("");
    try {
      const result = await requestJson(urls.dollarRate, {
        method: "PUT",
        body: JSON.stringify({ quote_date: quoteDate, usd_brl_rate: rate }),
      });
      state.quoteDate = result.quote?.date || quoteDate;
      if (window.showToast) window.showToast("success", result.message || "Cotação salva.");
      await loadData({ preservePeriods: true });
    } catch (error) {
      showFeedback(error.message || "Não foi possível salvar a cotação.");
    } finally {
      els.dollarSave.disabled = false;
      els.dollarSave.classList.remove("loading");
    }
  }

  document.querySelectorAll("[data-cost-tab]").forEach((button) => {
    button.addEventListener("click", () => {
      const nextTab = button.dataset.costTab;
      if (!tabMeta[nextTab] || nextTab === state.tab) return;
      state.tab = nextTab;
      document.querySelectorAll("[data-cost-tab]").forEach((tab) => {
        const active = tab.dataset.costTab === state.tab;
        tab.classList.toggle("tab-active", active);
        tab.setAttribute("aria-selected", active ? "true" : "false");
      });
      render();
    });
  });

  els.brandTabs?.addEventListener("click", (event) => {
    const button = event.target.closest("[data-cost-brand]");
    if (!button || button.dataset.costBrand === state.brand) return;
    state.brand = button.dataset.costBrand;
    render();
  });

  els.period?.addEventListener("change", () => {
    state.period = els.period.value || "";
    loadData({ preservePeriods: true });
  });
  els.refresh?.addEventListener("click", () => loadData({ preservePeriods: true }));
  els.search?.addEventListener("input", () => {
    state.query = els.search.value || "";
    renderTable();
  });
  els.rateSave?.addEventListener("click", saveRate);
  els.rateInput?.addEventListener("keydown", (event) => {
    if (event.key === "Enter") saveRate();
  });
  els.dollarHistory?.addEventListener("change", () => {
    if (!els.dollarHistory.value) return;
    state.quoteDate = els.dollarHistory.value;
    loadData({ preservePeriods: true });
  });
  els.dollarSave?.addEventListener("click", saveDollarRate);
  els.dollarRate?.addEventListener("keydown", (event) => {
    if (event.key === "Enter") saveDollarRate();
  });

  loadData();
})();
