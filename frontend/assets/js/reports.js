(() => {
  const library = document.querySelector('.library');
  const tabs = library.querySelectorAll('[data-state]');
  const search = library.querySelector('input');
  const period = library.querySelector('#period');
  const sort = library.querySelector('#sort');
  const table = library.querySelector('tbody');
  const rows = Array.from(table.rows);
  const output = library.querySelector('output');
  const normalize = text => text.toLowerCase().normalize('NFD')
    .replace(/\p{M}/gu, '').replace(/[’']/g, "'").trim();
  let state = 'all';

  function update() {
    const query = normalize(search.value);
    const counts = { all: 0, ready: 0, pending: 0, failed: 0 };
    rows.forEach(row => {
      const { status, period: years } = row.dataset;
      const matches = (!period.value || period.value === years)
        && normalize(row.cells[0].textContent).includes(query);
      if (matches) {
        counts.all++;
        counts[status]++;
      }
      row.hidden = !matches || (state !== 'all' && state !== status);
    });
    tabs.forEach(tab => {
      tab.setAttribute('aria-pressed', String(tab.dataset.state === state));
      tab.querySelector('b').textContent = counts[tab.dataset.state];
    });
    const count = counts[state];
    library.querySelector('#empty').hidden = count > 0;
    output.textContent = count + ' ' + (count === 1 ? output.dataset.single : output.dataset.plural);
  }

  tabs.forEach(tab => tab.onclick = () => {
    state = tab.dataset.state;
    update();
  });
  search.oninput = period.onchange = update;
  // The server returns newest first, independent of localized date formatting.
  sort.onchange = () => table.replaceChildren(...(sort.value === 'desc' ? rows : [...rows].reverse()));
  window.addEventListener('pageshow', () => {
    sort.onchange();
    update();
  });

  const jobs = rows.filter(row => row.dataset.job);
  if (!jobs.length) return;
  const delay = jobs.every(row => row.dataset.phase === 'QUOTE') ? 60000 : 10000;
  async function refresh() {
    if (!document.hidden) {
      try {
        const response = await fetch(library.dataset.statusUrl, {cache:'no-store'});
        if (response.redirected) return;
        if (response.ok) {
          const active = await response.json();
          if (jobs.some(row => active[row.dataset.job] !== row.dataset.phase)) {
            location.reload();
            return;
          }
        }
      } catch {
        // Retry on the next poll after a temporary loss of connectivity.
      }
    }
    setTimeout(refresh, delay);
  }
  setTimeout(refresh, delay);
})();
