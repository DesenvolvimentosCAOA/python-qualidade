(() => {
  const page = document.querySelector('.dnd-page');
  if (!page) return;
  const normalize = value => value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const search = page.querySelector('#dnd-class-search');
  const style = page.querySelector('#dnd-class-style');
  const classes = [...page.querySelectorAll('.dnd-class')].map(element => ({ element, text: normalize(element.textContent) }));
  function filterClasses() {
    const query = normalize(search.value.trim());
    let count = 0;
    for (const item of classes) {
      const visible = (style.value === 'all' || item.element.dataset.style === style.value) && item.text.includes(query);
      item.element.hidden = !visible;
      if (visible) count++;
    }
    page.querySelector('#dnd-class-count').textContent = `${count} ${count === 1 ? 'classe' : 'classes'}`;
    page.querySelector('#dnd-class-empty').hidden = count !== 0;
  }
  search.addEventListener('input', filterClasses);
  style.addEventListener('change', filterClasses);

  const form = page.querySelector('#dnd-roll-form');
  const die = page.querySelector('#dnd-die');
  const quantity = page.querySelector('#dnd-quantity');
  const modifier = page.querySelector('#dnd-modifier');
  const mode = page.querySelector('#dnd-roll-mode');
  const history = page.querySelector('#dnd-roll-history');
  const clear = page.querySelector('#dnd-clear-rolls');
  function syncMode() {
    const isD20 = die.value === '20';
    if (!isD20) mode.value = 'normal';
    mode.disabled = !isD20;
    quantity.disabled = mode.value !== 'normal';
    if (quantity.disabled) quantity.value = '1';
  }
  die.addEventListener('change', syncMode);
  mode.addEventListener('change', syncMode);
  // Rejection sampling avoids modulo bias for dice whose face count does not divide 2^32.
  function rollDie(faces) {
    const ceiling = Math.floor(0x100000000 / faces) * faces;
    const value = new Uint32Array(1);
    do { crypto.getRandomValues(value); } while (value[0] >= ceiling);
    return value[0] % faces + 1;
  }
  form.addEventListener('submit', event => {
    event.preventDefault();
    if (!form.reportValidity()) return;
    const faces = Number(die.value);
    const count = Number(quantity.value);
    const bonus = Number(modifier.value);
    if (![4,6,8,10,12,20,100].includes(faces) || !Number.isInteger(count) || count < 1 || count > 20 || !Number.isInteger(bonus) || bonus < -100 || bonus > 100) return;
    const special = faces === 20 && mode.value !== 'normal';
    const rolls = Array.from({length: special ? 2 : count}, () => rollDie(faces));
    const subtotal = special ? (mode.value === 'advantage' ? Math.max(...rolls) : Math.min(...rolls)) : rolls.reduce((sum, value) => sum + value, 0);
    const suffix = bonus === 0 ? '' : ` ${bonus > 0 ? '+' : '-'} ${Math.abs(bonus)}`;
    const expression = special ? `2d20 (${mode.value === 'advantage' ? 'maior' : 'menor'}: ${subtotal})${suffix}` : `${count}d${faces}${suffix}`;
    const detail = `${expression} | Dados: ${rolls.join(', ')}`;
    page.querySelector('#dnd-roll-total').textContent = String(subtotal + bonus);
    page.querySelector('#dnd-roll-breakdown').textContent = detail;
    history.querySelector('.dnd-history-empty')?.remove();
    const row = document.createElement('li');
    const label = document.createElement('span');
    const total = document.createElement('strong');
    label.textContent = detail;
    total.textContent = String(subtotal + bonus);
    row.append(label, total);
    history.prepend(row);
    while (history.children.length > 10) history.lastElementChild.remove();
    clear.disabled = false;
  });
  clear.addEventListener('click', () => {
    const empty = document.createElement('li');
    empty.className = 'dnd-history-empty';
    empty.textContent = 'Nenhuma rolagem nesta visita.';
    history.replaceChildren(empty);
    clear.disabled = true;
    page.querySelector('#dnd-roll-total').textContent = '—';
    page.querySelector('#dnd-roll-breakdown').textContent = 'Aguardando rolagem.';
  });
  syncMode();
})();
