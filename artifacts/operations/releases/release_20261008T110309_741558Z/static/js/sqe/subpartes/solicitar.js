document.addEventListener('DOMContentLoaded', () => {
  const root = document.getElementById('subpartes-solicitar-root');
  if (!root) return;

  const buttons = Array.from(root.querySelectorAll('[data-screen-target]'));
  const mainButtons = Array.from(root.querySelectorAll('[data-main-nav]'));
  const screens = Array.from(root.querySelectorAll('[data-screen]'));
  const validViews = new Set(['home', 'solicitar', 'pedidos']);

  function setView(viewName) {
    const target = validViews.has(viewName) ? viewName : 'home';

    screens.forEach((screen) => {
      const screenName = String(screen.getAttribute('data-screen') || '');
      screen.classList.toggle('hidden', screenName !== target);
    });

    mainButtons.forEach((button) => {
      const buttonTarget = String(button.getAttribute('data-screen-target') || '');
      const active = buttonTarget === target;
      button.classList.toggle('border-primary', active);
      button.classList.toggle('bg-primary/5', active);
      button.classList.toggle('shadow-md', active);
      button.setAttribute('aria-pressed', active ? 'true' : 'false');
    });
  }

  buttons.forEach((button) => {
    button.addEventListener('click', () => {
      const target = String(button.getAttribute('data-screen-target') || 'solicitar');
      setView(target);
    });
  });

  setView(String(root.dataset.initialView || 'solicitar'));
});
