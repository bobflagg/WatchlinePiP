const $ = s => document.querySelector(s);
const root = $("#app");
function h(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === "class") e.className = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) e.setAttribute(k, v === true ? "" : v);
  }
  for (const k of kids.flat()) if (k != null && k !== false) e.append(k.nodeType ? k : document.createTextNode(String(k)));
  return e;
}
const fr = r => r ? `${r.num}/${r.den} = ${r.display.toFixed(2)}` : "n/a";
const yn = v => v == null ? "not available" : v ? "yes" : "no";

// Per-item results live here until saving is added; keyed by "section|bbl".
const state = { pid: null, results: {}, notes: "", other: "", reviewer: "", notChecked: "", msg: null };

async function getJSON(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error("HTTP " + r.status);
  return r.json();
}
function fail(msg) { root.replaceChildren(h("div", { class: "warn" }, msg)); }

const STATUS_LABEL = { "verified": "verified", "needs re-check": "needs re-check", "unreviewed": "unreviewed" };
function statusCell(c) {
  const bits = [];
  if (c.status !== "unreviewed") bits.push(`${c.reviewer || "?"}, ${c.date || "?"}`);
  if (c.status === "needs re-check") bits.push(`+${c.added.length} / -${c.dropped.length} buildings since`);
  return h("td", {}, h("span", { class: "st st-" + c.status.replace(" ", "-").replace("-re-check", "-recheck") }, STATUS_LABEL[c.status]), bits.length ? h("div", { class: "note" }, bits.join("; ")) : "");
}
function gapCell(c, text) {
  if (!c.gaps) return h("td", { class: "note" }, "n/a");
  const lab = { erp_only: "ERP-only", rent_stab: "rent-stab (tax bill)", rs_over_units: "rent-stab > units" };
  const chips = Object.entries(c.gaps).filter(([, n]) => n).map(([k, n]) => h("span", { class: "chip", title: text[k] }, `${lab[k]} ×${n}`));
  return h("td", {}, chips.length ? chips : "");
}
function counts(x) { return `${x.verified} verified, ${x["needs re-check"]} needs re-check, ${x.unreviewed} unreviewed`; }

async function showRecheck() {
  let r;
  try { r = await getJSON("/api/recheck"); } catch (e) { return; }
  const box = document.getElementById("recheck");
  if (!box) return;
  box.replaceChildren(h("details", { open: r.need_recheck > 0 },
    h("summary", {}, `Verified clusters to re-check (diff_snapshots --verified): ${r.need_recheck}`),
    h("pre", { class: "note" }, r.text),
    h("div", { class: "note" }, "Compares each saved record's buildings with this snapshot, by overlap, not by portfolio id.")));
}

async function showList() {
  let d;
  try { d = await getJSON("/api/clusters"); } catch (e) { return fail("Could not load the cluster list: " + e.message); }
  const s = d.snapshot;
  const rate = d.rate ? `District rate ${d.rate.display} open Class C per unit (${d.rate.num}/${d.rate.den}); ${d.rate_note}.`
                      : `District rate not available (${d.rate_note}).`;
  const filter = h("select", { onchange: () => draw() }, [["", "all statuses"], ["unreviewed", "unreviewed"], ["verified", "verified"], ["needs re-check", "needs re-check"]]
    .map(([v, l]) => h("option", { value: v }, l)));
  const body = h("tbody", {});
  const draw = () => {
    const rows = d.clusters.filter(c => !filter.value || c.status === filter.value);
    body.replaceChildren(...rows.map((c, i) => h("tr", c.band === 3 && rows[i - 1] && rows[i - 1].band !== 3 ? { class: "sep" } : {},
      h("td", {}, c.position), h("td", {}, c.rank), h("td", {}, h("a", { href: "#" + encodeURIComponent(c.pid) }, c.pid)),
      h("td", {}, c.tier_label), statusCell(c), gapCell(c, d.gap_text),
      [c.score.toFixed(2), c.buildings, c.units, c.open_c].map(v => h("td", { class: "n" }, v)))));
  };
  draw();
  showRecheck();
  root.replaceChildren(
    h("h1", {}, `AD${d.district}: ${d.clusters.length} ranked clusters`),
    h("div", { class: "note" }, `Snapshot ${s.generated}, data through ${s.data_through}. Score = the weakest core building's open Class C per unit. ${rate}`),
    h("div", {}, h("strong", {}, `Top ${d.summary.top.n}: `), counts(d.summary.top), `. All ${d.summary.all.total}: `, counts(d.summary.all), "."),
    ...(d.orphan_records.length ? [h("div", { class: "warn" }, `${d.orphan_records.length} saved record(s) match no cluster in this snapshot: ` +
      d.orphan_records.map(o => `${o.pid} (${o.buildings} buildings, ${o.reviewer || "?"}, ${o.date || "?"})`).join("; ") + ". Cluster gone or merged away; not counted above.")] : []),
    h("div", { id: "recheck" }),
    h("details", { class: "gaps" }, h("summary", {}, "Known data gaps (affect how far to trust the program basis)"),
      h("ul", {}, d.gaps_general.map(g => h("li", {}, g))),
      h("div", { class: "note" }, "The Data gaps column counts a cluster's buildings that a gap applies to; hover a chip for the reason. The AEP and 7A gaps cannot be tied to single buildings.")),
    h("div", { class: "note" }, d.order_note, " Show: ", filter),
    h("table", {}, h("thead", {}, h("tr", {}, ["Order", "Rank", "Cluster", "Ownership link", "Status", "Data gaps", "Score", "Buildings", "Units", "Open Class C"].map((t, i) => h("th", { class: i > 5 ? "n" : "" }, t)))), body));
}

