(() => {
  const categories = [...document.querySelectorAll('.system-category')];
  categories.forEach((category) => {
    category.addEventListener('toggle', () => {
      if (!category.open) return;
      categories.forEach((other) => { if (other !== category) other.open = false; });
    });
  });
})();
