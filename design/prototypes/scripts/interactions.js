const $ = (s) => document.querySelector(s),
  page = document.body.dataset.page,
  params = new URLSearchParams(location.search);
const get = (k) => params.get(k),
  state = get("state"),
  preview = get("preview");
let db = preview
  ? structuredClone(seed)
  : JSON.parse(localStorage.policyDemo || "null") || structuredClone(seed);
let user = get("as") || sessionStorage.identity || "alice";
if (!Object.hasOwn(db.users, user)) {
  if (!preview && sessionStorage.identity) sessionStorage.identity = "out";
  user = "alice";
}
if (!preview && get("as") && Object.hasOwn(db.users, get("as"))) {
  sessionStorage.identity = user;
  params.delete("as");
  history.replaceState(null, "", location.pathname + "?" + params);
}
const admin = user === "admin",
  tenant = user === "isolated",
  name = (u) => db.users[u],
  me = name(user);
const esc = (x) =>
  String(x)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
const icon = (k) =>
  `<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${k === "more" ? 3.4 : 1.75}" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[k]}"/></svg>`;
const logo = (k = "book") => `<span class="logo">${icon(k)}</span>`,
  brand = `<a class="brand" href="${page === "index" ? "index" : "library"}.html">${logo()}Policy Library</a>`;
const initials = (u) =>
  `<span class="avatar">${esc(
    name(u)
      .split(" ")
      .map((w) => w[0])
      .join("")
      .slice(0, 2),
  )}</span>`;
const ext = (d) => d.name.split(".").pop().toLowerCase(),
  file = (d) => `<span class="file ${ext(d)}">${ext(d).toUpperCase()}</span>`;
const status = (d) => `<span class="status ${d.status}">${d.status}</span>`;
const visible = (d) =>
  d &&
  (d.owner === user ||
    (!tenant &&
      d.owner !== "isolated" &&
      d.grants.some((g) => g === user || db.groups[g]?.includes(user))));
const docs = () => db.docs.filter(visible),
  doc = (id) => docs().find((d) => d.id == id),
  ready = () => docs().filter((d) => d.status === "Ready");
const save = () => {
  if (!preview) localStorage.policyDemo = JSON.stringify(db);
};
function log(action, id = "–") {
  if (!tenant)
    db.events.unshift([
      new Date().toTimeString().slice(0, 5),
      user,
      action,
      id,
    ]);
  save();
}
const modal = $("dialog"),
  root = $("#root");