function resultControl(key) {
  const cur = state.results[key] || "not checked";
  return h("span", { class: "res" }, [["ok", "ok"], ["differs", "differs"], ["not checked", "not checked"]].map(([v, l]) =>
    h("label", {}, h("input", { type: "radio", name: key, value: v, checked: cur === v, onchange: () => { state.results[key] = v; } }), " " + l)));
}
const LIVE_SECTIONS = ["building", "violations", "program", "ownership"];
function item(key, title, content) {
  const live = LIVE_SECTIONS.includes(key.split("|")[0]) ? h("div", { class: "live", "data-live": key }, "Loading live data…") : null;
  return h("div", { class: "item" }, h("div", { class: "row" }, h("strong", {}, title), resultControl(key)), content, live);
}
function roleTag(b) { return h("span", { class: "tag " + b.role }, b.role); }
function bname(b) { return b.address ? `${b.address} (${b.bbl})` : b.bbl; }
function linkRow(b, names) {
  return h("div", { class: "links note" }, b.links.filter(l => !names || names.some(n => l.name.startsWith(n)))
    .map(l => h("a", { href: l.url, target: "_blank", rel: "noopener noreferrer", title: l.hint, "data-hpd-bbl": l.name.startsWith("HPD Online") ? b.bbl : null }, l.name)));
}

