const form = document.getElementById("predictForm");
const simulateBtn = document.getElementById("simulateBtn");
const formError = document.getElementById("formError");
const statusChip = document.getElementById("statusChip");

const battingName = document.getElementById("battingName");
const bowlingName = document.getElementById("bowlingName");
const battingPct = document.getElementById("battingPct");
const bowlingPct = document.getElementById("bowlingPct");
const battingBar = document.getElementById("battingBar");
const bowlingBar = document.getElementById("bowlingBar");
const metaSummary = document.getElementById("metaSummary");
const simSummary = document.getElementById("simSummary");
const batchSummary = document.getElementById("batchSummary");
const simFinalSummary = document.getElementById("simFinalSummary");
const tabButtons = document.querySelectorAll(".tab-btn");
const tabPanels = document.querySelectorAll(".tab-panel");
const liveRefreshBtn = document.getElementById("liveRefreshBtn");
const liveMeta = document.getElementById("liveMeta");
const liveMatchesList = document.getElementById("liveMatchesList");
const demoMatchesList = document.getElementById("demoMatchesList");
const lineChartEl = document.getElementById("lineChart");
const barChartEl = document.getElementById("barChart");
const simTableBody = document.getElementById("simTableBody");
const presetButtons = document.querySelectorAll(".preset-btn");
const snapRunsLeft = document.getElementById("snapRunsLeft");
const snapBallsLeft = document.getElementById("snapBallsLeft");
const snapWktsLeft = document.getElementById("snapWktsLeft");
const snapReqRR = document.getElementById("snapReqRR");

let lineChart = null;
let barChart = null;
let currentLiveMatches = [];
let currentDemoMatches = [];
const DEFAULT_SIMULATION_RUNS = 100;

function setActiveTab(targetId) {
  tabButtons.forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tabTarget === targetId);
  });
  tabPanels.forEach((panel) => {
    panel.classList.toggle("active", panel.id === targetId);
  });
}

function getPayload() {
  const seedRaw = document.getElementById("seed").value;
  return {
    batting_team: document.getElementById("batting_team").value,
    bowling_team: document.getElementById("bowling_team").value,
    city: document.getElementById("city").value,
    target: Number(document.getElementById("target").value),
    runs_scored: Number(document.getElementById("runs_scored").value),
    balls_bowled: Number(document.getElementById("balls_bowled").value),
    wickets_fallen: Number(document.getElementById("wickets_fallen").value),
    wickets_last_18_balls: Number(document.getElementById("wickets_last_18_balls").value),
    seed: seedRaw === "" ? null : Number(seedRaw)
  };
}

function validateTeams(payload) {
  if (payload.batting_team === payload.bowling_team) {
    throw new Error("Batting and bowling teams must be different.");
  }
}

function updateSnapshot() {
  const target = Number(document.getElementById("target").value || 0);
  const runsScored = Number(document.getElementById("runs_scored").value || 0);
  const ballsBowled = Number(document.getElementById("balls_bowled").value || 0);
  const wicketsFallen = Number(document.getElementById("wickets_fallen").value || 0);

  const runsLeft = Math.max(target - runsScored, 0);
  const ballsLeft = Math.max(120 - ballsBowled, 0);
  const wicketsLeft = Math.max(10 - wicketsFallen, 0);
  const reqRR = ballsLeft > 0 ? ((runsLeft * 6) / ballsLeft) : 0;

  snapRunsLeft.textContent = String(runsLeft);
  snapBallsLeft.textContent = String(ballsLeft);
  snapWktsLeft.textContent = String(wicketsLeft);
  snapReqRR.textContent = ballsLeft > 0 ? reqRR.toFixed(2) : "-";
}

function setBusy(isBusy, source = "") {
  simulateBtn.disabled = isBusy;
  if (source === "simulate") {
    simulateBtn.textContent = isBusy ? `Simulating ${DEFAULT_SIMULATION_RUNS}x...` : `Auto Simulate ${DEFAULT_SIMULATION_RUNS}x`;
  }
}

function parseNeedFromStatus(status) {
  const text = String(status || "").trim();
  const match = text.match(/need\s+(\d+)\s+off\s+(\d+)b/i);
  if (!match) return null;
  return {
    runsLeft: Number(match[1]),
    ballsLeft: Number(match[2])
  };
}

