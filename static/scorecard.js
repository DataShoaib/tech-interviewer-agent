// Scorecard page: skill ratings, evidence and recommendation.
// Escape text so it is safe to put in HTML.
function esc(text) {
  const div = document.createElement("div");
  div.textContent = text ?? "";
  return div.innerHTML;
}

// Pick the bar colour: green 70+, amber 50+, else red.
function barClass(percent) {
  if (percent >= 70) return "bar-good";
  if (percent >= 50) return "bar-mid";
  return "bar-low";
}

// Load and render the scorecard for the session id.
async function load() {
  const id = new URLSearchParams(location.search).get("id");
  const card = document.getElementById("scorecard-card");
  if (!id) {
    card.innerHTML = "<p>No session id given. Open a scorecard from the panel view.</p>";
    return;
  }
  const res = await fetch(`/api/panel/sessions/${id}/scorecard`);
  if (!res.ok) {
    card.innerHTML = "<p>Scorecard not found.</p>";
    return;
  }
  const data = await res.json();
  const skills = Object.entries(data.skills).map(([name, skill]) => `
    <div class="skill">
      <div class="skill-head">
        <span>${esc(name)}</span>
        <span>${skill.score}/${skill.max_score} · ${skill.percent}%</span>
      </div>
      <div class="progress-wrap">
        <div class="progress-bar ${barClass(skill.percent)}" style="width:${skill.percent}%"></div>
      </div>
      <ul class="evidence">
        ${skill.evidence.map((item) => `<li>${esc(item)}</li>`).join("")}
      </ul>
    </div>`).join("");

  card.innerHTML = `
    <div class="meta">Stage 5 of 5 · Scorecard report</div>
    <h2>${esc(data.candidate_name)} — ${esc(data.role)}${
      data.is_demo ? '<span class="badge demo">Demo session</span>' : ""}</h2>
    <p>${esc(data.email)} · ${esc(data.college)} · Status: ${esc(data.status)}</p>
    <div class="overall-block">
      <div>
        <div class="meta">Overall</div>
        <div class="overall-score">${data.overall_percent}%</div>
      </div>
      <div class="progress-wrap">
        <div class="progress-bar ${barClass(data.overall_percent)}"
             style="width:${data.overall_percent}%"></div>
      </div>
      <span class="badge big ${data.recommendation.toLowerCase()}">
        ${esc(data.recommendation)}</span>
    </div>
    ${skills}
    <p class="note"><strong>Human checkpoint:</strong> ${esc(data.human_checkpoint)}</p>
    <a class="button-link" href="/api/panel/sessions/${id}/notes">
      Download interview notes (.md)</a>
    <a class="button-link secondary" href="/panel">Back to panel</a>`;
}

load();
