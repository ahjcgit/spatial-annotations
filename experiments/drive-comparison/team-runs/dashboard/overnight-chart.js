"use strict";
const metric = document.getElementById("metric");
const series = document.getElementById("series");
const chart = document.getElementById("chart");

function drawChart() {
  series.replaceChildren();
  for (const article of document.querySelectorAll("#scores article")) {
    const group = document.createElement("div");
    group.className = "series";
    const name = document.createElement("b");
    name.textContent = article.querySelector("h3").textContent;
    group.append(name);
    for (const row of article.querySelectorAll("tbody tr")) {
      const value = row.cells[Number(metric.value)].textContent;
      const entry = document.createElement("p");
      const label = document.createElement("small");
      label.textContent = row.cells[0].textContent;
      entry.append(label, document.createElement("br"), value);
      const [hits, total] = value.split("/").map(Number);
      if (Number.isFinite(hits) && total > 0) {
        const bar = document.createElement("progress");
        bar.max = total;
        bar.value = hits;
        bar.setAttribute("aria-label", name.textContent+" · "+label.textContent+" · "+metric.selectedOptions[0].textContent);
        entry.append(bar);
      }
      group.append(entry);
    }
    series.append(group);
  }
  chart.hidden = series.childElementCount === 0;
}
metric.addEventListener("change", () => {
  try { sessionStorage.setItem("rayneo-overnight-metric", metric.value); } catch {}
  drawChart();
});
try {
  const saved = sessionStorage.getItem("rayneo-overnight-metric");
  if (Array.from(metric.options).some(o => o.value === saved)) metric.value = saved;
} catch {}
drawChart();
