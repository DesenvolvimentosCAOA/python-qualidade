(function(){
  var sidenavMounted = false;

  function isDesktop(){
    try { return window.matchMedia('(min-width: 1024px)').matches; }
    catch (e) { return true; }
  }

  function getSidebarSystem(drawer){
    return drawer ? (drawer.getAttribute('data-system') || 'app') : 'app';
  }

  function updateNavbarSidebarButton(collapsed){
    var button = document.querySelector('.js-toggle-sidenav');
    if (!button) return;
    var icon = button.querySelector('.js-sidebar-toggle-icon');
    var label = collapsed ? 'Expandir menu lateral' : 'Recolher menu lateral';
    button.setAttribute('aria-label', label);
    button.setAttribute('title', label);
    button.setAttribute('aria-expanded', collapsed ? 'false' : 'true');
    if (icon) icon.className = 'bi js-sidebar-toggle-icon ' + (collapsed ? 'bi-layout-sidebar' : 'bi-layout-sidebar-inset');
  }

  function setDesktopSidebarCollapsed(collapsed, persist){
    var drawer = document.getElementById('tw-sidenav');
    var system = getSidebarSystem(drawer);
    if (persist !== false) {
      try { localStorage.setItem('sb:' + system + ':collapsed', collapsed ? '1' : '0'); }
      catch (e) {}
    }
    document.documentElement.classList.toggle('sidebar-collapsed', collapsed);
    updateNavbarSidebarButton(collapsed);
    try { document.dispatchEvent(new CustomEvent('qapp:sidebar-collapse', { detail: { collapsed: collapsed } })); } catch (e) {}
  }

  function mountSidenav(){
    if (sidenavMounted) return true;
    var template = document.getElementById('tpl-sidenav');
    if (!template || !template.content) return false;
    try {
      document.body.appendChild(template.content.cloneNode(true));
      sidenavMounted = true;

      var closeButton = document.querySelector('.js-close-sidenav');
      var overlay = document.querySelector('.js-sidenav-overlay');
      if (closeButton) {
        closeButton.addEventListener('click', function(){
          if (isDesktop()) setDesktopSidebarCollapsed(true, true);
          else setSidenav(false);
        });
      }
      if (overlay) overlay.addEventListener('click', function(){ setSidenav(false); });

      var drawer = document.getElementById('tw-sidenav');
      if (drawer) drawer.style.transform = '';
      return true;
    } catch (e) {
      return false;
    }
  }

  function outsideClickOnce(target, onClose){
    function handler(event){
      if (!target.contains(event.target)) {
        document.removeEventListener('click', handler, true);
        try { if (onClose) onClose(); } catch (e) {}
      }
    }
    setTimeout(function(){ document.addEventListener('click', handler, true); }, 0);
  }

  function setSidenav(open){
    if (!sidenavMounted && !mountSidenav()) return;
    var drawer = document.getElementById('tw-sidenav');
    var overlay = document.querySelector('.js-sidenav-overlay');
    if (!drawer || !overlay) return;

    if (open) {
      drawer.classList.remove('-translate-x-full');
      overlay.classList.remove('hidden');
      highlightActiveLink();
      initSidebarPersistence();
      initSidebarSearch();
      initSidebarFavorites();
      scrollActiveLinkIntoView();
      outsideClickOnce(drawer, function(){ setSidenav(false); });
    } else {
      drawer.classList.add('-translate-x-full');
      overlay.classList.add('hidden');
    }

    try {
      localStorage.setItem('drawer:' + getSidebarSystem(drawer), open ? '1' : '0');
    } catch (e) {}
  }

  function initDesktopSidenavCollapse(){
    var drawer = document.getElementById('tw-sidenav');
    if (!drawer) return;
    var key = 'sb:' + getSidebarSystem(drawer) + ':collapsed';
    var toggleButton = document.querySelector('.js-toggle-sidenav');

    function applyState(){
      if (!isDesktop()) {
        document.documentElement.classList.remove('sidebar-collapsed');
        updateNavbarSidebarButton(false);
        return;
      }
      var collapsed = false;
      try { collapsed = localStorage.getItem(key) === '1'; } catch (e) {}
      setDesktopSidebarCollapsed(collapsed, false);
    }

    if (toggleButton && !toggleButton._sidebarToggleInited) {
      toggleButton.addEventListener('click', function(){
        var collapsed = document.documentElement.classList.contains('sidebar-collapsed');
        setDesktopSidebarCollapsed(!collapsed, true);
      });
      toggleButton._sidebarToggleInited = true;
    }

    applyState();
    window.addEventListener('resize', applyState);
  }

  function initSidenav(){
    var openButton = document.querySelector('.js-open-sidenav');
    if (openButton) openButton.addEventListener('click', function(){ setSidenav(true); });

    if (isDesktop()) mountSidenav();

    try {
      var startX = 0;
      var tracking = false;

      function onStart(event){
        if (isDesktop()) return;
        var point = event.touches && event.touches.length ? event.touches[0] : event;
        if (point.clientX <= 24) {
          startX = point.clientX;
          tracking = true;
        }
      }

      function onMove(event){
        if (!tracking) return;
        var point = event.touches && event.touches.length ? event.touches[0] : event;
        if (point.clientX - startX > 40) {
          tracking = false;
          setSidenav(true);
        }
      }

      function onEnd(){ tracking = false; }
      document.addEventListener('touchstart', onStart, { passive: true });
      document.addEventListener('touchmove', onMove, { passive: true });
      document.addEventListener('touchend', onEnd, { passive: true });
      document.addEventListener('pointerdown', onStart, { passive: true });
      document.addEventListener('pointermove', onMove, { passive: true });
      document.addEventListener('pointerup', onEnd, { passive: true });
    } catch (e) {}
  }

  function normalizePath(value){
    var path = String(value || '').split('?')[0].replace(/\/+$/, '');
    return path || '/';
  }

  function highlightActiveLink(){
    var drawer = document.getElementById('tw-sidenav');
    if (!drawer) return null;
    var currentPath = normalizePath(window.location.pathname);
    var activeLink = null;

    drawer.querySelectorAll('a[href]').forEach(function(link){
      link.classList.remove('active');
      link.removeAttribute('aria-current');
      var href = '';
      try { href = new URL(link.getAttribute('href'), window.location.origin).pathname; }
      catch (e) { href = link.getAttribute('href'); }
      if (normalizePath(href) === currentPath) activeLink = link;
    });

    if (activeLink) {
      activeLink.classList.add('active');
      activeLink.setAttribute('aria-current', 'page');
      var section = activeLink.closest('[data-sidebar-section]');
      if (section) section.setAttribute('data-active-section', 'true');
    }
    return activeLink;
  }

  function initSidebarPersistence(){
    var drawer = document.getElementById('tw-sidenav');
    if (!drawer || drawer._persistenceInited) return;

    var system = getSidebarSystem(drawer);
    var scrollKey = 'sb:' + system + ':scroll';
    var cookieKey = 'sb_' + system + '_open';
    var sections = Array.prototype.slice.call(drawer.querySelectorAll('details[data-key]'));
    var activeLink = drawer.querySelector('a.active');
    var activeSection = activeLink ? activeLink.closest('details[data-key]') : null;

    function setCookie(name, value){
      try { document.cookie = name + '=' + String(value) + '; Max-Age=' + (60 * 60 * 24 * 365) + '; Path=/; SameSite=Lax'; }
      catch (e) {}
    }

    function readOpenCookie(){
      try {
        var prefix = cookieKey + '=';
        var entry = document.cookie.split('; ').find(function(item){ return item.indexOf(prefix) === 0; });
        return entry ? decodeURIComponent(entry.slice(prefix.length)).split(',').filter(Boolean) : [];
      } catch (e) {
        return [];
      }
    }

    function saveOpen(){
      var openKeys = sections.filter(function(section){ return section.open; }).map(function(section){ return section.getAttribute('data-key'); });
      setCookie(cookieKey, openKeys.join(','));
    }

    function syncDetailsVisibility(section){
      Array.prototype.slice.call(section.children).forEach(function(child){
        if (child.tagName && child.tagName.toLowerCase() !== 'summary') child.hidden = !section.open;
      });
    }

    function updateToggleAllButton(){
      var button = drawer.querySelector('.js-sb-toggle-all');
      if (!button) return;
      var allOpen = sections.length > 0 && sections.every(function(section){ return section.open; });
      var label = allOpen ? 'Recolher tudo' : 'Expandir tudo';
      button.setAttribute('aria-label', label);
      button.setAttribute('title', label);
      button.setAttribute('aria-pressed', allOpen ? 'true' : 'false');
      var icon = button.querySelector('.bi');
      if (icon) icon.className = 'bi ' + (allOpen ? 'bi-arrows-collapse' : 'bi-arrows-expand');
    }

    function batchSections(callback, persist){
      drawer._batchingSections = true;
      callback();
      sections.forEach(syncDetailsVisibility);
      updateToggleAllButton();
      if (persist !== false) saveOpen();
      setTimeout(function(){ drawer._batchingSections = false; }, 0);
    }

    function restoreFocusedState(){
      var fallback = null;
      if (!activeSection) {
        var saved = readOpenCookie();
        fallback = sections.find(function(section){ return saved.indexOf(section.getAttribute('data-key')) !== -1; }) || null;
      }
      batchSections(function(){
        sections.forEach(function(section){ section.open = section === (activeSection || fallback); });
      }, false);
    }

    restoreFocusedState();

    sections.forEach(function(section){
      var summary = section.querySelector('summary');
      if (summary) {
        summary.addEventListener('click', function(event){
          if (drawer.dataset.filtering === '1') return;
          if (section === activeSection && section.open) event.preventDefault();
        });
      }
      section.addEventListener('toggle', function(){
        syncDetailsVisibility(section);
        if (drawer._batchingSections || drawer.dataset.filtering === '1') return;
        if (section.open) {
          batchSections(function(){
            sections.forEach(function(other){ if (other !== section) other.open = false; });
          }, true);
        } else {
          saveOpen();
          updateToggleAllButton();
        }
      });
    });

    var toggleAllButton = drawer.querySelector('.js-sb-toggle-all');
    if (toggleAllButton) {
      toggleAllButton.addEventListener('click', function(){
        var allOpen = sections.length > 0 && sections.every(function(section){ return section.open; });
        batchSections(function(){
          sections.forEach(function(section){ section.open = allOpen ? section === activeSection : true; });
        }, true);
      });
    }

    var scrollContainer = drawer.querySelector('.sidebar-navigation') || drawer;
    function saveScroll(){
      try { localStorage.setItem(scrollKey, String(scrollContainer.scrollTop || 0)); } catch (e) {}
    }
    function restoreScroll(){
      var value = 0;
      try { value = parseInt(localStorage.getItem(scrollKey) || '0', 10); } catch (e) {}
      scrollContainer.scrollTop = isNaN(value) ? 0 : value;
    }
    scrollContainer.addEventListener('scroll', function(){
      if (drawer._scrollFrame) return;
      drawer._scrollFrame = requestAnimationFrame(function(){
        saveScroll();
        drawer._scrollFrame = null;
      });
    });

    drawer._restoreFocusedState = restoreFocusedState;
    drawer._updateToggleAllButton = updateToggleAllButton;
    restoreScroll();
    drawer._persistenceInited = true;
  }

  function normalizeText(value){
    return String(value || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
  }

  // Writes `text` into `target`, wrapping accent-insensitive matches of `terms` in <mark>.
  function highlightText(target, text, terms){
    var source = String(text || '');
    target.textContent = '';
    var activeTerms = (terms || []).filter(Boolean);
    if (!activeTerms.length) { target.textContent = source; return; }
    var normalized = '';
    var indexMap = [];
    for (var i = 0; i < source.length; i += 1) {
      var piece = normalizeText(source.charAt(i));
      for (var j = 0; j < piece.length; j += 1) { normalized += piece.charAt(j); indexMap.push(i); }
    }
    var marks = [];
    activeTerms.forEach(function(term){
      var at = normalized.indexOf(term);
      while (at !== -1) {
        marks.push([indexMap[at], indexMap[at + term.length - 1] + 1]);
        at = normalized.indexOf(term, at + term.length);
      }
    });
    marks.sort(function(a, b){ return a[0] - b[0]; });
    var cursor = 0;
    marks.forEach(function(range){
      if (range[1] <= cursor) return;
      var startAt = Math.max(range[0], cursor);
      if (startAt > cursor) target.appendChild(document.createTextNode(source.slice(cursor, startAt)));
      var mark = document.createElement('mark');
      mark.textContent = source.slice(startAt, range[1]);
      target.appendChild(mark);
      cursor = range[1];
    });
    if (cursor < source.length) target.appendChild(document.createTextNode(source.slice(cursor)));
  }

  window.QAPPText = { normalize: normalizeText, highlight: highlightText };

  function isRailMode(){
    return isDesktop() && document.documentElement.classList.contains('sidebar-collapsed');
  }

  function scrollActiveLinkIntoView(){
    var drawer = document.getElementById('tw-sidenav');
    var active = drawer ? drawer.querySelector('.sidebar-menu a.active') : null;
    var container = drawer ? drawer.querySelector('.sidebar-navigation') : null;
    if (!active || !container || isRailMode()) return;
    var box = container.getBoundingClientRect();
    var rect = active.getBoundingClientRect();
    if (rect.top < box.top || rect.bottom > box.bottom) {
      container.scrollTop += rect.top - box.top - (box.height / 2) + (rect.height / 2);
    }
  }

  function initSidebarSearch(){
    var drawer = document.getElementById('tw-sidenav');
    var input = document.getElementById('sidebar-search');
    var emptyState = document.getElementById('sidebar-search-empty');
    if (!drawer || !input || input._sidebarSearchInited) return;

    drawer.querySelectorAll('.sidebar-menu .sidebar-link').forEach(function(link){
      if (!link.dataset.label) link.dataset.label = link.textContent.trim();
    });

    function applyFilter(){
      var terms = normalizeText(input.value).split(/\s+/).filter(Boolean);
      var query = terms.join(' ');
      var sections = Array.prototype.slice.call(drawer.querySelectorAll('[data-sidebar-section]'));
      var favorites = drawer.querySelector('[data-sidebar-favorites]');
      var visibleSections = 0;
      drawer.dataset.filtering = query ? '1' : '0';
      drawer._batchingSections = true;
      if (favorites) favorites.classList.toggle('is-filtering', !!query);

      sections.forEach(function(section){
        var details = section.querySelector('details[data-key]');
        var titleEl = section.querySelector('.sidebar-section-title');
        var sectionText = normalizeText(titleEl ? titleEl.textContent : '');
        var sectionMatches = !!query && terms.every(function(term){ return sectionText.indexOf(term) !== -1; });
        var visibleItems = 0;

        section.querySelectorAll('[data-sidebar-item]').forEach(function(item){
          var link = item.querySelector('.sidebar-link');
          var label = link ? link.dataset.label : item.textContent;
          var text = sectionText + ' ' + normalizeText(label);
          var matches = !query || terms.every(function(term){ return text.indexOf(term) !== -1; });
          item.hidden = !matches;
          if (link) highlightText(link, label, query ? terms : []);
          if (matches) visibleItems += 1;
        });

        var sectionVisible = !query || sectionMatches || visibleItems > 0;
        section.hidden = !sectionVisible;
        if (sectionVisible) visibleSections += 1;
        if (details && query) details.open = sectionVisible;
      });

      if (!query && drawer._restoreFocusedState) drawer._restoreFocusedState();
      if (emptyState) emptyState.classList.toggle('hidden', visibleSections > 0);
      if (drawer._updateToggleAllButton) drawer._updateToggleAllButton();
      setTimeout(function(){ drawer._batchingSections = false; }, 0);
    }

    input.addEventListener('input', applyFilter);
    input.addEventListener('keydown', function(event){
      if (event.key === 'Escape') {
        input.value = '';
        applyFilter();
        input.blur();
      } else if (event.key === 'Enter') {
        var first = drawer.querySelector('.sidebar-menu [data-sidebar-section]:not([hidden]) [data-sidebar-item]:not([hidden]) .sidebar-link');
        if (first && input.value.trim()) { event.preventDefault(); first.click(); }
      }
    });
    document.addEventListener('keydown', function(event){
      if (event.key !== '/' || event.ctrlKey || event.metaKey || event.altKey || event.defaultPrevented) return;
      var target = event.target;
      if (target && (target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName))) return;
      if (document.querySelector('dialog[open]') || isRailMode()) return;
      if (!isDesktop()) setSidenav(true);
      event.preventDefault();
      input.focus();
    });
    input._sidebarSearchInited = true;
  }

  function initSidebarFavorites(){
    var drawer = document.getElementById('tw-sidenav');
    if (!drawer || drawer._favoritesInited) return;
    var container = drawer.querySelector('[data-sidebar-favorites]');
    var list = container ? container.querySelector('.sidebar-favorites-list') : null;
    var head = container ? container.querySelector('.sidebar-favorites-head') : null;
    var counter = container ? container.querySelector('[data-favorites-count]') : null;
    if (!container || !list) return;
    // Per-browser convenience only; never the source of permissions.
    var storageKey = 'qapp:sb-favs:' + (drawer.getAttribute('data-user') || 'anon') + ':' + getSidebarSystem(drawer);
    var maxFavorites = 8;

    function read(){
      try {
        var value = JSON.parse(localStorage.getItem(storageKey) || '[]');
        return Array.isArray(value) ? value.filter(function(item){ return typeof item === 'string'; }) : [];
      } catch (e) { return []; }
    }
    function write(values){
      try { localStorage.setItem(storageKey, JSON.stringify(values)); } catch (e) {}
    }
    function menuLinks(){
      return Array.prototype.slice.call(drawer.querySelectorAll('.sidebar-menu .sidebar-link[href]'));
    }
    function pathOf(link){ return normalizePath(link.getAttribute('href')); }

    function makeToggle(label, path){
      var button = document.createElement('button');
      button.type = 'button';
      button.className = 'sidebar-fav-toggle';
      button.setAttribute('data-fav-path', path);
      button.setAttribute('data-fav-label', label);
      var icon = document.createElement('i');
      icon.setAttribute('aria-hidden', 'true');
      button.appendChild(icon);
      return button;
    }

    function syncToggle(button, saved){
      var pinned = saved.indexOf(button.getAttribute('data-fav-path')) !== -1;
      var label = button.getAttribute('data-fav-label');
      var text = pinned ? 'Remover ' + label + ' dos favoritos' : 'Fixar ' + label + ' nos favoritos';
      button.disabled = !pinned && saved.length >= maxFavorites;
      if (button.disabled) text = 'Limite de ' + maxFavorites + ' favoritos atingido';
      button.setAttribute('aria-pressed', pinned ? 'true' : 'false');
      button.setAttribute('aria-label', text);
      button.setAttribute('title', text);
      button.firstChild.className = 'bi ' + (pinned ? 'bi-star-fill' : 'bi-star');
    }

    function render(){
      var byPath = {};
      menuLinks().forEach(function(link){ byPath[pathOf(link)] = link; });
      // Only pages still present in the permission-filtered menu are shown.
      var saved = read().filter(function(path){ return byPath[path]; });
      list.textContent = '';
      saved.forEach(function(path){
        var source = byPath[path];
        var label = source.dataset.label || source.textContent.trim();
        var li = document.createElement('li');
        li.setAttribute('data-favorite-item', '');
        var link = document.createElement('a');
        link.className = 'sidebar-link' + (source.classList.contains('active') ? ' active' : '');
        link.href = source.getAttribute('href');
        link.textContent = label;
        if (source.classList.contains('active')) link.setAttribute('aria-current', 'page');
        li.appendChild(link);
        li.appendChild(makeToggle(label, path));
        list.appendChild(li);
      });
      container.hidden = saved.length === 0;
      if (counter) counter.textContent = String(saved.length);
      drawer.querySelectorAll('.sidebar-fav-toggle').forEach(function(button){ syncToggle(button, saved); });
    }

    menuLinks().forEach(function(link){
      if (!link.dataset.label) link.dataset.label = link.textContent.trim();
      var item = link.closest('[data-sidebar-item]');
      if (item && !item.querySelector('.sidebar-fav-toggle')) item.appendChild(makeToggle(link.dataset.label, pathOf(link)));
    });

    drawer.addEventListener('click', function(event){
      var button = event.target.closest ? event.target.closest('.sidebar-fav-toggle') : null;
      if (!button || !drawer.contains(button)) return;
      event.preventDefault();
      var path = button.getAttribute('data-fav-path');
      var fromFavorites = list.contains(button);
      var saved = read();
      var index = saved.indexOf(path);
      if (index === -1) { if (saved.length < maxFavorites) saved.push(path); }
      else saved.splice(index, 1);
      write(saved);
      render();
      if (!fromFavorites) {
        var again = Array.prototype.slice.call(drawer.querySelectorAll('.sidebar-menu .sidebar-fav-toggle')).filter(function(item){
          return item.getAttribute('data-fav-path') === path;
        })[0];
        if (again) again.focus();
      } else if (head && !container.hidden) {
        head.focus();
      }
    });

    if (head) {
      head.addEventListener('click', function(){
        if (isRailMode()) return;
        var expanded = head.getAttribute('aria-expanded') !== 'false';
        head.setAttribute('aria-expanded', expanded ? 'false' : 'true');
        list.hidden = expanded;
      });
    }

    render();
    drawer._favoritesInited = true;
  }

  function initSidebarRail(){
    var drawer = document.getElementById('tw-sidenav');
    if (!drawer || drawer._railInited) return;
    var flyout = document.createElement('div');
    flyout.className = 'sidebar-flyout';
    flyout.id = 'sidebar-flyout';
    flyout.setAttribute('role', 'group');
    flyout.hidden = true;
    document.body.appendChild(flyout);
    var currentTrigger = null;
    var openTimer = null;
    var closeTimer = null;

    function linksFor(trigger){
      var holder = trigger.closest('[data-sidebar-favorites]') || trigger.closest('details');
      var list = holder ? holder.querySelector('.sidebar-favorites-list, .sidebar-submenu') : null;
      return list ? Array.prototype.slice.call(list.querySelectorAll('.sidebar-link[href]')) : [];
    }

    function close(returnFocus){
      clearTimeout(openTimer);
      clearTimeout(closeTimer);
      if (flyout.hidden) return;
      flyout.hidden = true;
      if (currentTrigger && returnFocus) currentTrigger.focus();
      currentTrigger = null;
    }

    function open(trigger, focusFirst){
      clearTimeout(closeTimer);
      if (currentTrigger !== trigger || flyout.hidden) {
        var titleEl = trigger.querySelector('.sidebar-section-title');
        flyout.textContent = '';
        var title = document.createElement('p');
        title.className = 'sidebar-flyout-title';
        title.textContent = titleEl ? titleEl.textContent.trim() : '';
        flyout.appendChild(title);
        flyout.setAttribute('aria-label', title.textContent);
        var list = document.createElement('ul');
        linksFor(trigger).forEach(function(source){
          var li = document.createElement('li');
          var link = document.createElement('a');
          link.href = source.getAttribute('href');
          link.className = 'sidebar-flyout-link' + (source.classList.contains('active') ? ' active' : '');
          if (source.classList.contains('active')) link.setAttribute('aria-current', 'page');
          link.textContent = source.dataset.label || source.textContent.trim();
          li.appendChild(link);
          list.appendChild(li);
        });
        flyout.appendChild(list);
        flyout.hidden = false;
        var rect = trigger.getBoundingClientRect();
        var drawerRect = drawer.getBoundingClientRect();
        var top = Math.min(rect.top, window.innerHeight - flyout.offsetHeight - 8);
        flyout.style.top = Math.max(drawerRect.top + 4, top) + 'px';
        flyout.style.left = (drawerRect.right + 6) + 'px';
        currentTrigger = trigger;
      }
      if (focusFirst) { var first = flyout.querySelector('a'); if (first) first.focus(); }
    }

    function scheduleClose(){
      clearTimeout(openTimer);
      clearTimeout(closeTimer);
      closeTimer = setTimeout(function(){ close(false); }, 220);
    }

    drawer.addEventListener('click', function(event){
      if (!isRailMode()) return;
      var trigger = event.target.closest ? event.target.closest('[data-rail-trigger]') : null;
      if (!trigger || !drawer.contains(trigger)) return;
      event.preventDefault();
      event.stopPropagation();
      var keyboard = event.detail === 0;
      if (!keyboard && currentTrigger === trigger && !flyout.hidden) close(false);
      else open(trigger, keyboard);
    }, true);

    drawer.addEventListener('keydown', function(event){
      if (!isRailMode() || event.key !== 'ArrowRight') return;
      var trigger = event.target.closest ? event.target.closest('[data-rail-trigger]') : null;
      if (trigger) { event.preventDefault(); open(trigger, true); }
    });

    drawer.addEventListener('mouseover', function(event){
      if (!isRailMode()) return;
      var trigger = event.target.closest ? event.target.closest('[data-rail-trigger]') : null;
      if (!trigger) return;
      clearTimeout(closeTimer);
      clearTimeout(openTimer);
      openTimer = setTimeout(function(){ open(trigger, false); }, 90);
    });
    drawer.addEventListener('mouseleave', scheduleClose);
    flyout.addEventListener('mouseenter', function(){ clearTimeout(closeTimer); });
    flyout.addEventListener('mouseleave', scheduleClose);

    flyout.addEventListener('keydown', function(event){
      var links = Array.prototype.slice.call(flyout.querySelectorAll('a'));
      var index = links.indexOf(document.activeElement);
      if (event.key === 'Escape' || event.key === 'ArrowLeft') { event.preventDefault(); close(true); }
      else if (event.key === 'ArrowDown' && links.length) { event.preventDefault(); (links[index + 1] || links[0]).focus(); }
      else if (event.key === 'ArrowUp' && links.length) { event.preventDefault(); (links[index - 1] || links[links.length - 1]).focus(); }
      else if (event.key === 'Tab') { event.preventDefault(); close(true); }
    });
    document.addEventListener('keydown', function(event){ if (event.key === 'Escape' && !flyout.hidden) close(true); });
    document.addEventListener('click', function(event){
      if (flyout.hidden || flyout.contains(event.target) || drawer.contains(event.target)) return;
      close(false);
    });
    window.addEventListener('resize', function(){ close(false); });
    var nav = drawer.querySelector('.sidebar-navigation');
    if (nav) nav.addEventListener('scroll', function(){ close(false); }, { passive: true });
    document.addEventListener('qapp:sidebar-collapse', function(){ close(false); });
    drawer._railInited = true;
  }

  document.addEventListener('DOMContentLoaded', function(){
    try {
      initSidenav();
      highlightActiveLink();
      initSidebarPersistence();
      initSidebarSearch();
      initSidebarFavorites();
      initSidebarRail();
      initDesktopSidenavCollapse();
      scrollActiveLinkIntoView();
      document.documentElement.classList.remove('pre-hide-sidenav');
      requestAnimationFrame(function(){ document.documentElement.classList.remove('sidenav-boot'); });
    } catch (e) {}
  });
})();
