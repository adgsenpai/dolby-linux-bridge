// Order matches bridge.audio.SWEEP, one second per channel.
const speakers = [
  ["FL", "Front left", 111, 201], ["FC", "Front centre", 300, 158],
  ["FR", "Front right", 489, 201], ["SR", "Side right", 549, 279],
  ["BR", "Back right", 477, 365], ["BL", "Back left", 123, 365],
  ["SL", "Side left", 51, 279], ["TFL", "Top front left", 168, 68],
  ["TFR", "Top front right", 432, 68], ["TBR", "Top back right", 432, 196],
  ["TBL", "Top back left", 168, 196], ["LFE", "Low frequencies", 382, 393]
];
const get = id => document.getElementById(id);
const buttons = speakers.map(([abbr, name, x, y], index) => {
  const button = document.createElement("button");
  button.type = "button";
  button.className = abbr.startsWith("T") ? "speaker high" : "speaker";
  button.style.left = x / 6 + "%";
  button.style.top = y / 4.5 + "%";
  button.setAttribute("aria-label", "Play " + name.toLowerCase());
  button.title = name;
  button.innerHTML = "<span>" + abbr + "</span>";
  button.onclick = () => play(index);
  get("positions").append(button);
  return button;
});
for (let i = 0; i < 120; i++) {
  const angle = i * Math.PI / 60;
  const step = i % 5 === 0 ? 9 : 4;
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  const c = Math.cos(angle), s = Math.sin(angle);
  path.setAttribute("d", "M" + (300+255*c) + "," + (279+125*s) + "l" + step*c + "," + step*s);
  get("ticks").append(path);
}
const bars = Array.from({length: 46}, (_, i) => {
  const bar = document.createElement("i");
  bar.style.setProperty("--h", 12 + Math.abs(Math.sin(i*4.234)*Math.cos(i*0.28))*88 + "%");
  get("wave").append(bar);
  return bar;
});
let context, decoded, source, frame, ticket = 0;
const playButton = get("play");
function reset() {
  ticket++;
  cancelAnimationFrame(frame);
  if (source) {
    source.onended = null;
    source.stop();
    source.disconnect();
    source = null;
  }
  playButton.querySelector("path").setAttribute("d", "M7 4v16l13-8z");
  playButton.setAttribute("aria-label", "Play full speaker test");
  get("current").textContent = "7.1.4 headphone test";
  get("help").textContent = "Play all or pick a speaker";
  get("clock").textContent = "0:12";
  get("ray").removeAttribute("d");
  buttons.forEach(b => b.classList.remove("live"));
  bars.forEach(bar => bar.classList.remove("played"));
}
async function play(single) {
  reset();
  const id = ticket;
  try {
    context ??= new AudioContext();
    await context.resume();
    decoded ??= fetch("assets/sweep.mp3").then(r => r.arrayBuffer())
      .then(data => context.decodeAudioData(data));
    const buffer = await decoded;
    if (id !== ticket) return;
    source = context.createBufferSource();
    source.buffer = buffer;
    source.connect(context.destination);
    const duration = single === undefined ? 12 : 1;
    const start = context.currentTime;
    source.onended = reset;
    source.start(start, single ?? 0, duration);
    playButton.setAttribute("aria-label", "Stop speaker test");
    playButton.querySelector("path").setAttribute("d", "M5 5h14v14H5z");
    let previous;
    function update() {
      const time = context.currentTime - start;
      const index = single ?? Math.min(Math.floor(time), 11);
      if (index !== previous) {
        const [code, name, x, y] = speakers[index];
        buttons.forEach((b, i) => b.classList.toggle("live", i === index));
        get("ray").setAttribute("d", "M300 253L" + x + " " + y);
        get("current").textContent = name;
        get("help").textContent = code + " / " + (index < 7 ? "Ear level" : index === 11 ? "Subwoofer" : "Overhead");
        previous = index;
      }
      get("clock").textContent = "0:" + String(Math.max(0, Math.ceil(duration-time))).padStart(2,"0");
      bars.forEach((bar, i) => bar.classList.toggle("played", i / bars.length <= time / duration));
      frame = requestAnimationFrame(update);
    }
    update();
  } catch {
    if (ticket !== id) return;
    reset();
    decoded = null;
    get("help").innerHTML = '<a href="assets/sweep.mp3">Open the audio file ↗</a>';
  }
}
playButton.onclick = () => source ? reset() : play();
get("copy").onclick = async () => {
  try {
    await navigator.clipboard.writeText(get("cmd").textContent);
    get("copy").textContent = "Copied ✓";
  } catch {
    const range = document.createRange();
    range.selectNodeContents(get("cmd"));
    window.getSelection().removeAllRanges();
    window.getSelection().addRange(range);
    get("copy").textContent = "Select and copy";
  }
  setTimeout(() => get("copy").textContent = "Copy commands", 2400);
};