function applyLiveMatch(match) {
  if (!match) return;

  const battingEl = document.getElementById("batting_team");
  const bowlingEl = document.getElementById("bowling_team");
  const cityEl = document.getElementById("city");

  const battingCandidate = match.current_batting_team || match.team_a;
  const bowlingCandidate = match.current_bowling_team || match.team_b;

  if (battingCandidate && Array.from(battingEl.options).some((o) => o.value === battingCandidate)) {
    battingEl.value = battingCandidate;
  }
  if (bowlingCandidate && Array.from(bowlingEl.options).some((o) => o.value === bowlingCandidate)) {
    bowlingEl.value = bowlingCandidate;
  }
  if (match.city && Array.from(cityEl.options).some((o) => o.value === match.city)) {
    cityEl.value = match.city;
  }

  if (Number.isFinite(Number(match.runs_scored))) {
    document.getElementById("runs_scored").value = Number(match.runs_scored);
  }
  if (Number.isFinite(Number(match.wickets_fallen))) {
    document.getElementById("wickets_fallen").value = Number(match.wickets_fallen);
  }
  if (Number.isFinite(Number(match.balls_bowled))) {
    const balls = Number(match.balls_bowled);
    document.getElementById("balls_bowled").value = Math.max(0, Math.min(120, balls));
  }
  if (Number.isFinite(Number(match.target)) && Number(match.target) > 0) {
    document.getElementById("target").value = Number(match.target);
  }

  // If live status carries chase context (e.g., "Need 112 off 29b"), map it to form fields.
  const chase = parseNeedFromStatus(match.status);
  if (chase) {
    if (!Number.isFinite(Number(match.target)) || Number(match.target) <= 0) {
      const currentRuns = Number(document.getElementById("runs_scored").value || 0);
      document.getElementById("target").value = currentRuns + chase.runsLeft;
    }
    if (!Number.isFinite(Number(match.balls_bowled))) {
      document.getElementById("balls_bowled").value = Math.max(0, 120 - chase.ballsLeft);
    }
  }

  updateSnapshot();
  setActiveTab("simulationTab");
}

function applyPreset(name) {
  const presets = {
    balanced: { target: 175, runs_scored: 96, balls_bowled: 78, wickets_fallen: 3, wickets_last_18_balls: 1 },
    pressure: { target: 195, runs_scored: 118, balls_bowled: 96, wickets_fallen: 6, wickets_last_18_balls: 2 },
    collapse: { target: 178, runs_scored: 128, balls_bowled: 96, wickets_fallen: 7, wickets_last_18_balls: 3 }
  };

  const p = presets[name];
  if (!p) return;
  document.getElementById("target").value = p.target;
  document.getElementById("runs_scored").value = p.runs_scored;
  document.getElementById("balls_bowled").value = p.balls_bowled;
  document.getElementById("wickets_fallen").value = p.wickets_fallen;
  document.getElementById("wickets_last_18_balls").value = p.wickets_last_18_balls;
  updateSnapshot();
}

function renderCharts(rows) {
  if (!rows || rows.length === 0) {
    if (lineChart) {
      lineChart.destroy();
      lineChart = null;
    }
    if (barChart) {
      barChart.destroy();
      barChart = null;
    }
    return;
  }

  const labels = rows.map((r) => r.overs);
  const winPct = rows.map((r) => r.batting_win_percentage);
  const runs = rows.map((r) => r.runs_in_over);
  const wickets = rows.map((r) => r.wickets_in_over);

  if (lineChart) lineChart.destroy();
  if (barChart) barChart.destroy();

  lineChart = new Chart(lineChartEl, {
    type: "line",
    data: {
      labels,
      datasets: [
        {
          label: "Batting Win %",
          data: winPct,
          borderColor: "#147d8a",
          backgroundColor: "rgba(20, 125, 138, 0.15)",
          fill: true,
          tension: 0.25,
          pointRadius: 3
        }
      ]
    },
    options: {
      responsive: true,
      plugins: { legend: { display: true } },
      scales: {
        y: {
          min: 0,
          max: 100,
          title: { display: true, text: "Win %" }
        }
      }
    }
  });

  barChart = new Chart(barChartEl, {
    type: "bar",
    data: {
      labels,
      datasets: [
        {
          label: "Runs In Over",
          data: runs,
          backgroundColor: "rgba(230, 81, 46, 0.75)",
          borderColor: "#e6512e",
          borderWidth: 1
        },
        {
          label: "Wickets In Over",
          data: wickets,
          backgroundColor: "rgba(31, 143, 99, 0.75)",
          borderColor: "#1f8f63",
          borderWidth: 1
        }
      ]
    },
    options: {
      responsive: true,
      plugins: { legend: { display: true } },
      scales: {
        y: {
          beginAtZero: true,
          title: { display: true, text: "Count" }
        }
      }
    }
  });
}

