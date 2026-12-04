/* Painel "Corrigir no registro" das Pendências (SQE e Logística).
 *
 * QappPendenciaCorrecao.render(container, {
 *   bqr, record, item,            // record: {marca, modelo, part_number, part_name, qtde}; item: pendência salva
 *   corrigirUrl, onDone(record)   // onDone recebe o registro atualizado
 * })
 * Só aparece com pendência ABERTA de "Informações incoerentes" que peça Part Number e/ou Quantidade.
 * A troca de peça usa QappPartPicker (Marca › Carro › Versão › Peça) e o servidor reflete a correção em
 * Registros, Listas Mestras e Estoque.
 */
(function () {
  const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  function notify(kind, message) {
    if (typeof window.showToast === 'function') window.showToast(kind, message);
  }

  function pendingInfoItems(item) {
    if (!item || String(item.status || '').toUpperCase() !== 'ABERTA') return new Set();
    const keys = new Set();
    (item.pendencias || []).forEach((entry) => {
      if (String(entry?.tipo_pendencia || '').toUpperCase() !== 'INFO_INCORRETA') return;
      (entry.itens_pendencia || []).forEach((key) => keys.add(String(key || '').trim()));
    });
    return keys;
  }

  function brandKey(marca) {
    const folded = String(marca || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '');
    return ['chery', 'changan', 'hyundai', 'nacional'].find((key) => folded.startsWith(key.slice(0, 4))) || '';
  }

  function render(container, options) {
    if (!container) return;
    const { bqr, corrigirUrl } = options;
    let record = options.record || {};
    const pending = pendingInfoItems(options.item);
    const wantsPart = pending.has('part_number');
    const wantsQty = pending.has('qtde');
    container.innerHTML = '';
    container.classList.toggle('hidden', !(wantsPart || wantsQty) || !bqr);
    if (container.classList.contains('hidden')) return;

    const nacional = String(bqr || '').toUpperCase().startsWith('NBR');
    const recordBrand = brandKey(record.marca);
    let newPart = null;
    let picker = null;

    container.innerHTML = `
      <p class="rc-title"><i class="bi bi-pencil-square" aria-hidden="true"></i> Corrigir no registro</p>
      <p class="rc-hint">A correção é gravada em Registros, Listas Mestras e Estoque, em todas as bases em que o BQR aparece.</p>
      <div class="rc-block ${wantsPart ? '' : 'hidden'}" data-rc-part>
        <span class="rc-label">Part Number</span>
        <dl class="rc-compare" data-rc-compare></dl>
        <div class="flex flex-wrap gap-2">
          <button type="button" class="btn btn-sm btn-outline" data-rc-pick><i class="bi bi-search" aria-hidden="true"></i> Escolher nova peça</button>
          <button type="button" class="btn btn-sm btn-ghost hidden" data-rc-undo>Desfazer escolha</button>
        </div>
        <div class="pp hidden" data-rc-picker></div>
      </div>
      <div class="rc-block ${wantsQty ? '' : 'hidden'}">
        <label class="rc-qty"><span class="rc-label">Quantidade</span>
          <input type="number" min="1" step="1" inputmode="numeric" class="input input-bordered input-sm" data-rc-qty value="${esc(record.qtde ?? '')}" aria-label="Nova quantidade">
          <span class="rq-sub" data-rc-qty-current>Atual: ${esc(record.qtde ?? '—')}</span>
        </label>
      </div>
      <div class="rc-actions">
        <span class="text-xs text-base-content/70" data-rc-feedback aria-live="polite"></span>
        <button type="button" class="btn btn-sm btn-info" data-rc-apply disabled><i class="bi bi-check2" aria-hidden="true"></i> Aplicar correção</button>
      </div>`;

    const $ = (selector) => container.querySelector(selector);
    const qtyInput = $('[data-rc-qty]');
    const applyBtn = $('[data-rc-apply]');
    const pickerBox = $('[data-rc-picker]');

    function qtyChanged() {
      if (!wantsQty || !qtyInput) return false;
      const value = String(qtyInput.value || '').trim();
      return value !== '' && Number(value) !== Number(record.qtde);
    }

    function renderCompare() {
      const rows = [
        ['Atual', `${record.part_number || '—'} · ${record.part_name || '—'} · ${record.modelo || '—'}`, false],
      ];
      if (newPart) rows.push(['Nova', `${newPart.part_number} · ${newPart.part_name} · ${newPart.modelo}`, true]);
      $('[data-rc-compare]').innerHTML = rows.map(([label, value, isNew]) => `<dt>${label}</dt><dd class="${isNew ? 'is-new' : ''}">${esc(value)}</dd>`).join('');
      $('[data-rc-undo]').classList.toggle('hidden', !newPart);
      applyBtn.disabled = !(newPart || qtyChanged());
    }

    function closePicker() {
      picker?.destroy();
      picker = null;
      pickerBox.classList.add('hidden');
      $('[data-rc-pick]').classList.remove('hidden');
    }

    $('[data-rc-pick]').addEventListener('click', () => {
      pickerBox.classList.remove('hidden');
      $('[data-rc-pick]').classList.add('hidden');
      picker = window.QappPartPicker.mount(pickerBox, {
        lockBrand: nacional ? '' : (recordBrand === 'nacional' ? '' : recordBrand),
        nacional,
        onSelect(selection) {
          newPart = selection;
          closePicker();
          renderCompare();
        },
        onCancel: closePicker,
      });
    });
    $('[data-rc-undo]').addEventListener('click', () => { newPart = null; renderCompare(); });
    qtyInput?.addEventListener('input', renderCompare);

    applyBtn.addEventListener('click', async () => {
      const body = { bqr };
      const changes = [];
      if (newPart) {
        body.part = newPart;
        changes.push(`Part Number ${record.part_number || '—'} → ${newPart.part_number} (${newPart.part_name}, ${newPart.modelo})`);
      }
      if (qtyChanged()) {
        const qtde = Number(qtyInput.value);
        if (!Number.isInteger(qtde) || qtde <= 0) {
          notify('warning', 'Informe uma quantidade inteira maior que zero.');
          qtyInput.focus();
          return;
        }
        body.qtde = qtde;
        changes.push(`Quantidade ${record.qtde ?? '—'} → ${qtde}`);
      }
      if (!changes.length) return;
      const message = `Corrigir o BQR ${bqr}? ${changes.join('; ')}. A alteração vale para Registros, Listas Mestras e Estoque.`;
      const confirmed = typeof window.confirmDialog === 'function' ? await window.confirmDialog(message) : false;
      if (!confirmed) return;
      applyBtn.disabled = true;
      $('[data-rc-feedback]').textContent = 'Gravando…';
      try {
        const response = await fetch(corrigirUrl, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
          body: JSON.stringify(body),
        });
        if (!(response.headers.get('Content-Type') || '').includes('application/json')) {
          throw new Error(response.status === 403 ? 'Sem permissão para corrigir este ID.' : `Resposta inesperada (HTTP ${response.status}).`);
        }
        const payload = await response.json();
        if (!response.ok || !payload.ok) throw new Error(payload.error || 'Falha ao aplicar a correção.');
        record = payload.record || record;
        newPart = null;
        if (qtyInput) qtyInput.value = record.qtde ?? '';
        const currentQty = $('[data-rc-qty-current]');
        if (currentQty) currentQty.textContent = `Atual: ${record.qtde ?? '—'}`;
        $('[data-rc-feedback]').textContent = `Gravado em ${payload.updated?.total ?? 0} registro(s).`;
        notify('success', `BQR ${bqr} corrigido.`);
        renderCompare();
        options.onDone?.(record);
      } catch (error) {
        $('[data-rc-feedback]').textContent = '';
        notify('error', error.message || 'Falha ao aplicar a correção.');
        renderCompare();
      }
    });

    renderCompare();
  }

  window.QappPendenciaCorrecao = { render };
})();