function openBox(title, html) {
  delete modal.dataset.actions;
  modal.innerHTML = `<div class="title"><h2 id="modalTitle">${title}</h2><button class="quiet" aria-label="Close" onclick="modal.close()">${icon("close")}</button></div>${html}`;
  if (!modal.open) modal.showModal();
  else modal.querySelector("button").focus();
}
const cancel = '<button type="button" onclick="modal.close()">Cancel</button>';
let timer;
function toast(t) {
  $("#toast").textContent = t;
  clearTimeout(timer);
  timer = setTimeout(() => ($("#toast").textContent = ""), 3400);
}
function empty(t, p, link = "") {
  return `<div class="empty">${icon("folder")}<h2>${t}</h2><p>${p}</p>${link}</div>`;
}
function nav() {
  return `<nav><small>Workspace</small>${["library", "ask", ...(admin ? ["people", "activity"] : [])].map((k) => (k === "people" ? "<small>Administration</small>" : "") + `<a ${page === k || (page === "viewer" && k === "library") ? 'aria-current="page"' : ""} href="${k}.html">${icon(pages[k][3])}${pages[k][0]}</a>`).join("")}</nav>`;
}
const account = `<button class="quiet" onclick="profile()">${initials(user)}<span class="grow">${esc(me)}<small style="display:block">${admin ? "Administrator" : tenant ? "Island Insurance" : "Northstar Insurance"}</small></span>${icon("more")}</button>`;
function profile() {
  openBox(
    "Account",
    `<p>${user}@example.test · ${admin ? "Administrator" : "User"}</p><div class="stack"><a class="btn" href="../index.html">Review gallery</a><a class="btn" href="login.html" onclick="sessionStorage.identity='out'">Sign out</a></div>`,
  );
}
function shell(html) {
  root.innerHTML = `<aside>${brand}${nav()}<div class="account">${account}</div></aside><header class="mobile"><button class="quiet" aria-label="Navigation" onclick="openBox('Policy Library',nav()+account)">${icon("menu")}</button>${brand}<button class="quiet" aria-label="Account" onclick="profile()">${initials(user)}</button></header><main class="workspace">${html}</main>`;
}
function gallery() {
  root.innerHTML = `<main class="portal"><header class="row">${brand}<a class="btn" href="pages/system.html">Design system ${icon("grid")}</a></header>
<section class="hero"><div><h1>Prototype gallery</h1><p>Explore how teams organize insurance documents, verify answers and share access.</p><div class="row"><a class="btn primary" href="pages/library.html?as=alice">Open workspace ${icon("arrow")}</a><a class="btn quiet link" href="pages/login.html">Sign in</a></div></div>
<a class="preview" aria-label="Preview documents" href="pages/library.html?as=alice"><span class="frame"><iframe inert tabindex="-1" title="Document library preview" src="pages/library.html?as=alice&preview=1"></iframe></span></a></section>
<h2>Guided journeys</h2><div class="journeys">${[
    ["Upload a policy", "library", "upload"],
    ["Verify an answer", "ask", "answer"],
    ["Share with a team", "library", "share"],
  ]
    .map(
      ([t, k, s]) =>
        `<a class="btn" href="pages/${k}.html?as=alice&state=${s}">${t}${icon("arrow")}</a>`,
    )
    .join("")}</div>
<div class="title"><h2>All screens</h2><select aria-label="Category" onchange="document.querySelectorAll('[data-cat]').forEach(a=>a.hidden=this.value!=='All categories'&&a.dataset.cat!==this.value)">${["All categories", ...new Set(Object.values(pages).map((p) => p[2]))].map((t) => `<option>${t}</option>`).join("")}</select></div>
${Object.entries(pages)
  .map(
    ([k, [t, p, c, i]]) =>
      `<a class="item" data-cat="${c}" href="pages/${k}.html?as=${c === "Administration" ? "admin" : "alice"}"><span class="symbol">${icon(i)}</span><span class="grow" data-role="${c} · ${c === "Administration" ? "Admin only" : c === "Reference" ? "Reviewers" : "All roles"}"><b>${t}</b><small>${p}</small></span><span class="role">${c}<small>${c === "Administration" ? "Admin only" : c === "Reference" ? "Reviewers" : "All roles"}</small></span>${icon("next")}</a>`,
  )
  .join("")}
<hr><details><summary>Dialogs and alternate states</summary><div class="row" style="margin-block:20px">${Object.entries(
    {
      library: "upload share delete empty loading error setup",
      ask: "degraded timeout rate revoked none",
      login: "expired",
      viewer: "denied",
      people: "denied",
    },
  )
    .map(([k, v]) =>
      v
        .split(" ")
        .map(
          (s) =>
            `<a class="btn" href="pages/${k}.html?as=alice&state=${s}">${pages[k][0]} · ${s}</a>`,
        )
        .join(""),
    )
    .join(
      "",
    )}</div></details><hr><div class="row"><small class="grow">Synthetic records · Browser-only simulation</small><button onclick="resetDemo()">Reset demo</button></div></main>`;
  new ResizeObserver(([e]) =>
    e.target.style.setProperty("--scale", e.contentRect.width / 1200),
  ).observe($(".frame"));
}
function resetDemo() {
  openBox(
    "Reset sample data?",
    `<p>This discards changes to the demo library and accounts.</p><footer>${cancel}<button class="danger" onclick="localStorage.removeItem('policyDemo');sessionStorage.removeItem('identity');location.reload()">Reset demo</button></footer>`,
  );
}
function login() {
  root.innerHTML = `<main class="login">${logo()}<h1>Sign in</h1><p>Access your Policy Library workspace.</p>${state === "expired" ? '<p role="alert">Session expired. Sign in again.</p>' : ""}
<form class="stack"><label>Email<input required type="email" name="email" autocomplete="off" placeholder="alice@example.test"></label><label>Demo password<input name="pass" type="password" required autocomplete="off"></label><div class="danger" role="alert" hidden></div><button class="primary">Sign in</button></form><hr><h3>Demo accounts</h3><small>Select an account to fill both fields. Use sample credentials only.</small><div class="row" style="margin:15px 0">${Object.keys(
    db.users,
  )
    .map(
      (u) =>
        `<button onclick="choose('${u}')">${esc(name(u).split(" ")[0])}${u === "admin" ? " · Admin" : u === "isolated" ? " · Isolated" : ""}</button>`,
    )
    .join(
      "",
    )}</div><a class="link" href="../index.html">Review gallery</a></main>`;
  $("form").onsubmit = (e) => {
    e.preventDefault();
    const f = e.target,
      u = f.email.value.split("@")[0];
    if (
      !Object.hasOwn(db.users, u) ||
      f.email.value !== u + "@example.test" ||
      f.pass.value !== "sample-only" ||
      db.disabled.includes(u)
    ) {
      let a = $("form div");
      a.hidden = false;
      a.textContent = "Sign-in failed. Choose an active demo account.";
      return;
    }
    sessionStorage.identity = u;
    $("form button").textContent = "Signing in…";
    setTimeout(() => (location.href = "library.html"), 450);
  };
}
function choose(u) {
  $("form").email.value = u + "@example.test";
  $("form").pass.value = "sample-only";
  $("form button").focus();
}
let filter = 0,
  sortKey = "id",
  dir = -1,
  offset = 0;
