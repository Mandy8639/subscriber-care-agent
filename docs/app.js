// Dashboard: frozen snapshot first (GitHub Pages), local API as fallback.
async function load() {
  try {
    const r = await fetch("snapshot.json");
    if (r.ok) return await r.json();
    throw new Error("snapshot missing");
  } catch (e) {
    const r = await fetch("http://localhost:8000/api/results");
    return await r.json();
  }
}

const pct = (x) => (x * 100).toFixed(1) + "%";
const bar = (rate) =>
  `<div class="bar"><div class="fill" style="width:${rate * 100}%"></div>` +
  `<span>${pct(rate)}</span></div>`;
const dots = (arr) =>
  arr.map((v) => `<span class="dot ${v ? "pass" : "fail"}"></span>`).join("");

function render(d) {
  const h = d.headline, c = d.config;
  document.getElementById("hash").textContent =
    d.meta.scenario_set_sha256.slice(0, 12) + "…";

  document.getElementById("kpis").innerHTML = [
    ["Scenarios × runs", `${c.scenarios} × ${c.runs_per_scenario} × 2 channels`],
    ["Total conversations", c.total_runs],
    ["Text pass-rate", pct(h.text.pass_rate)],
    ["Voice-sim pass-rate", pct(h.voice_sim.pass_rate)],
    ["Voice-sim delta", `−${h.voice_sim_delta_pp} pp`],
    ["Exactly-once violations", d.exactly_once_violations],
  ].map(([k, v]) => `<div class="card"><div class="k">${k}</div>` +
    `<div class="v">${v}</div></div>`).join("");

  document.getElementById("channels").innerHTML =
    `<table><tr><th>Channel</th><th>Runs</th><th>Passes</th>` +
    `<th>Pass-rate</th><th></th></tr>` +
    ["text", "voice_sim"].map((ch) =>
      `<tr><td>${ch === "text" ? "Text (clean)" : "Voice-sim (noisy transcript)"}</td>` +
      `<td>${h[ch].runs}</td><td>${h[ch].passes}</td>` +
      `<td>${pct(h[ch].pass_rate)}</td><td class="wide">${bar(h[ch].pass_rate)}</td></tr>`
    ).join("") + `</table>`;

  document.getElementById("scenarios").innerHTML =
    `<table><tr><th>Scenario</th><th>Category</th><th>Variant</th>` +
    `<th>Text runs</th><th>Text</th><th>Voice-sim runs</th><th>Voice-sim</th>` +
    `<th>Top failure tags</th></tr>` +
    d.scenarios_detail.map((s) => {
      const m = d.run_matrix[s.id];
      const tags = Object.entries(s.channels.voice_sim.failure_tags)
        .slice(0, 2).map(([t, n]) => `${t} ×${n}`).join(", ") || "—";
      return `<tr><td><strong>${s.id}</strong> ${s.title}</td>` +
        `<td>${s.category}</td><td>${s.variant}</td>` +
        `<td class="dots">${dots(m.text)}</td>` +
        `<td>${pct(s.channels.text.pass_rate)}</td>` +
        `<td class="dots">${dots(m.voice_sim)}</td>` +
        `<td>${pct(s.channels.voice_sim.pass_rate)}</td>` +
        `<td class="tags">${tags}</td></tr>`;
    }).join("") + `</table>`;

  document.getElementById("clusters").innerHTML =
    ["text", "voice_sim"].map((ch) => {
      const rows = Object.entries(d.failure_clusters[ch]);
      return `<h3>${ch}</h3>` + (rows.length
        ? `<table>` + rows.map(([t, n]) =>
            `<tr><td>${t}</td><td>${n}</td></tr>`).join("") + `</table>`
        : `<p>No failed runs.</p>`);
    }).join("");

  const v = d.variants;
  document.getElementById("variants").innerHTML =
    `<table><tr><th>Variant</th><th>Runs</th><th>Pass-rate</th>` +
    `<th>Save-offer rate (churn)</th><th>Proactive credit rate (outage)</th></tr>` +
    ["A", "B"].map((k) =>
      `<tr><td>${k} — ${v[k].policy}</td><td>${v[k].runs}</td>` +
      `<td>${pct(v[k].pass_rate)}</td>` +
      `<td>${v[k].save_offer_rate === null ? "n/a" : pct(v[k].save_offer_rate)}</td>` +
      `<td>${v[k].proactive_credit_rate === null ? "n/a" : pct(v[k].proactive_credit_rate)}</td></tr>`
    ).join("") +
    `</table><p>B − A pass-rate delta: ${v.delta_pp > 0 ? "+" : ""}${v.delta_pp} pp ` +
    `(different subscriber/scenario mixes per bucket — read with the ` +
    `per-scenario table, not as a paired comparison).</p>`;

  if (d.memory_suite) {
    const ms = d.memory_suite;
    document.getElementById("memory").innerHTML =
      `<p>Memory suite: text <strong>${pct(ms.headline.text.pass_rate)}</strong> ` +
      `(${ms.headline.text.passes}/${ms.headline.text.runs}), voice-sim ` +
      `<strong>${pct(ms.headline.voice_sim.pass_rate)}</strong> ` +
      `(${ms.headline.voice_sim.passes}/${ms.headline.voice_sim.runs}) — ` +
      `identical pass-rates in full and trimmed context modes.</p>` +
      `<table><tr><th>Scenario</th><th>Capability proved</th>` +
      `<th>Text runs</th><th>Text</th><th>Voice-sim runs</th>` +
      `<th>Voice-sim</th></tr>` +
      ms.scenarios_detail.map((s) => {
        const m = ms.run_matrix[s.id];
        return `<tr><td><strong>${s.id}</strong> ${s.title}</td>` +
          `<td>${s.capability}</td>` +
          `<td class="dots">${dots(m.text)}</td>` +
          `<td>${pct(s.channels.text.pass_rate)}</td>` +
          `<td class="dots">${dots(m.voice_sim)}</td>` +
          `<td>${pct(s.channels.voice_sim.pass_rate)}</td></tr>`;
      }).join("") + `</table>`;
  }

  if (d.telemetry_comparison) {
    const tc = d.telemetry_comparison;
    const row = (label, o, fmt) =>
      `<tr><td>${label}</td><td>${fmt(o.full)}</td>` +
      `<td>${fmt(o.trimmed)}</td>` +
      `<td>${o.delta_pct > 0 ? "+" : ""}${o.delta_pct}%</td></tr>`;
    document.getElementById("telemetry").innerHTML =
      `<table><tr><th>Measure (original suite)</th><th>Full</th>` +
      `<th>Trimmed</th><th>Delta</th></tr>` +
      row("Mean context tokens / turn",
          tc.mean_context_tokens_per_turn, (x) => x) +
      row("Mean est. cost / conversation",
          tc.mean_est_cost_usd_per_conversation,
          (x) => "$" + x.toFixed(6)) +
      row("Mean est. latency / turn",
          tc.mean_est_latency_ms_per_turn, (x) => x + " ms") +
      `</table><p>Pass-rates at trimmed vs full: text ` +
      `${pct(tc.pass_rates.trimmed.text)} vs ${pct(tc.pass_rates.full.text)}, ` +
      `voice-sim ${pct(tc.pass_rates.trimmed.voice_sim)} vs ` +
      `${pct(tc.pass_rates.full.voice_sim)}; memory suite text ` +
      `${pct(tc.memory_pass_rates.trimmed.text)} in both modes. ` +
      `${tc.model}.</p>`;
  }

  if (d.partner_kit) {
    const pk = d.partner_kit;
    const comp = Object.entries(pk.by_component).map(([k, s]) =>
      `<tr><td>${k}</td><td>${s.passed}/${s.total}</td>` +
      `<td class="wide">${bar(s.passed / s.total)}</td></tr>`).join("");
    const cert = pk.certification_demo;
    const certRows = cert.candidates.map((c) =>
      `<tr><td>${c.partner_name}</td><td>${c.template_id}</td>` +
      `<td><strong>${c.verdict}</strong></td>` +
      `<td>${c.failed_checks.join(", ") || "—"}</td></tr>`).join("");
    const labRows = pk.lab_demo.exercises.map((e) =>
      `<tr><td>${e.exercise} ${e.title}</td>` +
      `<td>${e.found_defects.join(", ") || "—"}</td>` +
      `<td>${e.passed ? "diagnosed + fixed + SHIP" : "FAILED"}</td></tr>`
    ).join("");
    document.getElementById("partnerkit").innerHTML =
      `<p>Frozen eval: <strong>${pk.passed}/${pk.total} cases passed</strong> ` +
      `(set sha256 ${pk.meta.scenario_set_sha256.slice(0, 12)}…).</p>` +
      `<table><tr><th>Component</th><th>Cases</th><th></th></tr>` +
      comp + `</table>` +
      `<h3>Certification demo — ${cert.summary.ship} SHIP / ` +
      `${cert.summary.hold} HOLD</h3>` +
      `<table><tr><th>Partner candidate</th><th>Template</th>` +
      `<th>Verdict</th><th>Failed checks</th></tr>` + certRows +
      `</table>` +
      `<h3>Sandbox lab — ${pk.lab_demo.summary.passed}/` +
      `${pk.lab_demo.summary.total} exercises</h3>` +
      `<table><tr><th>Exercise</th><th>Seeded defects found</th>` +
      `<th>Outcome</th></tr>` + labRows + `</table>`;
  }

  document.getElementById("audit").innerHTML =
    `<table><tr><th>Scenario</th><th>Action</th><th>Idempotency key</th>` +
    `<th>Receipt</th></tr>` +
    d.audit_sample.map((a) =>
      `<tr><td>${a.scenario}</td><td>${a.action}</td>` +
      `<td><code>${a.key}…</code></td><td>${a.receipt}</td></tr>`
    ).join("") + `</table>`;
}

load().then(render).catch((e) => {
  document.body.insertAdjacentHTML("beforeend",
    `<p class="honest">Could not load results: ${e}</p>`);
});
