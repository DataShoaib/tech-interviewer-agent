// Candidate page: profile, concept questions, coding, done.
let sessionId = null;
let editor = null;
let timerId = null;
let submitting = false;
let starterCodes = {};

// Time limit per step, in seconds (frontend countdown + auto-submit).
const TIME_LIMITS = { concept: 180, followup: 120, coding: 900 };

// Short helper to get an element by id.
const $ = (id) => document.getElementById(id);

// Disable a button and show a spinner while a request is running,
// so the candidate can see the click worked and cannot click twice.
function setLoading(buttonId, loadingText) {
  const btn = $(buttonId);
  if (!btn.dataset.label) btn.dataset.label = btn.textContent;
  btn.disabled = true;
  btn.innerHTML = `<span class="spinner"></span>${loadingText}`;
}

// Restore a button after loading (error, or next question shown).
function clearLoading(buttonId) {
  const btn = $(buttonId);
  btn.disabled = false;
  if (btn.dataset.label) btn.textContent = btn.dataset.label;
}

const STAGE_STEP = { "DSA": "dsa", "DBMS & Core CS": "core", "Coding": "coding" };
const STEP_ORDER = ["profile", "dsa", "core", "coding", "done"];

// Highlight the current stage in the stepper.
function setStep(activeStep) {
  const activeIndex = STEP_ORDER.indexOf(activeStep);
  document.querySelectorAll("#stepper li").forEach((item) => {
    const index = STEP_ORDER.indexOf(item.dataset.step);
    item.classList.toggle("active", index === activeIndex);
    item.classList.toggle("done", index < activeIndex);
  });
}
setStep("profile");

// POST JSON to the backend and return the response.
async function api(path, body) {
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data.detail || `Request failed (${res.status})`);
    err.status = res.status;
    throw err;
  }
  return data;
}

// Show the countdown; at zero, run onExpire (auto-submit).
function startTimer(seconds, onExpire) {
  stopTimer();
  let left = seconds;
  const render = () => {
    const m = Math.floor(left / 60);
    const sec = String(left % 60).padStart(2, "0");
    for (const id of ["timer-label", "followup-timer-label"]) {
      $(id).textContent = `Time left: ${m}:${sec}`;
      $(id).classList.toggle("low", left <= 30);
    }
  };
  render();
  timerId = setInterval(() => {
    left -= 1;
    if (left <= 0) {
      stopTimer();
      $("timer-label").textContent = "Time up — submitting...";
      $("followup-timer-label").textContent = "Time up — submitting...";
      onExpire();
    } else {
      render();
    }
  }, 1000);
}

// Stop the countdown, if one is running.
function stopTimer() {
  if (timerId) clearInterval(timerId);
  timerId = null;
}

// Show one question, concept or coding.
function showQuestion(question, progress) {
  setStep(STAGE_STEP[question.stage] || "dsa");
  $("profile-card").hidden = true;
  $("done-card").hidden = true;
  $("question-card").hidden = false;
  $("followup-box").hidden = true;
  $("run-result").textContent = "";
  $("question-error").textContent = "";
  for (const id of ["answer-btn", "followup-btn", "run-btn",
                    "submit-code-btn"]) clearLoading(id);
  $("stage-label").textContent =
    `${question.stage} · ${question.category} · ${question.difficulty}`;
  $("prompt").textContent = question.prompt;
  $("progress-label").textContent =
    `Question ${progress.position} of ${progress.total}`;
  $("progress-bar").style.width =
    `${(100 * (progress.position - 1)) / progress.total}%`;

  if (question.is_coding) {
    $("concept-area").hidden = true;
    $("coding-area").hidden = false;
    if (!editor) {
      editor = CodeMirror.fromTextArea($("code"), {
        mode: "python", lineNumbers: true, indentUnit: 4,
      });
      // Code must be typed too, not pasted.
      editor.on("paste", (cm, event) => {
        event.preventDefault();
        $("integrity-warning").textContent =
          "Pasting is disabled. Please type your code.";
      });
    }
    starterCodes = question.starter_codes ||
      { python: question.starter_code || "" };
    $("language").value = "python";
    editor.setOption("mode", "python");
    editor.setValue(starterCodes.python || "");
    setTimeout(() => editor.refresh(), 50);
    startTimer(TIME_LIMITS.coding, () => submitCode(true));
  } else {
    $("coding-area").hidden = true;
    $("concept-area").hidden = false;
    $("answer").value = "";
    $("followup-answer").value = "";
    startTimer(TIME_LIMITS.concept, () => submitAnswer(true));
  }
}

// Show the interview-complete card.
function showDone() {
  stopTimer();
  setStep("done");
  $("question-card").hidden = true;
  $("done-card").hidden = false;
}

// Show the next question, or the done card.
function handleNext(data) {
  if (data.done) showDone();
  else showQuestion(data.question, data.progress);
}

// If page and server ever disagree (e.g. a submit succeeded but the
// reply was lost), ask the server where the interview really is and
// show that step — the candidate is never stuck on a dead screen.
async function resync() {
  const res = await fetch(`/api/sessions/${sessionId}/current`);
  const data = await res.json();
  if (data.done) { showDone(); return; }
  showQuestion(data.question, data.progress);
  if (data.phase === "awaiting_followup") {
    $("answer").value = data.pending_answer || "";
    $("answer-btn").innerHTML = "Answer submitted ✓";
    $("answer-btn").disabled = true;
    $("followup-text").textContent = data.follow_up;
    $("followup-box").hidden = false;
    startTimer(TIME_LIMITS.followup, () => submitFollowup(true));
  }
}