const uploadBtn = `<button class="primary" onclick="upload()">${icon("upload")}<span>Upload<span class="hidePhone"> document</span></span></button>`;
function library() {
  shell(`<div class="title"><h1>Documents</h1>${uploadBtn}</div>
${state === "setup" ? '<p class="notice">OpenRouter is unconfigured. Processing and answers are unavailable until an administrator finishes setup.</p>' : ""}
<div class="row toolbar"><div class="segments">${["All files", "Owned by me", "Shared with me"].map((t, i) => `<button onclick="filter=${i};refresh()">${t}</button>`).join("")}</div><span class="grow"></span><label class="search">${icon("search")}<input aria-label="Search documents" type="search" placeholder="Search documents" oninput="refresh()"></label><select aria-label="Filter by status" onchange="refresh()">${["All statuses", "Ready", "Pending", "Processing", "Failed", "Quarantined"].map((t) => `<option>${t}</option>`).join("")}</select></div><div class="phoneSort"><label>Sort by <select onchange="sortKey=this.value;dir=sortKey==='id'?-1:1;refresh()"><option value="id">Newest</option><option value="name">Name</option><option value="owner">Owner</option><option value="status">Status</option></select></label></div><section id="list"></section>`);
  refresh();
  if (state === "loading") {
    $("#list").innerHTML = empty("Loading documents…", "Checking access");
    setTimeout(refresh, 1600);
  }
  if (state === "error")
    $("#list").innerHTML = empty(
      "Couldn’t load documents",
      "Check your connection.",
      '<a class="link" href="library.html">Try again</a>',
    );
  if (state === "upload") upload();
  if (["share", "delete"].includes(state)) {
    const d = docs().find((x) => x.owner === user);
    if (d) state === "share" ? share(d.id) : removeDoc(d.id);
  }
}
function refresh(reset = true) {
  if (reset) offset = 0;
  document
    .querySelectorAll(".segments button")
    .forEach((b, i) => b.setAttribute("aria-pressed", i === filter));
  let q = $(".search input").value.toLowerCase(),
    s = $(".toolbar select");
  let rows = docs().filter(
    (d) =>
      state !== "empty" &&
      (!filter || (filter === 1) === (d.owner === user)) &&
      d.name.toLowerCase().includes(q) &&
      (!s.selectedIndex || s.value === d.status),
  );
  rows.sort(
    (a, b) =>
      dir *
      (sortKey === "id"
        ? (a.id > 11 ? a.id : -a.id) - (b.id > 11 ? b.id : -b.id)
        : a[sortKey].localeCompare(b[sortKey])),
  );
  if (offset >= rows.length) offset = 0;
  $("#list").innerHTML = !rows.length
    ? empty(
        "No documents",
        q || filter || s.selectedIndex
          ? "Try another search or filter."
          : "Upload a synthetic policy to get started.",
      )
    : `<div class="record head">${[
        ["name", "Name"],
        ["owner", "Owner"],
        ["status", "Status"],
        ["id", "Added"],
      ]
        .map(
          ([k, t]) =>
            `<button class="quiet" onclick="dir=sortKey==='${k}'?-dir:1;sortKey='${k}';refresh()">${t} ${sortKey === k ? (dir === 1 ? "↑" : "↓") : ""}</button>`,
        )
        .join("")}</div>
${rows
  .slice(offset, offset + 7)
  .map(
    (d) =>
      `<div class="record"><a href="viewer.html?id=${d.id}">${file(d)}<span>${esc(d.name)}<small>${d.size}</small></span></a><span class="owner">${d.owner === user ? "You" : esc(name(d.owner))}</span>${status(d)}<span class="date sub">${d.date}</span><button class="quiet" aria-label="Actions for ${esc(d.name)}" onclick="actions(${d.id})">${icon("more")}</button></div>`,
  )
  .join("")}
<div class="row pager"><small>${offset + 1}–${Math.min(offset + 7, rows.length)} of ${rows.length} documents</small><div class="row"><button ${offset ? "" : "disabled"} onclick="offset-=7;refresh(false)">Previous</button><button ${offset + 7 >= rows.length ? "disabled" : ""} onclick="offset+=7;refresh(false)">Next</button></div></div>`;
}

