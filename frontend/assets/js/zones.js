(() => {
  const manager = document.querySelector('.zone-manager');
  const rows = [...manager.querySelectorAll('tbody tr')];
  const search = manager.querySelector('input[type=search]');
  const status = manager.querySelector('select');
  const count = manager.querySelector('output');
  const normalize = text => text.toLowerCase().normalize('NFD').replace(/\p{M}/gu, '').replace(/[’']/g, "'").trim();

  function filter() {
    const query = normalize(search.value);
    let visible = 0;
    rows.forEach(row => {
      row.hidden = (status.value && row.dataset.status !== status.value)
        || !normalize(row.querySelector('th bdi').textContent).includes(query);
      if (!row.hidden) visible++;
    });
    count.textContent = visible + ' ' + (visible === 1 ? count.dataset.single : count.dataset.plural);
    manager.querySelector('#no-zones').hidden = visible > 0;
    manager.dispatchEvent(new Event('zones-filter'));
  }
  search.oninput = status.onchange = filter;
  manager.addEventListener('zones-clear', () => {
    search.value = status.value = '';
    filter();
  });
  filter();
  const layouts = manager.querySelectorAll('[data-layout]');
  layouts.forEach(button => button.onclick = () => {
    manager.classList.toggle('cards', button.dataset.layout === 'grid');
    layouts.forEach(tab => tab.setAttribute('aria-pressed', String(tab === button)));
  });
  manager.querySelectorAll('[data-options],[data-demo]').forEach(button => {
    button.onclick = event => {
      event.preventDefault();
      document.getElementById(button.dataset.options || 'demo-edit').showModal();
    };
  });
  const alerts = document.querySelector('#alerts');
  const badge = document.querySelector('.alert-count');
  const error = manager.querySelector('#save-error');
  const switches = rows.map(row => row.querySelector('[role=switch]'));
  function updateAlerts() {
    let priorities = 0;
    alerts.querySelectorAll('[data-alert]').forEach(link => {
      const index = Number(link.dataset.alert);
      link.hidden = switches[index].getAttribute('aria-checked') !== 'true';
      if (!link.hidden && rows[index].dataset.status === 'priority') priorities++;
    });
    const active = !!alerts.querySelector('[data-alert]:not([hidden])');
    alerts.querySelector('summary').classList.toggle('flagged', active);
    alerts.querySelector('p').hidden = active;
    badge.hidden = priorities === 0;
    badge.textContent = priorities;
  }
  switches.forEach(button => button.onclick = async () => {
    const enabled = button.getAttribute('aria-checked') !== 'true';
    button.disabled = true;
    error.hidden = true;
    try {
      const response = await fetch(button.dataset.url, {
        method: 'POST',
        body: new URLSearchParams({enabled}),
        headers: {'X-CSRFToken': manager.querySelector('[name=csrfmiddlewaretoken]').value},
      });
      if (!response.ok || (await response.json()).enabled !== enabled) throw Error();
      button.setAttribute('aria-checked', String(enabled));
      updateAlerts();
    } catch {
      error.hidden = false;
    } finally {
      button.disabled = false;
    }
  });
})();
