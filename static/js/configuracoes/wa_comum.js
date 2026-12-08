// Configurações › WhatsApp: utilitários comuns das telas (fetch JSON, toast, datas).
(() => {
  const esc = (v) => (window.QAPP && window.QAPP.esc ? window.QAPP.esc(v) : String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])));
  const toast = (kind, msg) => (window.showToast ? window.showToast(kind, msg) : null);

  async function api(url, corpo) {
    const opcoes = { credentials: 'same-origin', cache: 'no-store', headers: { Accept: 'application/json' } };
    if (corpo !== undefined) Object.assign(opcoes, { method: 'POST', headers: { Accept: 'application/json', 'Content-Type': 'application/json' }, body: JSON.stringify(corpo) });
    const resp = await fetch(url, opcoes);
    const tipo = resp.headers.get('Content-Type') || '';
    if (!tipo.includes('application/json')) throw new Error(`Resposta inesperada do servidor (${resp.status}).`);
    const dados = await resp.json();
    if (!resp.ok || !dados.ok) throw new Error(dados.error || 'Não foi possível concluir.');
    return dados;
  }

  // 'YYYY-MM-DD HH:MM:SS' -> 'DD/MM/YYYY HH:MM'
  function dataHora(v) {
    const m = /^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})/.exec(String(v || ''));
    return m ? `${m[3]}/${m[2]}/${m[1]} ${m[4]}:${m[5]}` : esc(v || '');
  }

  function telefone(v) {
    const d = String(v || '').replace(/\D/g, '');
    if (d.startsWith('55') && d.length >= 12) return `+55 (${d.slice(2, 4)}) ${d.slice(4, -4)}-${d.slice(-4)}`;
    return d ? `+${d}` : '';
  }

  const semAcento = (v) => String(v || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();

  window.QAPPWa = { esc, toast, api, dataHora, telefone, semAcento };
})();