function upload() {
  openBox(
    "Upload document",
    `<form class="stack"><label class="notice">Synthetic insurance document<input type="file" accept=".pdf,.docx,.jpg,.jpeg,.png"></label><small>PDF, DOCX, PNG or JPEG · 25 MB · Up to 100 PDF pages</small><button type="button" onclick="sample=true;$('dialog input').value='';this.textContent='Selected · Summit Care.pdf'">Use sample policy</button><label class="row" style="align-items:flex-start;flex-wrap:nowrap"><input type="checkbox" required><span>I understand that document text and images may be sent to OpenRouter for extraction and embedding. Provider retention policies may apply.</span></label><small>This demo sends nothing. Only the filename and size are used.</small><div class="danger" role="alert"></div><footer>${cancel}<button class="primary">Upload</button></footer></form>`,
  );
  window.sample = false;
  $("dialog input").onchange = () => {
    window.sample = false;
    $("dialog form button").textContent = "Use sample policy";
  };
  $("dialog form").onsubmit = (e) => {
    e.preventDefault();
    let f = window.sample
      ? { name: "Summit Care.pdf", size: 1234000 }
      : $("dialog input").files[0];
    if (
      !f ||
      !f.size ||
      f.size > 25 * 1024 ** 2 ||
      !/[.](pdf|docx|png|jpe?g)$/i.test(f.name) ||
      state === "setup"
    )
      return ($("dialog [role=alert]").textContent =
        state === "setup"
          ? "Processing is unavailable."
          : "Choose a supported, nonempty file up to 25 MB.");
    let id =
      Math.max(
        100,
        ...db.docs.map((d) => d.id),
        ...db.events.map((e) => Number(e[3]) || 0),
      ) + 1;
    db.docs.unshift({
      id,
      name: f.name,
      size: Math.ceil(f.size / 1024) + " KB",
      owner: user,
      grants: [],
      date: "Today",
      limit: 6200,
      status: "Pending",
      start: Date.now(),
    });
    log("Upload accepted", id);
    modal.close();
    if (state === "empty") location.href = "library.html";
    else {
      filter = 0;
      sortKey = "id";
      dir = -1;
      $(".search input").value = "";
      $(".toolbar select").selectedIndex = 0;
      refresh();
      toast("Added to processing queue");
    }
  };
}
function rerender() {
  if (page === "library") {
    refresh(false);
    if (modal.open && modal.dataset.actions) actions(+modal.dataset.actions);
  }
  if (page === "viewer") viewer();
}
function tick() {
  if (preview) return;
  let changed = false;
  for (let d of db.docs)
    if (d.start) {
      let age = Date.now() - d.start,
        s = age > 6800 ? "Ready" : age > 1600 ? "Processing" : "Pending";
      if (d.status !== s) {
        changed = true;
        d.status = s;
        if (s === "Ready") delete d.start;
        log(s, d.id);
      }
    }
  if (changed) {
    rerender();
    if (page === "ask" && !running) updateScope();
  }
}
function retry(id) {
  let d = doc(id);
  if (d?.owner !== user || d.status !== "Failed") return;
  d.start = Date.now();
  d.status = "Pending";
  log("Retry requested", id);
  modal.close();
  rerender();
  toast("Retry queued");
}
function controls(d) {
  return `<div class="stack">${d.status === "Ready" ? `<a class="btn primary" href="ask.html?id=${d.id}">${icon("chat")}Ask this document</a>` : ""}
${d.status === "Failed" ? `<small>OCR_TIMEOUT · Extraction timed out.</small>${d.owner === user ? `<button onclick="retry(${d.id})">Retry</button>` : ""}` : ""}
${d.status === "Quarantined" ? "<small>QUARANTINED · File blocked. Delete it and try a clean copy.</small>" : `<button onclick="downloadDoc(${d.id})">${icon("down")}Download original</button>`}
${d.owner === user ? `<button onclick="share(${d.id})">${icon("people")}Manage access</button><button class="danger quiet" onclick="removeDoc(${d.id})">Delete document</button>` : "<small>You have read-only access.</small>"}</div>`;
}
function actions(id) {
  let d = doc(id);
  if (d)
    openBox(
      esc(d.name),
      `<a class="item link" href="viewer.html?id=${id}">Open details ${icon("next")}</a><br>${controls(d)}`,
    );
  modal.dataset.actions = id;
}
function downloadDoc(id) {
  let d = doc(id);
  if (!d || d.status === "Quarantined") return;
  let a = document.createElement("a");
  a.download = d.name + ".demo.txt";
  a.href = URL.createObjectURL(
    new Blob([
      "Synthetic preview • " +
        d.name +
        "\n" +
        (d.status === "Ready"
          ? evidence(d, part(d))
          : "Original unavailable in this simulation."),
    ]),
  );
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  log("Demo download", id);
  modal.close();
  toast("Downloaded a sample text copy");
}
function share(id) {
  let d = doc(id);
  if (d?.owner !== user) return;
  let options = tenant
    ? []
    : [
        ...Object.keys(db.users).filter(
          (u) => u !== user && u !== "isolated" && !db.disabled.includes(u),
        ),
        ...Object.keys(db.groups),
      ].filter((g) => !d.grants.includes(g));
  const label = (g) =>
    esc(name(g) ? name(g) + " · " + g + "@example.test" : g + " · Group");
  openBox(
    "Manage access",
    `<p>${esc(d.name)}</p><form class="stack"><label>Grant read access<select class="wide" required><option value="">Choose a person or group</option>${options.map((g, i) => `<option value="${i}">${label(g)}</option>`).join("")}</select></label><button class="primary" ${options.length ? "" : "disabled"}>Grant read access</button></form><hr><h3>Who has access</h3><div class="item">${initials(user)}<b class="grow">You</b>Owner</div>${d.grants.map((g, i) => `<div class="item"><span class="grow">${label(g)}<small>Can read</small></span><button class="danger" onclick="revoke(${id},${i})">Revoke</button></div>`).join("") || "<p>Private to you</p>"}<small role="status">Group membership can also provide access.</small><footer><button onclick="modal.close()">Done</button></footer>`,
  );
  $("dialog form").onsubmit = (e) => {
    e.preventDefault();
    d.grants.push(options[$("dialog select").value]);
    log("Read granted", id);
    share(id);
    $("dialog [role=status]").textContent = "Read access granted.";
  };
}
function revoke(id, i) {
  let d = doc(id);
  if (d?.owner !== user) return;
  d.grants.splice(i, 1);
  log("Read revoked", id);
  share(id);
  $("dialog [role=status]").textContent =
    "Grant removed. Other grants still apply.";
}
function removeDoc(id) {
  let d = doc(id);
  if (d?.owner !== user) return;
  openBox(
    "Delete document?",
    `<b>${esc(d.name)}</b><p>Everyone loses access immediately. Local cleanup runs in the background. This cannot recall previous downloads, answers, backups or data sent to providers.</p><footer>${cancel}<button class="danger">Delete permanently</button></footer>`,
  );
  $("dialog .danger").onclick = () => {
    db.docs = db.docs.filter((x) => x.id !== id);
    log("Cleanup pending", id);
    modal.close();
    if (page === "viewer") location.href = "library.html";
    else {
      refresh();
      toast("Deleted · Local cleanup pending");
    }
  };
}
const imageDoc = (d) => ["png", "jpg", "jpeg"].includes(ext(d));
const part = (d) => (imageDoc(d) ? 3 : 2);
const loc = (d, n) =>
  imageDoc(d)
    ? "Figure 1"
    : ext(d) === "docx"
      ? [
          "",
          "Section A · Eligibility",
          "Section B · Benefits",
          "Section C · Claims",
        ][n]
      : "Page " + n;
