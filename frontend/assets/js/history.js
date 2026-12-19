(() => {
  const calendar = document.querySelector('.calendar');
  const controls = document.querySelector('.time-controls');
  const {start, end} = controls.elements;
  start.onchange = () => {
    end.min = start.value;
    if (end.value < start.value) end.value = start.value;
  };
  document.addEventListener('click', event => {
    if (!calendar.contains(event.target)) calendar.open = false;
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape') calendar.open = false;
  });
  document.querySelectorAll('.timeline select').forEach(select => {
    select.onchange = () => select.form.requestSubmit();
  });
  document.querySelectorAll('.open-note').forEach(button => {
    button.onclick = () => button.nextElementSibling.showModal();
  });
  const canvas = document.querySelector('.timeline canvas');
  if (canvas) {
    const points = JSON.parse(document.getElementById('history-data').textContent);
    const color = getComputedStyle(document.querySelector('.latest')).getPropertyValue('--dot').trim();
    document.fonts.ready.then(() => drawReadingChart(canvas, points, color, canvas.hasAttribute('data-demo')));
  }
})();
