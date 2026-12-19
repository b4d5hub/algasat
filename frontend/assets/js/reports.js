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
    const counts = { all: 0, ready: 0, pending: 0 };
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
})();