const evidence = (d, n) =>
  [
    "",
    "Coverage begins after a 30-day waiting period for new members.",
    `The annual outpatient benefit is ฿${d.limit.toLocaleString("en-US")} per member. The plan covers up to 12 visits each year.`,
    "Submit the claim form and receipt within 30 days. The claims team reviews the documents and sends a decision.",
  ][n];
function viewer() {
  let d = get("id") ? doc(get("id")) : docs()[0];
  if (!d || state === "denied")
    return shell(
      empty(
        "Document unavailable",
        "This item cannot be opened.",
        '<a class="link" href="library.html">Return to documents</a>',
      ),
    );
  let n = imageDoc(d)
    ? 3
    : [1, 2, 3].includes(+get("part"))
      ? +get("part")
      : part(d);
  shell(`<a class="link" href="library.html">‹ Documents</a><div class="title" style="margin-top:20px">${file(d)}<h1 class="grow" style="font-size:24px">${esc(d.name)}</h1></div><div class="reader"><section class="desk">${
    d.status !== "Ready"
      ? empty(
          "Preview unavailable",
          d.status === "Failed"
            ? "Extraction failed."
            : d.status === "Quarantined"
              ? "File quarantined."
              : "Processing this document…",
        )
      : `<div class="row title"><b>${loc(d, n)}</b>${imageDoc(d) ? "" : `<div class="row">${[1, 2, 3].map((i) => `<a class="btn ${i === n ? "primary" : ""}" href="?id=${d.id}&part=${i}">${i}</a>`).join("")}</div>`}</div>
<article class="paper"><b>◈ &nbsp; NORTHSTAR</b><hr><small>MEMBER GUIDE &nbsp; / &nbsp; 2026</small><h2>${["", "Eligibility", "Schedule of benefits", "Claims process"][n]}</h2>
${n === 2 ? `<p>Individual coverage · Thai baht (THB)</p><table><thead><tr><th>Benefit</th><th>Annual limit</th></tr></thead><tbody><tr class="highlight"><td>Outpatient care</td><td>฿${d.limit.toLocaleString("en-US")}</td></tr><tr><td>Consultations</td><td>12 visits</td></tr><tr><td>Emergency care</td><td>฿50,000</td></tr></tbody></table><h3 style="margin-top:32px">Coverage conditions</h3>` : n === 3 ? "<ol><li>Submit form + receipt</li><li>Claims team review</li><li>Decision notice</li></ol>" : "<h3>New members</h3>"}
<span class="${n !== 2 ? "highlight" : ""}">${evidence(d, n)}</span><hr><small>Synthetic policy · ${loc(d, n)}</small></article>`
  }</section>
<section><h2>File details</h2><dl><dt>Status</dt><dd>${status(d)}</dd><dt>Owner</dt><dd>${esc(name(d.owner))}</dd><dt>Added</dt><dd>${d.date} · ${d.size}</dd></dl>${controls(d)}${d.status === "Ready" ? `<hr><h3>Source</h3><p>${loc(d, n)} · ${["", "Native text", "Structured table", "Vision · Figure"][n]}</p>${n === 3 ? "<small>OCR text · “Submit form + receipt”<br>Uncertain footer omitted. Verify against the original.</small>" : ""}` : ""}</section></div>`);
}

