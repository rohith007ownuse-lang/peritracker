"use strict";

/* ── THEME ────────────────────────────────────────────────────────────── */
document.documentElement.style.setProperty(
  "--bg",
  getComputedStyle(document.documentElement).getPropertyValue("--bg") || "#080808"
);
document.documentElement.style.setProperty(
  "--card",
  getComputedStyle(document.documentElement).getPropertyValue("--card") || "#151515"
);
document.documentElement.style.setProperty(
  "--accent",
  getComputedStyle(document.documentElement).getPropertyValue("--accent") || "#E10613"
);
document.documentElement.style.setProperty(
  "--accent2",
  getComputedStyle(document.documentElement).getPropertyValue("--accent2") || "#FF2E3A"
);
document.documentElement.style.setProperty(
  "--ok",
  getComputedStyle(document.documentElement).getPropertyValue("--ok") || "#22C55E"
);
document.documentElement.style.setProperty(
  "--warn",
  getComputedStyle(document.documentElement).getPropertyValue("--warn") || "#F59E0B"
);
document.documentElement.style.setProperty(
  "--gold",
  getComputedStyle(document.documentElement).getPropertyValue("--gold") || "#F5B301"
);
document.documentElement.style.setProperty(
  "--radius",
  getComputedStyle(document.documentElement).getPropertyValue("--radius") || "16px"
);

const RGX = {
  HIGH: "bg-ok",
  MEDIUM: "bg-warn",
  UNCONFIRMED: "bg-bad",
};
/* ── STATE ────────────────────────────────────────────────────────────── */
function isAdmin() { return !!(state.user && (state.user.role === "super_admin" || state.user.role === "dept_admin")); }
const state = {
  token: null,
  user: null,
  // Spider Credits & Tokens
  credits: 0,
  tokens: 0,
  // Per-screen
  screen: "login", // login, splash, register, home, map, building, facultyDir, facultyProfile, report, rewards, leaderboard, profile
  reportFaculty: null,
  selectedLoc: null,
  mapFilter: "all",
  admin: false,
  showGoogle: false,
};