async function showCluster(pid) {
  if (state.pid !== pid) Object.assign(state, { pid, results: {}, notes: "", other: "", reviewer: "", notChecked: "", msg: null });
  let d;
  try { d = await getJSON("/api/cluster?pid=" + encodeURIComponent(pid)); } catch (e) { return fail("Could not load cluster " + pid + ": " + e.message); }
  const bs = d.buildings, sc = d.score_check, c = d.cluster;
  const out = [h("p", {}, h("a", { href: "#" }, "← all clusters")),
    h("h1", {}, `${d.pid}: rank #${d.rank} in AD${d.district}`),
    h("div", { class: "note" }, `Snapshot ${d.snapshot.generated}, data through ${d.snapshot.data_through}. Building data comes from the saved AD86 query results; live lookups are added later and will show here.`)];
  out.push(h("div", { id: "livestatus", class: "note" }, "Live lookups: loading…"));
  if (d.unavailable) out.push(h("div", { class: "warn" }, d.unavailable + ". Only BBLs and link-outs are shown."));
  if (d.lookup_note) out.push(h("div", { class: "note" }, d.lookup_note + "."));
  if (!d.core_known) out.push(h("div", { class: "warn" }, "This snapshot does not record which buildings are core or the anchor."));

  // 1. Building
  out.push(h("h2", {}, "1. The building itself"));
  for (const b of bs) out.push(item("building|" + b.bbl, bname(b), h("div", {},
    b.missing ? h("div", { class: "muted" }, "Not in the saved building data.") :
    h("div", {}, `${b.units} units, built ${b.year ?? "?"}. Inside district: `, h("strong", {}, yn(b.in_district)),
      ". Is it really 6+ residential units? Compare with PLUTO or ZoLa."), roleTag(b), linkRow(b, ["ZoLa", "HPD Online"]))));

  // 2. Violations
  out.push(h("h2", {}, "2. Violations"));
  const dr = d.district_rate;
  out.push(h("div", { class: "note" }, `District rate (total open Class C / total units over all 6+ unit buildings): ${fr(dr)}. Small differences from live open data are normal (our database is a snapshot).`));
  if (sc) out.push(h("div", { class: "item" }, h("strong", {}, "Score arithmetic"), h("div", {},
    `Weakest core building: ${sc.weakest_address} (${sc.weakest_bbl}): ${sc.open_c} open Class C / ${sc.units} units = ${fr(sc.rate)}. `,
    "Snapshot score ", h("strong", {}, c.score.toFixed(4)), ": ", h("span", { class: sc.matches ? "good" : "bad" }, sc.matches ? "matches" : "DOES NOT MATCH"),
    `. ${sc.above_district_rate ? "Above" : "NOT above"} the district rate.`),
    h("div", { class: "note" }, `Pooled rate of all ${c.n} buildings, for comparison only: ${c.open_c}/${c.units} = ${(c.open_c / c.units).toFixed(2)}.`),
    h("div", { class: "note" }, "Rank neighbours: " + d.rank_context.map(r => `#${r.rank} ${r.pid} (${r.score.toFixed(2)})${r.this ? " ← this" : ""}`).join("; ") +
      ". Order across the district " + (d.rank_order_ok ? "is consistent." : "IS NOT sorted by score."))));
  for (const b of bs) if (!b.missing) out.push(item("violations|" + b.bbl, bname(b), h("div", {},
    `${b.open_c} open Class C / ${b.units} units = ${fr(b.rate)}. `,
    h("span", { class: b.above_rate ? "good" : "bad" }, b.above_rate ? "Above" : "Not above"), " the district rate. ", roleTag(b),
    h("div", { class: "note" }, "Share of open Class C inspected before 2022 (about 21% in AD86): check in the open-data rows."),
    linkRow(b, ["HPD Online", "Open Data"]))));

  // 3. Program basis
  out.push(h("h2", {}, "3. Program basis (any one is enough)"));
  out.push(h("div", { class: "gaps" }, h("strong", {}, "Known data gaps for this section"), h("ul", {}, d.gaps.map(g => h("li", {}, g)))));
  for (const b of bs) if (!b.missing) out.push(item("program|" + b.bbl, bname(b), h("div", {},
    ...(b.gap_flags || []).map(g => h("div", { class: g.key === "erp_only" ? "warn" : "note" }, g.text)),
    h("ul", {}, Object.values(b.tests).map(t => h("li", {}, t.label + ": ", h("strong", {}, t.yes ? "yes" : "no")))),
    h("div", { class: "note" }, b.basis || "No program basis in the saved data."),
    h("div", { class: "note" }, "Saved data has no 7A cases; check HPD Online."))));

  // 4. Ownership
  out.push(h("h2", {}, "4. Ownership (the most important check)"));
  const ev = d.ownership;
  if (ev) out.push(h("div", { class: "item" }, h("strong", {}, "Graph evidence (saved data): "), ev.label, h("div", { id: "live-evidence", class: "live" }, "Loading live data…"),
    h("div", { class: "note" }, "Strongest first: one node covers all; same name and address; Splink match only; company link only; shared business address only. The last three need a human decision."),
    h("ul", {}, (ev.details || []).map(t => h("li", {}, t)))));
  for (const b of bs) if (!b.missing) out.push(item("ownership|" + b.bbl, bname(b), h("div", {},
    h("div", {}, "HPD head officer: ", h("strong", {}, b.officer || "none"), "; corporate owner: ", h("strong", {}, b.corporate_owner || "none"), "."),
    h("div", { class: "note" }, "Business address: not in the saved data (check HPD Online or hpd_registrations)."),
    h("div", {}, "Landlord nodes: ", b.landlords.length ? b.landlords.map(x => `${x.name} (#${x.nodeId}${x.addr ? ", " + x.addr : ""})`).join("; ") : "none"),
    linkRow(b, ["HPD Online", "Who Owns What", "ACRIS"]))));
  out.push(h("div", { class: "item" }, h("div", { class: "row" }, h("strong", {}, "Overall ownership call"),
    h("span", { class: "res" }, ["confirmed", "could not confirm"].map(v => h("label", {}, h("input", { type: "radio", name: "own-overall", value: v,
      checked: state.results["own-overall"] === v, onchange: () => { state.results["own-overall"] = v; } }), " " + v)))),
    h("div", { class: "note" }, "'Could not confirm' is a valid answer. Say what you could and could not confirm in the notes.")));

  // 5. Spatial rule
  out.push(h("h2", {}, "5. Spatial rule (each core building within 400 m of the anchor)"));
  out.push(h("div", { class: "note" }, d.core_known ? "Anchor and core come from the snapshot. Core buildings can be farther apart than 400 m; only the distance to the anchor matters." : "Core and anchor are not recorded in this snapshot."));
  for (const b of bs) if (!b.missing && b.dist_m != null) out.push(item("spatial|" + b.bbl, bname(b), h("div", {},
    b.role === "anchor" ? "Anchor." : [`${b.dist_m} m from the anchor: `, h("strong", { class: b.within_radius ? "good" : "bad" }, b.within_radius ? "within 400 m" : "OUTSIDE 400 m"), " ", roleTag(b)])));

  // 6. Other flags
  out.push(h("h2", {}, "6. Anything else to flag"));
  out.push(h("textarea", { placeholder: "Nonprofit, HDFC or mission-driven owner, litigation, pending 7A, press...", oninput: e => { state.other = e.target.value; } }, state.other));

  out.push(h("h2", {}, "Record the result"));
  if (d.recheck) out.push(h("div", { class: "warn" }, h("strong", {}, "Needs re-check: "),
    `this cluster's buildings changed since ${d.recheck.reviewer || "?"} verified it on ${d.recheck.date || "?"}. `,
    d.recheck.added.length ? `Added: ${d.recheck.added.join(", ")}. ` : "", d.recheck.dropped.length ? `Dropped: ${d.recheck.dropped.join(", ")}. ` : "",
    "Check the new buildings in every section, then save again to replace the record."));
  const v = d.verified;
  if (v) out.push(h("div", { class: "warn" }, h("strong", {}, `Already recorded by ${v.reviewer || "?"} on ${v.date}`),
    ` (snapshot ${v.snapshot}, rank #${v.rank}). Saving again replaces it.`, h("pre", { class: "note" }, v.notes || ""),
    h("button", { onclick: () => post("/api/remove", { pid: d.pid }, "Entry removed.", () => confirm("Remove this saved entry from data/verified_clusters.json?")) }, "Remove entry")));
  out.push(h("label", {}, "Reviewer (your name) ", h("input", { type: "text", value: state.reviewer, oninput: e => { state.reviewer = e.target.value; } })));
  out.push(h("h3", {}, "What you checked and found"));
  out.push(h("textarea", { oninput: e => { state.notes = e.target.value; } }, state.notes));
  out.push(h("h3", {}, "What you did NOT check (required)"));
  out.push(h("textarea", { placeholder: "e.g. ACRIS and Department of State filings; 2380 Creston ownership", oninput: e => { state.notChecked = e.target.value; } }, state.notChecked));
  out.push(h("div", { class: "note" }, "Item results above, the ownership call and the other flags are added to the note automatically. Saved to data/verified_clusters.json through scripts/verify_cluster.py."));
  out.push(h("p", {}, h("button", { onclick: () => post("/api/save", { pid: d.pid, reviewer: state.reviewer, notes: state.notes, not_checked: state.notChecked,
    other: state.other, results: state.results }, "Saved.") }, "Save"), " ", h("span", { id: "msg", class: state.msg && state.msg.bad ? "bad" : "good" }, state.msg ? state.msg.text : "")));
  root.replaceChildren(...out);
  loadLive(d);
}