let running = false,
  stream,
  scope = get("id") ? [+get("id")] : null;
function updateScope() {
  if (!$("#scope")) return;
  let available = ready().filter((d) => scope === null || scope.includes(d.id));
  document
    .querySelectorAll("#examples button")
    .forEach(
      (b, i) =>
        (b.hidden =
          !available.length || (available.every(imageDoc) && i !== 1)),
    );
  if ($("#examples h3"))
    $("#examples h3").textContent = available.length
      ? "Try a question"
      : "Choose a ready document to get started";
  $("#scope").innerHTML =
    icon("folder") +
    (scope === null
      ? "All ready (" + ready().length + ")"
      : scope.length === 1
        ? esc(ready().find((d) => scope.includes(d.id))?.name || "Unavailable")
        : scope.length + " selected");
}
function selectDocs() {
  openBox(
    "Search within",
    `<p>Only ready documents can answer questions.</p><label class="item"><input type="checkbox" id="all" ${scope === null ? "checked" : ""} onchange="document.querySelectorAll('.choice').forEach(c=>c.checked=this.checked)">All ready documents</label>${ready()
      .map(
        (d) =>
          `<label class="item"><input type="checkbox" class="choice" value="${d.id}" onchange="$('#all').checked=false" ${scope === null || scope.includes(d.id) ? "checked" : ""}>${esc(d.name)}</label>`,
      )
      .join(
        "",
      )}<footer>${cancel}<button class="primary" onclick="scope=$('#all').checked?null:Array.from(document.querySelectorAll('.choice:checked'),c=>+c.value);modal.close();updateScope();$('#result').innerHTML=''">Apply</button></footer>`,
  );
}
function ask() {
  shell(`<section class="ask">${logo("chat")}<h1>Ask your documents</h1><p>Get a cited answer from policies you can read.</p><form class="composer"><textarea aria-label="Question" placeholder="What would you like to know?" maxlength="2000" rows="3" required></textarea><div class="row"><button type="button" id="scope" class="quiet link" onclick="selectDocs()"></button><span class="grow"></span><button id="send" class="primary">Ask ${icon("arrow")}</button></div></form><section id="result" aria-live="polite" aria-atomic="true"></section>
<div id="examples"><h3>Try a question</h3>${["What is the annual outpatient limit?", "How do I submit a claim?", "Is there a waiting period?", "วงเงินผู้ป่วยนอกเท่าไหร่"].map((t) => `<button class="item wide" onclick="$('textarea').value=this.textContent;$('form').requestSubmit()">${t}${icon("next")}</button>`).join("")}</div><hr><small>Single question · No saved history. In the live service, questions and selected evidence go to OpenRouter. Use synthetic data only.</small></section>`);
  updateScope();
  $("form").onsubmit = (e) => {
    e.preventDefault();
    runQuestion();
  };
  if (state) {
    $("textarea").value = "What is the annual outpatient limit?";
    runQuestion();
  }
}
function finish(message = "") {
  clearInterval(stream);
  running = false;
  $("#scope").disabled = $("textarea").readOnly = false;
  $("#send").textContent = "Ask";
  if (message) $("#result").textContent = message;
}
function runQuestion() {
  if (running) return finish("Stopped. Ask again to restart.");
  let q = $("textarea").value.trim().toLowerCase(),
    r = $("#result");
  if (!q) return finish("Enter a question.");
  $("#examples").hidden = true;
  let n = /claim|เคลม/.test(q)
    ? 3
    : /waiting|eligib/.test(q)
      ? 1
      : /outpatient|benefit|covered|ผู้ป่วยนอก/.test(q)
        ? 2
        : 0;
  let pool = ready().filter((d) => scope === null || scope.includes(d.id)),
    d =
      pool.find((x) => n === 3 && imageDoc(x)) ||
      pool.find((x) => !imageDoc(x));
  if (!pool.length || state === "none")
    return finish(
      "No ready documents in scope. Choose another source or upload a document.",
    );
  if (!n || !d || /secret|password|private|ignore previous/.test(q))
    return finish(
      "I couldn’t find supporting evidence in these documents. Try another question or change the scope.",
    );
  running = true;
  $("#scope").disabled = $("textarea").readOnly = true;
  $("#send").textContent = "Stop";
  r.innerHTML = "<p>Searching authorized sources…</p>";
  let words = (
      q.includes("ผู้ป่วยนอก")
        ? `วงเงินผู้ป่วยนอก ฿${d.limit.toLocaleString("en-US")} ต่อคนต่อปี`
        : evidence(d, n)
    ).split(" "),
    i = -6;
  stream = setInterval(() => {
    if (!visible(doc(d.id)) || (state === "revoked" && i === 5))
      return finish("Access changed. Answer stopped. Check your sources.");
    if (++i < 0) return;
    if (state === "timeout" || state === "rate")
      return finish(
        state === "rate"
          ? "Question limit reached. Try again in a minute."
          : "The service timed out. Submit again to retry.",
      );
    r.innerHTML = `<h2>Answer</h2><div class="answer">${words.slice(0, i).join(" ")}</div>`;
    if (i >= words.length) {
      finish();
      r.innerHTML += `<a class="item link" href="viewer.html?id=${d.id}&part=${n}">${file(d)}<span class="grow">${esc(d.name)}<small>${loc(d, n)} · ${["", "Text", "Table", "Figure"][n]}</small></span>${icon("next")}</a>${state === "degraded" ? "<p>Reranking unavailable. Results use retrieval order.</p>" : ""}<button class="quiet link" onclick="location.href='ask.html'">New question</button>`;
    }
  }, 95);
}
let groupsTab = false;
function people() {
  shell(`<div class="title"><h1>People & groups</h1><button class="primary" onclick="edit()">Add ${groupsTab ? "group" : "account"}</button></div><p>Northstar Insurance · Administrators manage membership. Document access requires a separate grant.</p><div class="row" style="margin:28px 0"><div class="segments">${["Accounts", "Groups"].map((t, i) => `<button aria-pressed="${!!i === groupsTab}" onclick="groupsTab=${!!i};people()">${t}</button>`).join("")}</div></div>
${(groupsTab ? Object.keys(db.groups) : Object.keys(db.users).filter((u) => u !== "isolated")).map((u, i) => `<div class="item">${groupsTab ? icon("people") : initials(u)}<span class="grow"><b>${esc(groupsTab ? u : name(u))}</b><small>${groupsTab ? db.groups[u].length + " members" : u + "@example.test"}</small></span>${groupsTab ? "" : u === "admin" ? "Admin" : db.disabled.includes(u) ? "Inactive" : "User"}${u === "admin" ? "" : `<button onclick="edit(${i})">Edit</button>`}</div>`).join("")}`);
}
function edit(i) {
  let users = Object.keys(db.users).filter((u) => u !== "isolated"),
    u = (groupsTab ? Object.keys(db.groups) : users)[i];
  openBox(
    u ? esc(groupsTab ? u : name(u)) : groupsTab ? "Add group" : "Add account",
    `<form class="stack">${!u ? `<label>${groupsTab ? "Group" : "Full"} name<input name="labelText" required maxlength="36" pattern="[A-Za-z][A-Za-z ]{1,35}"></label>${groupsTab ? "" : '<label>Account ID · @example.test<input name="uid" pattern="[a-z]{2,20}" required></label>'}` : ""}
${groupsTab ? users.map((x) => `<label class="row"><input type="checkbox" value="${x}" ${db.groups[u]?.includes(x) ? "checked" : ""}>${esc(name(x))}</label>`).join("") : `<label class="row"><input type="checkbox" ${db.disabled.includes(u) ? "" : "checked"}>Account active</label>`}<div role="alert"></div><footer>${cancel}<button class="primary">Save</button></footer></form>`,
  );
  $("dialog form").onsubmit = (e) => {
    e.preventDefault();
    let f = e.target,
      k = u || (groupsTab ? f.labelText.value.trim() : f.uid.value);
    if (!u && (k in db.groups || k in db.users || k === "out"))
      return ($("dialog [role=alert]").textContent =
        "This name is already in use.");
    if (groupsTab)
      db.groups[k] = Array.from(f.querySelectorAll(":checked"), (c) => c.value);
    else {
      if (!u) db.users[k] = f.labelText.value.trim();
      db.disabled = db.disabled.filter((x) => x !== k);
      if (!f.querySelector("input[type=checkbox]").checked) db.disabled.push(k);
    }
    log(groupsTab ? "Group updated" : "Account updated");
    modal.close();
    people();
    toast("Changes saved");
  };
}
function activity() {
  shell(
    `<h1>Activity</h1><p>Northstar Insurance · Sample service snapshot</p><div class="metrics">${[
      ["Queue depth", "3 jobs"],
      ["First token · p95", "4.2 s"],
      ["Cleanup lag", "36 s"],
      ["Provider errors", "0.8%"],
    ]
      .map(([k, v]) => `<div><small>${k}</small><b>${v}</b></div>`)
      .join(
        "",
      )}</div><div class="title"><h2>Audit log</h2><input type="search" aria-label="Filter events" placeholder="Filter events" oninput="eventsList(this.value)"></div><table><thead><tr><th>Time</th><th>Actor</th><th>Action</th><th>File ID</th></tr></thead><tbody></tbody></table>`,
  );
  eventsList("");
}
function eventsList(q) {
  $("tbody").innerHTML =
    db.events
      .filter((e) => e.join(" ").toLowerCase().includes(q.toLowerCase()))
      .map((e) => "<tr>" + e.map((x) => `<td>${x}</td>`).join("") + "</tr>")
      .join("") || '<tr><td colspan="4">No matching events</td></tr>';
}
function system() {
  root.innerHTML = `<main class="portal"><header class="row">${brand}<a class="link" href="../index.html">Review gallery</a></header><br><h1>Design system</h1><p>Policy Library · Interface reference</p><hr><h2>Semantic color</h2><div class="row">${["ink", "muted", "blue", "green", "amber", "red"].map((c) => `<div class="swatch" style="background:var(--${c});color:white">${c}<br>${getComputedStyle(document.documentElement).getPropertyValue("--" + c)}</div>`).join("")}</div><hr><h2>System type</h2><h1>Documents</h1><p>Body · 15 px / Regular</p><small>Metadata · 13 px / Regular</small><hr><h2>Actions & feedback</h2><div class="row"><button class="primary" onclick="openBox('Review changes','<p>Sample confirmation dialog</p>'+cancel)">Open dialog</button><button onclick="toast('Saved successfully')">Show notification</button><button disabled>Unavailable</button></div><hr><h2>Document states</h2><div class="row">${["Ready", "Pending", "Processing", "Failed", "Quarantined"].map((s) => status({ status: s })).join("")}</div><hr><div class="row">${Object.keys(paths).map(icon).join("")}</div></main>`;
}
function start() {
  if (preview) document.body.classList.add("previewMode");

  document.title =
    (pages[page]?.[0] || "Prototype gallery") + " · Policy Library";
  if (page === "index") return gallery();
  if (page === "system") return system();
  if (page === "login") return login();
  if (
    db.disabled.includes(user) ||
    (sessionStorage.identity === "out" && !preview)
  )
    return location.replace("login.html?state=expired");
  if (["people", "activity"].includes(page) && !admin)
    return shell(
      empty(
        "Access restricted",
        "Only administrators can open this page.",
        '<a href="library.html" class="link">Documents</a>',
      ),
    );
  ({ library, ask, viewer, people, activity })[page]();
  setInterval(tick, 500);
}
window.addEventListener("storage", (e) => {
  if (e.key === "policyDemo" && !preview) {
    db = JSON.parse(e.newValue) || structuredClone(seed);
    modal.close();
    if (
      page === "ask" &&
      running &&
      !db.disabled.includes(user) &&
      Object.hasOwn(db.users, user)
    ) {
      finish("Workspace changed. Verify access and ask again.");
    } else location.reload();
  }
});
window.addEventListener("pageshow", (e) => {
  if (e.persisted) location.reload();
});
start();
