const tabs = document.querySelectorAll('[role="tab"]');
tabs.forEach((tab) => tab.addEventListener('click', () => {
  tabs.forEach((item) => {
    const active = item === tab;
    item.setAttribute('aria-selected', String(active));
    document.getElementById(item.getAttribute('aria-controls')).hidden = !active;
  });
}));