function renderSimTable(rows) {
  if (!rows || rows.length === 0) {
    simTableBody.innerHTML = '<tr><td colspan="8">No over steps returned.</td></tr>';
    return;
  }

  simTableBody.innerHTML = rows.map((r) => (
    `<tr>
      <td>${r.step}</td>
      <td>${r.overs}</td>
      <td>${r.runs_in_over}</td>
      <td>${r.wickets_in_over}</td>
      <td>${r.score}</td>
      <td>${r.runs_left}</td>
      <td>${r.balls_left}</td>
      <td>${r.batting_win_percentage}%</td>
    </tr>`
  )).join("");
}

async function checkHealth() {
  try {
    const res = await fetch("/health");
    if (!res.ok) throw new Error("health failed");
    const data = await res.json();
    statusChip.textContent = `Backend ready`;
  } catch (err) {
    statusChip.textContent = "Backend unavailable";
  }
}

async function postJson(url, payload) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.error || "Request failed");
  }
  return data;
}

function toOversNotationFromBalls(ballsBowled) {
  const balls = Number(ballsBowled);
  if (!Number.isFinite(balls) || balls < 0) return null;
  return `${Math.floor(balls / 6)}.${balls % 6}`;
}

function formatLiveScore(match) {
  const runs = Number(match.runs_scored);
  const wickets = Number(match.wickets_fallen);
  if (!Number.isFinite(runs) || !Number.isFinite(wickets)) {
    const statusText = String(match.status || "").toLowerCase();
    const phase = String(match.innings_phase || "");
    if (phase === "upcoming" || phase === "first_innings" || statusText.includes("live updates")) {
      return "Current Score: Not Started";
    }
    return "Current Score: unavailable";
  }

  const overs = toOversNotationFromBalls(match.balls_bowled);
  if (runs === 0 && wickets === 0 && (overs === "0.0" || overs === null)) {
    return "Current Score: Not Started";
  }
  return overs === null
    ? `Current Score: ${runs}/${wickets}`
    : `Current Score: ${runs}/${wickets} (${overs} ov)`;
}

function renderLiveMatches(data) {
  const matches = (data.matches || []).filter((m) => !m.is_demo);
  currentLiveMatches = matches;
  if (!matches.length) {
    const message = data.error ? `No live matches. ${data.error}` : "No live matches currently listed.";
    liveMatchesList.innerHTML = `<div class="live-empty">${message}</div>`;
    return;
  }

  liveMatchesList.innerHTML = matches.map((m, idx) => {
    const isFirstInnings = String(m.innings_phase || "") === "first_innings";
    const isCompleted = String(m.innings_phase || "") === "completed";
    const useMatchButton = isCompleted
      ? ""
      : isFirstInnings
      ? `<button type="button" class="btn-secondary live-use-btn" data-live-index="${idx}" disabled title="Use Match is available only during chase innings">Use Match (2nd innings only)</button>`
      : `<button type="button" class="btn-secondary live-use-btn" data-live-index="${idx}">Use Match</button>`;

    return (
    `<article class="live-card">
      <div class="live-top-row">
        <div class="live-title">${m.title}</div>
        <div class="live-phase ${m.innings_phase || "first_innings"}">${m.innings_label || "Live"}</div>
      </div>
      <div class="live-current-score">${formatLiveScore(m)}</div>
      <div class="live-status">${m.status}</div>
      <div class="live-tags">
        <span class="live-tag">${m.city || "City unavailable"}</span>
        ${m.is_demo ? '<span class="live-tag demo">Demo Match</span>' : '<span class="live-tag">Live Feed</span>'}
      </div>
      <div class="live-details">${m.details || ""}</div>
      ${useMatchButton}
      ${m.link ? `<a class="live-link" href="${m.link}" target="_blank" rel="noopener noreferrer">Open on Cricbuzz</a>` : ""}
    </article>`
    );
  }).join("");
}

