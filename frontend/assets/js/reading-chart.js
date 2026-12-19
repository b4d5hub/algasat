function drawReadingChart(canvas, points, color, demo = false, plugins = []) {
  const dates = new Intl.DateTimeFormat(document.documentElement.lang, {
    day: "numeric", month: "short", timeZone: "UTC", numberingSystem: "latn",
  });
  const last = points.findLastIndex(p => p.value != null);
  const chartBox = canvas.closest(".history");
  const large = !!canvas.closest(".timeline");
  const detail = !!canvas.closest(".detail-history");
  const font = getComputedStyle(document.body).fontFamily;
  const tick = context => ({ family: font, size: context.chart.width < 500 ? 11 : large ? 18 : 15 });
  const values = points.map(p => p.value);
  canvas.hidden = false;
  canvas.setAttribute("aria-label", chartBox.querySelector("h2").textContent.trim() + " " + chartBox.querySelector("#reading").textContent);
  return new Chart(canvas, {
    type: "line",
    plugins,
    data: {
      labels: points.map(p => dates.format(new Date(p.date))),
      datasets: [
        { data: points.map(p => p.low), borderWidth: 0, pointRadius: 0 },
        { data: points.map(p => p.high), borderWidth: 0, pointRadius: 0, fill: "-1", backgroundColor: "#e3f7da" },
        { label: "mg/m³", data: values, borderColor: "#005928", borderWidth: large ? 3 : 2.5, tension: .22,
          pointRadius: values.map((v, i) => i === last ? 6 : !demo && values[i-1] == null && values[i+1] == null ? 3 : 0),
          pointBackgroundColor: values.map((v, i) => i === last ? color : "#005028"),
          pointBorderColor: "white", pointBorderWidth: 1, pointHoverRadius: 5 },
      ],
    },
    options: {
      spanGaps: demo, animation: false, responsive: true, maintainAspectRatio: false, locale: document.documentElement.lang,
      interaction: { mode: "index", intersect: false },
      plugins: {
        filler: { drawTime: "beforeDatasetsDraw" },
        legend: { display: false }, tooltip: { filter: item => item.datasetIndex === 2 },
        title: { display: true, text: "mg/m³", align: "start", color: "#35424d", font: tick,
          padding: detail ? { top: 2, bottom: 14 } : 4 },
      },
      scales: {
        x: { grid: { display: false }, ticks: {
          color: "#35424d", autoSkip: false, maxRotation: 0, font: tick, padding: 8,
          callback(value) {
            const intervals = Math.max(1, Math.min(large ? 6 : detail ? 5 : 4, Math.floor(this.chart.width / 110)));
            for (let i = 0; i < intervals; i++) {
              if (value === Math.round(i * points.length / intervals)) return this.getLabelForValue(value);
            }
            return value === points.length - 1 ? this.getLabelForValue(value) : null;
          },
        } },
        y: { beginAtZero: true, grid: { color: "#d5ded9" }, ticks: {
          color: "#35424d", maxTicksLimit: large || detail ? 5 : 9, font: tick, padding: 9,
          format: large ? { minimumFractionDigits: 1, maximumFractionDigits: 4 } : {},
        } },
      },
    },
  });

}
