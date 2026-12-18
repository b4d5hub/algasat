const figure = document.querySelector("[data-series]");
if (figure) {
  const canvas = figure.querySelector("canvas");
  const skeleton = figure.querySelector(".chart-skeleton");
  const failure = figure.querySelector(".chart-error");
  const empty = figure.querySelector(".chart-empty");
  const locale = document.documentElement.lang;
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const formatter = new Intl.DateTimeFormat(locale, { month: "short", day: "numeric", timeZone: "UTC", numberingSystem: "latn" });

  async function draw() {
    skeleton.hidden = false;
    failure.hidden = true;
    try {
      if (!window.Chart) throw new Error("chart");
      const response = await fetch(figure.dataset.series, { headers: { Accept: "application/json" } });
      if (!response.ok) throw new Error("chart");
      const { values } = await response.json();
      if (!values.some(point => point.value !== null)) {
        empty.hidden = false;
        return;
      }
      await document.fonts.ready;
      Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
      Chart.defaults.color = "#356358";
      Chart.defaults.borderColor = "#D9DFD8";
      const times = values.map(point => formatter.format(new Date(point.date)));
      canvas.hidden = false;
      new Chart(canvas, {
        type: "line",
        data: {
          labels: times,
          datasets: [
            { label: figure.dataset.band, data: values.map(point => point.low), borderWidth: 0, pointRadius: 0 },
            { label: figure.dataset.band, data: values.map(point => point.high), borderWidth: 0, pointRadius: 0, fill: "-1", backgroundColor: "#DCE7E3" },
            { label: figure.dataset.curve, data: values.map(point => point.value), borderColor: "#123D33", borderWidth: 2,
              pointRadius: values.map((point, index) => index === values.length - 1 && point.value !== null ? 4 : 0) },
          ],
        },
        options: {
          responsive: true, maintainAspectRatio: false, animation: reduced ? false : { duration: 180 },
          locale, interaction: { intersect: false, mode: "index" },
          plugins: {
            filler: { drawTime: "beforeDatasetsDraw" },
            legend: { labels: { filter: item => item.datasetIndex !== 0, color: "#14231E", boxWidth: 14, font: { size: 14 } } },
            tooltip: { filter: item => item.datasetIndex === 2 },
          },
          scales: { x: { ticks: { maxTicksLimit: 5, font: { size: 13 } } }, y: { beginAtZero: true, ticks: { font: { size: 13 } } } },
        },
      });
    } catch {
      canvas.hidden = true;
      failure.hidden = false;
    } finally {
      skeleton.hidden = true;
    }
  }
  failure.querySelector("button").addEventListener("click", draw);
  draw();
}
