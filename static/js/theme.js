(function(){
  const STORAGE_KEY = 'theme';
  const THEMES = ['light','dark','retro','synthwave','cyberpunk','fallout','steinsgate','eva01'];

  function setCookieTheme(value){
    try{
      document.cookie = `theme=${value}; Max-Age=${60*60*24*365}; Path=/; SameSite=Lax`;
    }catch(e){}
  }

  function humanLabel(name){
    const map = { fallout:'Fallout', dark:'Dark', light:'Light', retro:'Retro', synthwave:'Synthwave', cyberpunk:'Cyberpunk', steinsgate:'Steins;Gate', eva01:'EVA-01' };
    return map[name] || name;
  }

  function updateUIFor(theme){
    document.querySelectorAll('.js-theme-icon').forEach(function(el){ el.textContent = 'palette'; });
    document.querySelectorAll('.js-theme-toggle').forEach(function(btn){
      const label = `Tema atual: ${humanLabel(theme)} (clique para alterar)`;
      btn.setAttribute('title', label);
      btn.setAttribute('aria-label', 'Alternar tema');
    });
    document.querySelectorAll('.js-theme-label').forEach(function(labelEl){
      labelEl.textContent = humanLabel(theme);
    });
    document.querySelectorAll('.js-theme-choose').forEach(function(opt){
      const isActive = (opt.dataset.theme === theme);
      opt.classList.toggle('active', isActive);
      opt.setAttribute('aria-selected', isActive ? 'true' : 'false');
    });
  }

  function nextTheme(current){
    const idx = THEMES.indexOf(current);
    return THEMES[(idx >= 0 ? idx + 1 : 1) % THEMES.length];
  }

  function toggleTheme(){
    const current = document.documentElement.getAttribute('data-theme') || 'dark';
    const next = nextTheme(current);
    setTheme(next);
  }

  const THEME_FONTS = {
    fallout: 'family=VT323',
    cyberpunk: 'family=Rajdhani:wght@500;600;700',
    steinsgate: 'family=Nixie+One&family=Cormorant+Garamond:wght@600;700',
    eva01: 'family=Shippori+Mincho+B1:wght@700;800',
  };

  function ensureThemeFonts(theme){
    const query = THEME_FONTS[theme];
    if (!query || document.querySelector(`link[data-theme-fonts="${theme}"]`)) return;
    const link = document.createElement('link');
    link.rel = 'stylesheet';
    link.href = `https://fonts.googleapis.com/css2?${query}&display=swap`;
    link.dataset.themeFonts = theme;
    document.head.appendChild(link);
  }

  function setTheme(theme){
    const next = THEMES.includes(theme) ? theme : 'light';
    ensureThemeFonts(next);
    document.documentElement.setAttribute('data-theme', next);
    updateUIFor(next);
    try{ localStorage.setItem(STORAGE_KEY, next); }catch(e){}
    setCookieTheme(next);
    document.dispatchEvent(new CustomEvent('qapp:themechange', { detail: { theme: next } }));
  }

  document.addEventListener('DOMContentLoaded', function(){
    let current = document.documentElement.getAttribute('data-theme') || 'light';
    if (!THEMES.includes(current)) current = 'light';
    try{ localStorage.setItem(STORAGE_KEY, current); }catch(e){}
    updateUIFor(current);
    document.querySelectorAll('.js-theme-toggle').forEach(function(btn){
      btn.addEventListener('click', toggleTheme);
    });
    document.querySelectorAll('.js-theme-choose').forEach(function(btn){
      btn.addEventListener('click', function(ev){
        ev.preventDefault();
        const chosen = btn.dataset.theme;
        setTheme(chosen);
        try{
          const dd = btn.closest('.dropdown');
          const trigger = dd && dd.querySelector('.js-user-menu-trigger');
          window.setTimeout(function(){
            if (document.activeElement && dd && dd.contains(document.activeElement) && document.activeElement.blur) {
              document.activeElement.blur();
            }
            if (trigger && trigger.blur) trigger.blur();
          }, 0);
        }catch(e){}
      });
    });
  });
})();