// Start the interview from the profile form.
$("start-btn").addEventListener("click", async () => {
  $("profile-error").textContent = "";
  setLoading("start-btn", "Starting… please wait");
  try {
    const data = await api("/api/sessions", {
      candidate_name: $("name").value.trim(),
      email: $("email").value.trim(),
      college: $("college").value.trim(),
    });
    sessionId = data.session_id;
    showQuestion(data.question, data.progress);
  } catch (err) {
    $("profile-error").textContent = err.message;
  } finally {
    clearLoading("start-btn");
  }
});

// Submit the main answer and show the follow-up.
async function submitAnswer(timedOut = false) {
  if (submitting) return;
  submitting = true;
  stopTimer();
  setLoading("answer-btn", "Submitting… your follow-up is coming");
  $("question-error").textContent = "";
  // Empty is allowed: it submits as "(no answer)" and moves on.
  const answer = $("answer").value.trim() || "(no answer)";
  try {
    const data = await api(`/api/sessions/${sessionId}/answer`, { answer });
    $("followup-text").textContent = data.follow_up;
    $("followup-box").hidden = false;
    $("answer-btn").innerHTML = "Answer submitted ✓";
    // Fresh 2-minute timer for the follow-up, from the start.
    startTimer(TIME_LIMITS.followup, () => submitFollowup(true));
    $("followup-box").scrollIntoView({ behavior: "smooth" });
  } catch (err) {
    if (err.status === 409) await resync().catch(() => {});
    else {
      $("question-error").textContent = err.message;
      clearLoading("answer-btn");
      startTimer(TIME_LIMITS.concept, () => submitAnswer(true));
    }
  } finally {
    submitting = false;
  }
}
$("answer-btn").addEventListener("click", () => submitAnswer());

// Submit the follow-up answer and move on.
async function submitFollowup(timedOut = false) {
  if (submitting) return;
  submitting = true;
  stopTimer();
  setLoading("followup-btn", "Grading your answer… please wait");
  $("question-error").textContent = "";
  // Empty is allowed: it submits as "(no answer)" and moves on.
  const answer = $("followup-answer").value.trim() || "(no answer)";
  try {
    const data = await api(`/api/sessions/${sessionId}/followup`, { answer });
    handleNext(data);
  } catch (err) {
    if (err.status === 409) await resync().catch(() => {});
    else {
      $("question-error").textContent = err.message;
      clearLoading("followup-btn");
      startTimer(TIME_LIMITS.followup, () => submitFollowup(true));
    }
  } finally {
    submitting = false;
  }
}
$("followup-btn").addEventListener("click", () => submitFollowup());

// Run the code against the hidden tests.
$("run-btn").addEventListener("click", async () => {
  setLoading("run-btn", "Running tests…");
  $("run-result").textContent = "Running tests...";
  try {
    const data = await api(`/api/sessions/${sessionId}/coding/run`,
      { code: editor.getValue(), language: $("language").value });
    $("run-result").textContent =
      `Passed ${data.passed} of ${data.total} tests.`;
  } catch (err) {
    $("run-result").textContent = err.message;
  } finally {
    clearLoading("run-btn");
  }
});

// Submit the code for scoring and move on.
async function submitCode(timedOut = false) {
  if (submitting) return;
  submitting = true;
  stopTimer();
  setLoading("submit-code-btn", "Submitting… running hidden tests");
  setLoading("run-btn", "Please wait…");
  $("question-error").textContent = "";
  try {
    const data = await api(`/api/sessions/${sessionId}/coding/submit`,
      { code: editor.getValue(), language: $("language").value });
    handleNext(data);
  } catch (err) {
    if (err.status === 409) await resync().catch(() => {});
    else {
      $("question-error").textContent = err.message;
      clearLoading("submit-code-btn");
      clearLoading("run-btn");
      startTimer(TIME_LIMITS.coding, () => submitCode(true));
    }
  } finally {
    submitting = false;
  }
}
$("submit-code-btn").addEventListener("click", () => submitCode());

// --- Integrity checks (frontend): no paste, tab-switch flag --------

// Block pasting into answer boxes; answers must be typed.
for (const id of ["answer", "followup-answer"]) {
  $(id).addEventListener("paste", (event) => {
    event.preventDefault();
    $("integrity-warning").textContent =
      "Pasting is disabled. Please type your answer in your own words.";
  });
}

// Count leaving the interview tab and flag it for the panel.
let tabSwitches = 0;
document.addEventListener("visibilitychange", async () => {
  if (document.visibilityState !== "hidden" || !sessionId) return;
  tabSwitches += 1;
  $("integrity-warning").textContent =
    `Warning: you left the interview tab ${tabSwitches} time(s). ` +
    "This is recorded for the panel.";
  try {
    await api(`/api/sessions/${sessionId}/tab-switch`, {});
  } catch (err) {
    // Flagging must never break the interview itself.
  }
});

// Switch coding language: editor mode + starter template.
const EDITOR_MODES = { python: "python", javascript: "javascript",
                       cpp: "text/x-c++src" };
$("language").addEventListener("change", () => {
  const language = $("language").value;
  if (editor) {
    editor.setOption("mode", EDITOR_MODES[language]);
    editor.setValue(starterCodes[language] || "");
  }
});