function getDefaultDemoMatches() {
  return [
    {
      title: "Royal Challengers Bengaluru vs Kolkata Knight Riders",
      innings_phase: "first_innings",
      innings_label: "Demo First Innings",
      status: "1st innings in progress",
      city: "Bengaluru",
      runs_scored: 78,
      wickets_fallen: 2,
      balls_bowled: 60,
      is_demo: true
    },
    {
      title: "Mumbai Indians vs Chennai Super Kings",
      innings_phase: "second_innings_chase",
      innings_label: "Demo Chase",
      status: "Need 48 off 30b",
      city: "Mumbai",
      runs_scored: 132,
      wickets_fallen: 4,
      balls_bowled: 90,
      is_demo: true
    }
  ];
}

function renderDemoMatches(matches) {
  if (!demoMatchesList) return;
  const items = Array.isArray(matches) && matches.length ? matches : getDefaultDemoMatches();
  currentDemoMatches = items;

  demoMatchesList.innerHTML = items.map((m, idx) => {
    const isFirstInnings = String(m.innings_phase || "") === "first_innings";
    const isCompleted = String(m.innings_phase || "") === "completed";
    const useMatchButton = isCompleted
      ? ""
      : isFirstInnings
      ? `<button type="button" class="btn-secondary live-use-btn demo-use-btn" data-demo-index="${idx}" disabled title="Use Match is available only during chase innings">Use Match (2nd innings only)</button>`
      : `<button type="button" class="btn-secondary live-use-btn demo-use-btn" data-demo-index="${idx}">Use Match</button>`;

    return (
    `<article class="live-card demo-card">
      <div class="live-top-row">
        <div class="live-title">${m.title}</div>
        <div class="live-phase ${m.innings_phase || "first_innings"}">${m.innings_label || "Demo"}</div>
      </div>
      <div class="live-current-score">${formatLiveScore(m)}</div>
      <div class="live-status">${m.status || "Demo status"}</div>
      <div class="live-tags">
        <span class="live-tag">${m.city || "City unavailable"}</span>
        <span class="live-tag demo">Demo Match</span>
      </div>
      ${useMatchButton}
    </article>`
    );
  }).join("");
}

async function loadLiveMatches(force = false) {
  liveRefreshBtn.disabled = true;
  liveRefreshBtn.textContent = "Refreshing...";
  try {
    const endpoint = force ? "/live-matches?force=1" : "/live-matches";
    const res = await fetch(endpoint);
    if (!res.ok) throw new Error("live endpoint failed");
    const data = await res.json();
    renderLiveMatches(data);
    renderDemoMatches(data.demo_matches);

    const ts = data.fetched_at_unix ? new Date(data.fetched_at_unix * 1000).toLocaleTimeString() : "-";
    const quality = matchesHasDemo(data.matches) ? "Demo shown" : "Live source";
    const visibleLiveCount = currentLiveMatches.length;
    liveMeta.textContent = `Source ${data.source || "Cricbuzz"} | ${visibleLiveCount} matches | ${quality} | Updated ${ts}`;
  } catch (err) {
    liveMeta.textContent = "Live matches unavailable right now.";
    liveMatchesList.innerHTML = `<div class="live-empty">Could not load live matches: ${err.message}</div>`;
    renderDemoMatches(getDefaultDemoMatches());
  } finally {
    liveRefreshBtn.disabled = false;
    liveRefreshBtn.textContent = "Refresh Live";
  }
}

function matchesHasDemo(matches) {
  return (matches || []).some((m) => Boolean(m.is_demo));
}

