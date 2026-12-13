// Panel page: session list, answers, scorecard links.
// Short helper to get an element by id.
const $ = (id) => document.getElementById(id);

// Escape text so it is safe to put in HTML.
function esc(text) {
  const div = document.createElement("div");
  div.textContent = text ?? "";
  return div.innerHTML;
}

// Load and render the session list.
async function loadSessions() {
  const res = await fetch("/api/panel/sessions");
  const data = await res.json();
  const body = $("sessions-body");
  if (!data.sessions.length) {
    body.innerHTML = '<tr><td colspan="6">No sessions yet. ' +
      'Run a candidate interview from the candidate page.</td></tr>';
    return;
  }
  body.innerHTML = data.sessions.map((session) => `
    <tr>
      <td><strong>${esc(session.candidate_name)}</strong>${
        session.is_demo ? '<span class="badge demo">Demo</span>' : ""}<br>${esc(session.email)}</td>
      <td>${esc(session.college)}</td>
      <td>${esc(session.status)}${session.tab_switches
        ? `<br><span class="badge reject">Tab switches: ${session.tab_switches}</span>`
        : ""}</td>
      <td><strong>${session.overall_percent}%</strong></td>
      <td><span class="badge ${session.recommendation.toLowerCase()}">${esc(session.recommendation)}</span></td>
      <td>
        <a href="/scorecard?id=${session.session_id}">Scorecard</a> ·
        <a href="#" data-detail="${session.session_id}">Answers</a> ·
        <a href="/api/panel/sessions/${session.session_id}/notes">Notes</a>
      </td>
    </tr>`).join("");
  body.querySelectorAll("[data-detail]").forEach((link) => {
    link.addEventListener("click", (event) => {
      event.preventDefault();
      loadDetail(link.dataset.detail);
    });
  });
}

// Load and render one session's answers.
async function loadDetail(sessionId) {
  const res = await fetch(`/api/panel/sessions/${sessionId}`);
  const data = await res.json();
  $("detail-card").hidden = false;
  $("detail-title").textContent =
    `${data.session.candidate_name} — answers and scores`;
  const answers = data.answers.map((answer) => `
    <h3>${esc(answer.question_id)} (${esc(answer.category)}) — ${answer.score}/${answer.max_score}</h3>
    <p><strong>Answer:</strong> ${esc(answer.answer_text)}</p>
    <p><strong>Follow-up answer:</strong> ${esc(answer.followup_text)}</p>
    <p><strong>Feedback:</strong> ${esc(answer.feedback)}</p>
    <ul class="evidence">${answer.evidence.map((item) => `<li>${esc(item)}</li>`).join("")}</ul>
  `).join("");
  const coding = data.coding_results.map((result) => `
    <h3>${esc(result.question_id)} (Coding) — ${result.score}/${result.max_score},
        passed ${result.passed}/${result.total} tests</h3>
    <pre class="code">${esc(result.code)}</pre>
  `).join("");
  $("detail-body").innerHTML =
    (answers + coding) || "<p>No answers recorded yet.</p>";
  $("detail-card").scrollIntoView({ behavior: "smooth" });
}

loadSessions();
