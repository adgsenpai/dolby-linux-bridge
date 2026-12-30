const chart = document.getElementById("ear-chart");
const selector = document.getElementById("profile");
const names = ["Front left", "Centre", "Front right", "Side right", "Rear right", "Rear left",
  "Side left", "Top front left", "Top front right", "Top rear right", "Top rear left", "LFE"];

function draw(measurements) {
  const rows = Object.entries(chart.dataset.source
    ? measurements[selector.value].rms_per_ear
    : measurements.rms_per_ear[selector.value]);
  const header = document.createElement("div");
  header.className = "ear-row ear-header";
  header.innerHTML = "<span>Input</span><span>Left</span><span>Right</span>";
  chart.replaceChildren(header);
  rows.forEach(([code, channels], index) => {
    const row = document.createElement("div");
    row.className = "ear-row";
    const speaker = document.createElement("span");
    speaker.textContent = names[index];
    speaker.title = code;
    row.append(speaker);
    channels.forEach(value => {
      const bar = document.createElement("span");
      bar.textContent = value === 0 ? "0" : value.toFixed(5);
      bar.style.setProperty("--level", (100 * value / Number(chart.dataset.max || 0.08)) + "%");
      row.append(bar);
    });
    chart.append(row);
  });
}

fetch(chart.dataset.source || "galaxy.json").then(response => response.json()).then(measurements => {
  draw(measurements);
  selector.addEventListener("change", () => draw(measurements));
}).catch(() => { selector.disabled = true; });