async function runOneSimulation(payload) {
  const data = await postJson("/simulate", payload);
  renderCharts(data.timeline);
  renderSimTable(data.timeline);
  simSummary.textContent = `Mode Randomized | Status ${data.result_status} | Overs ${data.overs_simulated} | Initial ${Math.round(data.initial_batting_win_probability * 10000) / 100}% | Final ${Math.round(data.final_batting_win_probability * 10000) / 100}%`;
  simFinalSummary.textContent = `${data.summary_text} | Final Score ${data.final_score} | Target ${data.target}`;
  return data;
}

async function runPredictFlow() {
  formError.textContent = "";
  const payload = getPayload();
  validateTeams(payload);
  const data = await postJson("/predict", payload);

  battingName.textContent = data.batting_team;
  bowlingName.textContent = data.bowling_team;
  battingPct.textContent = `${data.batting_win_percentage}%`;
  bowlingPct.textContent = `${data.bowling_win_percentage}%`;
  battingBar.style.width = `${data.batting_win_percentage}%`;
  bowlingBar.style.width = `${data.bowling_win_percentage}%`;

  const runsLeft = Math.max(payload.target - payload.runs_scored, 0);
  const ballsLeft = Math.max(120 - payload.balls_bowled, 0);
  const reqRR = ballsLeft > 0 ? (runsLeft * 6) / ballsLeft : 0;
  metaSummary.textContent = `CRR ${data.features_used.CRR.toFixed(2)} | Req RR ${reqRR.toFixed(2)} | RRR* ${data.features_used.RRR_smoothed.toFixed(2)} | Pressure ${data.features_used.pressure_index.toFixed(2)}`;
}

function computeWinRateCI95(wins, totalRuns) {
  if (!Number.isFinite(wins) || !Number.isFinite(totalRuns) || totalRuns <= 0) {
    return { lowPct: 0, highPct: 0 };
  }

  // Wilson score interval (more stable than normal approximation for proportions).
  const z = 1.96;
  const z2 = z * z;
  const n = totalRuns;
  const pHat = wins / n;
  const denom = 1 + (z2 / n);
  const center = (pHat + (z2 / (2 * n))) / denom;
  const margin = (z * Math.sqrt(((pHat * (1 - pHat)) + (z2 / (4 * n))) / n)) / denom;

  return {
    lowPct: Math.max(0, (center - margin) * 100),
    highPct: Math.min(100, (center + margin) * 100)
  };
}

async function runAutoPredictFlow() {
  formError.textContent = "";
  batchSummary.textContent = `Running ${DEFAULT_SIMULATION_RUNS} simulations...`;
  setBusy(true, "simulate");
  try {
    const payload = getPayload();
    validateTeams(payload);
    payload.randomize = true;

    const finals = [];
    const projected = [];
    let battingWins = 0;
    let lastData = null;
    const baseSeed = payload.seed;

    for (let i = 0; i < DEFAULT_SIMULATION_RUNS; i += 1) {
      const runPayload = { ...payload };
      runPayload.seed = (baseSeed === null || Number.isNaN(baseSeed))
        ? Math.floor(Math.random() * 1000000000)
        : Number(baseSeed) + i;

      const data = await postJson("/simulate", runPayload);
      lastData = data;
      finals.push(data.final_batting_win_probability);
      projected.push(data.initial_batting_win_probability);
      if (data.winner === payload.batting_team) {
        battingWins += 1;
      }
    }

    if (lastData) {
      renderCharts(lastData.timeline);
      renderSimTable(lastData.timeline);
      simSummary.textContent = `Batch Randomized | Runs ${DEFAULT_SIMULATION_RUNS} | Projected pre-outcome ${(projected.reduce((a, b) => a + b, 0) / projected.length * 100).toFixed(2)}% | Final simulated batting win rate ${(battingWins / DEFAULT_SIMULATION_RUNS * 100).toFixed(2)}%`;
      simFinalSummary.textContent = `Latest run: ${lastData.summary_text} | Final Score ${lastData.final_score} | Target ${lastData.target}`;
    }

    const avgFinal = finals.reduce((a, b) => a + b, 0) / finals.length;
    const avgFinalPct = Math.round(avgFinal * 10000) / 100;
    const minFinalPct = Math.round(Math.min(...finals) * 10000) / 100;
    const maxFinalPct = Math.round(Math.max(...finals) * 10000) / 100;
    const finalWinRatePct = ((battingWins / DEFAULT_SIMULATION_RUNS) * 100).toFixed(2);
    const ci95 = computeWinRateCI95(battingWins, DEFAULT_SIMULATION_RUNS);
    const ciText = `${ci95.lowPct.toFixed(2)}%-${ci95.highPct.toFixed(2)}%`;

    if (lastData) {
      simSummary.textContent = `Batch Randomized | Runs ${DEFAULT_SIMULATION_RUNS} | Projected pre-outcome ${(projected.reduce((a, b) => a + b, 0) / projected.length * 100).toFixed(2)}% | Final simulated batting win rate ${finalWinRatePct}% | 95% CI ${ciText}`;
    }

    batchSummary.textContent = `Batting wins ${battingWins}/${DEFAULT_SIMULATION_RUNS} (${finalWinRatePct}%, 95% CI ${ciText}). Avg final batting win ${avgFinalPct}% (min ${minFinalPct}% | max ${maxFinalPct}%).`;
  } catch (err) {
    batchSummary.textContent = "Batch summary will appear here.";
    throw err;
  } finally {
    setBusy(false, "simulate");
  }
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await runPredictFlow();
  } catch (err) {
    formError.textContent = err.message;
  }
});

