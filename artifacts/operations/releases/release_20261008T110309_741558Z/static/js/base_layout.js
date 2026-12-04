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
    if (icon) icon.textContent = collapsed ? 'menu' : 'menu_open';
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
      var icon = button.querySelector('.material-icons');
      if (icon) icon.textContent = allOpen ? 'unfold_less' : 'unfold_more';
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

  function initSidebarSearch(){
    var drawer = document.getElementById('tw-sidenav');
    var input = document.getElementById('sidebar-search');
    var emptyState = document.getElementById('sidebar-search-empty');
    if (!drawer || !input || input._sidebarSearchInited) return;

    function normalize(value){
      return String(value || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();
    }

    function applyFilter(){
      var query = normalize(input.value);
      var sections = Array.prototype.slice.call(drawer.querySelectorAll('[data-sidebar-section]'));
      var visibleSections = 0;
      drawer.dataset.filtering = query ? '1' : '0';
      drawer._batchingSections = true;

      sections.forEach(function(section){
        var details = section.querySelector('details[data-key]');
        var summary = section.querySelector('[data-sidebar-summary]');
        var items = Array.prototype.slice.call(section.querySelectorAll('[data-sidebar-item]'));
        var sectionMatches = query && normalize(summary ? summary.textContent : '').indexOf(query) !== -1;
        var visibleItems = 0;

        items.forEach(function(item){
          var matches = !query || sectionMatches || normalize(item.textContent).indexOf(query) !== -1;
          item.hidden = !matches;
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
      }
    });
    input._sidebarSearchInited = true;
  }

  document.addEventListener('DOMContentLoaded', function(){
    try {
      initSidenav();
      highlightActiveLink();
      initSidebarPersistence();
      initSidebarSearch();
      initDesktopSidenavCollapse();
      document.documentElement.classList.remove('pre-hide-sidenav');
      requestAnimationFrame(function(){ document.documentElement.classList.remove('sidenav-boot'); });
    } catch (e) {}
  });
})();
