const $ = s => document.querySelector(s);
const td = (t, cls) => { const e = document.createElement("td"); e.textContent = t; if (cls) e.className = cls; return e; };

async function main() {
  let d;
  try {
    const r = await fetch("/api/clusters");
    if (!r.ok) throw new Error("HTTP " + r.status);
    d = await r.json();
  } catch (e) {
    $("#status").className = "warn";
    $("#status").textContent = "Could not load the cluster list: " + e.message;
    return;
  }
  $("#title").textContent = `AD${d.district}: ${d.clusters.length} ranked clusters`;
  const s = d.snapshot;
  const rate = d.rate ? `District rate ${d.rate.display} open Class C per unit (${d.rate.num}/${d.rate.den}); ${d.rate_note}.`
                      : `District rate not available (${d.rate_note}).`;
  $("#meta").textContent = `Snapshot ${s.generated}, data through ${s.data_through}. ${rate}`;
  const body = $("#list tbody");
  for (const c of d.clusters) {
    const tr = document.createElement("tr");
    tr.append(td(c.rank), td(c.pid), td(c.score.toFixed(2), "n"), td(c.buildings, "n"), td(c.units, "n"), td(c.open_c, "n"));
    body.append(tr);
  }
  $("#list").hidden = false;
}
main();