simulateBtn.addEventListener("click", async () => {
  try {
    await runAutoPredictFlow();
  } catch (err) {
    formError.textContent = err.message;
  }
});

presetButtons.forEach((btn) => {
  btn.addEventListener("click", () => applyPreset(btn.dataset.preset));
});

liveRefreshBtn.addEventListener("click", () => {
  loadLiveMatches(true);
});

liveMatchesList.addEventListener("click", async (e) => {
  const target = e.target;
  if (!(target instanceof HTMLElement)) return;
  const btn = target.closest(".live-use-btn");
  if (!btn) return;
  const idx = Number(btn.dataset.liveIndex);
  if (Number.isNaN(idx) || !currentLiveMatches[idx]) return;

  const selected = currentLiveMatches[idx];
  if (String(selected.innings_phase || "") === "completed") {
    formError.textContent = "Use Match is disabled because this match is completed.";
    return;
  }
  if (String(selected.innings_phase || "") === "first_innings") {
    formError.textContent = "Use Match is disabled during 1st innings. Please wait for chase innings.";
    return;
  }

  formError.textContent = "";
  const selectedTitle = selected.title;

  try {
    await loadLiveMatches(true);
    const refreshedMatch = currentLiveMatches.find((m) => m.title === selectedTitle) || currentLiveMatches[0];
    if (refreshedMatch) {
      applyLiveMatch(refreshedMatch);
      return;
    }
  } catch (_err) {
    // Fallback to currently loaded card when refresh fails.
  }

  applyLiveMatch(selected);
});

demoMatchesList.addEventListener("click", (e) => {
  const target = e.target;
  if (!(target instanceof HTMLElement)) return;
  const btn = target.closest(".demo-use-btn");
  if (!btn) return;

  const idx = Number(btn.dataset.demoIndex);
  if (Number.isNaN(idx) || !currentDemoMatches[idx]) return;

  const selected = currentDemoMatches[idx];
  if (String(selected.innings_phase || "") === "completed") {
    formError.textContent = "Use Match is disabled because this match is completed.";
    return;
  }
  if (String(selected.innings_phase || "") === "first_innings") {
    formError.textContent = "Use Match is disabled during 1st innings. Please choose chase innings demo.";
    return;
  }

  formError.textContent = "";
  applyLiveMatch(selected);
});

tabButtons.forEach((btn) => {
  btn.addEventListener("click", () => {
    setActiveTab(btn.dataset.tabTarget);
  });
});

["target", "runs_scored", "balls_bowled", "wickets_fallen"].forEach((id) => {
  const el = document.getElementById(id);
  el.addEventListener("input", updateSnapshot);
});

checkHealth();
simulateBtn.textContent = `Auto Simulate ${DEFAULT_SIMULATION_RUNS}x`;
renderCharts([]);
renderSimTable([]);
batchSummary.textContent = "Batch summary will appear here.";
simFinalSummary.textContent = "Final simulation result will appear here.";
updateSnapshot();
loadLiveMatches(false);
setInterval(() => {
  loadLiveMatches(false);
}, 60000);
