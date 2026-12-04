// Global page search (Ctrl+K) over the permission-filtered navigation.
(function(){
  var dialog = document.getElementById('qapp-command');
  if (!dialog) return;
  var input = document.getElementById('qapp-command-input');
  var list = document.getElementById('qapp-command-results');
  var stateEl = document.getElementById('qapp-command-state');
  var url = dialog.getAttribute('data-url') || '';
  var currentSystem = (document.body && document.body.getAttribute('data-current-system')) || '';
  var text = window.QAPPText || {
    normalize: function(value){ return String(value || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase(); },
    highlight: function(target, value){ target.textContent = value; }
  };
  var pages = null;
  var pending = null;
  var results = [];
  var activeIndex = -1;
  var maxResults = 60;

  function setState(message){
    stateEl.textContent = message || '';
    stateEl.hidden = !message;
  }

  function load(){
    if (pages) return Promise.resolve(pages);
    if (pending) return pending;
    pending = fetch(url, { credentials: 'same-origin', headers: { Accept: 'application/json' }, cache: 'no-store' })
      .then(function(response){
        var type = response.headers.get('content-type') || '';
        // A redirect to the login page answers with HTML instead of JSON.
        if (response.redirected || type.indexOf('application/json') === -1) throw new Error('session');
        if (!response.ok) throw new Error('http');
        return response.json();
      })
      .then(function(payload){
        if (!payload || payload.ok !== true || !Array.isArray(payload.items)) throw new Error('payload');
        pages = payload.items.map(function(item){
          return Object.assign({}, item, {
            pageKey: text.normalize(item.page),
            searchKey: text.normalize([item.page, item.section, item.system_label, item.system].join(' '))
          });
        });
        return pages;
      })
      .catch(function(error){
        pending = null;
        throw error;
      });
    return pending;
  }

  function rank(item, terms){
    var score = 0;
    if (item.pageKey.indexOf(terms[0]) === 0) score -= 3;
    else if (item.pageKey.indexOf(terms[0]) !== -1) score -= 2;
    if (item.system === currentSystem) score -= 1;
    return score;
  }

  function search(query){
    var terms = text.normalize(query).split(/\s+/).filter(Boolean);
    if (!terms.length) {
      return {
        terms: terms,
        items: pages.filter(function(item){ return item.system === currentSystem; }).slice(0, maxResults)
      };
    }
    var matched = pages.filter(function(item){
      return terms.every(function(term){ return item.searchKey.indexOf(term) !== -1; });
    });
    matched.sort(function(a, b){ return rank(a, terms) - rank(b, terms); });
    return { terms: terms, items: matched.slice(0, maxResults) };
  }

  function setActive(index){
    var options = list.querySelectorAll('[role="option"]');
    if (!options.length) { activeIndex = -1; input.removeAttribute('aria-activedescendant'); return; }
    activeIndex = (index + options.length) % options.length;
    options.forEach(function(option, position){
      var selected = position === activeIndex;
      option.setAttribute('aria-selected', selected ? 'true' : 'false');
      option.classList.toggle('is-active', selected);
    });
    var active = options[activeIndex];
    input.setAttribute('aria-activedescendant', active.id);
    active.scrollIntoView({ block: 'nearest' });
  }

  function render(){
    var outcome = search(input.value);
    results = outcome.items;
    list.textContent = '';
    results.forEach(function(item, index){
      var option = document.createElement('li');
      option.id = 'qapp-command-option-' + index;
      option.setAttribute('role', 'option');
      var link = document.createElement('a');
      link.href = item.url;
      link.tabIndex = -1;
      var icon = document.createElement('i');
      icon.className = 'bi ' + (item.icon || 'bi-file-earmark') + ' qapp-command-icon';
      icon.setAttribute('aria-hidden', 'true');
      var copy = document.createElement('span');
      copy.className = 'qapp-command-copy';
      var title = document.createElement('strong');
      text.highlight(title, item.page, outcome.terms);
      var path = document.createElement('small');
      text.highlight(path, item.system_label + (item.section ? ' › ' + item.section : ''), outcome.terms);
      copy.appendChild(title);
      copy.appendChild(path);
      link.appendChild(icon);
      link.appendChild(copy);
      if (item.system === currentSystem) {
        var badge = document.createElement('span');
        badge.className = 'qapp-command-badge';
        badge.textContent = 'Sistema atual';
        link.appendChild(badge);
      }
      option.appendChild(link);
      option.addEventListener('mousemove', function(){ if (activeIndex !== index) setActive(index); });
      list.appendChild(option);
    });
    if (!results.length) {
      setState(outcome.terms.length ? 'Nenhuma página encontrada.' : 'Digite para buscar em todos os sistemas liberados para você.');
    } else if (!outcome.terms.length) {
      setState('Páginas do sistema atual. Digite para buscar em todos os sistemas.');
    } else {
      setState(results.length === 1 ? '1 página encontrada' : results.length + ' páginas encontradas');
    }
    setActive(0);
  }

  var returnFocus = null;

  function close(){
    if (typeof dialog.close === 'function') dialog.close();
    else dialog.removeAttribute('open');
  }

  dialog.addEventListener('close', function(){
    if (returnFocus && document.contains(returnFocus) && typeof returnFocus.focus === 'function') returnFocus.focus();
    returnFocus = null;
  });

  function open(){
    if (dialog.open) { input.focus(); return; }
    returnFocus = document.activeElement && document.activeElement !== document.body ? document.activeElement : null;
    input.value = '';
    list.textContent = '';
    setState('Carregando páginas...');
    if (typeof dialog.showModal === 'function') dialog.showModal();
    else dialog.setAttribute('open', '');
    input.focus();
    load().then(render).catch(function(error){
      setState(error && error.message === 'session'
        ? 'Sua sessão expirou. Atualize a página e entre novamente.'
        : 'Não foi possível carregar as páginas. Tente novamente.');
    });
  }

  function go(index){
    var item = results[index];
    if (item) window.location.href = item.url;
  }

  input.addEventListener('input', function(){ if (pages) render(); });
  input.addEventListener('keydown', function(event){
    if (event.key === 'ArrowDown') { event.preventDefault(); setActive(activeIndex + 1); }
    else if (event.key === 'ArrowUp') { event.preventDefault(); setActive(activeIndex - 1); }
    else if (event.key === 'Enter') { event.preventDefault(); go(activeIndex); }
    else if (event.key === 'Escape') { event.preventDefault(); close(); }
  });

  document.querySelectorAll('.js-open-command').forEach(function(button){
    button.addEventListener('click', open);
  });
  // Pages with their own Ctrl+K (e.g. DMS Fornecedores) handle it first and call preventDefault.
  window.addEventListener('keydown', function(event){
    if (event.defaultPrevented || event.altKey || !(event.ctrlKey || event.metaKey)) return;
    if (String(event.key || '').toLowerCase() !== 'k') return;
    event.preventDefault();
    open();
  });
})();
