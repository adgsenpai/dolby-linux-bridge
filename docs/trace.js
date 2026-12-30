const byId = id => document.getElementById(id);
const x = i => 60 + (i + 0.5) * 535 / 20;
const y = dB => 146 - dB * 20;
fetch("results.json").then(r => r.json()).then(data => {
  for (const codec of ["eac3", "truehd"]) {
    const points = data[codec].headphone_db_per_100ms.map((dB,i) => x(i) + "," + y(dB));
    byId(codec).setAttribute("points", points.join(" "));
  }
  function readout() {
    const i = Number(byId("time").value);
    const value = codec => data[codec].headphone_db_per_100ms[i];
    byId("cursor").setAttribute("d", "M" + x(i) + " 12v202");
    byId("point").setAttribute("cx", x(i));
    byId("point").setAttribute("cy", y(value("eac3")));
    const labels = [(i/10).toFixed(1) + "–" + ((i+1)/10).toFixed(1) + " s",
      "JOC " + value("eac3").toFixed(2) + " dB", "TrueHD " + value("truehd").toFixed(2) + " dB"];
    byId("values").replaceChildren(...labels.map(text => {
      const span = document.createElement("span");
      span.textContent = text;
      return span;
    }));
  }
  byId("time").oninput = readout;
  readout();
  byId("trace").hidden = false;
});