// ---- live lookups: filled in after the page renders; unavailable sources say why --------------------------
const driftSpan = dr => h("span", { class: dr && dr.kind === "large" ? "bad" : "muted" }, dr ? dr.text : "");
function setLive(sel, ...kids) { document.querySelectorAll(sel).forEach(e => e.replaceChildren(...kids)); }
function liveNote(text, bad) { return h("span", { class: bad ? "bad" : "muted" }, text); }

async function loadLive(d) {
  const pid = d.pid;
  let L;
  try { L = await getJSON("/api/live?pid=" + encodeURIComponent(pid)); }
  catch (e) { L = { enabled: true, postgres: { ok: false, reason: "live request failed: " + e.message }, neo4j: { ok: false, reason: "live request failed: " + e.message }, buildings: {} }; }
  if (state.pid !== pid || !$("#livestatus")) return;      // the reviewer moved on
  if (!L.enabled) {
    $("#livestatus").textContent = "Live lookups are off (started with --no-live). Showing saved data only.";
    setLive(".live", liveNote("Live lookups are off."));
    return;
  }
  const pg = L.postgres, neo = L.neo4j;
  $("#livestatus").replaceChildren(
    h("span", { class: pg.ok ? "good" : "bad" }, pg.ok ? `Postgres: connected (live inspections through ${L.data_through || "?"}; ours through ${L.snapshot_through})` : "Postgres: not available. " + pg.reason),
    " · ", h("span", { class: neo.ok ? "good" : "bad" }, neo.ok ? "Neo4j: connected" : "Neo4j: not available. " + neo.reason));
  for (const b of d.buildings) {
    const x = (L.buildings || {})[b.bbl] || {};
    if (x.building_id) document.querySelectorAll(`a[data-hpd-bbl="${b.bbl}"]`).forEach(a => {
      a.href = `https://hpdonline.nyc.gov/hpdonline/building/${x.building_id}/overview`; a.title = "building id " + x.building_id; });
    const off = (src, text) => liveNote(`${src} not available: ${text}`, true);
    // building
    setLive(`[data-live="building|${b.bbl}"]`, !pg.ok ? off("Postgres", pg.reason) :
      !x.pluto ? liveNote("Not in live PLUTO.", true) :
      h("div", {}, h("strong", {}, "Live PLUTO: "), `${x.pluto.address}, ${x.pluto.units} units, built ${x.pluto.year ?? "?"}, owner of record ${x.pluto.ownername || "?"}. `,
        driftSpan(x.units_drift)));
    // violations
    const old = x.before_2022, tot = x.open_c;
    setLive(`[data-live="violations|${b.bbl}"]`, !pg.ok ? off("Postgres", pg.reason) :
      h("div", {}, h("strong", {}, "Live open Class C: "), `${tot}. `, driftSpan(x.open_c_drift),
        h("div", { class: "note" }, `Inspected before 2022: ${old} of ${tot}${tot ? ` (${Math.round(100 * old / tot)}%)` : ""}; latest inspection ${x.latest_violation || "n/a"}.`)));
    // program: live 7A
    const ours7a = b.tests && b.tests.sevena && b.tests.sevena.yes;
    setLive(`[data-live="program|${b.bbl}"]`, !pg.ok ? off("Postgres", pg.reason) :
      h("div", {}, h("strong", {}, "Live open 7A case: "), x.open_7a ? "yes" : "no",
        x.open_7a && !ours7a ? liveNote(" (the saved data has no 7A cases, so 7A may be this building's only basis)") : null));
    // ownership
    const reg = (r) => r ? `${r.name || "?"}${r.business_address ? ", " + r.business_address : ""}` : "none on file";
    const lit = x.litigation || [];
    const own = [];
    if (pg.ok) {
      own.push(h("div", {}, h("strong", {}, "HPD registration: "), "head officer ", h("strong", {}, reg(x.officer)), "; corporate owner ", h("strong", {}, reg(x.corporate_owner)), ".",
        x.officer || x.corporate_owner ? h("span", { class: "muted" }, ` Registered ${(x.officer || x.corporate_owner).registered || "?"}, expires ${(x.officer || x.corporate_owner).expires || "?"}.`) : null));
      own.push(h("div", {}, h("strong", {}, "HPD litigation: "), lit.length ? lit.map(l => `${l.casetype} ${l.casestatus} (${l.opened || "?"}${l.findingofharassment ? ", harassment finding: " + l.findingofharassment : ""})`).join("; ") : "none on file"));
    } else own.push(off("Postgres", pg.reason));
    if (neo.ok) own.push(h("div", {}, h("strong", {}, "Live Landlord nodes: "), (x.landlords || []).length ? x.landlords.map(n => `${n.name} (#${n.nodeId}${n.addr ? ", " + n.addr : ""})`).join("; ") : "none"));
    else own.push(off("Neo4j", neo.reason));
    setLive(`[data-live="ownership|${b.bbl}"]`, ...own);
  }
  setLive("#live-evidence", neo.ok && L.evidence ? h("div", {}, h("strong", {}, "Live: "), L.evidence.label,
      h("ul", {}, (L.evidence.details || []).map(t => h("li", {}, t))), h("div", { class: "note" }, L.portfolio_note || ""))
    : off2("Neo4j", neo.reason));
}
const off2 = (src, text) => liveNote(`${src} not available: ${text}`, true);

async function post(url, body, okText, confirmFn) {
  if (confirmFn && !confirmFn()) return;
  const set = (text, bad) => { state.msg = { text, bad }; const m = $("#msg"); if (m) { m.textContent = text; m.className = bad ? "bad" : "good"; } };
  try {
    const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) return set(j.error || "HTTP " + r.status, true);
    state.msg = { text: okText, bad: false };
    await showCluster(state.pid);
  } catch (e) { set("Could not reach the app: " + e.message, true); }
}

function route() {
  const pid = decodeURIComponent(location.hash.slice(1));
  if (pid) showCluster(pid); else showList();
}
window.addEventListener("hashchange", route);
route();