/* ── HELPERS ──────────────────────────────────────────────────────────── */
function el(tag, props = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "class") e.className = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "style") Object.assign(e.style, v);
    else e.setAttribute(k, v);
  }
  for (const k of kids) e.append(k);
  return e;
}
function $(id) { return document.getElementById(String(id).replace(/^#/, "")); }
function toast(msg) {
  const t = $("#toast");
  if (!t) {
    const toastUI = el("div", { id: "toast", class: "toast" }, msg);
    document.body.append(toastUI);
    setTimeout(() => toastUI.remove(), 2600);
    return;
  }
  t.textContent = msg; t.hidden = false;
  clearTimeout(toast._t);
  toast._t = setTimeout(() => (t.hidden = true), 2600);
}
function renderCredits() {
  const cb = $("#creditsBalance");
  const tb = $("#tokensBalance");
  if (cb) cb.textContent = state.credits;
  if (tb) tb.textContent = state.tokens;
}
async function loadPoints() {
  if (!state.token) return;
  try {
    const data = await api("/api/me/points");
    state.credits = data.points || 0;
    state.tokens = data.tokens != null ? data.tokens : Math.floor(state.credits / 20);
    renderCredits();
    state._pointsData = data;
  } catch (e) {
    // keep existing
  }
}

/* ── BOTTOM NAVIGATION ──────────────────────────────────────────────── */
function renderBottomNav(active) {
  const nav = $("#bottomNav");
  if (!nav) return "";
  const hide = active === "login" || active === "register" || active === "splash";
  nav.style.display = hide ? "none" : "";
  const children = Array.from(nav.children);
  children.forEach(c => c.classList.remove("active"));
  const idx = { home: 0, map: 1, report: 2, rewards: 3, profile: 4 }[active];
  if (typeof idx === "number" && children[idx]) children[idx].classList.add("active");
  return "";
}

/* ── SCREEN ROUTING ──────────────────────────────────────────────────── */
function renderScreen(screen) {
  switch (screen) {
    case "splash": showSplash(); break;
    case "login": renderLogin(); break;
    case "register": renderRegister(); break;
    case "home": renderHome(); break;
    case "map": renderMap(); break;
    case "building": renderBuilding(state.building || { name: "Building", desc: "" }); break;
    case "facultyDir": renderFacultyDir(); break;
    case "facultyProfile": renderFacultyProfile(state.faculty || {}); break;
    case "report": renderReport(); break;
    case "rewards": renderRewards(); break;
    case "leaderboard": renderLeaderboard(); break;
    case "profile": renderProfile(); break;
    case "announcements": renderAnnouncements(); break;
    case "mapEditor": renderMapEditor(); break;
    case "adminPanel": renderAdminPanel(); break;
    case "campusUpdates": renderCampusUpdates(); break;
    case "notifications": renderNotifications(); break;
    case "assistant": renderAssistant(); break;
    case "complaints": renderComplaints(); break;
    case "emergency": renderEmergency(); break;
    case "events": renderEvents(); break;
    default: renderLogin();
  }
}
function navigate(screen) {
  state.screen = screen;
  renderScreen(screen);
  renderBottomNav(screen);
}

/* ── SCREEN TEMPLATES ───────────────────────────────────────────────── */
// Screen 1: Splash
function showSplash() {
  $("app").innerHTML = `
    <div class="splash" style="display:flex;flex-direction:column;align-items:center;justify-content:center;min-height:100vh;text-align:center;padding:24px">
      <div style="margin-bottom:12px"><span style="font-size:36px">🕷️</span></div>
      <h1 style="font-family:serif;font-size:2.4rem;margin:0">SPIDER</h1>
      <h1 style="font-family:serif;font-size:2.4rem;margin:0;color:var(--accent)">TRACKER</h1>
      <p style="color:var(--muted);margin:8px 0 24px">Student-Powered Campus Navigation</p>
      <div style="width:100%;max-width:320px;height:180px;background:linear-gradient(180deg,#1a1a1a,#0b0b10);border:1px solid var(--line);border-radius:var(--radius);display:flex;align-items:flex-end;justify-content:center;padding:12px;margin-bottom:24px;position:relative;overflow:hidden">
        <div style="position:absolute;top:10px;left:10px;right:10px;height:60%;background:radial-gradient(circle at 50% 0%, rgba(225,6,19,0.25), transparent 70%)"></div>
        <div style="text-align:center;color:var(--muted);font-size:.85rem">PERI INSTITUTE OF TECHNOLOGY</div>
      </div>
      <div style="color:var(--muted);font-size:.8rem">v1.0</div>
    </div>
  `;
  renderBottomNav("splash");
  setTimeout(() => {
    if (!state.user) showLogin();
  }, 1800);
}
// Screen 2: Login
function showLogin() {
  renderScreen("login");
  renderBottomNav("login");
}
function renderLogin() {
  $("app").innerHTML = `
    <div class="top"><div class="brand"><span>🕷️ Spider Tracker</span></div></div>
    <main style="display:flex;flex-direction:column;align-items:center;padding-top:24px">
      <section class="panel" id="authPanel" style="width:100%;max-width:420px">
        <div style="text-align:center;margin-bottom:16px">
          <div style="font-size:28px;margin-bottom:6px">🕷️</div>
          <h2 style="margin:0">SPIDER TRACKER</h2>
        </div>
        <h2 style="margin:0 0 4px">Welcome Back!</h2>
        <p class="muted small" style="margin:0 0 16px">Sign in to continue</p>
        <form id="authForm">
          <div style="position:relative;margin-bottom:10px">
            <span style="position:absolute;left:12px;top:50%;transform:translateY(-50%);color:var(--muted)">👤</span>
            <input id="aEmail" placeholder="Register Number / Email" autocomplete="username" required style="padding-left:36px" />
          </div>
          <div style="position:relative;margin-bottom:10px">
            <span style="position:absolute;left:12px;top:50%;transform:translateY(-50%);color:var(--muted)">🔒</span>
            <input id="aPass" type="password" placeholder="Password" autocomplete="current-password" required style="padding-left:36px" />
            <span style="position:absolute;right:12px;top:50%;transform:translateY(-50%);color:var(--muted)">👁</span>
          </div>
          <button type="submit" class="btn" style="width:100%">Login →</button>
          <p class="muted small" style="margin:12px 0;text-align:center"><a href="#" onclick="showForgot()">Forgot Password?</a></p>
          <p class="muted small" style="margin:4px 0;text-align:center">No account? <a href="#" onclick="showRegister()">Sign up</a></p>
          <div style="display:flex;align-items:center;gap:8px;margin:8px 0"><div style="flex:1;height:1px;background:var(--line)"></div><span class="muted small">or</span><div style="flex:1;height:1px;background:var(--line)"></div></div>
          <button type="button" class="btn join" style="width:100%" onclick="signInGoogle()"><span style="margin-right:8px">G</span>Continue with Google</button>
        </form>
        <p class="muted small" style="margin-top:12px;text-align:center" id="authErr"></p>
      </section>
    </main>
    ${renderBottomNav("login")}
  `;
  document.getElementById("authForm").addEventListener("submit", handleLogin);
  $("#aEmail").focus();
}
// Screen 3: Create Account
function showRegister() {
  renderScreen("register");
  renderBottomNav("register");
}
function renderRegister() {
  $("app").innerHTML = `
    <div class="top"><div class="brand"><span>🕷️ Spider Tracker</span></div></div>
    <main style="display:flex;flex-direction:column;align-items:center;padding-top:24px">
      <section class="panel" id="authPanel" style="width:100%;max-width:420px">
        <div style="text-align:center;margin-bottom:16px">
          <div style="font-size:28px;margin-bottom:6px">🕷️</div>
          <h2 style="margin:0">SPIDER TRACKER</h2>
        </div>
        <h2 style="margin:0 0 4px">Create Account</h2>
        <p class="muted small" style="margin:0 0 16px">Join the Spider Tracker community</p>
        <form id="authForm">
          <div style="position:relative;margin-bottom:10px"><span style="position:absolute;left:12px;top:50%;transform:translateY(-50%);color:var(--muted)">👤</span><input id="aName" placeholder="Full Name" required style="padding-left:36px" /></div>
          <div style="position:relative;margin-bottom:10px"><span style="position:absolute;left:12px;top:50%;transform:translateY(-50%);color:var(--muted)">🪪</span><input id="aRegNo" placeholder="Register Number" required style="padding-left:36px" /></div>
          <div style="position:relative;margin-bottom:10px"><span style="position:absolute;left:12px;top:50%;transform:translateY(-50%);color:var(--muted)">🏢</span><select id="aDept" required style="padding-left:36px"><option value="">Select Department</option><option value="robotics-ai">Robotics and Artificial Intelligence</option><option value="cse">Computer Science and Engineering</option><option value="ece">Electronics and Communication Engineering</option><option value="eee">Electrical and Electronics Engineering</option><option value="mech">Mechanical Engineering</option><option value="civil">Civil Engineering</option><option value="other">Other</option></select></div>
          <div style="position:relative;margin-bottom:10px"><span style="position:absolute;left:12px;top:50%;transform:translateY(-50%);color:var(--muted)">📅</span><select id="aYear" required style="padding-left:36px"><option value="">Academic Year</option><option value="Year I">Year I</option><option value="Year II">Year II</option><option value="Year III">Year III</option><option value="Year IV">Year IV</option></select></div>
          <div style="position:relative;margin-bottom:10px"><span style="position:absolute;left:12px;top:50%;transform:translateY(-50%);color:var(--muted)">✉️</span><input id="aEmail" placeholder="College Email Address" required style="padding-left:36px" /></div>
          <div style="position:relative;margin-bottom:10px"><span style="position:absolute;left:12px;top:50%;transform:translateY(-50%);color:var(--muted)">🔒</span><input id="aPass" type="password" placeholder="Password" required style="padding-left:36px" /><span style="position:absolute;right:12px;top:50%;transform:translateY(-50%);color:var(--muted)">👁</span></div>
          <button type="submit" class="btn" style="width:100%">Register</button>
          <p class="muted small" style="margin-top:12px;text-align:center">Already have an account? <a href="#" onclick="showLogin()">Log in</a></p>
        </form>
        <p class="muted small" style="margin-top:8px;text-align:center" id="authErr"></p>
      </section>
    </main>
    ${renderBottomNav("register")}
  `;
  document.getElementById("authForm").addEventListener("submit", handleRegister);
}
// Screen 4: Home Dashboard
function showHome() {
  renderScreen("home");
  renderBottomNav("home");
}
function renderHome() {
  const u = state.user || {};
  const name = u.name || "Student";
  const dept = u.department || (u.department_id ? "Department " + u.department_id : "—");
  const year = u.year || "—";
  $("app").innerHTML = `
    <div class="top">
      <div style="display:flex;align-items:center;gap:10px">
        <div style="width:40px;height:40px;border-radius:50%;background:var(--card2);overflow:hidden"><img src="/static/images/default-avatar.png" style="width:100%;height:100%;object-fit:cover" alt="avatar"/></div>
        <div>
          <div style="font-weight:700">Hello, ${name}! 🔥</div>
          <div style="color:var(--muted);font-size:.85rem">${dept} • ${year}</div>
        </div>
      </div>
      <button class="btn ghost small" onclick="navigate('notifications')" style="position:relative;font-size:1.3rem">🔔</button>
    </div>
    <main>
      <div id="homeBanner"></div>
      <div style="margin-bottom:10px;display:flex;gap:6px">
        <input id="homeSearch" placeholder="Search campus (buildings, rooms, faculty, depts…)" style="flex:1;padding:8px;border-radius:8px;border:1px solid var(--line);background:var(--card2);color:var(--text)" oninput="debounceSearch()" />
      </div>
      <div id="homeSearchResults" style="margin-bottom:10px"></div>
      <section class="panel" style="background:linear-gradient(135deg,var(--card),#1a0a0e);border:1px solid var(--accent);display:flex;align-items:center;gap:12px">
        <div style="font-size:32px">🕷️</div>
        <div>
          <div style="font-weight:700">SPIDER TRACKER</div>
          <div style="color:var(--muted);font-size:.85rem">Find • Report • Locate</div>
          <div style="color:var(--accent);font-weight:700;font-size:.85rem">Earn Spider Credits</div>
        </div>
      </section>
      <div class="grid grid-3" id="featureGrid" style="gap:12px"></div>
    </main>
    ${renderBottomNav("home")}
  `;
  const grid = $("#featureGrid");
  const cards = [
    ["🗺️","Campus Map","Navigate Campus","map"],
    ["👥","Find Faculty","Locate & Contact","facultyDir"],
    ["📣","Report Location","Update Faculty Location","report"],
    ["🎁","My Rewards","Credits & Tokens","rewards"],
    ["🏆","Leaderboard","Top Contributors","leaderboard"],
    ["📢","Announcements","College Updates","home"],
  ];
  if (grid) {
    grid.innerHTML = cards.map(c => `
      <div class="card" onclick="navigate('${c[3]}')" style="cursor:pointer;padding:14px;text-align:center">
        <div style="font-size:1.8rem;margin-bottom:6px">${c[0]}</div>
        <div style="font-weight:700;font-size:.95rem">${c[1]}</div>
        <div style="color:var(--muted);font-size:.8rem">${c[2]}</div>
      </div>
    `).join("");
  }
  loadHomeData();
}
// Screen 5: Campus Map
function showMap() {
  renderScreen("map");
  renderBottomNav("map");
}
function renderMap() {
  $("app").innerHTML = `
    <div class="top">
      <div style="display:flex;align-items:center;gap:10px"><span onclick="navigate('home')" style="cursor:pointer">←</span><span style="font-weight:700">Campus Map</span></div>
      <span style="font-size:1.2rem">🔍</span>
    </div>
    <main style="padding:8px">
      <div style="display:flex;gap:8px;margin-bottom:8px;overflow-x:auto" id="mapChips">
        <div class="chip active" data-cat="all" style="background:var(--accent);color:#fff;border-color:var(--accent)" onclick="setMapFilter('all')">All</div>
        <div class="chip" data-cat="blocks" onclick="setMapFilter('blocks')">Blocks</div>
        <div class="chip" data-cat="facilities" onclick="setMapFilter('facilities')">Facilities</div>
        <div class="chip" data-cat="sports" onclick="setMapFilter('sports')">Sports</div>
      </div>
      <div class="muted small" style="margin-bottom:6px">PERI Institute of Technology campus map. Locations are editable by admins.</div>
      <div id="mapCanvas" class="mapwrap" style="position:relative;height:60vh;overflow:hidden">
        <img src="/static/campus-map.jpg" alt="Campus Map" style="width:100%;height:100%;object-fit:contain;display:block" />
        <svg id="map" style="position:absolute;inset:0;width:100%;height:100%;pointer-events:all"></svg>
        <div style="position:absolute;right:8px;top:8px;display:flex;flex-direction:column;gap:6px;z-index:5">
          <button class="btn small" onclick="zoomIn()">+</button>
          <button class="btn small" onclick="zoomOut()">−</button>
          <button class="btn small" onclick="locateMe()">◎</button>
        </div>
        <div id="mapDetail" style="display:none;position:absolute;left:8px;right:8px;bottom:8px;z-index:6;max-height:45%;overflow:auto"></div>
      </div>
    </main>
    ${renderBottomNav("map")}
  `;
  renderMapSVG();
}
async function showMapDetail(id, name) {
  const detail = $("#mapDetail");
  if (!detail) return;
  detail.style.display = "";
  detail.innerHTML = "<p class='muted'>Loading...</p>";
  let facs = [];
  try { facs = await api("/api/faculty"); } catch (e) { facs = []; }
  const here = facs.filter(f => (f.last_report || {}).location_id == id);
  const facultyHtml = here.length
    ? here.map(f => `<div style="display:flex;justify-content:space-between;padding:10px 0;border-bottom:1px solid var(--line);cursor:pointer" onclick="showFacultyProfile(${f.id})"><span>${f.name} <span style='color:var(--muted);font-size:.8rem'>${f.designation} · ${f.department}</span></span><span style="color:var(--muted)">›</span></div>`).join("")
    : "<p class='muted'>No faculty currently reported at this location.</p>";
  detail.innerHTML = `
    <div class="card" style="padding:14px">
      <div style="display:flex;align-items:center;gap:10px;margin-bottom:8px">
        <div style="width:36px;height:36px;border-radius:8px;background:var(--accent);display:flex;align-items:center;justify-content:center">🏢</div>
        <div>
          <div style="font-weight:700">${name}</div>
          <div style="color:var(--muted);font-size:.85rem">Campus location</div>
        </div>
      </div>
      <div style="display:flex;gap:8px;margin:10px 0">
        <div class="tab active" onclick="switchMapTab(this,'dept')">Departments</div>
        <div class="tab" onclick="switchMapTab(this,'fac')">Faculty</div>
        <div class="tab" onclick="switchMapTab(this,'facil')">Facilities</div>
      </div>
      <div id="mapDetailBody">
        <div id="mapTab-dept"><ul style="margin:4px 0 0;padding:0;color:var(--muted)"><li>Principal Office</li><li>Registrar Office</li><li>Academic Section</li></ul></div>
        <div id="mapTab-fac" style="display:none">${facultyHtml}</div>
        <div id="mapTab-facil" style="display:none"><p class='muted'>No facilities listed.</p></div>
      </div>
      <button class="btn" style="width:100%;margin-top:12px" onclick="navigate('map')">Navigate on Map →</button>
    </div>
  `;
}
function switchMapTab(el, tab) {
  document.querySelectorAll("#mapDetail .tab").forEach(t => t.classList.remove("active"));
  el.classList.add("active");
  ["dept","fac","facil"].forEach(t => { const e = $("#mapTab-" + t); if (e) e.style.display = (t === tab) ? "" : "none"; });
}
let _adminTab = "faculty";
async function renderAdminPanel() {
  if (!isAdmin()) { toast("Admin only"); navigate('profile'); return; }
  const app = $("#app");
  app.innerHTML = `
    <div class="top"><div class="brand"><span>🕷️ Spider Tracker</span><span class="muted small">Admin Panel</span></div></div>
    <main style="padding:12px">
      <div style="display:flex;gap:6px;margin-bottom:10px;flex-wrap:wrap">
        <button class="btn small" onclick="switchAdminTab('faculty')">Faculty</button>
        <button class="btn small" onclick="switchAdminTab('departments')">Departments</button>
        <button class="btn small" onclick="switchAdminTab('announcements')">Announcements</button>
        <button class="btn small" onclick="switchAdminTab('buildings')">Buildings</button>
        <button class="btn small" onclick="switchAdminTab('users')">Users & Roles</button>
        <button class="btn small" onclick="switchAdminTab('rewards')">Rewards</button>
        <button class="btn small" onclick="switchAdminTab('transactions')">Transactions</button>
        <button class="btn small" onclick="switchAdminTab('analytics')">Analytics</button>
        <button class="btn small" onclick="switchAdminTab('reports')">Reports</button>
        <button class="btn small" onclick="switchAdminTab('audit')">Audit Log</button>
        <button class="btn small" onclick="switchAdminTab('broadcast')">Broadcast</button>
        <button class="btn small" onclick="navigate('mapEditor')">Locations (map)</button>
      </div>
      <div id="adminBody"><p class="muted">Loading…</p></div>
    </main>
  `;
  renderBottomNav("map");
  await switchAdminTab(_adminTab);
}
async function switchAdminTab(tab) {
  _adminTab = tab;
  const body = $("#adminBody");
  if (!body) return;
  if (tab === "faculty") await renderAdminFaculty(body);
  else if (tab === "departments") await renderAdminDepartments(body);
  else if (tab === "announcements") await renderAdminAnnouncements(body);
  else if (tab === "buildings") await renderAdminBuildings(body);
  else if (tab === "users") await renderAdminUsers(body);
  else if (tab === "rewards") await renderAdminRewards(body);
  else if (tab === "transactions") await renderAdminTransactions(body);
  else if (tab === "analytics") await renderAdminAnalytics(body);
  else if (tab === "reports") await renderAdminReports(body);
  else if (tab === "audit") await renderAdminAudit(body);
  else if (tab === "broadcast") await renderAdminBroadcast(body);
}

async function renderAdminFaculty(body) {
  let facs = [], depts = [];
  try { facs = await api("/api/faculty"); } catch (e) { facs = []; }
  try { depts = await api("/api/departments"); } catch (e) { depts = []; }
  // fetch all faculty including hidden? use admin endpoint? none; use /api/faculty (visible only). For editing, ok.
  const deptOpts = depts.map(d => `<option value="${d.id}">${d.name}</option>`).join("");
  body.innerHTML = `
    <h3 style="margin:0 0 8px">Add Faculty</h3>
    <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:12px">
      <input id="afName" placeholder="Name" style="flex:1;min-width:120px;padding:6px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)" />
      <select id="afDept" style="padding:6px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)">${deptOpts}</select>
      <input id="afDesig" placeholder="Designation" style="flex:1;min-width:120px;padding:6px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)" />
      <input id="afSpec" placeholder="Specialization" style="flex:1;min-width:120px;padding:6px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)" />
      <button class="btn small" onclick="addAdminFaculty()">Add</button>
    </div>
    <h3 style="margin:0 0 8px">Faculty List</h3>
    <div id="afList"><p class="muted">Loading…</p></div>
  `;
  const list = $("#afList");
  list.innerHTML = facs.map(f => `
    <div class="card" style="padding:10px;margin-bottom:6px;display:flex;align-items:center;gap:8px;flex-wrap:wrap">
      <div style="flex:1"><b>${f.name}</b> <span class="muted small">${f.designation} · ${f.department}</span><br/><span class="muted small">${f.specialization || ''}</span></div>
      <button class="btn ghost small" onclick="editAdminFaculty(${f.id})">Edit</button>
      <button class="btn ghost small" style="color:#ef4444" onclick="deleteAdminFaculty(${f.id})">Delete</button>
    </div>
  `).join("") || "<p class='muted'>No faculty.</p>";
}
async function addAdminFaculty() {
  try {
    await api("/api/admin/faculty", { method: "POST", body: JSON.stringify({
      name: $("#afName").value.trim(),
      department_id: Number($("#afDept").value),
      designation: $("#afDesig").value.trim() || "Professor",
      specialization: $("#afSpec").value.trim() || null,
    })});
    toast("Faculty added");
    await renderAdminFaculty($("#adminBody"));
  } catch (e) { toast("Failed: " + e.message); }
}
async function editAdminFaculty(id) {
  const name = prompt("Name:"); if (name === null) return;
  const desig = prompt("Designation:"); if (desig === null) return;
  const spec = prompt("Specialization:");
  try {
    // need department_id; fetch current via /api/faculty/{id}
    const f = await api("/api/faculty/" + id);
    await api("/api/admin/faculty/" + id, { method: "PUT", body: JSON.stringify({
      name: name.trim() || f.name,
      department_id: f.department_id,
      designation: (desig.trim() || f.designation),
      specialization: spec === null ? f.specialization : (spec.trim() || null),
    })});
    toast("Updated");
    await renderAdminFaculty($("#adminBody"));
  } catch (e) { toast("Failed: " + e.message); }
}
async function deleteAdminFaculty(id) {
  if (!confirm("Delete this faculty?")) return;
  try {
    await api("/api/admin/faculty/" + id, { method: "DELETE" });
    toast("Deleted");
    await renderAdminFaculty($("#adminBody"));
  } catch (e) { toast("Failed: " + e.message); }
}

async function renderAdminDepartments(body) {
  let depts = [];
  try { depts = await api("/api/departments"); } catch (e) { depts = []; }
  body.innerHTML = `
    <h3 style="margin:0 0 8px">Add Department</h3>
    <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:12px">
      <input id="adName" placeholder="Name" style="flex:1;min-width:160px;padding:6px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)" />
      <input id="adShort" placeholder="Short (e.g. CSE)" style="width:120px;padding:6px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)" />
      <button class="btn small" onclick="addAdminDept()">Add</button>
    </div>
    <h3 style="margin:0 0 8px">Departments</h3>
    <div id="adList"><p class="muted">Loading…</p></div>
  `;
  const list = $("#adList");
  list.innerHTML = depts.map(d => `
    <div class="card" style="padding:10px;margin-bottom:6px;display:flex;align-items:center;gap:8px">
      <div style="flex:1"><b>${d.name}</b> <span class="muted small">(${d.short})</span></div>
      <button class="btn ghost small" onclick="editAdminDept(${d.id},'${d.name.replace(/'/g,"\\'")}','${d.short}')">Edit</button>
      <button class="btn ghost small" style="color:#ef4444" onclick="deleteAdminDept(${d.id})">Delete</button>
    </div>
  `).join("") || "<p class='muted'>No departments.</p>";
}
async function addAdminDept() {
  try {
    await api("/api/admin/departments", { method: "POST", body: JSON.stringify({ name: $("#adName").value.trim(), short: $("#adShort").value.trim() }) });
    toast("Department added");
    await renderAdminDepartments($("#adminBody"));
  } catch (e) { toast("Failed: " + e.message); }
}
async function editAdminDept(id, name, short) {
  const n = prompt("Name:", name); if (n === null) return;
  const s = prompt("Short:", short); if (s === null) return;
  try {
    await api("/api/admin/departments/" + id, { method: "PUT", body: JSON.stringify({ name: n.trim() || name, short: s.trim() || short }) });
    toast("Updated");
    await renderAdminDepartments($("#adminBody"));
  } catch (e) { toast("Failed: " + e.message); }
}
async function deleteAdminDept(id) {
  if (!confirm("Delete this department?")) return;
  try {
    await api("/api/admin/departments/" + id, { method: "DELETE" });
    toast("Deleted");
    await renderAdminDepartments($("#adminBody"));
  } catch (e) { toast("Failed: " + e.message); }
}

async function renderAdminAnnouncements(body) {
  let anns = [], depts = [];
  try { anns = await api("/api/announcements"); } catch (e) { anns = []; }
  try { depts = await api("/api/departments"); } catch (e) { depts = []; }
  const deptOpts = `<option value="">All campus</option>` + depts.map(d => `<option value="${d.id}">${d.name}</option>`).join("");
  body.innerHTML = `
    <h3 style="margin:0 0 8px">Post Announcement</h3>
    <div style="display:flex;flex-direction:column;gap:6px;margin-bottom:12px">
      <input id="anTitle" placeholder="Title" style="padding:6px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)" />
      <textarea id="anBody" placeholder="Message" rows="3" style="padding:6px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)"></textarea>
      <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
        <select id="anDept" style="padding:6px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)">${deptOpts}</select>
        <input id="anImage" placeholder="Image URL (optional)" style="flex:1;min-width:160px;padding:6px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)" />
        <button class="btn ghost small" onclick="uploadAnnImage()">Upload Image</button>
        <label style="display:flex;align-items:center;gap:4px;color:var(--muted);font-size:.85rem"><input type="checkbox" id="anPinned" /> Pin to top</label>
        <button class="btn small" onclick="postAdminAnnouncement()">Post</button>
      </div>
    </div>
    <h3 style="margin:0 0 8px">Announcements</h3>
    <div id="anList"><p class="muted">Loading…</p></div>
  `;
  const list = $("#anList");
  list.innerHTML = anns.map(a => `
    <div class="card" style="padding:10px;margin-bottom:6px">
      <div style="display:flex;align-items:center;gap:8px">
        <b>${a.title}</b>${a.pinned ? ' <span style="color:var(--gold);font-size:.75rem">📌 pinned</span>' : ''}
        <span style="flex:1"></span>
        <button class="btn ghost small" onclick="deleteAdminAnnouncement(${a.id})">Delete</button>
      </div>
      ${a.image_url ? `<img src="${a.image_url}" style="max-width:100%;border-radius:6px;margin-top:6px" />` : ''}
      <p class="muted small" style="margin:4px 0 0">${a.body || ''}</p>
    </div>
  `).join("") || "<p class='muted'>No announcements.</p>";
}
async function uploadAnnImage() {
  const inp = document.createElement("input");
  inp.type = "file"; inp.accept = "image/*";
  inp.onchange = async () => {
    const f = inp.files[0]; if (!f) return;
    const reader = new FileReader();
    reader.onload = async () => {
      const b64 = String(reader.result).split(",")[1];
      try {
        const d = await api("/api/admin/upload", { method: "POST", body: JSON.stringify({ filename: f.name, data: b64 }) });
        if (d.url) { $("#anImage").value = d.url; toast("Image uploaded"); }
        else toast("Upload failed");
      } catch (e) { toast("Upload failed: " + e.message); }
    };
    reader.readAsDataURL(f);
  };
  inp.click();
}
async function postAdminAnnouncement() {
  try {
    await api("/api/admin/announcements", { method: "POST", body: JSON.stringify({
      title: $("#anTitle").value.trim(),
      body: $("#anBody").value.trim() || null,
      image_url: $("#anImage").value.trim() || null,
      pinned: $("#anPinned").checked,
      department_id: $("#anDept").value ? Number($("#anDept").value) : null,
    })});
    toast("Posted");
    await renderAdminAnnouncements($("#adminBody"));
  } catch (e) { toast("Failed: " + e.message); }
}
async function deleteAdminAnnouncement(id) {
  if (!confirm("Delete this announcement?")) return;
  try {
    await api("/api/admin/announcements/" + id, { method: "DELETE" });
    toast("Deleted");
    await renderAdminAnnouncements($("#adminBody"));
  } catch (e) { toast("Failed: " + e.message); }
}

async function renderAdminUsers(body) {
  let users = [];
  try { users = await api("/api/admin/users"); } catch (e) { users = []; }
  body.innerHTML = `
    <h3 style="margin:0 0 8px">Users & Roles</h3>
    <div id="auList"><p class="muted">Loading…</p></div>
  `;
  const list = $("#auList");
  list.innerHTML = users.map(u => `
    <div class="card" style="padding:10px;margin-bottom:6px;display:flex;align-items:center;gap:8px;flex-wrap:wrap">
      <div style="flex:1"><b>${u.name}</b> <span class="muted small">${u.email}</span><br/><span class="muted small">role: ${u.role} · status: ${u.status || 'active'}</span></div>
      <button class="btn ghost small" onclick="toggleUserStatus(${u.id}, '${u.status || 'active'}')">${(u.status||'active')==='active'?'Suspend':'Activate'}</button>
      <select onchange="setUserRole(${u.id}, this.value)" style="padding:6px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)">
        ${["student","campus_editor","faculty","dept_admin","super_admin"].map(r => `<option value="${r}" ${r===u.role?'selected':''}>${r}</option>`).join("")}
      </select>
    </div>
  `).join("") || "<p class='muted'>No users.</p>";
}
async function setUserRole(id, role) {
  try { await api("/api/admin/users/" + id + "/role?role=" + encodeURIComponent(role), { method: "PUT" }); toast("Role updated"); }
  catch (e) { toast("Failed: " + e.message); }
}
async function toggleUserStatus(id, current) {
  const next = current === 'active' ? 'suspended' : 'active';
  try { await api("/api/admin/users/" + id + "/status?status=" + next, { method: "PUT" }); toast("Status: " + next); await renderAdminUsers($("#adminBody")); }
  catch (e) { toast("Failed: " + e.message); }
}

async function renderAdminRewards(body) {
  let rules = [];
  try { rules = await api("/api/admin/reward-rules"); } catch (e) { rules = []; }
  body.innerHTML = `
    <h3>Reward Rules</h3>
    <div id="rrList">${rules.map(r => `
      <div class="card" style="padding:10px;margin-bottom:6px;display:flex;align-items:center;gap:8px;flex-wrap:wrap">
        <div style="flex:1"><b>${r.activity_code}</b> — ${r.name}<br/><span class="muted small">credits: ${r.credits} · tokens: ${r.tokens} · daily_limit: ${r.daily_limit ?? '∞'} · cooldown: ${r.cooldown_minutes ?? '∞'} min</span></div>
        <button class="btn ghost small" onclick="toggleRewardRule('${r.activity_code}', ${!r.enabled})">${r.enabled ? 'Disable' : 'Enable'}</button>
      </div>
    `).join("") || "<p class='muted'>No rules.</p>"}
    <h3 style="margin-top:14px">Manual Credit Award</h3>
    <form onsubmit="doManualAward(event)" style="display:flex;flex-direction:column;gap:6px;max-width:420px">
      <select id="maUser" style="padding:8px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)"><option value="">Select user</option></select>
      <input id="maAmount" type="number" min="1" placeholder="Amount" style="padding:8px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)"/>
      <input id="maActivity" type="text" placeholder="Activity (e.g. MANUAL_ADJUSTMENT)" style="padding:8px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)"/>
      <input id="maDesc" type="text" placeholder="Reason" style="padding:8px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)"/>
      <button class="btn" type="submit">Award Credits</button>
    </form>
  `;
  loadAdminUsersForSelect($("#maUser"));
}
async function loadAdminUsersForSelect(sel) {
  if (!sel) return;
  let users = [];
  try { users = await api("/api/admin/users"); } catch (e) { users = []; }
  sel.innerHTML = '<option value="">Select user</option>' + users.map(u => `<option value="${u.id}">${u.name} (${u.email})</option>`).join("");
}
async function toggleRewardRule(code, enable) {
  try {
    await api("/api/admin/reward-rules/" + code, { method: "PUT", body: JSON.stringify({ enabled: enable }) });
    toast("Rule updated");
    await renderAdminRewards($("#adminBody"));
  } catch (e) { toast("Failed: " + e.message); }
}
async function doManualAward(event) {
  event.preventDefault();
  try {
    const fd = new FormData(event.target);
    const body = { user_id: parseInt(fd.get("maUser")), amount: parseInt(fd.get("maAmount")), activity: fd.get("maActivity") || "MANUAL_ADJUSTMENT", description: fd.get("maDesc") || "Manual admin adjustment" };
    await api("/api/admin/credits/award", { method: "POST", body: JSON.stringify(body) });
    toast("Awarded");
    await renderAdminRewards($("#adminBody"));
  } catch (e) { toast("Failed: " + e.message); }
}
async function renderAdminTransactions(body) {
  let rows = [];
  try { rows = await api("/api/admin/credit-transactions?limit=200"); } catch (e) { rows = []; }
  body.innerHTML = `
    <h3>Credit Transactions</h3>
    <div id="atList">${rows.map(r => `
      <div class="card" style="padding:10px;margin-bottom:6px">
        <div><b>${r.user_id}</b> · <b>${r.activity}</b> · ${r.transaction_type} · <b>${r.amount > 0 ? "+" : ""}${r.amount}</b> <span style="color:var(--muted)">· ${r.status}</span></div>
        <div class="muted small">${r.description || ""} — ${r.created_at}</div>
        ${r.status === "APPROVED" ? `<button class="btn ghost small" style="margin-top:6px" onclick="reverseTx(${r.id})">Reverse</button>` : ""}
      </div>
    `).join("") || "<p class='muted'>No transactions.</p>"}
  `;
}
async function reverseTx(id) {
  if (!confirm("Reverse this transaction?")) return;
  try {
    await api("/api/admin/credits/reverse/" + id + "?reason=admin+reversal", { method: "POST" });
    toast("Reversed");
    await renderAdminTransactions($("#adminBody"));
  } catch (e) { toast("Failed: " + e.message); }
}
async function renderAdminAnalytics(body) {
  let data = {};
  try { data = await api("/api/admin/analytics"); } catch (e) { data = {}; }
  body.innerHTML = `
    <h3>Analytics</h3>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:12px">
      <div class="card" style="padding:12px;text-align:center"><div style="font-size:1.6rem;color:var(--gold)">${data.total_credits || 0}</div><div class="muted small">Total Credits</div></div>
      <div class="card" style="padding:12px;text-align:center"><div style="font-size:1.6rem;color:var(--gold)">${data.total_tokens || 0}</div><div class="muted small">Total Tokens</div></div>
      <div class="card" style="padding:12px;text-align:center"><div style="font-size:1.6rem">${data.users || 0}</div><div class="muted small">Students</div></div>
      <div class="card" style="padding:12px;text-align:center"><div style="font-size:1.6rem">${data.reports || 0}</div><div class="muted small">Reports</div></div>
      <div class="card" style="padding:12px;text-align:center"><div style="font-size:1.6rem;color:var(--ok)">${data.accepted_reports || 0}</div><div class="muted small">Accepted</div></div>
      <div class="card" style="padding:12px;text-align:center"><div style="font-size:1.6rem">${data.confirmations || 0}</div><div class="muted small">Confirmations</div></div>
      <div class="card" style="padding:12px;text-align:center"><div style="font-size:1.6rem;color:#ff2e3a">${data.open_suspicious || 0}</div><div class="muted small">Open Suspicious</div></div>
    </div>
    <h4>Top Contributors</h4>
    <div>${(data.top_users || []).map(u => `<div class="card" style="padding:8px;margin-bottom:4px;display:flex;justify-content:space-between"><span>${u.name}</span><span style="color:var(--gold)">${u.credits} SP</span></div>`).join("") || "<p class='muted'>No data.</p>"}</div>
  `;
}
async function renderAdminReports(body) {
  let reports = [];
  try { reports = await api("/api/admin/reports"); } catch (e) { reports = []; }
  body.innerHTML = `
    <h3 style="margin:0 0 8px">Reports (faculty sightings)</h3>
    <div id="arList"><p class="muted">Loading…</p></div>
  `;
  const list = $("#arList");
  list.innerHTML = reports.map(r => `
    <div class="card" style="padding:10px;margin-bottom:6px">
      <div><b>${r.faculty}</b> → ${r.location} ${r.flagged ? '<span style="color:#ff2e3a">(flagged)</span>' : ''}</div>
      <div class="muted small">reporter: ${r.reporter_name || r.reporter} (${r.reporter}) · observed ${r.observed_at} · submitted ${r.submitted_at}</div>
      ${r.note ? '<div class="muted small">note: ' + r.note + '</div>' : ''}
      <div style="display:flex;gap:6px;margin-top:6px;flex-wrap:wrap">
        <button class="btn ghost small" onclick="flagReport(${r.id}, ${!r.flagged})">${r.flagged ? 'Unflag' : 'Flag'}</button>
        <button class="btn ghost small" onclick="banReporter(${r.user_id})">Ban reporter</button>
      </div>
    </div>
  `).join("") || "<p class='muted'>No reports.</p>";
}
async function flagReport(id, flagged) {
  try { await api("/api/admin/reports/" + id + "/flag?flagged=" + flagged, { method: "POST" }); toast("Updated"); await renderAdminReports($("#adminBody")); }
  catch (e) { toast("Failed: " + e.message); }
}
async function banReporter(uid) {
  if (!confirm("Suspend this reporter?")) return;
  try { await api("/api/admin/users/" + uid + "/status?status=suspended", { method: "PUT" }); toast("Reporter suspended"); await renderAdminReports($("#adminBody")); }
  catch (e) { toast("Failed: " + e.message); }
}

async function renderAdminAudit(body) {
  let logs = [];
  try { logs = await api("/api/admin/audit"); } catch (e) { logs = []; }
  body.innerHTML = `
    <h3 style="margin:0 0 8px">Audit Log</h3>
    <div id="alList"><p class="muted">Loading…</p></div>
  `;
  const list = $("#alList");
  list.innerHTML = logs.map(l => `
    <div class="card" style="padding:8px;margin-bottom:4px;font-size:.85rem">
      <b>${l.action}</b> ${l.entity}${l.entity_id ? ' #' + l.entity_id : ''} — <span class="muted">${l.user_email || 'system'}</span>
      <div class="muted small">${l.created_at}${l.details ? ' · ' + l.details : ''}</div>
    </div>
  `).join("") || "<p class='muted'>No audit entries.</p>";
}

async function renderCampusUpdates() {
  const app = $("#app");
  const isEditor = isAdmin() || (state.user && state.user.role === "campus_editor");
  app.innerHTML = `
    <div class="top"><div class="brand"><span>🕷️ Spider Tracker</span><span class="muted small">Campus Updates</span></div></div>
    <main style="padding:12px">
      <section class="panel" style="margin-bottom:12px">
        <h3 style="margin:0 0 8px">Submit an Update</h3>
        <div style="display:flex;flex-direction:column;gap:6px">
          <input id="cuTitle" placeholder="Title" style="padding:6px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)" />
          <textarea id="cuBody" placeholder="Details" rows="3" style="padding:6px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)"></textarea>
          <button class="btn small" onclick="submitCampusUpdate()">Submit for Review</button>
        </div>
      </section>
      <section class="panel">
        <h3 style="margin:0 0 8px">${isEditor ? 'All Updates (review)' : 'My Updates'}</h3>
        <div id="cuFilter" style="margin-bottom:8px">${isEditor ? `
          <button class="btn ghost small" onclick="loadCampusUpdates('pending')">Pending</button>
          <button class="btn ghost small" onclick="loadCampusUpdates('approved')">Approved</button>
          <button class="btn ghost small" onclick="loadCampusUpdates('rejected')">Rejected</button>
          <button class="btn ghost small" onclick="loadCampusUpdates()">All</button>` : ''}</div>
        <div id="cuList"><p class="muted">Loading…</p></div>
      </section>
    </main>
  `;
  renderBottomNav("home");
  await loadCampusUpdates(isEditor ? 'pending' : null);
}
async function loadCampusUpdates(status) {
  try {
    const url = status ? "/api/campus-updates?status=" + status : "/api/campus-updates";
    const data = await api(url);
    const isEditor = isAdmin() || (state.user && state.user.role === "campus_editor");
    const list = $("#cuList");
    list.innerHTML = (data || []).map(u => `
      <div class="card" style="padding:10px;margin-bottom:6px">
        <div style="display:flex;align-items:center;gap:8px">
          <b>${u.title}</b>
          <span style="margin-left:auto;font-size:.75rem;padding:2px 6px;border-radius:4px;background:${u.status==='approved'?'var(--ok)':u.status==='rejected'?'#ef4444':'var(--gold)'};color:#000">${u.status}</span>
        </div>
        <p class="muted small" style="margin:4px 0">${u.body || ''}</p>
        <div class="muted small">by ${u.author} · ${u.created_at}</div>
        ${isEditor && u.status === 'pending' ? `
          <div style="display:flex;gap:6px;margin-top:6px">
            <button class="btn small" onclick="reviewCampusUpdate(${u.id},'approved')">Approve</button>
            <button class="btn ghost small" onclick="reviewCampusUpdate(${u.id},'rejected')">Reject</button>
          </div>` : ''}
        ${u.review_note ? `<div class="muted small" style="margin-top:4px">Note: ${u.review_note}</div>` : ''}
      </div>
    `).join("") || "<p class='muted'>No updates.</p>";
  } catch (e) { toast("Failed: " + e.message); }
}
async function submitCampusUpdate() {
  try {
    await api("/api/campus-updates", { method: "POST", body: JSON.stringify({
      title: $("#cuTitle").value.trim(),
      body: $("#cuBody").value.trim() || null,
    })});
    toast("Submitted for review");
    $("#cuTitle").value = ""; $("#cuBody").value = "";
    await loadCampusUpdates();
  } catch (e) { toast("Failed: " + e.message); }
}
async function reviewCampusUpdate(id, status) {
  try {
    await api("/api/campus-updates/" + id + "/review?status=" + status, { method: "POST" });
    toast(status);
    await loadCampusUpdates('pending');
  } catch (e) { toast("Failed: " + e.message); }
}

async function renderAdminBuildings(body) {
  let buildings = [], locs = [];
  try { buildings = await api("/api/buildings"); } catch (e) { buildings = []; }
  try { locs = await api("/api/locations"); } catch (e) { locs = []; }
  const locOpts = `<option value="">— none —</option>` + locs.map(l => `<option value="${l.id}">${l.name}</option>`).join("");
  body.innerHTML = `
    <h3 style="margin:0 0 8px">Add Building</h3>
    <div style="display:flex;flex-direction:column;gap:6px;margin-bottom:12px">
      <input id="abName" placeholder="Name" style="padding:6px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)" />
      <input id="abShort" placeholder="Short code" style="padding:6px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)" />
      <textarea id="abDesc" placeholder="Description" rows="2" style="padding:6px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)"></textarea>
      <input id="abFloors" placeholder="Floors (e.g. Ground,1,2,3)" style="padding:6px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)" />
      <input id="abDepts" placeholder="Departments" style="padding:6px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)" />
      <input id="abLabs" placeholder="Labs" style="padding:6px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)" />
      <input id="abRooms" placeholder="Classrooms" style="padding:6px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)" />
      <input id="abFac" placeholder="Facilities" style="padding:6px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)" />
      <input id="abImg" placeholder="Image URL" style="padding:6px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)" />
      <select id="abLoc" style="padding:6px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)">${locOpts}</select>
      <button class="btn small" onclick="addAdminBuilding()">Add</button>
    </div>
    <h3 style="margin:0 0 8px">Buildings</h3>
    <div id="abList"><p class="muted">Loading…</p></div>
  `;
  const list = $("#abList");
  list.innerHTML = buildings.map(b => `
    <div class="card" style="padding:10px;margin-bottom:6px">
      <div style="display:flex;align-items:center;gap:8px">
        <b>${b.name}</b> <span class="muted small">${b.short || ''}</span>
        <span style="flex:1"></span>
        <button class="btn ghost small" style="color:#ef4444" onclick="deleteAdminBuilding(${b.id})">Delete</button>
      </div>
      ${b.description ? `<p class="muted small" style="margin:4px 0">${b.description}</p>` : ''}
    </div>
  `).join("") || "<p class='muted'>No buildings.</p>";
}
async function addAdminBuilding() {
  try {
    await api("/api/admin/buildings", { method: "POST", body: JSON.stringify({
      name: $("#abName").value.trim(),
      short: $("#abShort").value.trim() || null,
      description: $("#abDesc").value.trim() || null,
      floors: $("#abFloors").value.trim() || null,
      departments: $("#abDepts").value.trim() || null,
      labs: $("#abLabs").value.trim() || null,
      classrooms: $("#abRooms").value.trim() || null,
      facilities: $("#abFac").value.trim() || null,
      image_url: $("#abImg").value.trim() || null,
      location_id: $("#abLoc").value ? Number($("#abLoc").value) : null,
    })});
    toast("Building added");
    await renderAdminBuildings($("#adminBody"));
  } catch (e) { toast("Failed: " + e.message); }
}
async function deleteAdminBuilding(id) {
  if (!confirm("Delete this building?")) return;
  try {
    await api("/api/admin/buildings/" + id, { method: "DELETE" });
    toast("Deleted");
    await renderAdminBuildings($("#adminBody"));
  } catch (e) { toast("Failed: " + e.message); }
}

async function renderNotifications() {
  const app = $("#app");
  app.innerHTML = `
    <div class="top"><div class="brand"><span>🕷️ Spider Tracker</span><span class="muted small">Notifications</span></div>
      <button class="btn ghost small" onclick="markAllNotifsRead()">Mark all read</button>
    </div>
    <main style="padding:12px"><div id="notifList"><p class="muted">Loading…</p></div></main>
  `;
  renderBottomNav("home");
  await loadNotifications();
}
async function loadNotifications() {
  try {
    const data = await api("/api/me/notifications");
    const list = $("#notifList");
    list.innerHTML = (data || []).map(n => `
      <div class="card" style="padding:10px;margin-bottom:6px;${n.read ? 'opacity:.6' : ''}">
        <div style="display:flex;align-items:center;gap:8px">
          <b>${n.title}</b>
          ${!n.read ? '<span style="background:var(--accent);color:#fff;font-size:.65rem;padding:1px 6px;border-radius:4px">new</span>' : ''}
        </div>
        <p class="muted small" style="margin:4px 0">${n.body || ''}</p>
        <div class="muted small">${n.kind} · ${n.created_at}</div>
        ${!n.read ? `<button class="btn ghost small" style="margin-top:4px" onclick="markNotifRead(${n.id})">Mark read</button>` : ''}
      </div>
    `).join("") || "<p class='muted'>No notifications.</p>";
  } catch (e) { toast("Failed: " + e.message); }
}
async function markNotifRead(id) {
  try { await api("/api/me/notifications/" + id + "/read", { method: "POST" }); await loadNotifications(); }
  catch (e) { toast("Failed: " + e.message); }
}
async function markAllNotifsRead() {
  try { await api("/api/me/notifications/read-all", { method: "POST" }); await loadNotifications(); toast("All marked read"); }
  catch (e) { toast("Failed: " + e.message); }
}

async function renderAdminBroadcast(body) {
  body.innerHTML = `
    <h3 style="margin:0 0 8px">Broadcast Notification</h3>
    <div style="display:flex;flex-direction:column;gap:6px">
      <input id="bcTitle" placeholder="Title" style="padding:6px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)" />
      <textarea id="bcBody" placeholder="Message" rows="3" style="padding:6px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)"></textarea>
      <select id="bcKind" style="padding:6px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)">
        <option value="info">Info</option><option value="alert">Alert</option><option value="emergency">Emergency</option>
      </select>
      <button class="btn small" onclick="sendBroadcast()">Send to All Users</button>
    </div>
  `;
}
async function sendBroadcast() {
  try {
    const t = $("#bcTitle").value.trim();
    const b = $("#bcBody").value.trim();
    const k = $("#bcKind").value;
    await api("/api/admin/notifications/broadcast?title=" + encodeURIComponent(t) + "&body=" + encodeURIComponent(b) + "&kind=" + k, { method: "POST" });
    toast("Broadcast sent");
  } catch (e) { toast("Failed: " + e.message); }
}

async function renderAssistant() {
  const app = $("#app");
  app.innerHTML = `
    <div class="top"><div class="brand"><span>🕷️ Spider Tracker</span><span class="muted small">Spider Assist</span></div></div>
    <main style="padding:12px">
      <div style="display:flex;gap:6px;margin-bottom:10px">
        <input id="asQ" placeholder="Ask about campus…" style="flex:1;padding:8px;border-radius:8px;border:1px solid var(--line);background:var(--card2);color:var(--text)" />
        <button class="btn small" onclick="askAssistant()">Ask</button>
      </div>
      <div id="asAns" class="card" style="padding:12px;min-height:60px"><p class="muted">Answers come from approved campus data.</p></div>
    </main>
  `;
  renderBottomNav("home");
  $("#asQ").addEventListener("keydown", e => { if (e.key === "Enter") askAssistant(); });
}
async function askAssistant() {
  const q = $("#asQ").value.trim();
  if (!q) return;
  const box = $("#asAns");
  box.innerHTML = "<p class='muted'>Thinking…</p>";
  try {
    const d = await api("/api/assistant/ask", { method: "POST", body: JSON.stringify({ question: q }) });
    box.innerHTML = `<pre style="white-space:pre-wrap;margin:0;font-family:inherit">${d.answer}</pre>`;
  } catch (e) { box.innerHTML = "<p class='muted'>Failed: " + e.message + "</p>"; }
}

async function renderComplaints() {
  const app = $("#app");
  const isAdm = isAdmin();
  let locs = [];
  try { locs = await api("/api/locations"); } catch (e) { locs = []; }
  const locOpts = `<option value="">— none —</option>` + locs.map(l => `<option value="${l.id}">${l.name}</option>`).join("");
  app.innerHTML = `
    <div class="top"><div class="brand"><span>🕷️ Spider Tracker</span><span class="muted small">Complaints</span></div></div>
    <main style="padding:12px">
      <section class="panel" style="margin-bottom:12px">
        <h3 style="margin:0 0 8px">Submit a Complaint</h3>
        <div style="display:flex;flex-direction:column;gap:6px">
          <input id="cpTitle" placeholder="Title" style="padding:6px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)" />
          <textarea id="cpDesc" placeholder="Description" rows="3" style="padding:6px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)"></textarea>
          <select id="cpCat" style="padding:6px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)">
            <option value="facility">Facility</option><option value="electrical">Electrical</option><option value="water">Water</option><option value="furniture">Furniture</option><option value="other">Other</option>
          </select>
          <select id="cpLoc" style="padding:6px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)">${locOpts}</select>
          <button class="btn small" onclick="submitComplaint()">Submit</button>
        </div>
      </section>
      <section class="panel">
        <h3 style="margin:0 0 8px">${isAdm ? 'All Complaints' : 'My Complaints'}</h3>
        <div id="cpList"><p class="muted">Loading…</p></div>
      </section>
    </main>
  `;
  renderBottomNav("home");
  await loadComplaints();
}
async function loadComplaints() {
  try {
    const data = await api("/api/complaints");
    const isAdm = isAdmin();
    const list = $("#cpList");
    list.innerHTML = (data || []).map(c => `
      <div class="card" style="padding:10px;margin-bottom:6px">
        <div style="display:flex;align-items:center;gap:8px">
          <b>${c.title}</b>
          <span style="margin-left:auto;font-size:.75rem;padding:2px 6px;border-radius:4px;background:var(--gold);color:#000">${c.status}</span>
        </div>
        <p class="muted small" style="margin:4px 0">${c.description || ''}</p>
        <div class="muted small">${c.category} · ${c.location_name || '—'} · by ${c.author} · ${c.created_at}</div>
        ${isAdm ? `
          <div style="display:flex;gap:6px;margin-top:6px;flex-wrap:wrap">
            ${["Under Review","Assigned","In Progress","Resolved"].map(s => `<button class="btn ghost small" onclick="updateComplaintStatus(${c.id},'${s}')">${s}</button>`).join("")}
          </div>` : ''}
      </div>
    `).join("") || "<p class='muted'>No complaints.</p>";
  } catch (e) { toast("Failed: " + e.message); }
}
async function submitComplaint() {
  try {
    await api("/api/complaints", { method: "POST", body: JSON.stringify({
      title: $("#cpTitle").value.trim(),
      description: $("#cpDesc").value.trim() || null,
      category: $("#cpCat").value,
      location_id: $("#cpLoc").value ? Number($("#cpLoc").value) : null,
    })});
    toast("Submitted");
    $("#cpTitle").value = ""; $("#cpDesc").value = "";
    await loadComplaints();
  } catch (e) { toast("Failed: " + e.message); }
}
async function updateComplaintStatus(id, status) {
  try {
    await api("/api/admin/complaints/" + id + "/status?status=" + encodeURIComponent(status), { method: "PUT" });
    toast("Updated");
    await loadComplaints();
  } catch (e) { toast("Failed: " + e.message); }
}

async function renderEvents() {
  const app = $("#app");
  app.innerHTML = `
    <div class="top"><div class="brand"><span>🕷️ Spider Tracker</span><span class="muted small">Events</span></div>
      ${isAdmin() ? '<button class="btn small" onclick="showCreateEvent()">+ Event</button>' : ''}
    </div>
    <main style="padding:12px"><div id="evList"><p class="muted">Loading…</p></div></main>
  `;
  renderBottomNav("home");
  await loadEvents();
}
async function loadEvents() {
  try {
    const data = await api("/api/events");
    const list = $("#evList");
    list.innerHTML = (data || []).map(e => `
      <div class="card" style="padding:10px;margin-bottom:8px">
        <div style="display:flex;align-items:center;gap:8px">
          <b>${e.title}</b>
          <span style="margin-left:auto;font-size:.75rem;color:var(--muted)">${e.start_at || ''}</span>
        </div>
        <p class="muted small" style="margin:4px 0">${e.description || ''}</p>
        <div class="muted small">${e.department || ''} · ${e.location || ''} · ${e.registrations || 0} registered</div>
        ${e.results ? `<div class="muted small" style="margin-top:4px;color:var(--ok)">Results: ${e.results}</div>` : ''}
        <div style="display:flex;gap:6px;margin-top:6px">
          <button class="btn small" onclick="registerEvent(${e.id})">Register</button>
          <button class="btn ghost small" onclick="unregisterEvent(${e.id})">Unregister</button>
        </div>
      </div>
    `).join("") || "<p class='muted'>No events.</p>";
  } catch (e) { toast("Failed: " + e.message); }
}
async function registerEvent(id) {
  try { await api("/api/events/" + id + "/register", { method: "POST" }); toast("Registered"); await loadEvents(); }
  catch (e) { toast("Failed: " + e.message); }
}
async function unregisterEvent(id) {
  try { await api("/api/events/" + id + "/register", { method: "DELETE" }); toast("Unregistered"); await loadEvents(); }
  catch (e) { toast("Failed: " + e.message); }
}
function showCreateEvent() {
  const title = prompt("Event title:"); if (!title) return;
  const desc = prompt("Description:");
  const start = prompt("Start (YYYY-MM-DD HH:MM):");
  const loc = prompt("Location:");
  api("/api/admin/events", { method: "POST", body: JSON.stringify({ title: title.trim(), description: desc ? desc.trim() : null, start_at: start ? start.trim() : null, location: loc ? loc.trim() : null }) })
    .then(() => { toast("Created"); loadEvents(); }).catch(e => toast("Failed: " + e.message));
}

async function renderEmergency() {
  const app = $("#app");
  app.innerHTML = `
    <div class="top"><div class="brand"><span>🕷️ Spider Tracker</span><span class="muted small">Emergency</span></div></div>
    <main style="padding:12px"><div id="emList"><p class="muted">Loading…</p></div></main>
  `;
  renderBottomNav("home");
  try {
    const data = await api("/api/emergency");
    localStorage.setItem("st_emergency", JSON.stringify(data));
    const list = $("#emList");
    list.innerHTML = data.map(e => `
      <div class="card" style="padding:12px;margin-bottom:8px">
        <div style="font-weight:700">${e.label}</div>
        <div style="color:var(--accent);font-size:1.1rem;margin-top:4px">${e.value}</div>
        <div class="muted small">${e.kind}</div>
      </div>
    `).join("") || "<p class='muted'>No contacts.</p>";
  } catch (e) {
    // offline fallback
    const cached = localStorage.getItem("st_emergency");
    if (cached) {
      const data = JSON.parse(cached);
      $("#emList").innerHTML = data.map(e => `<div class="card" style="padding:12px;margin-bottom:8px"><div style="font-weight:700">${e.label}</div><div style="color:var(--accent);font-size:1.1rem;margin-top:4px">${e.value}</div></div>`).join("");
    } else {
      $("#emList").innerHTML = "<p class='muted'>Offline and no cached info.</p>";
    }
  }
}

async function renderMapEditor() {
  if (!isAdmin()) { toast("Admin only"); navigate('map'); return; }
  const app = $("#app");
  app.innerHTML = `
    <div class="top"><div class="brand"><span>🕷️ Spider Tracker</span><span class="muted small">Map Editor</span></div></div>
    <main style="padding:12px">
      <p class="muted small">Drag rectangles to move, drag the yellow handle to resize. Add new, edit name/kind, delete. Click Save to persist.</p>
      <div style="display:flex;gap:8px;margin-bottom:8px;flex-wrap:wrap">
        <button class="btn small" onclick="addMapLocation()">➕ Add Location</button>
        <button class="btn small" onclick="deleteSelectedMapLocation()" style="background:#7f1d1d">🗑️ Delete Selected</button>
        <button class="btn" onclick="saveMapEditor()">Save All</button>
        <button class="btn join" onclick="navigate('map')">Done</button>
      </div>
      <div id="medProps" style="display:none;margin-bottom:8px;padding:8px;border:1px solid var(--line);border-radius:8px">
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
          <label class="muted small">Name</label>
          <input id="medName" style="flex:1;min-width:120px;padding:6px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)" />
          <label class="muted small">Kind</label>
          <select id="medKind" style="padding:6px;border-radius:6px;border:1px solid var(--line);background:var(--card2);color:var(--text)">
            <option value="building">building</option>
            <option value="lab">lab</option>
            <option value="facility">facility</option>
          </select>
          <button class="btn small" onclick="applyMapProps()">Apply</button>
        </div>
      </div>
      <div id="medCanvas" style="position:relative;height:60vh;overflow:hidden;border:1px solid var(--line);border-radius:8px">
        <img src="/static/campus-map.jpg" alt="Campus Map" style="width:100%;height:100%;object-fit:contain;display:block" />
        <svg id="medSvg" viewBox="0 0 931 1186" preserveAspectRatio="xMidYMid meet" style="position:absolute;inset:0;width:100%;height:100%;pointer-events:all"></svg>
      </div>
      <p id="medStatus" class="muted small" style="margin-top:8px"></p>
    </main>
  `;
  renderBottomNav("map");
  await loadMapEditor();
}

let _medLocs = [];
let _medDeleted = [];
let _medSelected = null;
let _medNextTemp = -1;
async function loadMapEditor() {
  try { _medLocs = await api("/api/locations"); } catch (e) { _medLocs = []; }
  _medDeleted = [];
  _medSelected = null;
  drawMapEditor();
}
function _svgPoint(svg, evt) {
  const pt = svg.createSVGPoint();
  pt.x = evt.clientX; pt.y = evt.clientY;
  const ctm = svg.getScreenCTM();
  if (!ctm) return { x: 0, y: 0 };
  const p = pt.matrixTransform(ctm.inverse());
  return { x: p.x, y: p.y };
}
function selectMedLoc(id) {
  _medSelected = id;
  const loc = _medLocs.find(l => l.id === id);
  const props = $("#medProps");
  if (props) props.style.display = loc ? "" : "none";
  if (loc) {
    const ni = $("#medName"); if (ni) ni.value = loc.name;
    const ki = $("#medKind"); if (ki) ki.value = loc.kind;
  }
  drawMapEditor();
}
function addMapLocation() {
  const loc = { id: _medNextTemp--, name: "New Location", kind: "building", building: null, x: 400, y: 500, w: 80, h: 60 };
  _medLocs.push(loc);
  selectMedLoc(loc.id);
}
function deleteSelectedMapLocation() {
  if (_medSelected == null) { toast("Select a location first"); return; }
  const idx = _medLocs.findIndex(l => l.id === _medSelected);
  if (idx === -1) return;
  const loc = _medLocs[idx];
  if (loc.id > 0) _medDeleted.push(loc.id);
  _medLocs.splice(idx, 1);
  _medSelected = null;
  const props = $("#medProps"); if (props) props.style.display = "none";
  drawMapEditor();
}
function applyMapProps() {
  if (_medSelected == null) return;
  const loc = _medLocs.find(l => l.id === _medSelected);
  if (!loc) return;
  const ni = $("#medName"); if (ni) loc.name = ni.value.trim() || loc.name;
  const ki = $("#medKind"); if (ki) loc.kind = ki.value;
  drawMapEditor();
}
function drawMapEditor() {
  const svg = $("#medSvg");
  if (!svg) return;
  svg.innerHTML = _medLocs.map(l => {
    const sel = l.id === _medSelected;
    return `
    <g data-id="${l.id}" style="cursor:move">
      <rect class="med-rect" data-id="${l.id}" x="${l.x}" y="${l.y}" width="${l.w}" height="${l.h}" fill="${sel ? 'rgba(225,6,19,0.3)' : 'rgba(225,6,19,0.15)'}" stroke="${sel ? '#F5B301' : '#FF2E3A'}" stroke-width="${sel ? 3 : 2}" />
      <text x="${l.x+4}" y="${l.y+14}" font-size="12" fill="#fff" style="pointer-events:none">${l.name}</text>
      <circle class="med-handle" data-id="${l.id}" cx="${l.x+l.w}" cy="${l.y+l.h}" r="6" fill="#F5B301" style="cursor:nwse-resize" />
    </g>
  `; }).join("");
  svg.querySelectorAll(".med-rect").forEach(rect => {
    rect.addEventListener("click", (e) => { e.stopPropagation(); selectMedLoc(Number(rect.getAttribute("data-id"))); });
    rect.addEventListener("mousedown", (e) => {
      // only drag if not clicking handle
      if (e.target.classList.contains("med-handle")) return;
      e.preventDefault();
      const id = Number(rect.getAttribute("data-id"));
      const loc = _medLocs.find(l => l.id === id);
      if (!loc) return;
      selectMedLoc(id);
      const start = _svgPoint(svg, e);
      const orig = { x: loc.x, y: loc.y };
      const onMove = (ev) => {
        const p = _svgPoint(svg, ev);
        loc.x = Math.max(0, Math.min(931 - loc.w, orig.x + (p.x - start.x)));
        loc.y = Math.max(0, Math.min(1186 - loc.h, orig.y + (p.y - start.y)));
        drawMapEditor();
      };
      const onUp = () => { window.removeEventListener("mousemove", onMove); window.removeEventListener("mouseup", onUp); };
      window.addEventListener("mousemove", onMove);
      window.addEventListener("mouseup", onUp);
    });
  });
  svg.querySelectorAll(".med-handle").forEach(h => {
    h.addEventListener("mousedown", (e) => {
      e.preventDefault(); e.stopPropagation();
      const id = Number(h.getAttribute("data-id"));
      const loc = _medLocs.find(l => l.id === id);
      if (!loc) return;
      selectMedLoc(id);
      const start = _svgPoint(svg, e);
      const orig = { w: loc.w, h: loc.h };
      const onMove = (ev) => {
        const p = _svgPoint(svg, ev);
        loc.w = Math.max(10, Math.min(931 - loc.x, orig.w + (p.x - start.x)));
        loc.h = Math.max(10, Math.min(1186 - loc.y, orig.h + (p.y - start.y)));
        drawMapEditor();
      };
      const onUp = () => { window.removeEventListener("mousemove", onMove); window.removeEventListener("mouseup", onUp); };
      window.addEventListener("mousemove", onMove);
      window.addEventListener("mouseup", onUp);
    });
  });
}
async function saveMapEditor() {
  const status = $("#medStatus");
  status.textContent = "Saving...";
  try {
    // deletes
    for (const id of _medDeleted) {
      await api("/api/admin/locations/" + id, { method: "DELETE" });
    }
    // updates + creates
    for (const loc of _medLocs) {
      const body = { name: loc.name, kind: loc.kind, building: loc.building, x: loc.x, y: loc.y, w: loc.w, h: loc.h };
      if (loc.id > 0) {
        await api("/api/admin/locations/" + loc.id, { method: "PUT", body: JSON.stringify(body) });
      } else {
        const created = await api("/api/admin/locations", { method: "POST", body: JSON.stringify(body) });
        loc.id = created.id;
      }
    }
    _medDeleted = [];
    status.textContent = "Saved " + _medLocs.length + " locations.";
    await loadMapEditor();
  } catch (e) {
    status.textContent = "Save failed: " + e.message;
  }
}
// Screen 6: Building page
function showBuilding(building) {
  state.building = building || state.building;
  navigate("building");
}
async function renderBuilding(building) {
  building = building || {};
  const name = building.name || "Admin Block";
  $("app").innerHTML = `
    <div class="top"><div style="display:flex;align-items:center;gap:10px"><span onclick="navigate('map')" style="cursor:pointer">←</span><span style="font-weight:700">${name}</span></div><span>🔍</span></div>
    <main style="padding:8px">
      <div style="height:160px;border-radius:var(--radius);background:linear-gradient(135deg,#3a0a0e,#1a1a1a);display:flex;align-items:flex-end;padding:12px;margin-bottom:12px;border:1px solid var(--line)">
        <span style="font-weight:700;font-size:1.2rem">${name.toUpperCase()}</span>
      </div>
      <h2 style="margin:0 0 4px">${name}</h2>
      <p style="color:var(--muted);margin:0 0 12px">Administrative and academic operations of the institute.</p>
      <div style="display:flex;gap:8px;margin-bottom:12px">
        <div class="tab active">Departments</div>
        <div class="tab">Faculty</div>
        <div class="tab">Facilities</div>
      </div>
      <div id="buildingContent"></div>
      <button class="btn" style="width:100%;margin-top:12px">Navigate on Map →</button>
    </main>
    ${renderBottomNav("building")}
  `;
  const content = $("#buildingContent");
  if (content) {
    content.innerHTML = "<p class='muted'>Loading...</p>";
    try {
      const facs = await api("/api/faculty");
      const here = facs.filter(f => (f.last_report || {}).location_id == (building.id));
      if (here.length) {
        content.innerHTML = here.map(f => `<div style="display:flex;justify-content:space-between;padding:12px 0;border-bottom:1px solid var(--line);cursor:pointer" onclick="showFacultyProfile(${f.id})"><span>${f.name} <span style='color:var(--muted);font-size:.8rem'>${f.designation} · ${f.department}</span></span><span style="color:var(--muted)">›</span></div>`).join("");
      } else {
        content.innerHTML = "<p class='muted'>No faculty currently reported at this location.</p>";
      }
    } catch (e) {
      content.innerHTML = "<p class='muted'>Could not load faculty.</p>";
    }
  }
}
// Screen 7: Faculty Directory
function showFacultyDir() {
  renderScreen("facultyDir");
  renderBottomNav("facultyDir");
}
function renderFacultyDir() {
  $("app").innerHTML = `
    <div class="top"><div style="display:flex;align-items:center;gap:10px"><span onclick="navigate('home')" style="cursor:pointer">←</span><span style="font-weight:700">Faculty Directory</span></div><div style="display:flex;gap:8px"><span>🔍</span><span>⚙</span></div></div>
    <main style="padding:8px">
      <div style="position:relative;margin-bottom:10px"><span style="position:absolute;left:12px;top:50%;transform:translateY(-50%);color:var(--muted)">🔍</span><input id="facSearch" placeholder="Search faculty (name / dept)" style="padding-left:36px" /></div>
      <div style="display:flex;gap:8px;margin-bottom:10px;overflow-x:auto">
        <div class="chip active" style="background:var(--accent);color:#fff;border-color:var(--accent)">All</div>
        <div class="chip">R&AI</div><div class="chip">CSE</div><div class="chip">ECE</div><div class="chip">EEE</div>
      </div>
      <div id="facList"></div>
    </main>
    ${renderBottomNav("facultyDir")}
  `;
  renderFacultyList();
}
// Screen 8: Faculty Profile
async function showFacultyProfile(fac) {
  if (typeof fac === "number" || (typeof fac === "string" && /^\d+$/.test(fac))) {
    try {
      const data = await api("/api/faculty/" + fac);
      state.faculty = data;
    } catch (e) {
      toast(e.message);
      return;
    }
  } else {
    state.faculty = fac || state.faculty;
  }
  navigate("facultyProfile");
}
function renderFacultyProfile(fac) {
  fac = fac || {};
  const lr = fac.last_report || {};
  const name = fac.name || "Dr. S. Karthikeyan";
  const dept = fac.department || "Robotics & AI";
  const locName = lr.location_name || "Admin Block";
  $("app").innerHTML = `
    <div class="top"><div style="display:flex;align-items:center;gap:10px"><span onclick="navigate('facultyDir')" style="cursor:pointer">←</span><span style="font-weight:700">Faculty Profile</span></div></div>
    <main style="padding:8px">
      <section style="text-align:center;padding:16px 0">
        <div style="width:110px;height:110px;border-radius:50%;background:var(--card2);margin:0 auto 10px;overflow:hidden"><img src="/static/images/default-avatar.png" style="width:100%;height:100%;object-fit:cover" alt="${name}"/></div>
        <h1 style="margin:0;font-size:1.4rem">${name}</h1>
        <p style="color:var(--muted);margin:4px 0">${fac.designation || "HOD"} - ${dept}</p>
      </section>
      <div style="display:flex;justify-content:center;gap:16px;margin:12px 0">
        <div style="text-align:center"><div style="width:52px;height:52px;border-radius:50%;background:var(--accent);display:flex;align-items:center;justify-content:center;margin:0 auto 4px">📞</div><div style="font-size:.75rem;color:var(--muted)">Call</div></div>
        <div style="text-align:center"><div style="width:52px;height:52px;border-radius:50%;background:var(--accent);display:flex;align-items:center;justify-content:center;margin:0 auto 4px">💬</div><div style="font-size:.75rem;color:var(--muted)">Message</div></div>
        <div style="text-align:center"><div style="width:52px;height:52px;border-radius:50%;background:var(--accent);display:flex;align-items:center;justify-content:center;margin:0 auto 4px">✉️</div><div style="font-size:.75rem;color:var(--muted)">Mail</div></div>
      </div>
      <section class="card" style="padding:14px;margin-top:12px">
        <div style="font-weight:700;margin-bottom:8px">Current Location</div>
        <div style="display:flex;align-items:center;gap:8px;color:var(--muted)"><span style="color:var(--accent)">📍</span> ${locName}</div>
        <div style="color:var(--muted);font-size:.8rem;margin:6px 0">Last Updated: ${lr.age_min != null ? lr.age_min + " min ago" : "no recent report"}</div>
        <button class="btn ghost small" style="width:100%;margin-top:8px" onclick="viewOnMap(${lr.location_id || 57})">View on Campus Map</button>
        ${lr.report_id ? `<button class="btn small" style="width:100%;margin-top:8px" onclick="confirmSighting(${lr.report_id})">Confirm this sighting (+5)</button>` : ""}
      </section>
      <section class="card" style="padding:14px;margin-top:12px">
        <div style="font-weight:700;margin-bottom:8px">Office Details</div>
        <div style="color:var(--muted)">Room No. A-102</div>
      </section>
    </main>
    ${renderBottomNav("facultyProfile")}
  `;
}
// Screen 9: Report Location
function showReport() {
  renderScreen("report");
  renderBottomNav("report");
}
function renderReport() {
  const fac = state.reportFaculty;
  if (!fac) {
    $("app").innerHTML = `
      <div class="top"><div style="display:flex;align-items:center;gap:10px"><span onclick="navigate('home')" style="cursor:pointer">←</span><span style="font-weight:700">Report Location</span></div></div>
      <main><section class="panel"><h2>Report Location</h2><p>Select a faculty member to report.</p><button class="btn" style="margin-top:12px" onclick="navigate('facultyDir')">Choose Faculty</button></section></main>
      ${renderBottomNav("report")}
    `;
    return;
  }
  fetch("/api/locations").then(r => r.json()).then(locs => {
    $("app").innerHTML = `
      <div class="top"><div style="display:flex;align-items:center;gap:10px"><span onclick="navigate('home')" style="cursor:pointer">←</span><span style="font-weight:700">Report Location</span></div></div>
      <main style="padding:8px">
        <div style="display:flex;gap:8px;margin-bottom:12px">
          <div class="tab active">Faculty</div>
          <div class="tab">Facility / Issue</div>
        </div>
        <section class="panel" style="padding:14px">
          <h2 style="margin:0 0 12px">Report Location</h2>
          <p style="color:var(--muted);margin:0 0 12px">Help your campus community stay connected.</p>
          <div style="margin-bottom:10px">
            <label style="display:block;margin-bottom:4px;color:var(--muted);font-size:.85rem">Select Faculty</label>
            <select style="width:100%;padding:10px;border-radius:var(--radius);border:1px solid var(--line);background:var(--card2);color:var(--text);font:inherit">
              <option>${fac.name || "Dr. S. Karthikeyan"}</option>
            </select>
          </div>
          <div style="margin-bottom:10px">
            <label style="display:block;margin-bottom:4px;color:var(--muted);font-size:.85rem">When did you see them?</label>
            <select id="rWhen" style="width:100%;padding:10px;border-radius:var(--radius);border:1px solid var(--line);background:var(--card2);color:var(--text);font:inherit">
              <option value="0">Just now</option>
              <option value="5">5 min ago</option>
              <option value="10">10 min ago</option>
              <option value="15">15 min ago</option>
              <option value="30">30 min ago</option>
              <option value="45">45 min ago</option>
              <option value="60">60 min ago</option>
            </select>
          </div>
          <div style="margin-bottom:10px">
            <label style="display:block;margin-bottom:4px;color:var(--muted);font-size:.85rem">Current Location</label>
            <select id="rLoc" required style="width:100%;padding:10px;border-radius:var(--radius);border:1px solid var(--line);background:var(--card2);color:var(--text);font:inherit">
              <option value="">Select a location</option>
              ${locs.map(l => `<option value="${l.id}">${l.name}</option>`).join("")}
            </select>
          </div>
          <div style="margin-bottom:10px">
            <label style="display:block;margin-bottom:4px;color:var(--muted);font-size:.85rem">Add Details (Optional)</label>
            <textarea id="rNote" rows="3" style="width:100%;padding:10px;border-radius:var(--radius);border:1px solid var(--line);background:var(--card2);color:var(--text);font:inherit;resize:none" maxlength="200" placeholder="Attending lab session."></textarea>
            <div style="margin-top:4px;color:var(--muted);font-size:.8rem;text-align:right" id="noteCounter">22 / 200</div>
          </div>
          <button type="button" class="btn ghost small" style="width:100%;margin-bottom:10px">📷 Attach Photo (Optional)</button>
          <button type="button" class="btn" style="width:100%" onclick="handleReportSubmit(new Event('submit'))">Submit Report</button>
          <p style="color:var(--muted);font-size:.8rem;margin-top:8px;text-align:center">⚠️ Valid reports will earn Spider Credits.</p>
        </section>
      </main>
      ${renderBottomNav("report")}
    `;
    const note = $("#rNote");
    if (note) note.addEventListener("input", () => { $("#noteCounter").textContent = note.value.length + " / 200"; });
    const form = $("#reportForm");
    // attach submit via button already calls handler; also wrap
  });
}
// Screen 10: My Rewards
function showRewards() {
  renderScreen("rewards");
  renderBottomNav("rewards");
}
function renderRewards() {
  $("app").innerHTML = `
    <div class="top"><div style="display:flex;align-items:center;gap:10px"><span onclick="navigate('home')" style="cursor:pointer">←</span><span style="font-weight:700">My Rewards</span></div></div>
    <main style="padding:8px">
      <section class="card" style="padding:18px;margin-bottom:12px;border:1px solid var(--accent)">
        <div style="display:flex;align-items:center;gap:12px">
          <div style="font-size:32px">🏆</div>
          <div>
            <div style="color:var(--muted);font-size:.85rem">Spider Credits</div>
            <div id="creditsBalance" style="font-size:2rem;font-weight:700;color:var(--gold)">${state.credits || 0}</div>
          </div>
        </div>
      </section>
      <section class="card" style="padding:18px;margin-bottom:12px;display:flex;align-items:center;justify-content:space-between">
        <div style="display:flex;align-items:center;gap:12px">
          <div style="font-size:32px">🪙</div>
          <div>
            <div style="color:var(--muted);font-size:.85rem">Spider Tokens</div>
            <div id="tokensBalance" style="font-size:2rem;font-weight:700;color:var(--ok)">${state.tokens || 0}</div>
          </div>
        </div>
        <span style="color:var(--muted)">›</span>
      </section>
      <section class="card" style="padding:18px;margin-bottom:12px;display:flex;align-items:center;gap:12px">
        <div style="font-size:32px">🎓</div>
        <div>
          <div style="color:var(--muted);font-size:.85rem">Student Level</div>
          <div id="levelInfo" style="font-size:1.2rem;font-weight:700"></div>
        </div>
      </section>
      <section class="card" style="padding:14px">
        <h3 style="margin:0 0 8px">Challenges</h3>
        <div id="challengeList"><p class="muted small">Loading…</p></div>
      </section>
      <section class="card" style="padding:14px">
        <h3 style="margin:0 0 8px">Transaction History</h3>
        <div id="rewardTx"><p class="muted small">Loading…</p></div>
      </section>
      <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px;margin-bottom:12px">
        <div class="card" style="padding:12px;text-align:center"><div style="font-size:1.4rem;margin-bottom:4px">🎁</div><div style="font-size:.8rem">Redeem Tokens</div></div>
        <div class="card" style="padding:12px;text-align:center"><div style="font-size:1.4rem;margin-bottom:4px">🛒</div><div style="font-size:.8rem">Rewards Store</div></div>
        <div class="card" style="padding:12px;text-align:center"><div style="font-size:1.4rem;margin-bottom:4px">📜</div><div style="font-size:.8rem">My History</div></div>
      </div>
      <section class="card" style="padding:14px">
        <h3 style="margin:0 0 8px">How to Earn?</h3>
        <div style="display:flex;justify-content:space-between;padding:6px 0"><span>Report Faculty Location</span><span style="color:var(--gold)">+10 Credits</span></div>
        <div style="display:flex;justify-content:space-between;padding:6px 0"><span>Valid Location Update</span><span style="color:var(--gold)">+20 Credits</span></div>
        <div style="display:flex;justify-content:space-between;padding:6px 0"><span>Daily Activity (Login)</span><span style="color:var(--gold)">+5 Credits</span></div>
      </section>
    </main>
    ${renderBottomNav("rewards")}
  `;
  renderCredits();
  loadRewardsDetail();
}
async function claimChallenge(code) {
  try {
    const data = await api("/api/me/challenges/" + code + "/claim", { method: "POST" });
    toast("Claimed! +" + (data.credits_awarded || 0) + " credits");
    await loadRewardsDetail();
  } catch (e) { toast("Failed: " + e.message); }
}
async function loadRewardsDetail() {
  try {
    const data = await api("/api/me/points");
    const lv = $("#levelInfo");
    if (lv && data.level) lv.textContent = (data.level.name || "New Spider") + (data.level.min != null ? " (" + data.level.min + "–" + (data.level.max ?? "∞") + " SP)" : "");
    const cl = $("#challengeList");
    if (cl) {
      try {
        const chs = await api("/api/me/challenges");
        cl.innerHTML = chs.map(c => `<div style="padding:6px 0;border-bottom:1px solid var(--line);display:flex;justify-content:space-between;align-items:center"><span>${c.title} (${c.progress}/${c.target})</span>${c.claimed ? '<span style="color:var(--ok)">Claimed</span>' : (c.progress >= c.target ? `<button class="btn small" onclick="claimChallenge('${c.code}')">Claim +${c.reward_credits}</button>` : '<span class="muted small">In progress</span>')}</div>`).join("") || "<p class='muted small'>No challenges.</p>";
      } catch (e) {}
    }
    const body = $("#rewardTx");
    if (!body) return;
    let tx = [];
    try { tx = await api("/api/me/credit-history?limit=50"); } catch (e) {}
    try {
      const txs = await api("/api/me/token-history?limit=20");
      if (Array.isArray(txs) && txs.length) tx = tx.concat(txs);
    } catch (e) {}
    body.innerHTML = tx.length
      ? tx.map(t => `<div style="display:flex;justify-content:space-between;padding:6px 0;border-bottom:1px solid var(--line)"><span>${t.activity}${t.description ? " — " + t.description : ""}</span><span style="color:var(--gold)">${t.amount > 0 ? "+" : ""}${t.amount}</span></div>`).join("")
      : '<p class="muted small">No transactions yet.</p>';
  } catch (e) {}
}
// Screen 11: Leaderboard
function showLeaderboard() {
  renderScreen("leaderboard");
  renderBottomNav("leaderboard");
}
function renderLeaderboard() {
  $("app").innerHTML = `
    <div class="top"><div style="display:flex;align-items:center;gap:10px"><span onclick="navigate('home')" style="cursor:pointer">←</span><span style="font-weight:700">Leaderboard</span></div></div>
    <main style="padding:8px">
      <div style="display:flex;gap:8px;margin-bottom:12px">
        <div class="tab active" onclick="tabLb('week')">This Week</div>
        <div class="tab" onclick="tabLb('month')">This Month</div>
        <div class="tab" onclick="tabLb('overall')">Overall</div>
      </div>
      <div id="lbBody"></div>
    </main>
    ${renderBottomNav("leaderboard")}
  `;
  loadLeaderboard("week");
}
// Screen 12: My Profile
function showProfile() {
  renderScreen("profile");
  renderBottomNav("profile");
}
function renderProfile() {
  if (!state.user) { showLogin(); return; }
  const u = state.user;
  const name = u.name || "Student";
  const reg = u.register_number || u.email || "—";
  const dept = u.department || (u.department_id ? "Department " + u.department_id : "—");
  const year = u.year || "—";
  $("app").innerHTML = `
    <div class="top"><div style="display:flex;align-items:center;gap:10px"><span onclick="navigate('home')" style="cursor:pointer">←</span><span style="font-weight:700">My Profile</span></div><span style="font-size:1.2rem">✏️</span></div>
    <main style="padding:8px">
      <section style="text-align:center;padding:16px 0">
        <div style="width:90px;height:90px;border-radius:50%;background:var(--card2);margin:0 auto 10px;overflow:hidden;border:2px solid var(--accent)"><img src="${u.profile_picture || "/static/images/default-avatar.png"}" style="width:100%;height:100%;object-fit:cover" alt="${name}"/></div>
        <h1 style="margin:0;font-size:1.25rem">${name}</h1>
        <p style="color:var(--muted);margin:4px 0;font-size:.85rem">Reg. No: ${reg}</p>
        <p style="color:var(--muted);margin:0;font-size:.85rem">${dept} • ${year}</p>
      </section>
      <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px;margin-bottom:12px">
        <div class="card" style="padding:12px;text-align:center"><div style="font-size:1.6rem;margin-bottom:4px;color:var(--gold)">🏆</div><div id="profileCredits" style="font-size:1.2rem;font-weight:700">${state.credits || 0}</div><div style="color:var(--muted);font-size:.8rem">Credits</div></div>
        <div class="card" style="padding:12px;text-align:center"><div style="font-size:1.6rem;margin-bottom:4px;color:var(--gold)">🪙</div><div id="profileTokens" style="font-size:1.2rem;font-weight:700">${state.tokens || 0}</div><div style="color:var(--muted);font-size:.8rem">Tokens</div></div>
        <div class="card" style="padding:12px;text-align:center"><div style="font-size:1.6rem;margin-bottom:4px;color:var(--accent)">📄</div><div id="profileReports" style="font-size:1.2rem;font-weight:700">${(state._pointsData && state._pointsData.stats && state._pointsData.stats.reports) || 0}</div><div style="color:var(--muted);font-size:.8rem">Reports</div></div>
      </div>
      <section class="card" style="padding:12px;margin-bottom:12px">
        <h3 style="margin:0 0 8px">My Badges</h3>
        <div id="profileBadges"><p class="muted small">Loading…</p></div>
      </section>
      <section class="card" style="padding:0;overflow:hidden">
        <div style="display:flex;align-items:center;gap:12px;padding:12px 14px;border-bottom:1px solid var(--line)"><span style="color:var(--accent)">📍</span><span style="flex:1">My Reports</span><span style="color:var(--muted)">›</span></div>
        <div style="display:flex;align-items:center;gap:12px;padding:12px 14px;border-bottom:1px solid var(--line)"><span style="color:var(--accent)">🎗️</span><span style="flex:1">Rewards History</span><span style="color:var(--muted)">›</span></div>
        <div style="display:flex;align-items:center;gap:12px;padding:12px 14px;border-bottom:1px solid var(--line)"><span style="color:var(--accent)">⚙️</span><span style="flex:1">Account Settings</span><span style="color:var(--muted)">›</span></div>
        <div style="display:flex;align-items:center;gap:12px;padding:12px 14px;border-bottom:1px solid var(--line)"><span style="color:var(--accent)">❓</span><span style="flex:1">Help & Support</span><span style="color:var(--muted)">›</span></div>
        <div style="display:flex;align-items:center;gap:12px;padding:12px 14px"><span style="color:var(--accent)">ℹ️</span><span style="flex:1">About Spider Tracker</span><span style="color:var(--muted)">›</span></div>
      </section>
      ${isAdmin() ? `
      <div style="display:flex;align-items:center;gap:12px;padding:12px 14px;border:1px solid var(--line);border-radius:8px;margin-bottom:8px;cursor:pointer" onclick="navigate('adminPanel')"><span style="color:var(--accent)">🛠️</span><span style="flex:1">Admin Panel (edit everything)</span><span style="color:var(--muted)">›</span></div>
      <div style="display:flex;align-items:center;gap:12px;padding:12px 14px;border:1px solid var(--line);border-radius:8px;margin-bottom:8px;cursor:pointer" onclick="navigate('mapEditor')"><span style="color:var(--accent)">🗺️</span><span style="flex:1">Edit Campus Map (hotspots)</span><span style="color:var(--muted)">›</span></div>
      ` : ''}
      <button class="btn ghost" style="width:100%;margin-top:8px" onclick="doLogoutAll()">🚪 Logout All Devices</button>
      <button class="btn ghost" style="width:100%;margin-top:16px;border-color:var(--accent);color:var(--accent)" onclick="doLogout()">🚪 Logout</button>
    </main>
    ${renderBottomNav("profile")}
  `;
  loadProfileBadges();
}
async function toggleLeaderboardPrivacy() {
  try {
    let hide = state.user ? !state.user.hide_leaderboard : true;
    const data = await api("/api/me/profile", { method: "PATCH", body: JSON.stringify({ hide_leaderboard: hide }) });
    state.user = data.user;
    toast(hide ? "Leaderboard hidden" : "Leaderboard visible");
  } catch (e) { toast("Failed: " + e.message); }
}
async function confirmSighting(reportId) {
  try {
    const data = await api("/api/reports/" + reportId + "/confirm", { method: "POST" });
    toast("Confirmed! +" + (data.credits_awarded || 0) + " credits");
  } catch (e) { toast("Failed: " + e.message); }
}
async function loadProfileBadges() {
  try {
    const data = await api("/api/me/badges");
    const box = $("#profileBadges");
    if (!box) return;
    box.innerHTML = (data || []).map(b => `<span style="display:inline-block;margin:2px;padding:4px 8px;border-radius:6px;background:var(--card2);border:1px solid var(--line)">${b.icon || '🏅'} ${b.name}</span>`).join("") || "<p class='muted small'>No badges yet.</p>";
  } catch (e) {}
}

/* ── SCREEN: Announcements ─────────────────────────────────────────── */
function renderAnnouncements() {
  $("app").innerHTML = `
    <div class="top"><div style="display:flex;align-items:center;gap:10px"><span onclick="navigate('home')" style="cursor:pointer">←</span><span style="font-weight:700">Announcements</span></div></div>
    <main style="padding:8px">
      <div id="annList"><p class="muted">Loading…</p></div>
    </main>
    ${renderBottomNav("announcements")}
  `;
  renderBottomNav("announcements");
  api("/api/announcements").then(data => {
    const list = $("#annList");
    if (!list) return;
    const rows = Array.isArray(data) ? data : [];
    if (!rows.length) { list.innerHTML = "<p class='muted'>No announcements yet.</p>"; return; }
    list.innerHTML = rows.map(a => `
      <div class="card" style="padding:14px;margin:8px 0">
        <div style="font-weight:700;margin-bottom:4px">${a.title}</div>
        ${a.body ? `<p style="color:var(--muted);margin:0 0 6px">${a.body}</p>` : ""}
        <div style="color:var(--muted);font-size:.8rem">${a.department ? a.department + " • " : "Campus-wide • "}${new Date(a.created_at).toLocaleString()}</div>
      </div>
    `).join("");
  }).catch(() => { const l = $("#annList"); if (l) l.innerHTML = "<p class='muted'>Could not load announcements.</p>"; });
}

/* ── API ──────────────────────────────────────────────────────────────── */
const API_BASE = ""; // same origin

async function api(path, opts = {}) {
  const headers = { "Content-Type": "application/json" };
  if (state.token) headers.Authorization = "Bearer " + state.token;
  const res = await fetch(API_BASE + path, { ...opts, headers });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    if (res.status === 401 && state.token) doLogout();
    const err = data.detail || data.message || "Something went wrong";
    throw new Error(err);
  }
  return data;
}

async function doLogoutAll() {
  try { await api("/api/me/logout-all", { method: "POST" }); } catch (e) {}
  doLogout();
  toast("Logged out from all devices");
}
async function doLogout() {
  state.token = null; state.user = null; state.credits = 0; state.tokens = 0;
  localStorage.removeItem("st_token");
  const ap = $("#adminPanel"); if (ap) ap.hidden = true;
  const fp = $("#facultyPanel"); if (fp) fp.hidden = true;
  renderUserbar();
  navigate("login");
  toast("Logged out");
}

function renderUserbar() {
  const bar = $("#userbar");
  if (!bar) return;
  if (!state.user) {
    bar.innerHTML = el("button", { class: "btn small", onclick: () => showAuth("login") }, "Log in").outerHTML;
    return;
  }
  bar.innerHTML = `
    <span>${state.user.name}</span>
    ${isAdmin() ? el("button", { class: "btn ghost small", onclick: () => navigate('adminPanel') }, "🛠️ Admin") : ''}
    ${state.user.role === "faculty" ? el("button", { class: "btn ghost small", onclick: toggleFacultyPanel }, "My profile") : ""}
    <button class="btn ghost small" onclick="doLogout()">Log out</button>
  `;
}

/* ── AUTH HANDLERS ──────────────────────────────────────────────────── */
async function handleLogin(e) {
  e.preventDefault();
  const email = $("#aEmail").value.trim();
  const pw = $("#aPass").value;
  try {
    const data = await api("/api/login", { method: "POST", body: JSON.stringify({ email, password: pw }) });
    state.token = data.token;
    localStorage.setItem("st_token", data.token);
    state.user = data.user;
    await loadPoints();
    $("#authPanel").hidden = true;
    $("#authForm").reset();
    afterLogin(data.user);
    toast("Welcome, " + data.user.name);
    navigate("home");
  } catch (err) {
    $("#authErr").textContent = err.message;
  }
}

async function handleRegister(e) {
  e.preventDefault();
  const name = $("#aName").value.trim();
  const regNo = $("#aRegNo").value.trim();
  const dept = $("#aDept").value;
  const year = $("#aYear").value;
  const email = $("#aEmail").value.trim();
  const pw = $("#aPass").value;
  try {
    const deptMap = { "robotics-ai": 1, "cse": 2, "ece": 3, "mech": 4, "civil": 5 };
    const data = await api("/api/register", { method: "POST", body: JSON.stringify({ name, email, password: pw, register_number: regNo, department_id: deptMap[dept] || null, year: year }) });
    state.token = data.token;
    localStorage.setItem("st_token", data.token);
    state.user = data.user;
    await loadPoints();
    $("#authPanel").hidden = true;
    $("#authForm").reset();
    afterLogin(data.user);
    toast("Account created! Welcome, " + data.user.name);
    navigate("home");
  } catch (err) {
    $("#authErr").textContent = err.message;
  }
}

/* ── HOME DATA ──────────────────────────────────────────────────────── */
let _searchTimer = null;
function debounceSearch() {
  clearTimeout(_searchTimer);
  _searchTimer = setTimeout(doCampusSearch, 300);
}
async function doCampusSearch() {
  const q = $("#homeSearch")?.value.trim();
  const box = $("#homeSearchResults");
  if (!box) return;
  if (!q) { box.innerHTML = ""; return; }
  try {
    const d = await api("/api/search?q=" + encodeURIComponent(q));
    const res = d.results || [];
    box.innerHTML = res.length ? res.map(r => `
      <div class="card" style="padding:8px;margin-bottom:4px;font-size:.85rem">
        <b>${r.title}</b> <span class="muted small">${r.type}</span>
        <div class="muted small">${r.subtitle || ''}</div>
      </div>`).join("") : "<p class='muted small'>No results.</p>";
  } catch (e) { box.innerHTML = ""; }
}

function loadHomeData() {
  // fetch faculty nearby, reports, etc.
  Promise.allSettled([
    fetch("/api/me", { headers: state.token ? { Authorization: "Bearer " + state.token } : {} }).then(r => r.json()),
    fetch("/api/leaderboard").then(r => r.json()),
  ]).then(([meRes, lbRes]) => {
    const meFac = (meRes.status === "fulfilled") ? meRes.value : {};
    const recentReports = (lbRes.status === "fulfilled") ? (lbRes.value || []) : [];
    // feature grid
    const grid = $("#featureGrid");
    if (grid) {
      grid.style.gridTemplateColumns = "1fr 1fr";
      grid.innerHTML = `
        <div class="card" onclick="navigate('map')" style="cursor:pointer;display:flex;align-items:center;gap:12px;padding:12px">
          <div style="width:40px;height:40px;border-radius:10px;background:var(--accent);display:flex;align-items:center;justify-content:center;font-size:1.2rem;flex-shrink:0">🗺️</div>
          <div><div style="font-weight:700;font-size:.95rem">Campus Map</div><div style="color:var(--muted);font-size:.8rem">Navigate Campus</div></div>
        </div>
        <div class="card" onclick="navigate('assistant')" style="cursor:pointer;display:flex;align-items:center;gap:12px;padding:12px">
          <div style="width:40px;height:40px;border-radius:10px;background:var(--accent);display:flex;align-items:center;justify-content:center;font-size:1.2rem;flex-shrink:0">🤖</div>
          <div><div style="font-weight:700;font-size:.95rem">Spider Assist</div><div style="color:var(--muted);font-size:.8rem">Ask anything</div></div>
        </div>
        <div class="card" onclick="navigate('complaints')" style="cursor:pointer;display:flex;align-items:center;gap:12px;padding:12px">
          <div style="width:40px;height:40px;border-radius:10px;background:var(--accent);display:flex;align-items:center;justify-content:center;font-size:1.2rem;flex-shrink:0">🔧</div>
          <div><div style="font-weight:700;font-size:.95rem">Complaints</div><div style="color:var(--muted);font-size:.8rem">Report issues</div></div>
        </div>
        <div class="card" onclick="navigate('emergency')" style="cursor:pointer;display:flex;align-items:center;gap:12px;padding:12px">
          <div style="width:40px;height:40px;border-radius:10px;background:#ef4444;display:flex;align-items:center;justify-content:center;font-size:1.2rem;flex-shrink:0">🚨</div>
          <div><div style="font-weight:700;font-size:.95rem">Emergency</div><div style="color:var(--muted);font-size:.8rem">Contacts & info</div></div>
        </div>
        <div class="card" onclick="navigate('events')" style="cursor:pointer;display:flex;align-items:center;gap:12px;padding:12px">
          <div style="width:40px;height:40px;border-radius:10px;background:var(--accent);display:flex;align-items:center;justify-content:center;font-size:1.2rem;flex-shrink:0">📅</div>
          <div><div style="font-weight:700;font-size:.95rem">Events</div><div style="color:var(--muted);font-size:.8rem">Register & view</div></div>
        </div>
        <div class="card" onclick="navigate('campusUpdates')" style="cursor:pointer;display:flex;align-items:center;gap:12px;padding:12px">
          <div style="width:40px;height:40px;border-radius:10px;background:var(--accent);display:flex;align-items:center;justify-content:center;font-size:1.2rem;flex-shrink:0">📝</div>
          <div><div style="font-weight:700;font-size:.95rem">Campus Updates</div><div style="color:var(--muted);font-size:.8rem">Submit & review</div></div>
        </div>
        <div class="card" onclick="navigate('facultyDir')" style="cursor:pointer;display:flex;align-items:center;gap:12px;padding:12px">
          <div style="width:40px;height:40px;border-radius:10px;background:var(--accent);display:flex;align-items:center;justify-content:center;font-size:1.2rem;flex-shrink:0">👥</div>
          <div><div style="font-weight:700;font-size:.95rem">Find Faculty</div><div style="color:var(--muted);font-size:.8rem">Locate & Contact</div></div>
        </div>
        <div class="card" onclick="navigate('report')" style="cursor:pointer;display:flex;align-items:center;gap:12px;padding:12px">
          <div style="width:40px;height:40px;border-radius:10px;background:var(--accent);display:flex;align-items:center;justify-content:center;font-size:1.2rem;flex-shrink:0">📍</div>
          <div><div style="font-weight:700;font-size:.95rem">Report Location</div><div style="color:var(--muted);font-size:.8rem">Update Faculty Location</div></div>
        </div>
        <div class="card" onclick="navigate('rewards')" style="cursor:pointer;display:flex;align-items:center;gap:12px;padding:12px">
          <div style="width:40px;height:40px;border-radius:10px;background:var(--accent);display:flex;align-items:center;justify-content:center;font-size:1.2rem;flex-shrink:0">🎁</div>
          <div><div style="font-weight:700;font-size:.95rem">My Rewards</div><div style="color:var(--muted);font-size:.8rem">Credits & Tokens</div></div>
        </div>
        <div class="card" onclick="navigate('leaderboard')" style="cursor:pointer;display:flex;align-items:center;gap:12px;padding:12px">
          <div style="width:40px;height:40px;border-radius:10px;background:var(--accent);display:flex;align-items:center;justify-content:center;font-size:1.2rem;flex-shrink:0">🏆</div>
          <div><div style="font-weight:700;font-size:.95rem">Leaderboard</div><div style="color:var(--muted);font-size:.8rem">Top Contributors</div></div>
        </div>
        <div class="card" onclick="navigate('announcements')" style="cursor:pointer;display:flex;align-items:center;gap:12px;padding:12px">
          <div style="width:40px;height:40px;border-radius:10px;background:var(--accent);display:flex;align-items:center;justify-content:center;font-size:1.2rem;flex-shrink:0">🔔</div>
          <div><div style="font-weight:700;font-size:.95rem">Announcements</div><div style="color:var(--muted);font-size:.8rem">College Updates</div></div>
        </div>
      `;
    }
    // dashboard stats
    const stats = $("#dashboardStats");
    if (stats) {
      stats.innerHTML = `
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:12px">
          <div class="card"><div style="font-size:2rem;color:var(--gold)">🏆</div><div style="font-weight:700">${state.credits || 0}</div><div style="color:var(--muted)">Credits</div></div>
          <div class="card"><div style="font-size:2rem;color:var(--ok)">🎯</div><div style="font-weight:700">${state.tokens || 0}</div><div style="color:var(--muted)">Tokens</div></div>
          <div class="card"><div style="font-size:2rem;color:var(--ok)">✅</div><div style="font-weight:700">${(meFac?.acceptedReportsCount || 0)}</div><div style="color:var(--muted)">Reports</div></div>
        </div>
      `;
    }
    // recent updates
    const updates = $("#recentUpdates");
    if (updates) {
      let html = "<h3>Recent Campus Updates</h3>";
      if (!recentReports.length) html += "<p class='muted'>No recent updates.</p>";
      else {
        html += "<ul style='margin:4px 0 0;padding:0'>";
        recentReports.slice(0, 5).forEach(r => {
          const confClass = r.confidence === "HIGH" ? "bg-ok" : r.confidence === "MEDIUM" ? "bg-warn" : "bg-bad";
          html += `<li style="margin:4px 0;padding:4px 8px;background:var(--card2);border-radius:var(--radius)"><span style="color:var(--accent)">${r.faculty}</span> at <span style="color:var(--muted)">${r.location}</span> (${r.status})</li>`;
        });
        html += "</ul>";
      }
      updates.innerHTML = html;
    }
    // pinned announcements banner
    fetch("/api/announcements", { headers: state.token ? { Authorization: "Bearer " + state.token } : {} }).then(r=>r.json()).then(anns => {
      const pinned = (anns||[]).filter(a=>a.pinned);
      const hb = $("#homeBanner");
      if (hb && pinned.length) {
        hb.innerHTML = pinned.map(a => `
          <div class="card" style="margin-bottom:8px;border:1px solid var(--gold);background:linear-gradient(135deg,var(--card),#1a1a0e)">
            <div style="font-weight:700;color:var(--gold)">📌 ${a.title}</div>
            ${a.image_url ? `<img src="${a.image_url}" style="max-width:100%;border-radius:6px;margin-top:6px" />` : ''}
            <p style="margin:4px 0 0;color:var(--muted);font-size:.85rem">${a.body || ''}</p>
          </div>`).join("");
      }
    }).catch(()=>{});
  });
}

/* ── MAP SVG ──────────────────────────────────────────────────────────── */
function locCategory(l) {
  const name = (l.name || "").toLowerCase();
  if (name.includes("ground") || name.includes("court") || name.includes("cricket")) return "sports";
  if (l.kind === "building") return "blocks";
  return "facilities";
}
async function renderMapSVG() {
  const map = $("#map");
  if (!map) return;
  let locs = [];
  let facs = [];
  try { locs = await api("/api/locations"); } catch (e) { locs = []; }
  try { facs = await api("/api/faculty"); } catch (e) { facs = []; }
  const filter = state.mapFilter || "all";
  const visibleLocs = filter === "all" ? locs : locs.filter(l => locCategory(l) === filter);
  const locById = new Map(locs.map(l => [l.id, l]));
  const visibleIds = new Set(visibleLocs.map(l => l.id));
  // Invisible hotspots keep building detail reachable without drawing over the image
  const hotspots = visibleLocs.map(l => `
    <rect class="hotspot" data-id="${l.id}" data-name="${l.name}" x="${l.x}" y="${l.y}" width="${l.w}" height="${l.h}" fill="rgba(225,6,19,0.05)" style="cursor:pointer;pointer-events:all" onclick="showMapDetail('${l.id}','${l.name.replace(/'/g,"\\'")}')" />`).join("");
  // faculty pins overlaid on the image
  const pins = facs.map(f => {
    const lr = f.last_report || {};
    const loc = locById.get(lr.location_id);
    if (!loc || !visibleIds.has(loc.id)) return "";
    const cx = loc.x + loc.w/2;
    const cy = loc.y + loc.h/2;
    return `<g class="pin" data-faculty="${f.id}" style="pointer-events:all;cursor:pointer" onclick="event.stopPropagation();showFacultyProfile(${f.id})"><circle cx="${cx}" cy="${cy}" r="11" fill="var(--accent)" stroke="#fff" stroke-width="2" /><text x="${cx}" y="${cy+4}" class="pinc" text-anchor="middle" font-size="10" fill="#fff">${f.id}</text></g>`;
  }).join("");
  map.innerHTML = `
    <svg viewBox="0 0 931 1186" preserveAspectRatio="xMidYMid meet" style="width:100%;height:100%;background:transparent;pointer-events:all;">
      <g style="pointer-events:all">
        ${hotspots}
        ${pins}
      </g>
    </svg>`;
  // Re-bind click handlers (hotspots + pins)
  document.querySelectorAll("#map .hotspot").forEach(g => {
    g.addEventListener("click", async () => {
      const id = g.getAttribute("data-id");
      const name = g.getAttribute("data-name");
      await showMapDetail(id, name);
    });
  });
  document.querySelectorAll("#map .pin").forEach(p => {
    p.addEventListener("click", (e) => {
      e.stopPropagation();
      const fid = p.getAttribute("data-faculty");
      showFacultyProfile(Number(fid));
    });
  });
}

/* ── BUILDING CONTENT ──────────────────────────────────────────────── */
function loadBuildingContent(buildingId) {
  fetch("/buildings/" + buildingId).then(r => r.json()).then(b => {
    const content = $("#buildingContent");
    if (!content) return;
    if (b.id === "admin") {
      content.innerHTML = `
        <div class="grid grid-2" style="gap:12px;margin-top:12px">
          <div>
            <h3>Departments</h3>
            <ul style="margin:4px 0 0;padding:0">
              <li>Principal Office</li>
              <li>Registrar Office</li>
              <li>Academic Section</li>
              <li>Examination Cell</li>
              <li>Accounts Section</li>
            </ul>
          </div>
          <div>
            <h3>Faculty</h3>
            <ul style="margin:4px 0 0;padding:0">
              <li>Dr. S. Karthikeyan, HOD - Robotics & AI</li>
              <br/>
              <li>Mrs. A. Gowri, Asst. Professor - R&AI</li>
            </ul>
          </div>
        </div>
        <button class="btn" style="width:100%">Navigate on Map</button>
      `;
    }
  });
}

/* ── FACULTY DIRECTORY ──────────────────────────────────────────────── */
function renderFacultyList() {
  fetch("/api/faculty").then(r => r.json()).then(fac => {
    const list = $("#facList");
    if (!list) return;
    let html = "";
    fac.forEach(f => {
      const lr = f.last_report || {};
      const statusClass = lr.status || "UNCONFIRMED";
      const isOnCampus = statusClass === "HIGH" || statusClass === "MEDIUM";
      const statusText = isOnCampus ? "On Campus" : (lr.location_name ? `Last seen: ${lr.location_name} ${lr.age_min ? lr.age_min + " min ago" : ""}` : "No recent report");
      const dotColor = isOnCampus ? "#22C55E" : "#F59E0B";
      html += `
        <div class="card" style="padding:12px;margin:8px 0;display:flex;align-items:center;gap:12px;cursor:pointer" onclick="showFacultyProfile(${f.id})">
          <div style="width:44px;height:44px;border-radius:50%;background:var(--card2);overflow:hidden;flex-shrink:0"><img src="/static/images/default-avatar.png" style="width:100%;height:100%;object-fit:cover" alt="${f.name}"/></div>
          <div style="flex:1">
            <div style="font-weight:600;color:var(--text)">${f.name}</div>
            <div style="color:var(--muted);font-size:.85rem">${f.designation} · ${f.department}</div>
            <div style="color:var(--muted);font-size:.8rem;margin-top:2px;display:flex;align-items:center;gap:6px"><span style="width:8px;height:8px;border-radius:50%;background:${dotColor};display:inline-block"></span>${statusText}</div>
          </div>
          <span style="color:var(--muted)">›</span>
        </div>
      `;
    });
    list.innerHTML = html || "<p class='muted'>No faculty found.</p>";
  });
}

function filterFaculty() {
  const q = $("#facSearch").value.trim().toLowerCase();
  const activeChip = document.querySelector("#deptChips .chip.active");
  const dept = activeChip ? activeChip.value : "";
  renderFacultyListFilter(q, dept);
}
function renderFacultyListFilter(q, dept) {
  // This would filter based on query and department
  renderFacultyList();
}

/* ── REWARDS / CREDITS LOGIC ────────────────────────────────────────── */
async function awardCredits(amount, reason) {
  // Balance is authoritative on the backend; refresh after any award.
  await loadPoints();
  toast(`+${amount} ${reason}`);
}

// Daily login bonus (server-side dedup)
async function awardDailyLogin() {
  try {
    const data = await api("/api/me/daily-login", { method: "POST" });
    state.credits = data.points;
    state.tokens = data.tokens;
    renderCredits();
    if (data.awarded) toast("+2 Credits for daily login!");
  } catch (e) {
    // fallback to local tracking if endpoint unavailable
    const lastLogin = localStorage.getItem("lastLoginDate");
    const today = new Date().toISOString().split("T")[0];
    if (lastLogin !== today) {
      state.credits += 5;
      renderCredits();
      localStorage.setItem("lastLoginDate", today);
             toast("+2 Credits for daily login!");
    }
  }
}

/* ── LEADERBOARD ────────────────────────────────────────────────────── */
function loadLeaderboard(period) {
  let url = "/api/leaderboard";
  if (period === "week") { const d = new Date(Date.now() - 7*24*60*60*1000); url += "?since=" + encodeURIComponent(d.toISOString()); }
  else if (period === "month") { const d = new Date(Date.now() - 30*24*60*60*1000); url += "?since=" + encodeURIComponent(d.toISOString()); }
  fetch(url).then(r => r.json()).then(data => {
    const body = $("#lbBody");
    if (!body) return;
    const rows = Array.isArray(data) ? data : [];
    let html = "";
    if (rows.length >= 3) {
      const medals = ["🥈", "👑", "🥉"];
      const borders = ["#C0C0C0", "var(--gold)", "#CD7F32"];
      const sizes = [64, 80, 64];
      html += `<div style="display:flex;justify-content:center;align-items:flex-end;gap:12px;margin:16px 0 24px">`;
      [1, 0, 2].forEach(idx => {
        const r = rows[idx];
        const you = state.user && r.user_id === state.user.id ? " (You)" : "";
        html += `
          <div style="text-align:center;flex:1">
            <div style="width:${sizes[idx]}px;height:${sizes[idx]}px;border-radius:50%;background:var(--card2);margin:0 auto 6px;overflow:hidden;border:3px solid ${borders[idx]}"><img src="/static/images/default-avatar.png" style="width:100%;height:100%;object-fit:cover"/></div>
            <div style="font-size:1.1rem">${medals[idx]}</div>
            <div style="font-size:.85rem;font-weight:600">${r.name}${you}</div>
            <div style="color:var(--gold);font-size:.8rem">${r.points} Credits</div>
          </div>`;
      });
      html += `</div>`;
    }
    rows.slice(3).forEach((r, i) => {
      const you = state.user && r.user_id === state.user.id ? " (You)" : "";
      html += `<div class="card" style="padding:10px 12px;margin:6px 0;display:flex;align-items:center;gap:12px">
        <div style="width:28px;height:28px;border-radius:50%;background:var(--card2);display:flex;align-items:center;justify-content:center;font-weight:700;font-size:.85rem">${r.rank}</div>
        <div style="width:36px;height:36px;border-radius:50%;background:var(--card2);overflow:hidden"><img src="/static/images/default-avatar.png" style="width:100%;height:100%;object-fit:cover"/></div>
        <div style="flex:1;font-weight:600">${r.name}${you}</div>
        <div style="color:var(--gold);font-weight:700">${r.points}</div>
      </div>`;
    });
    if (!rows.length) html = "<p class='muted'>No leaderboard data yet.</p>";
    body.innerHTML = html;
  }).catch(() => { const b = $("#lbBody"); if (b) b.innerHTML = "<p class='muted'>Could not load leaderboard.</p>"; });
}

/* ── MISSING HELPERS ─────────────────────────────────────────────────── */
async function afterLogin(user) {
  state.user = user;
  await loadPoints();
  renderCredits();
  renderUserbar();
  await awardDailyLogin();
}
function showAuth(mode) { if (mode === "register") showRegister(); else showLogin(); }
async function showForgot() {
  const email = prompt("Enter your registered email:");
  if (!email) return;
  try {
    const d = await api("/api/forgot-password?email=" + encodeURIComponent(email.trim()));
    const token = d.reset_token;
    if (!token) { toast("If the email exists, a reset link was sent"); return; }
    const np = prompt("Reset token (demo): " + token + "\nNew password:");
    if (!np) return;
    await api("/api/reset-password?token=" + encodeURIComponent(token) + "&new_password=" + encodeURIComponent(np));
    toast("Password reset. Please log in.");
  } catch (e) { toast("Failed: " + e.message); }
}
function signInGoogle() { toast("Google sign-in not configured"); }
function toggleAdmin() { navigate('mapEditor'); }
function toggleFacultyPanel() {}
async function handleReportSubmit(e) {
  e.preventDefault();
  if (!state.reportFaculty) { toast("Select a faculty first"); return; }
  const loc = $("#rLoc").value;
  const _rw = $("#rWhen");
  const mins = _rw ? parseInt(_rw.value || "0", 10) : 0;
  const note = $("#rNote") ? $("#rNote").value.trim() : "";
  try {
    const data = await api("/api/reports", { method: "POST", body: JSON.stringify({ faculty_id: state.reportFaculty.id, location_id: parseInt(loc, 10), minutes_ago: mins, note: note || null }) });
    await awardCredits(10, "Report submitted");
    toast("Report submitted");
    navigate("home");
  } catch (err) {
    toast(err.message);
  }
}
function tabSelect(t) {}
function tabLb(p) {
  document.querySelectorAll(".tab").forEach(t => t.classList.remove("active"));
  const labels = { week: "This Week", month: "This Month", overall: "Overall" };
  document.querySelectorAll(".tab").forEach(t => { if (t.textContent.trim() === labels[p]) t.classList.add("active"); });
  loadLeaderboard(p);
}
function setMapFilter(cat) {
  state.mapFilter = cat;
  const chips = document.querySelectorAll("#mapChips .chip");
  chips.forEach(c => {
    if (c.getAttribute("data-cat") === cat) {
      c.classList.add("active"); c.style.background = "var(--accent)"; c.style.color = "#fff"; c.style.borderColor = "var(--accent)";
    } else {
      c.classList.remove("active"); c.style.background = ""; c.style.color = ""; c.style.borderColor = "";
    }
  });
  renderMapSVG();
}
function zoomIn() {}
function zoomOut() {}
function locateMe() {}
async function viewOnMap(locId) {
  navigate("map");
  if (!locId) return;
  await new Promise(r => setTimeout(r, 120));
  try {
    const locs = await api("/api/locations");
    const loc = locs.find(l => l.id === locId);
    if (loc) await showMapDetail(loc.id, loc.name);
  } catch (e) {}
}
function contactFaculty(kind) { toast(kind + " not available in demo"); }
function doLogoutSafe() { doLogout(); }

/* ── INIT ─────────────────────────────────────────────────────────────── */
(async function init() {
  // Check for existing token
  const savedToken = localStorage.getItem("st_token");
  if (savedToken) {
    try {
      state.token = savedToken;
      state.user = await api("/api/me");
      await loadPoints();
      renderCredits();
      renderUserbar();
      if (state.user.role === "faculty") {
        navigate("facultyProfile");
      } else {
        navigate("home");
      }
    } catch (err) {
      localStorage.removeItem("st_token");
      init();
    }
  } else {
    // Show splash first, then login
    showSplash();
  }
})();