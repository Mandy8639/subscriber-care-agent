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
