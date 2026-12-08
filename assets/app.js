/* Research profile — tabs, lists, detail views. Data comes from data/dashboard.js and data/activities.js. */
(function () {
  "use strict";
  const D = window.DASHBOARD_DATA || { summary: {}, publications: [], citations_by_year: {} };
  const A = (window.ACTIVITIES_DATA || { items: [] }).items;
  const PUBS = D.publications.map((p, i) => ({ ...p, id: i }));
  const ACTS = A.map((a, i) => ({ ...a, id: i }));

  const LINKS = [
    ["Scopus", "https://www.scopus.com/authid/detail.uri?authorId=57211391793"],
    ["ORCID", "https://orcid.org/0000-0002-0371-2586"],
    ["Google Scholar", "https://scholar.google.com/citations?user=wlMIcp8AAAAJ"],
    ["Web of Science", "https://www.webofscience.com/wos/author/record/ABA-2116-2021"],
    ["ResearchGate", "https://www.researchgate.net/profile/Pathmanaban-Pugazhendi-2"],
    ["LinkedIn", "https://www.linkedin.com/in/dr-pathmanaban-pugazhendi-3545a576"],
    ["GitHub", "https://github.com/pathmanaban86"],
    ["Hugging Face", "https://huggingface.co/pathmanabanp13"],
  ];

  // Activity categories (id must match category in activities.json)
  const CATS = [
    ["fdp", "FDPs", "Faculty development programmes attended"],
    ["courses", "Courses & NPTEL", "Certification courses, NPTEL and short-term courses"],
    ["conferences", "Conferences", "Conference participation and paper presentations"],
    ["workshops", "Workshops & Seminars", "Workshops, seminars and webinars"],
    ["reviewer", "Reviewer", "Journals reviewed for (manuscript details are confidential)"],
    ["patents", "Patents", "Published patent applications"],
    ["books", "Books & Chapters", "Authored book and book chapters"],
    ["memberships", "Memberships", "Professional body memberships"],
    ["talks", "Talks & Organised", "Invited talks, jury roles and events organised"],
    ["other", "Other", "Competitions and industrial visits"],
  ];

  const TABS = [["overview", "Overview", null], ["publications", "Publications", PUBS.length], "sep"]
    .concat(CATS.map(([id, label]) => [id, label, ACTS.filter(a => a.category === id).length]).filter(t => t[2] > 0))
    .concat(["sep", ["about", "About", null], ["contact", "Contact", null]]);

  const QCOL = { Q1: "#0072B2", Q2: "#009E73", Q3: "#E69F00", Q4: "#D55E00", "Not ranked": "#8a8f98" };
  const $ = s => document.querySelector(s);
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const view = $("#view");
  let charts = [];

  if (new URLSearchParams(location.search).has("embed")) document.body.classList.add("embed");

  // header & footer
  $("#profile-links").innerHTML = LINKS.map(([n, u]) => `<a href="${u}" target="_blank" rel="noopener">${n}</a>`).join("");
  $("#updated").textContent = D.generated ? `Updated ${D.generated}` : "";
  if (D.scopus_metrics) $("#scopus-credit").innerHTML = ' and <a href="https://www.scopus.com" target="_blank" rel="noopener">Scopus</a>';

  // tabs
  $("#tabs").innerHTML = TABS.map(t => t === "sep" ? '<div class="tab-sep"></div>' :
    `<button class="tab" role="tab" data-tab="${t[0]}" aria-selected="false"><span>${t[1]}</span>${t[2] != null ? `<span class="n">${t[2]}</span>` : ""}</button>`).join("");
  $("#tabs").addEventListener("click", e => { const b = e.target.closest(".tab"); if (b) location.hash = b.dataset.tab; });

  // ---------- helpers
  const qOf = p => p.quartile || "Not ranked";
  const qBadge = q => `<span class="badge q q-${q && q !== "Not ranked" ? q : "none"}">${q && q !== "Not ranked" ? q : "—"}</span>`;
  const typeLabel = t => ({ "article": "Article", "review": "Review", "conference-paper": "Conference paper", "book-chapter": "Book chapter", "data-paper": "Data paper" }[t] || t);
  const venueOf = p => p.type === "book-chapter" ? `Book chapter · ${p.publisher || "—"}` : p.journal;
  function destroyCharts() { charts.forEach(c => c.destroy()); charts = []; }
  function chart(el, cfg) {
    if (!window.Chart) { el.parentElement.innerHTML = '<p class="sub">Charts need an internet connection.</p>'; return; }
    Chart.defaults.font.family = "Inter, system-ui, sans-serif"; Chart.defaults.font.size = 13; Chart.defaults.color = "#5b6470";
    charts.push(new Chart(el, cfg));
  }
  const noGrid = { grid: { display: false }, border: { color: "#d6dae0" } };

  // ---------- Overview
  function overview() {
    const s = D.summary;
    const ifs = PUBS.map(p => parseFloat(p.impact_factor)).filter(x => !isNaN(x));
    const cnt = id => ACTS.filter(a => a.category === id).length;
    const tiles = [
      [s.publications, "Publications", "publications"], [s.citations, "Citations", null], [s.h_index, "h-index", null],
      [s.i10_index, "i10-index", null], [s.q1, "Q1 papers", "publications"], [ifs.reduce((a, b) => a + b, 0).toFixed(1), "Cumulative IF", "publications"],
      [cnt("fdp"), "FDPs attended", "fdp"], [cnt("patents"), "Patents", "patents"], [cnt("reviewer"), "Reviewer roles", "reviewer"],
    ];
    if (D.scopus_metrics) tiles.splice(3, 0, [D.scopus_metrics.h_index, "Scopus h-index", null]);
    view.innerHTML = `
      <h2>Research at a glance</h2>
      <p class="sub">Published work only. Citations from ${esc(s.source)}; quartiles and impact factors from JCR.</p>
      <div class="tiles">${tiles.map(([v, k, go]) => `<div class="tile${go ? " link" : ""}" ${go ? `data-go="${go}"` : ""}><div class="v">${v ?? "—"}</div><div class="k">${k}</div></div>`).join("")}</div>
      <div class="grid2">
        <div class="panel"><h3>Publications per year, by quartile</h3><div class="chart"><canvas id="c1"></canvas></div></div>
        <div class="panel"><h3>Citations per year</h3><div class="chart"><canvas id="c2"></canvas></div></div>
      </div>
      <div class="grid2">
        <div class="panel"><h3>Quartile mix</h3><div class="chart"><canvas id="c3"></canvas></div></div>
        <div class="panel"><h3>Activities by category</h3><div class="chart"><canvas id="c4"></canvas></div></div>
      </div>
      <div class="panel"><h3>Recent publications</h3><div class="list" id="recent"></div></div>`;
    view.querySelectorAll(".tile.link").forEach(t => t.onclick = () => location.hash = t.dataset.go);

    const years = [...new Set(PUBS.map(p => p.year))].sort();
    const qs = ["Q1", "Q2", "Q3", "Q4", "Not ranked"];
    chart($("#c1"), { type: "bar", data: { labels: years, datasets: qs.map(q => ({ label: q, backgroundColor: QCOL[q], borderRadius: 3,
      data: years.map(y => PUBS.filter(p => p.year === y && qOf(p) === q).length) })) },
      options: { maintainAspectRatio: false, plugins: { legend: { position: "bottom", labels: { boxWidth: 12 } } },
        scales: { x: { stacked: true, ...noGrid }, y: { stacked: true, ...noGrid, ticks: { precision: 0 } } } } });
    const cy = D.citations_by_year || {};
    chart($("#c2"), { type: "bar", data: { labels: Object.keys(cy), datasets: [{ label: "Citations", data: Object.values(cy), backgroundColor: "#0b5cad", borderRadius: 3 }] },
      options: { maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { x: noGrid, y: { ...noGrid, ticks: { precision: 0 } } } } });
    const qc = qs.map(q => PUBS.filter(p => qOf(p) === q).length);
    chart($("#c3"), { type: "doughnut", data: { labels: qs, datasets: [{ data: qc, backgroundColor: qs.map(q => QCOL[q]), borderWidth: 2, borderColor: "#fff" }] },
      options: { maintainAspectRatio: false, cutout: "58%", plugins: { legend: { position: "right", labels: { boxWidth: 12 } } } } });
    const cats = CATS.filter(c => ACTS.some(a => a.category === c[0]));
    chart($("#c4"), { type: "bar", data: { labels: cats.map(c => c[1]), datasets: [{ data: cats.map(c => ACTS.filter(a => a.category === c[0]).length), backgroundColor: "#56B4E9", borderRadius: 3 }] },
      options: { indexAxis: "y", maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { x: { ...noGrid, ticks: { precision: 0 } }, y: noGrid },
        onClick: (e, els) => { if (els.length) location.hash = cats[els[0].index][0]; } } });
    $("#recent").innerHTML = PUBS.slice(0, 5).map(pubRow).join("");
    bindItems("#recent", "publications");
  }

  // ---------- Publications
  const pf = { q: "All", type: "All", year: "All", text: "", sort: "year" };
  function pubRow(p) {
    return `<button class="item" data-id="${p.id}">
      <div><div class="t">${esc(p.title)}</div><div class="m">${esc(venueOf(p))} · ${p.year}</div></div>
      <div class="r">${qBadge(p.quartile)}${p.impact_factor ? `<span class="badge if">IF ${esc(p.impact_factor)}</span>` : ""}<span class="badge cit">${p.citations} cit.</span></div>
    </button>`;
  }
  function publications() {
    const years = [...new Set(PUBS.map(p => p.year))].sort((a, b) => b - a);
    const types = [...new Set(PUBS.map(p => typeLabel(p.type)))];
    view.innerHTML = `
      <h2>Publications</h2><p class="sub">Journal articles, reviews, conference papers and book chapters. Click any paper for details.</p>
      <div class="toolbar">
        ${["All", "Q1", "Q2", "Q3", "Q4"].map(q => `<button class="chip" data-q="${q}" aria-pressed="${pf.q === q}">${q}</button>`).join("")}
        <select id="f-type" aria-label="Type"><option>All</option>${types.map(t => `<option ${pf.type === t ? "selected" : ""}>${t}</option>`).join("")}</select>
        <select id="f-year" aria-label="Year"><option>All</option>${years.map(y => `<option ${String(pf.year) === String(y) ? "selected" : ""}>${y}</option>`).join("")}</select>
        <select id="f-sort" aria-label="Sort"><option value="year">Newest first</option><option value="cit" ${pf.sort === "cit" ? "selected" : ""}>Most cited</option><option value="if" ${pf.sort === "if" ? "selected" : ""}>Highest IF</option></select>
      </div>
      <div class="toolbar"><input type="search" id="f-text" placeholder="Search title, journal or co-author…" value="${esc(pf.text)}"><span class="count" id="f-count"></span></div>
      <div class="list" id="plist"></div>`;
    view.querySelectorAll(".chip").forEach(c => c.onclick = () => { pf.q = c.dataset.q; publications(); });
    $("#f-type").onchange = e => { pf.type = e.target.value; drawPubs(); };
    $("#f-year").onchange = e => { pf.year = e.target.value; drawPubs(); };
    $("#f-sort").onchange = e => { pf.sort = e.target.value; drawPubs(); };
    $("#f-text").oninput = e => { pf.text = e.target.value; drawPubs(); };
    drawPubs();
  }
  function drawPubs() {
    const t = pf.text.toLowerCase();
    let list = PUBS.filter(p => (pf.q === "All" || p.quartile === pf.q) && (pf.type === "All" || typeLabel(p.type) === pf.type)
      && (pf.year === "All" || String(p.year) === String(pf.year))
      && (!t || (p.title + " " + p.journal + " " + p.authors.join(" ")).toLowerCase().includes(t)));
    if (pf.sort === "cit") list.sort((a, b) => b.citations - a.citations);
    if (pf.sort === "if") list.sort((a, b) => (parseFloat(b.impact_factor) || 0) - (parseFloat(a.impact_factor) || 0));
    $("#f-count").textContent = `${list.length} of ${PUBS.length}`;
    $("#plist").innerHTML = list.length ? list.map(pubRow).join("") : '<div class="empty">No publications match these filters.</div>';
    bindItems("#plist", "publications");
  }
  function pubDetail(p) {
    const cy = Object.entries(p.citations_by_year || {}).sort();
    return `<h3 id="modal-title">${esc(p.title)}</h3>
      <div>${qBadge(p.quartile)} ${p.impact_factor ? `<span class="badge if">Impact factor ${esc(p.impact_factor)}</span>` : ""} <span class="badge">${typeLabel(p.type)}</span> ${p.open_access ? '<span class="badge">Open access</span>' : ""}</div>
      <dl class="kv">
        <dt>${p.type === "book-chapter" ? "Book" : "Journal"}</dt><dd>${esc(venueOf(p))}</dd>
        <dt>Publisher</dt><dd>${esc(p.publisher || "—")}</dd>
        <dt>Year</dt><dd>${esc(p.date || p.year)}</dd>
        <dt>Quartile (JCR)</dt><dd>${esc(p.quartile || "Not ranked")}</dd>
        <dt>Impact factor</dt><dd>${esc(p.impact_factor || "—")}</dd>
        <dt>Indexing</dt><dd>${esc(p.indexing || "—")}</dd>
        <dt>Authors</dt><dd>${esc(p.authors.join(", "))}${p.n_authors > p.authors.length ? " et al." : ""}</dd>
        <dt>Citations</dt><dd>${p.citations}${cy.length ? ` <span class="m">(${cy.map(([y, c]) => `${y}: ${c}`).join(" · ")})</span>` : ""}</dd>
        ${p.doi ? `<dt>DOI</dt><dd>${esc(p.doi)}</dd>` : ""}
      </dl>
      <div class="actions">${p.doi ? `<a class="btn" href="https://doi.org/${esc(p.doi)}" target="_blank" rel="noopener">Open article</a>` : ""}
      <button class="btn ghost" data-copy>Copy link to this paper</button></div>`;
  }

  // ---------- Activity tabs
  const af = { text: "" };
  function actRow(a) {
    const right = [a.role ? `<span class="badge">${esc(a.role)}</span>` : "", a.days > 1 ? `<span class="badge cit">${a.days} days</span>` : ""].join("");
    const meta = [a.subtitle, a.venue].filter(Boolean).map(esc).join(" · ");
    return `<button class="item" data-id="${a.id}"><div><div class="t">${esc(a.title)}</div>${meta ? `<div class="m">${meta}</div>` : ""}</div><div class="r">${right}</div></button>`;
  }
  function activities(cat) {
    const [, label, desc] = CATS.find(c => c[0] === cat);
    view.innerHTML = `<h2>${label}</h2><p class="sub">${desc}. Click an item for details.</p>
      <div class="toolbar"><input type="search" id="a-text" placeholder="Search ${label.toLowerCase()}…" value="${esc(af.text)}"><span class="count" id="a-count"></span></div>
      <div id="alist"></div>`;
    $("#a-text").oninput = e => { af.text = e.target.value; drawActs(cat); };
    drawActs(cat);
  }
  function drawActs(cat) {
    const t = af.text.toLowerCase();
    const all = ACTS.filter(a => a.category === cat);
    const list = all.filter(a => !t || [a.title, a.subtitle, a.venue].join(" ").toLowerCase().includes(t));
    $("#a-count").textContent = `${list.length} of ${all.length}`;
    if (!list.length) { $("#alist").innerHTML = '<div class="empty">Nothing matches your search.</div>'; return; }
    const groups = {};
    list.forEach(a => (groups[a.year || "Date not recorded"] ||= []).push(a));
    const keys = Object.keys(groups).sort((x, y) => (parseInt(y) || 0) - (parseInt(x) || 0));
    $("#alist").innerHTML = keys.map(k => `<div class="year-h">${k}</div><div class="list">${groups[k].map(actRow).join("")}</div>`).join("");
    bindItems("#alist", cat);
  }
  function actDetail(a) {
    const cat = (CATS.find(c => c[0] === a.category) || [])[1] || "";
    return `<h3 id="modal-title">${esc(a.title)}</h3>
      <div><span class="badge">${esc(cat)}</span> ${a.role ? `<span class="badge">${esc(a.role)}</span>` : ""}</div>
      <dl class="kv">
        ${a.subtitle ? `<dt>${a.category === "patents" ? "Application" : "Programme / topic"}</dt><dd>${esc(a.subtitle)}</dd>` : ""}
        ${a.venue ? `<dt>${a.category === "reviewer" ? "Publisher" : "Venue / host"}</dt><dd>${esc(a.venue)}</dd>` : ""}
        <dt>Date</dt><dd>${esc(a.date_text || (a.year ?? "Not recorded"))}</dd>
        ${a.days ? `<dt>Duration</dt><dd>${a.days} day${a.days > 1 ? "s" : ""}</dd>` : ""}
        <dt>Type</dt><dd>${esc(a.event_type || cat)}</dd>
        ${a.remarks ? `<dt>Notes</dt><dd>${esc(a.remarks)}</dd>` : ""}
      </dl>
      <div class="actions">
        ${a.url ? `<a class="btn" href="${esc(a.url)}" target="_blank" rel="noopener">${a.url.includes("amazon") ? "View book" : "Open publication"}</a>` : ""}
        ${a.link ? `<a class="btn ${a.url ? "ghost" : ""}" href="${esc(a.link)}" target="_blank" rel="noopener">View certificate</a>` : ""}
        <button class="btn ghost" data-copy>Copy link to this item</button>
      </div>`;
  }

  // ---------- About & Contact
  function about() {
    view.innerHTML = `<h2>About</h2><p class="sub">Associate Professor, Department of Automobile Engineering, Easwari Engineering College (SRM Group), Chennai</p>
    <div class="prose">
      <p>Dr. Pathmanaban Pugazhendi works on applied artificial intelligence for engineering systems. His research combines thermal imaging, computer vision and machine learning, with applications in precision agriculture and food quality, battery thermal management for electric vehicles, composite materials, manufacturing inspection, and edge-AI deployment on embedded hardware.</p>
      <p>He is a recognised research supervisor of Anna University, Chennai (Ref. No. 4420030), and has over a decade of teaching experience in automobile and mechanical engineering.</p>
      <h3>Education</h3>
      <ul class="timeline">
        <li><b>Ph.D., Mechanical Engineering</b> — Anna University, 2023</li>
        <li><b>M.E., CAD/CAM</b> — Anna University, 2013</li>
        <li><b>B.E.</b> — Anna University, 2009</li>
        <li><b>Diploma</b> — Alagappa Polytechnic College, 2006</li>
        <li><b>PG Certificate, AI &amp; ML in Business Applications</b> — IIT Kanpur (AICTE QIP), 2026</li>
      </ul>
      <h3>Research areas</h3>
      <p>Thermal imaging and deep learning · Agricultural and food quality inspection · Electric vehicle batteries · Natural-fibre and hybrid composites · Machine learning for manufacturing and fault diagnosis · Edge AI</p>
      <h3>Book</h3>
      <p><a href="https://www.amazon.in/dp/B0GK9WM24C" target="_blank" rel="noopener"><i>AI-Assisted Research: From Data to Publication Without Coding</i></a> (2026) — a practical guide for PhD scholars, faculty and R&amp;D engineers.</p>
    </div>`;
  }
  function contact() {
    view.innerHTML = `<h2>Contact</h2><p class="sub">Open to research collaboration, PhD supervision enquiries and invited talks.</p>
    <div class="prose">
      <dl class="kv">
        <dt>Email (institution)</dt><dd><a href="mailto:pathmanaban.p@eec.srmrmp.edu.in">pathmanaban.p@eec.srmrmp.edu.in</a></dd>
        <dt>Email (personal)</dt><dd><a href="mailto:princepathu@gmail.com">princepathu@gmail.com</a></dd>
        <dt>Address</dt><dd>Department of Automobile Engineering, Easwari Engineering College, Ramapuram, Chennai, India</dd>
        <dt>Profiles</dt><dd>${LINKS.map(([n, u]) => `<a href="${u}" target="_blank" rel="noopener">${n}</a>`).join(" · ")}</dd>
      </dl>
      <div class="actions"><a class="btn" href="https://forms.gle/Vp5ntHLbTDSdVT9Z6" target="_blank" rel="noopener">Collaboration form</a>
      <a class="btn ghost" href="https://drive.google.com/file/d/1fmcZ-ugngfky5Ov0yNetkE716aqDCRe-/view?usp=sharing" target="_blank" rel="noopener">Download CV</a>
      <a class="btn ghost" href="https://www.youtube.com/@EECAutomobileDepartment" target="_blank" rel="noopener">Department YouTube</a></div>
    </div>`;
  }

  // ---------- item clicks, modal, routing
  function bindItems(sel, tab) {
    document.querySelectorAll(sel + " .item").forEach(b => b.onclick = () => { location.hash = `${tab}/${b.dataset.id}`; });
  }
  const modal = $("#modal");
  function openModal(html, closeTo) {
    $("#modal-body").innerHTML = html;
    modal.hidden = false; modal.dataset.back = closeTo;
    const c = $("#modal-body [data-copy]");
    if (c) c.onclick = () => { navigator.clipboard?.writeText(location.href); c.textContent = "Link copied"; };
    $("#modal-close").focus();
  }
  function closeModal() { if (!modal.hidden) { modal.hidden = true; history.replaceState(null, "", "#" + modal.dataset.back); } }
  $("#modal-close").onclick = closeModal;
  modal.onclick = e => { if (e.target === modal) closeModal(); };
  document.addEventListener("keydown", e => { if (e.key === "Escape") closeModal(); });

  let current = null;
  function route() {
    const [tab = "overview", id] = location.hash.replace(/^#/, "").split("/");
    const valid = TABS.some(t => t !== "sep" && t[0] === tab) ? tab : "overview";
    if (valid !== current) {
      destroyCharts(); af.text = ""; current = valid;
      document.querySelectorAll(".tab").forEach(t => t.setAttribute("aria-selected", t.dataset.tab === valid));
      document.querySelector(`.tab[data-tab="${valid}"]`)?.scrollIntoView({ block: "nearest", inline: "center" });
      ({ overview, publications, about, contact }[valid] || (() => activities(valid)))();
      if (!id) window.scrollTo({ top: 0 });
    }
    if (id != null && id !== "") {
      const n = +id;
      if (valid === "publications" && PUBS[n]) openModal(pubDetail(PUBS[n]), valid);
      else if (ACTS[n] && ACTS[n].category === valid) openModal(actDetail(ACTS[n]), valid);
    } else if (!modal.hidden) modal.hidden = true;
  }
  window.addEventListener("hashchange", route);
  route();
})();
