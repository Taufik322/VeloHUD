const ARC_MAX = 197.92;
const ARC_CIRC = 263.89;
const MAX_PTS = 35;

// DOM cache & memoization maps (0 redundant DOM writes = 0 unnecessary Safari repaints)
const _el = Object.create(null);
const _txt = Object.create(null);
const _cls = Object.create(null);
const _sty = Object.create(null);
const _cnt = Object.create(null);
const _vis = Object.create(null);
const _initedTpl = Object.create(null);

function $(id) {
  let e = _el[id];
  if (e === undefined) e = _el[id] = document.getElementById(id);
  return e;
}
function setTxt(id, val) {
  if (_txt[id] === val) return;
  const e = $(id);
  if (!e) return;
  _txt[id] = val;
  e.textContent = val;
}
function setCls(id, cls) {
  if (_cls[id] === cls) return;
  const e = $(id);
  if (!e) return;
  _cls[id] = cls;
  e.className = cls;
}
function setSty(id, prop, val) {
  const k = id + ":" + prop;
  if (_sty[k] === val) return;
  const e = $(id);
  if (!e) return;
  _sty[k] = val;
  e.style[prop] = val;
}

// Lazy-init extra template DOM only when that template is active (keeps DOM small on iPhone X)
function ensureTemplateInit(tpl) {
  if ((tpl === "flat" || tpl === "cyber" || tpl === "retro") && !_initedTpl.segs) {
    _initedTpl.segs = true;
    ["gpuSegs", "cpuSegs"].forEach(id => {
      const el = $(id);
      if (el) el.innerHTML = Array.from({ length: 20 }, () => '<div class="seg"></div>').join("");
    });
  } else if (tpl === "vumeter" && !_initedTpl.vu) {
    _initedTpl.vu = true;
    ["gpuVuTempLeds", "gpuVuLoadLeds", "cpuVuTempLeds", "cpuVuLoadLeds"].forEach(id => {
      const el = $(id);
      if (el) el.innerHTML = Array.from({ length: 12 }, () => '<div class="vu-led"></div>').join("");
    });
  } else if (tpl === "dotmatrix" && !_initedTpl.dots) {
    _initedTpl.dots = true;
    ["gpuDotGrid", "cpuDotGrid"].forEach(id => {
      const el = $(id);
      if (el) el.innerHTML = Array.from({ length: 45 }, () => '<div class="dm-dot"></div>').join("");
    });
  } else if (tpl === "tacho" && !_initedTpl.tacho) {
    _initedTpl.tacho = true;
    const makeDial = (svgId, needleId, accentVar) => {
      const svg = $(svgId);
      if (!svg) return;
      let ticks = "";
      for (let i = 0; i <= 20; i++) {
        const deg = -120 + i * 12, maj = i % 4 === 0, red = i >= 16;
        const r1 = maj ? 70 : 76, r2 = 86, rad = (deg - 90) * Math.PI / 180;
        const x1 = (100 + r1 * Math.cos(rad)).toFixed(1), y1 = (100 + r1 * Math.sin(rad)).toFixed(1);
        const x2 = (100 + r2 * Math.cos(rad)).toFixed(1), y2 = (100 + r2 * Math.sin(rad)).toFixed(1);
        ticks += `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${red ? '#ff3b30' : (maj ? '#fff' : '#3a4254')}" stroke-width="${maj ? 2.6 : 1.3}" stroke-linecap="round"/>`;
      }
      svg.innerHTML = `<circle cx="100" cy="100" r="89" fill="none" stroke="#181c26" stroke-width="2"/>${ticks}
        <g class="tacho-needle" id="${needleId}" style="transform:rotate(-120deg);">
          <polygon points="97,104 103,104 100.8,24 99.2,24" fill="var(${accentVar})"/>
          <circle cx="100" cy="100" r="7" fill="#181c26" stroke="var(${accentVar})" stroke-width="2.5"/>
        </g>`;
      _el[needleId] = document.getElementById(needleId);
    };
    makeDial("gpuTachoSvg", "gpuNeedle", "--red");
    makeDial("cpuTachoSvg", "cpuNeedle", "--cyan");
  }
}

function setSegs(id, pct) {
  const lit = Math.round((Math.max(0, Math.min(100, pct)) / 100) * 20);
  if (_cnt[id] === lit) return;
  const el = $(id);
  if (!el || el.children.length < 20) return;
  _cnt[id] = lit;
  for (let i = 0; i < 20; i++) el.children[i].className = i < lit ? (i >= 17 ? "seg hot" : "seg on") : "seg";
}
function setDots(id, pct) {
  const lit = Math.round((Math.max(0, Math.min(100, pct)) / 100) * 45);
  if (_cnt[id] === lit) return;
  const el = $(id);
  if (!el || el.children.length < 45) return;
  _cnt[id] = lit;
  for (let i = 0; i < 45; i++) el.children[i].className = i < lit ? (i >= 36 ? "dm-dot hi" : "dm-dot on") : "dm-dot";
}
function setVu(id, pct) {
  const lit = Math.round((Math.max(0, Math.min(100, pct)) / 100) * 12);
  if (_cnt[id] === lit) return;
  const el = $(id);
  if (!el || el.children.length < 12) return;
  _cnt[id] = lit;
  for (let i = 0; i < 12; i++) {
    el.children[i].className = i < lit ? (i >= 10 ? "vu-led r" : (i >= 7 ? "vu-led y" : "vu-led g")) : "vu-led";
  }
}

const hist = { gpu: [], cpu: [], ram: [], netDown: [], netUp: [], d0W: [], d0R: [], d1W: [], d1R: [] };
const API_URL = "/api/metrics";
const SETTINGS_URL = "/api/settings";
const FAN_URL = "/api/fan";
const PWR_URL = "/api/power";
const LAUNCH_URL = "/api/launch";
const ICON_URL = "/api/icon?id=";

const SC_ICONS = {
  globe: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/></svg>',
  code: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/></svg>',
  music: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/></svg>',
  game: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="6" width="20" height="12" rx="4"/><line x1="6" y1="12" x2="10" y2="12"/><line x1="8" y1="10" x2="8" y2="14"/><circle cx="15.5" cy="11" r="1"/><circle cx="17.5" cy="13" r="1"/></svg>',
  folder: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/></svg>',
  terminal: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><polyline points="4 17 10 11 4 5"/><line x1="12" y1="19" x2="20" y2="19"/></svg>',
  video: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><polygon points="5 3 19 12 5 21 5 3"/></svg>',
  app: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></svg>',
};

let lastScSig = "";
function renderShortcuts(list) {
  if (!Array.isArray(list)) return;
  const sig = JSON.stringify(list);
  if (sig === lastScSig) return;
  lastScSig = sig;
  const pager = $("scPager");
  const dots = $("scDots");
  if (!pager) return;

  const activePages = Array.from(new Set(list.map(s => Number(s.page) || 0))).sort((a, b) => a - b);
  if (!activePages.length) activePages.push(0);
  const totalPages = activePages.length;

  const renderTile = (s, i) => {
    const useCustom = s.icon === "custom" && !!s.custom_icon;
    const useAuto = !s.icon || s.icon === "auto";
    const useImg = useCustom || useAuto;
    const ico = SC_ICONS[s.icon] || SC_ICONS.app;
    const col = s.color || "#00e5ff";
    const safeId = String(s.id || "").replace(/'/g, "");
    const safeName = String(s.name || "App").replace(/</g, "&lt;");
    const sx = s.x != null ? s.x : (i % 4) * 3;
    const sy = s.y != null ? s.y : Math.min(3, Math.floor(i / 4) * 3);
    const sw = s.w || 3;
    const sh = s.h || 3;
    const px = s.px != null ? s.px : (i % 3) * 2;
    const py = s.py != null ? s.py : Math.min(10, Math.floor(i / 3) * 2);
    const pw = s.pw || 2;
    const ph = s.ph || 2;
    const hasBg = !!(s.bg_enabled && s.bg_image);
    const hasAmb = !hasBg && !!s.ambient_bg;
    const posCls = s.icon_pos && s.icon_pos !== "center" ? ` pos-${s.icon_pos}` : "";
    const blurPx = Number(s.bg_blur) || 0;
    const blurSty = blurPx ? ` style="filter:blur(${blurPx}px);transform:scale(1.1);"` : "";
    const icoSrc = useCustom ? s.custom_icon : `${ICON_URL}${encodeURIComponent(safeId)}&icv=2&v=${encodeURIComponent(s.target || '')}`;
    const bgHtml = hasBg
      ? `<img class="sc-bg-img" decoding="async" src="${s.bg_image}" alt=""${blurSty} /><div class="sc-bg-shade"></div>`
      : (hasAmb && useImg ? `<img class="sc-ambient-img" decoding="async" src="${icoSrc}" alt="" onerror="this.style.display='none'" />` : "");
    const imgHtml = useImg
      ? `<img class="sc-img" decoding="async" src="${icoSrc}" alt="" onerror="this.style.display='none';this.nextElementSibling.style.display='flex';" /><div class="sc-ico" style="display:none;">${ico}</div>`
      : `<div class="sc-ico">${ico}</div>`;
    const hideLbl = !!s.hide_label;
    const icoScale = ((Number(s.icon_scale) || 100) / 100).toFixed(2);
    const fntScale = ((Number(s.font_scale) || 100) / 100).toFixed(2);
    const bgDim = ((s.bg_dim != null ? Number(s.bg_dim) : 35) / 100).toFixed(2);
    let ambHash = i * 7;
    for (let k = 0; k < safeId.length; k++) ambHash = (ambHash * 31 + safeId.charCodeAt(k)) & 255;
    const ambCls = hasAmb ? ` has-ambient amb-v${ambHash % 6}` : "";
    return `<button type="button" class="sc-tile${hasBg ? ' has-bg' : ''}${ambCls}${hideLbl ? ' no-label' : ''}${posCls}" style="--sc:${col};--sx:${sx + 1} / span ${sw};--sy:${sy + 1} / span ${sh};--psx:${px + 1} / span ${pw};--psy:${py + 1} / span ${ph};--is:${icoScale};--fs:${fntScale};--bg-dim:${bgDim};" onclick="launchShortcut('${safeId}', this)">
      ${bgHtml}
      <span class="sc-ripple"></span>
      <span class="sc-badge"><span class="sc-badge-pill"></span></span>
      ${imgHtml}
      ${hideLbl ? '' : `<span class="sc-name">${safeName}</span>`}
    </button>`;
  };

  const prevScroll = pager.scrollLeft;
  const prevIdx = pager.clientWidth > 0 ? Math.round(prevScroll / pager.clientWidth) : 0;
  let slidesHtml = "";
  activePages.forEach(p => {
    const items = list.filter(s => (Number(s.page) || 0) === p);
    slidesHtml += `<div class="sc-slide"><div class="sc-grid">${items.map((s, idx) => renderTile(s, idx)).join("")}</div></div>`;
  });
  pager.innerHTML = slidesHtml;
  const activeIdx = Math.min(prevIdx, totalPages - 1);
  if (activeIdx > 0 && pager.clientWidth > 0) pager.scrollLeft = activeIdx * pager.clientWidth;

  if (dots) {
    if (totalPages > 1) {
      dots.style.display = "flex";
      dots.innerHTML = Array.from({ length: totalPages }, (_, p) =>
        `<button type="button" class="sc-dot${p === activeIdx ? ' active' : ''}" onclick="jumpScPage(${p})"></button>`
      ).join("");
    } else {
      dots.style.display = "none";
      dots.innerHTML = "";
    }
  }
}

function jumpScPage(p) {
  const pager = $("scPager");
  if (!pager) return;
  pager.scrollTo({ left: p * pager.clientWidth, behavior: "smooth" });
}

const _scPagerEl = document.getElementById("scPager");
if (_scPagerEl) {
  let _scScrollT = null;
  _scPagerEl.addEventListener("scroll", () => {
    if (_scScrollT) clearTimeout(_scScrollT);
    _scScrollT = setTimeout(() => {
      const idx = Math.round(_scPagerEl.scrollLeft / Math.max(1, _scPagerEl.clientWidth));
      const dots = document.querySelectorAll("#scDots .sc-dot");
      dots.forEach((d, i) => d.classList.toggle("active", i === idx));
    }, 100);
  }, { passive: true });
}

async function launchShortcut(id, btn) {
  const pill = btn ? btn.querySelector(".sc-badge-pill") : null;
  if (btn) {
    if (btn._t) clearTimeout(btn._t);
    btn.classList.remove("sc-ok", "sc-err");
    void btn.offsetWidth;
    btn.classList.add("sc-busy");
  }
  try {
    const res = await fetch(LAUNCH_URL, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id }) });
    const j = await res.json();
    if (j && j.ok) {
      if (btn) { btn.classList.remove("sc-busy"); btn.classList.add("sc-ok"); if (pill) pill.textContent = "✓ OPENED"; }
    } else {
      if (btn) { btn.classList.remove("sc-busy"); btn.classList.add("sc-err"); if (pill) pill.textContent = "✕ FAILED"; }
    }
  } catch (e) {
    if (btn) { btn.classList.remove("sc-busy"); btn.classList.add("sc-err"); if (pill) pill.textContent = "✕ OFFLINE"; }
  }
  if (btn) {
    btn._t = setTimeout(() => { btn.classList.remove("sc-busy", "sc-ok", "sc-err"); }, 950);
  }
}

function renderPowerCard(plan) {
  const p = plan || "balanced";
  const lbl = p === "ultimate" ? "ULTIMATE" : (p === "minimal" ? "MINIMAL" : "BALANCED");
  const col = p === "ultimate" ? "#ffb300" : (p === "minimal" ? "#34d399" : "#00e5ff");
  setTxt("powerBadge", lbl);
  setSty("powerBadge", "color", col);
  setCls("pwrMinBtn", p === "minimal" ? "fan-tile active-silent" : "fan-tile");
  setCls("pwrBalBtn", p === "balanced" ? "fan-tile active-bal" : "fan-tile");
  setCls("pwrUltBtn", p === "ultimate" ? "fan-tile active-ult" : "fan-tile");
}

let pwrLockUntil = 0, pwrReqSeq = 0;
async function setPowerPlan(plan) {
  const seq = ++pwrReqSeq;
  pwrLockUntil = Date.now() + 3000;
  renderPowerCard(plan);
  try {
    const res = await fetch(PWR_URL, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ plan }) });
    const j = await res.json();
    if (seq === pwrReqSeq && j && j.power_plan) {
      pwrLockUntil = Date.now() + 1500;
      renderPowerCard(j.power_plan);
    }
  } catch (e) { }
}

function renderFanCard(mode) {
  const m = mode || "balanced";
  const lbl = m === "turbo" ? "TURBO" : (m === "silent" ? "SILENT" : "BALANCED");
  const col = m === "turbo" ? "#ff4d4f" : (m === "silent" ? "#34d399" : "#00e5ff");
  setTxt("fanModeBadge", lbl);
  setSty("fanModeBadge", "color", col);
  setCls("fanSilentBtn", m === "silent" ? "fan-tile active-silent" : "fan-tile");
  setCls("fanBalBtn", m === "balanced" ? "fan-tile active-bal" : "fan-tile");
  setCls("fanTurboBtn", m === "turbo" ? "fan-tile active-turbo" : "fan-tile");
}

let fanLockUntil = 0, fanReqSeq = 0;
async function setFanMode(mode) {
  const seq = ++fanReqSeq;
  fanLockUntil = Date.now() + 3000;
  renderFanCard(mode);
  try {
    const res = await fetch(FAN_URL, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ mode }) });
    const j = await res.json();
    if (seq === fanReqSeq && j && j.fan_mode) {
      fanLockUntil = Date.now() + 1500;
      renderFanCard(j.fan_mode);
    }
  } catch (e) { }
}

const CTRL_URL = "/api/control";
let ctrlLockUntil = 0, curVolVal = 50, curBrightVal = 50, curMuted = false, curMicMuted = false, curNightLight = false;

function setMonitorPage(idx) {
  const mp = $("monPager");
  if (!mp) return;
  mp.scrollTo({ left: idx * mp.clientWidth, behavior: "smooth" });
  const dots = document.querySelectorAll("#monDots .mon-dot");
  dots.forEach((d, i) => d.classList.toggle("active", i === idx));
}

(function initMonPager() {
  const mp = $("monPager");
  if (!mp) return;
  mp.addEventListener("scroll", () => {
    const idx = mp.clientWidth > 0 ? Math.round(mp.scrollLeft / mp.clientWidth) : 0;
    document.querySelectorAll("#monDots .mon-dot").forEach((d, i) => d.classList.toggle("active", i === idx));
  }, { passive: true });
})();

function renderControls(c) {
  if (!c) return;
  if (c.volume != null) curVolVal = Math.max(0, Math.min(100, Math.round(c.volume)));
  if (c.muted != null) curMuted = !!c.muted;
  const vTxt = curMuted ? "MUTE" : (curVolVal + "%");
  setTxt("ctrlVolBadge", vTxt);
  setTxt("ctrlVolBig", vTxt);
  setSty("ctrlVolBadge", "color", curMuted ? "#ff3b4e" : "var(--cyan)");
  setCls("ctrlMuteBtn", curMuted ? "cc5-pillar-btn muted" : "cc5-pillar-btn");
  const vf = $("ctrlVolFill");
  if (vf) vf.style.setProperty("--pct", (curMuted ? 0 : curVolVal) + "%");
  setCls("ctrlVolFill", curMuted ? "cc5-pillar-fill is-muted" : "cc5-pillar-fill");
  if (typeof syncPhoneSpeakerVolume === "function") syncPhoneSpeakerVolume();

  if (Array.isArray(c.monitors_brightness)) {
    renderBrightMonBar(c.monitors_brightness);
  }
  if (c.brightness != null || (curBrightMon >= 0 && curMonBrights[curBrightMon] != null)) {
    const bv = (curBrightMon >= 0 && curMonBrights[curBrightMon] != null) ? curMonBrights[curBrightMon] : c.brightness;
    if (bv != null) {
      curBrightVal = Math.max(0, Math.min(100, Math.round(bv)));
      setTxt("ctrlBrightBadge", curBrightVal + "%");
      setTxt("ctrlBrightBig", curBrightVal + "%");
      const bf = $("ctrlBrightFill");
      if (bf) bf.style.setProperty("--pct", curBrightVal + "%");
    }
  }

  if (c.kbd_bl != null) {
    const k = Number(c.kbd_bl);
    const lbls = ["OFF", "LOW", "MED", "MAX"];
    setTxt("ctrlKbdBadge", lbls[k] || "LOW");
    document.querySelectorAll("#ctrlKbdBtns .ctrl-tile").forEach(b => {
      b.classList.toggle("active-kbd", Number(b.dataset.kbd) === k);
    });
  }
  if (c.disp_off != null) {
    const off = !!c.disp_off;
    setCls("ctrlDispBtn", off ? "cc5-key active-kbd" : "cc5-key");
    setTxt("ctrlDispLbl", off ? "WAKE" : "DISP");
  }
  if (c.mic_muted != null) {
    curMicMuted = !!c.mic_muted;
    setCls("ctrlMicBtn", curMicMuted ? "cc5-key is-mic-muted" : "cc5-key");
    setTxt("ctrlMicLbl", curMicMuted ? "MIC OFF" : "MIC");
  }
  if (c.night_light != null) {
    curNightLight = !!c.night_light;
    setCls("ctrlNightBtn", curNightLight ? "cc5-key is-night-on" : "cc5-key");
    setTxt("ctrlNightLbl", curNightLight ? "NIGHT ON" : "NIGHT");
  }
  if (c.virtual_speaker_present && typeof syncVirtualSpeakerFromWindows === "function") {
    syncVirtualSpeakerFromWindows(!!c.virtual_speaker_active);
  }
}

async function sendControl(type, value, cmd) {
  ctrlLockUntil = Date.now() + 2800;
  try {
    const res = await fetch(CTRL_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ type, value, action: cmd || "" }),
    });
    const j = await res.json();
    if (j && j.controls) {
      ctrlLockUntil = Date.now() + 1500;
      renderControls(j.controls);
    }
  } catch (e) { }
}

function onVolSlide(v) {
  ctrlLockUntil = Date.now() + 2500;
  curVolVal = Math.max(0, Math.min(100, Math.round(Number(v) || 0)));
  if (curVolVal > 0) curMuted = false;
  const t = curMuted ? "MUTE" : (curVolVal + "%");
  setTxt("ctrlVolBadge", t);
  setTxt("ctrlVolBig", t);
  const vf = $("ctrlVolFill");
  if (vf) vf.style.setProperty("--pct", (curMuted ? 0 : curVolVal) + "%");
  if (typeof syncPhoneSpeakerVolume === "function") syncPhoneSpeakerVolume();
}
function setVolume(v) {
  const n = Math.max(0, Math.min(100, Math.round(Number(v) || 0)));
  renderControls({ volume: n, muted: n === 0 ? curMuted : false });
  sendControl("volume", n);
}
function stepVolume(d) { setVolume(curVolVal + d); }
function toggleMute() {
  curMuted = !curMuted;
  renderControls({ muted: curMuted });
  sendControl("mute", curMuted);
}
function toggleMicMute() {
  curMicMuted = !curMicMuted;
  renderControls({ mic_muted: curMicMuted });
  sendControl("mic_mute", curMicMuted);
}
function toggleNightLight() {
  curNightLight = !curNightLight;
  renderControls({ night_light: curNightLight });
  sendControl("night_light", curNightLight);
}

/* === PHONE SPEAKER (LIVE WASAPI LOOPBACK -> WEB AUDIO API) === */
let spkrWs = null;
let spkrCtx = null;
let spkrSilentEl = null;
let spkrGainNode = null;
let spkrEqFilters = [];
let spkrLimiter = null;
let spkrActive = false;
let spkrReconTimer = null;
let spkrNextTime = 0;
let spkrRate = 48000;
let spkrCh = 2;
let spkrEqCfg = { enabled: true, gain: 0, bands: [0, 0, 0, 0, 0, 0, 0] };

const _SPKR_EQ_FREQS = [60, 150, 400, 1000, 2400, 6000, 12000];
const _SILENT_WAV_URI = "data:audio/wav;base64,UklGRigAAABXQVZFZm10IBIAAAABAAEARKwAAIhYAQACABAAAABkYXRhAgAAAAEA";

function syncPhoneSpeakerVolume() {
  if (!spkrCtx || !spkrGainNode) return;
  const now = spkrCtx.currentTime;
  const on = spkrEqCfg.enabled !== false;
  const eqGain = on ? Math.pow(10, (Number(spkrEqCfg.gain) || 0) / 20) : 1.0;
  const volFactor = curMuted ? 0 : Math.pow(Math.max(0, Math.min(100, curVolVal)) / 100, 1.5);
  spkrGainNode.gain.setTargetAtTime(eqGain * volFactor, now, 0.015);
}

function applySpeakerEq(eqCfg) {
  if (eqCfg && typeof eqCfg === "object") {
    spkrEqCfg = {
      enabled: eqCfg.enabled !== false,
      gain: Math.max(-6, Math.min(12, Number(eqCfg.gain) || 0)),
      bands: Array.isArray(eqCfg.bands) && eqCfg.bands.length === 7
        ? eqCfg.bands.map(v => Math.max(-12, Math.min(12, Number(v) || 0)))
        : [0, 0, 0, 0, 0, 0, 0],
    };
  }
  if (!spkrCtx || !spkrGainNode) return;
  const now = spkrCtx.currentTime;
  const on = spkrEqCfg.enabled !== false;
  syncPhoneSpeakerVolume();
  for (let i = 0; i < spkrEqFilters.length; i++) {
    const db = on ? (spkrEqCfg.bands[i] || 0) : 0;
    spkrEqFilters[i].gain.setTargetAtTime(db, now, 0.02);
  }
}

function _buildSpeakerGraph(ctx) {
  const gain = ctx.createGain();
  const filters = _SPKR_EQ_FREQS.map((freq, idx) => {
    const f = ctx.createBiquadFilter();
    f.type = idx === 0 ? "lowshelf" : (idx === _SPKR_EQ_FREQS.length - 1 ? "highshelf" : "peaking");
    f.frequency.value = freq;
    f.Q.value = 1.1;
    f.gain.value = 0;
    return f;
  });
  const lim = ctx.createDynamicsCompressor();
  lim.threshold.value = -1.5;
  lim.knee.value = 6;
  lim.ratio.value = 12;
  lim.attack.value = 0.003;
  lim.release.value = 0.08;

  let prev = gain;
  for (const f of filters) {
    prev.connect(f);
    prev = f;
  }
  prev.connect(lim);
  lim.connect(ctx.destination);

  spkrGainNode = gain;
  spkrEqFilters = filters;
  spkrLimiter = lim;
  applySpeakerEq(spkrEqCfg);
}

function _setSpkrUi(on, label) {
  const btn = $("ctrlSpkrBtn");
  const lbl = $("ctrlSpkrLbl");
  if (btn) btn.classList.toggle("is-spkr-on", !!on);
  if (lbl) lbl.textContent = label || (on ? "LIVE" : "SPKR");
}

const _SPKR_PREF_KEY = "velohud_spkr_on";

function _savePref(k, v) {
  try { localStorage.setItem(k, String(v)); } catch {}
}
function _loadPref(k, fb = "") {
  try { const v = localStorage.getItem(k); return v === null ? fb : v; } catch { return fb; }
}

let spkrPendingRestore = false;
let spkrSyncGraceUntil = 0;

function syncVirtualSpeakerFromWindows(winVirtActive) {
  if (_IS_PREVIEW) return;
  if (Date.now() < spkrSyncGraceUntil) return;
  if (winVirtActive) {
    // Windows was switched directly to VeloHUD Speaker -> sync phone button & try auto-start
    if (!spkrActive && !spkrPendingRestore) {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtx) return;
      try {
        togglePhoneSpeaker(true, true);
        if (spkrCtx && spkrCtx.state === "suspended") {
          spkrPendingRestore = true;
          _setSpkrUi(true, "TAP");
          _setSpkrResumePill(true);
          document.addEventListener("click", _onFirstGestureRestore, true);
        }
      } catch {
        spkrPendingRestore = true;
        _setSpkrUi(true, "TAP");
        _setSpkrResumePill(true);
        document.addEventListener("click", _onFirstGestureRestore, true);
      }
    }
  } else {
    // Windows was switched away from VeloHUD Speaker -> turn phone SPKR off cleanly (don't echo back to Windows)
    if (spkrActive || spkrPendingRestore) {
      stopPhoneSpeaker(true, false);
    }
  }
}

function _setSpkrResumePill(show) {
  const pill = $("spkrResumePill");
  if (pill) pill.classList.toggle("show", !!show);
}

function _clearRestoreListeners() {
  spkrPendingRestore = false;
  _setSpkrResumePill(false);
  document.removeEventListener("click", _onFirstGestureRestore, true);
}

function _onFirstGestureRestore(ev) {
  if (!spkrPendingRestore) return;
  if (ev && ev.target && ev.target.closest && ev.target.closest("#ctrlSpkrBtn, #spkrResumePill")) {
    return;
  }
  togglePhoneSpeaker(true);
}

function stopPhoneSpeaker(clearPref = true, syncWindows = true) {
  spkrSyncGraceUntil = Date.now() + 3500;
  _clearRestoreListeners();
  spkrActive = false;
  if (clearPref) _savePref(_SPKR_PREF_KEY, "0");
  if (clearPref && syncWindows && !_IS_PREVIEW) {
    sendControl("virtual_speaker", false);
  }
  clearTimeout(spkrReconTimer);
  spkrReconTimer = null;
  if (spkrWs) {
    try { spkrWs.onclose = null; spkrWs.onerror = null; spkrWs.close(); } catch {}
    spkrWs = null;
  }
  if (spkrCtx) {
    try { spkrCtx.close(); } catch {}
    spkrCtx = null;
  }
  spkrGainNode = null;
  spkrEqFilters = [];
  spkrLimiter = null;
  if (spkrSilentEl) {
    try { spkrSilentEl.pause(); } catch {}
  }
  spkrNextTime = 0;
  _setSpkrUi(false, "SPKR");
}

function _connectSpeakerWs() {
  if (!spkrActive) return;
  if (spkrWs) {
    try { spkrWs.onclose = null; spkrWs.onerror = null; spkrWs.close(); } catch {}
    spkrWs = null;
  }
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  const ws = new WebSocket(`${proto}//${location.host}/api/audio/ws`);
  ws.binaryType = "arraybuffer";
  spkrWs = ws;

  ws.onmessage = (ev) => {
    if (!spkrActive || !spkrCtx) return;
    if (typeof ev.data === "string") {
      try {
        const meta = JSON.parse(ev.data);
        if (meta.ping) return;
        if (meta.error) {
          stopPhoneSpeaker();
          _setSpkrUi(false, "ERR");
          setTimeout(() => { if (!spkrActive) _setSpkrUi(false, "SPKR"); }, 2200);
          return;
        }
        spkrRate = Number(meta.sampleRate) || 48000;
        spkrCh = Math.max(1, Math.min(2, Number(meta.channels) || 2));
        _setSpkrUi(true, "LIVE");
      } catch {}
      return;
    }
    if (spkrCtx.state === "suspended") spkrCtx.resume().catch(() => {});
    if (spkrCtx.state !== "running") return;

    const now = spkrCtx.currentTime;
    // Allow up to 320ms jitter headroom before dropping excess chunks to catch up cleanly
    if (spkrNextTime > now + 0.320) return;

    const i16 = new Int16Array(ev.data);
    const frames = Math.floor(i16.length / spkrCh);
    if (frames <= 0) return;

    const buf = spkrCtx.createBuffer(spkrCh, frames, spkrRate);
    if (spkrCh === 2) {
      const chL = buf.getChannelData(0);
      const chR = buf.getChannelData(1);
      for (let i = 0, j = 0; i < frames; i++, j += 2) {
        chL[i] = i16[j] / 32768;
        chR[i] = i16[j + 1] / 32768;
      }
    } else {
      const ch0 = buf.getChannelData(0);
      for (let i = 0; i < frames; i++) ch0[i] = i16[i] / 32768;
    }

    if (spkrNextTime < now + 0.012) {
      spkrNextTime = now + 0.120;
    }
    const src = spkrCtx.createBufferSource();
    src.buffer = buf;
    src.connect(spkrGainNode || spkrCtx.destination);
    src.start(spkrNextTime);
    spkrNextTime += buf.duration;
  };

  const scheduleReconnect = () => {
    if (!spkrActive) return;
    _setSpkrUi(true, "SYNC…");
    clearTimeout(spkrReconTimer);
    spkrReconTimer = setTimeout(() => {
      if (spkrActive) _connectSpeakerWs();
    }, 650);
  };
  ws.onerror = () => { try { ws.close(); } catch {} };
  ws.onclose = scheduleReconnect;
}

function _unlockIosAudioSession() {
  try {
    if (navigator.audioSession) navigator.audioSession.type = "playback";
  } catch {}
  try {
    if (!spkrSilentEl) {
      spkrSilentEl = new Audio(_SILENT_WAV_URI);
      spkrSilentEl.setAttribute("playsinline", "");
    }
    spkrSilentEl.play().catch(() => {});
  } catch {}
}

function togglePhoneSpeaker(fromRestore = false, fromWinSync = false) {
  if (_IS_PREVIEW) return;
  if (spkrActive && !fromRestore) {
    stopPhoneSpeaker(true, true);
    return;
  }
  spkrSyncGraceUntil = Date.now() + 3500;
  if (!fromWinSync) {
    sendControl("virtual_speaker", true);
  }
  const AudioCtx = window.AudioContext || window.webkitAudioContext;
  if (!AudioCtx) {
    _setSpkrUi(false, "N/A");
    return;
  }
  _clearRestoreListeners();
  _unlockIosAudioSession();
  // Create & resume AudioContext synchronously inside a real click gesture (required by iOS Safari)
  try {
    if (!spkrCtx || spkrCtx.state === "closed") {
      spkrCtx = new AudioCtx({ latencyHint: "interactive" });
      _buildSpeakerGraph(spkrCtx);
    }
    if (spkrCtx.state === "suspended") {
      spkrCtx.resume().then(() => {
        if (spkrActive && spkrCtx && spkrCtx.state === "running") {
          _setSpkrResumePill(false);
          _setSpkrUi(true, "LIVE");
        }
      }).catch(() => {});
    }
  } catch {
    stopPhoneSpeaker(false);
    return;
  }

  spkrActive = true;
  _savePref(_SPKR_PREF_KEY, "1");
  spkrNextTime = 0;
  _setSpkrUi(true, "CONN…");
  _connectSpeakerWs();
}
window.addEventListener("pagehide", () => stopPhoneSpeaker(false));
if (_loadPref(_SPKR_PREF_KEY, "0") === "1") {
  // Show a clean 1-tap resume pill & listen for real clicks (never touchend-on-scroll which iOS rejects)
  spkrPendingRestore = true;
  _setSpkrUi(true, "TAP");
  _setSpkrResumePill(true);
  document.addEventListener("click", _onFirstGestureRestore, true);
}
function openProjectMenu() {
  const ov = $("projectOverlay");
  if (ov) ov.classList.add("show");
}
function closeProjectMenu() {
  const ov = $("projectOverlay");
  if (ov) ov.classList.remove("show");
}
function setProjectMode(mode) {
  closeProjectMenu();
  sendControl("project", mode, mode);
}
function onBrightSlide(v) {
  ctrlLockUntil = Date.now() + 2500;
  curBrightVal = Math.max(0, Math.min(100, Math.round(Number(v) || 0)));
  setTxt("ctrlBrightBadge", curBrightVal + "%");
  setTxt("ctrlBrightBig", curBrightVal + "%");
  const bf = $("ctrlBrightFill");
  if (bf) bf.style.setProperty("--pct", curBrightVal + "%");
}
let curBrightMon = Number(_loadPref("velohud_bright_mon", "-1")); // -1 = ALL, 0 = M1, 1 = M2
if (Number.isNaN(curBrightMon)) curBrightMon = -1;
let curMonBrights = [];

function selectBrightMon(idx) {
  curBrightMon = idx;
  _savePref("velohud_bright_mon", idx);
  const bar = $("brightMonSel");
  if (bar) {
    bar.querySelectorAll(".mon-sel-btn").forEach(b => {
      b.classList.toggle("active", Number(b.dataset.m) === curBrightMon);
    });
  }
  const v = (curBrightMon >= 0 && curMonBrights[curBrightMon] != null) ? curMonBrights[curBrightMon] : curBrightVal;
  curBrightVal = Math.max(0, Math.min(100, Math.round(v)));
  setTxt("ctrlBrightBadge", curBrightVal + "%");
  setTxt("ctrlBrightBig", curBrightVal + "%");
  const bf = $("ctrlBrightFill");
  if (bf) bf.style.setProperty("--pct", curBrightVal + "%");
}

function renderBrightMonBar(arr) {
  if (!Array.isArray(arr)) return;
  curMonBrights = arr.map(v => Math.max(0, Math.min(100, Math.round(v))));
  const bar = $("brightMonSel");
  if (!bar) return;
  if (curMonBrights.length < 2) {
    bar.style.display = "none";
    curBrightMon = -1;
    return;
  }
  bar.style.display = "flex";
  if (bar.dataset.cnt !== String(curMonBrights.length)) {
    bar.dataset.cnt = String(curMonBrights.length);
    let h = `<button type="button" class="mon-sel-btn ${curBrightMon === -1 ? "active" : ""}" data-m="-1" onclick="selectBrightMon(-1)">ALL</button>`;
    for (let i = 0; i < curMonBrights.length; i++) {
      h += `<button type="button" class="mon-sel-btn ${curBrightMon === i ? "active" : ""}" data-m="${i}" onclick="selectBrightMon(${i})">M${i + 1}</button>`;
    }
    bar.innerHTML = h;
  }
}

function setBrightness(v) {
  const n = Math.max(0, Math.min(100, Math.round(Number(v) || 0)));
  curBrightVal = n;
  if (curBrightMon >= 0 && curMonBrights.length > curBrightMon) {
    curMonBrights[curBrightMon] = n;
  } else if (curMonBrights.length) {
    curMonBrights = curMonBrights.map(() => n);
  }
  setTxt("ctrlBrightBadge", n + "%");
  setTxt("ctrlBrightBig", n + "%");
  const bf = $("ctrlBrightFill");
  if (bf) bf.style.setProperty("--pct", n + "%");
  ctrlLockUntil = Date.now() + 2800;
  fetch("/api/control", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ type: "brightness", value: n, monitor: curBrightMon }),
  }).catch(() => { });
}

// Universal Adaptive Horizontal <-> Vertical Touch/Mouse Bar Drag Engine (iOS Safari Safe)
function attachBarDrag(trackId, onSlide, onCommit, onTap) {
  const el = $(trackId);
  if (!el) return;
  const calc = (cx, cy) => {
    const r = el.getBoundingClientRect();
    const raw = r.height > r.width
      ? (r.bottom - cy) / Math.max(1, r.height)
      : (cx - r.left) / Math.max(1, r.width);
    return Math.max(0, Math.min(100, Math.round(raw * 50) * 2));
  };

  // Dedicated iOS Safari Touch Engine (touchmove passive:false reliably blocks .pager vertical scroll)
  el.addEventListener("touchstart", e => {
    if (e.touches.length !== 1) return;
    const t0 = e.touches[0];
    const r = el.getBoundingClientRect();
    const isVertBar = r.height > r.width;
    const sx = t0.clientX, sy = t0.clientY;
    let mode = ""; // "" | "drag" | "scroll"
    let last = calc(sx, sy);
    let holdTimer = null;

    if (!isVertBar) {
      holdTimer = setTimeout(() => {
        if (mode) return;
        mode = "drag";
        el.classList.add("bar-armed");
        onSlide(last);
      }, 180);
    }

    const cleanup = () => {
      if (holdTimer) { clearTimeout(holdTimer); holdTimer = null; }
      el.classList.remove("bar-armed");
      el.removeEventListener("touchmove", onMove);
      el.removeEventListener("touchend", onEnd);
      el.removeEventListener("touchcancel", onCancel);
    };

    const onMove = ev => {
      const t = ev.touches[0];
      if (!t || mode === "scroll") return;
      const dx = Math.abs(t.clientX - sx);
      const dy = Math.abs(t.clientY - sy);
      if (!mode) {
        if (isVertBar) {
          if (dx > 6 && dx > dy * 1.15) { mode = "scroll"; return; }
          if (ev.cancelable) ev.preventDefault();
          if (dy > 4 && dy >= dx) {
            mode = "drag";
            el.classList.add("bar-armed");
            last = calc(t.clientX, t.clientY);
            onSlide(last);
          }
          return;
        } else {
          if (dx > 7 || dy > 7) {
            mode = "scroll";
            if (holdTimer) { clearTimeout(holdTimer); holdTimer = null; }
          }
          return;
        }
      }
      if (mode === "drag") {
        if (ev.cancelable) ev.preventDefault();
        const v = calc(t.clientX, t.clientY);
        if (v !== last) { last = v; onSlide(v); }
      }
    };

    const onEnd = () => {
      const m = mode;
      cleanup();
      if (m === "drag") onCommit(last);
      else if (m === "" && onTap) onTap();
    };

    const onCancel = () => cleanup();

    el.addEventListener("touchmove", onMove, { passive: false });
    el.addEventListener("touchend", onEnd);
    el.addEventListener("touchcancel", onCancel);
  }, { passive: true });

  // Desktop Mouse / Pen Engine
  el.addEventListener("pointerdown", e => {
    if (e.pointerType === "touch") return;
    e.preventDefault();
    const pid = e.pointerId;
    const sx = e.clientX, sy = e.clientY;
    let dragging = !onTap;
    let last = calc(sx, sy);
    try { el.setPointerCapture(pid); } catch (_) { }
    if (dragging) onSlide(last);

    const onMove = ev => {
      if (ev.pointerId !== pid) return;
      if (!dragging && (Math.abs(ev.clientX - sx) > 5 || Math.abs(ev.clientY - sy) > 5)) dragging = true;
      if (dragging) {
        const v = calc(ev.clientX, ev.clientY);
        if (v !== last) { last = v; onSlide(v); }
      }
    };
    const cleanup = () => {
      try { el.releasePointerCapture(pid); } catch (_) { }
      el.removeEventListener("pointermove", onMove);
      el.removeEventListener("pointerup", onEnd);
      el.removeEventListener("pointercancel", onEnd);
    };
    const onEnd = ev => {
      if (ev && ev.pointerId !== pid) return;
      const wasDrag = dragging;
      cleanup();
      if (wasDrag) onCommit(last);
      else if (onTap) onTap();
    };
    el.addEventListener("pointermove", onMove);
    el.addEventListener("pointerup", onEnd);
    el.addEventListener("pointercancel", onEnd);
  });
}
attachBarDrag("ctrlVolTrack", onVolSlide, setVolume, openAudioMixer);
attachBarDrag("ctrlBrightTrack", onBrightSlide, setBrightness);

/* === PER-APP AUDIO MIXER === */
let _mixerTimer = null;
let _mixerDragging = false;

function _syncMixerOrigin() {
  const sheet = $("audioMixerSheet");
  const outSh = $("audioOutputSheet");
  const volEl = $("ctrlVolTrack");
  if (!volEl) return;
  const r = volEl.getBoundingClientRect();
  if (r.width > 0 && r.height > 0) {
    const dx = Math.round((r.left + r.width / 2) - window.innerWidth / 2);
    const dy = Math.round((r.top + r.height / 2) - window.innerHeight / 2);
    if (sheet) {
      sheet.style.setProperty("--mx-dx", dx + "px");
      sheet.style.setProperty("--mx-dy", dy + "px");
    }
    if (outSh) {
      outSh.style.setProperty("--mx-dx", dx + "px");
      outSh.style.setProperty("--mx-dy", dy + "px");
    }
  }
}

function openAudioMixer() {
  const ov = $("audioMixerOverlay");
  if (!ov) return;
  _syncMixerOrigin();
  requestAnimationFrame(() => ov.classList.add("show"));
  fetchAudioSessions();
  if (_mixerTimer) clearInterval(_mixerTimer);
  _mixerTimer = setInterval(() => { if (!_mixerDragging) fetchAudioSessions(); }, 2000);
}

function closeAudioMixer() {
  const ov = $("audioMixerOverlay");
  const sh = $("audioMixerSheet");
  if (sh) sh.classList.remove("picking-output");
  if (ov) {
    _syncMixerOrigin();
    ov.classList.remove("show");
  }
  if (_mixerTimer) { clearInterval(_mixerTimer); _mixerTimer = null; }
}

async function fetchAudioSessions() {
  const list = $("audioMixerList");
  if (!list) return;
  try {
    const r = await fetch("/api/audio/sessions?t=" + Date.now(), { cache: "no-store" });
    const d = await r.json();
    renderAudioOutputs(d && Array.isArray(d.outputs) ? d.outputs : []);
    const sess = (d && Array.isArray(d.sessions)) ? d.sessions : [];
    if (!sess.length) {
      list.dataset.sig = "";
      list.innerHTML = `<div class="mixer-empty">No active audio apps.</div>`;
      return;
    }

    // If same apps are active, update values in-place so app icons never flicker/reload!
    const sig = sess.map(s => s.exe).join("|");
    if (list.dataset.sig === sig && list.querySelectorAll(".vmix-ch").length === sess.length) {
      sess.forEach(s => {
        const ch = Array.from(list.querySelectorAll(".vmix-ch")).find(el => el.dataset.exe === s.exe);
        if (!ch) return;
        ch.classList.toggle("is-muted", !!s.muted);
        ch.dataset.muted = s.muted ? "1" : "0";
        const fill = ch.querySelector(".vmix-fill");
        if (fill) fill.style.setProperty("--pct", (s.muted ? 0 : s.volume) + "%");
        const pctEl = ch.querySelector(".vmix-pct");
        if (pctEl) pctEl.textContent = s.muted ? "MUTE" : s.volume + "%";
      });
      return;
    }
    list.dataset.sig = sig;

    const fallbackSvg = `<svg class="vmix-app-fallback" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/></svg>`;
    list.innerHTML = sess.map(s => {
      const safeExe = String(s.exe || "").replace(/"/g, "&quot;");
      const safeName = String(s.name || s.exe || "App").replace(/</g, "&lt;");
      const ico = s.muted
        ? `<svg class="vmix-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><line x1="23" y1="9" x2="17" y2="15"/><line x1="17" y1="9" x2="23" y2="15"/></svg>`
        : `<svg class="vmix-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/></svg>`;
      const appIconHtml = s.has_icon
        ? `<img class="vmix-app-ico" src="/api/icon?exe=${encodeURIComponent(s.exe)}" alt="" decoding="async" onerror="this.style.display='none';this.nextElementSibling.style.display='block';" />${fallbackSvg.replace('class="vmix-app-fallback"', 'class="vmix-app-fallback" style="display:none;"')}`
        : fallbackSvg;
      return `
        <div class="vmix-ch ${s.muted ? "is-muted" : ""}" data-exe="${safeExe}" data-muted="${s.muted ? "1" : "0"}">
          <div class="vmix-pill">
            <div class="vmix-fill" style="--pct:${s.muted ? 0 : s.volume}%;"></div>
            <span class="vmix-pct">${s.muted ? "MUTE" : s.volume + "%"}</span>
            ${ico}
          </div>
          <div class="vmix-app-meta">
            <div class="vmix-app-badge">${appIconHtml}</div>
            <span class="vmix-name">${safeName}</span>
          </div>
        </div>
      `;
    }).join("");

    // Attach iOS-safe vertical touch + desktop mouse drag (+ short tap to mute/unmute)
    list.querySelectorAll(".vmix-pill").forEach(pill => {
      const ch = pill.closest(".vmix-ch");
      const exe = ch.dataset.exe;
      const fill = pill.querySelector(".vmix-fill");
      const pctEl = ch.querySelector(".vmix-pct");
      const calcV = cy => {
        const r = pill.getBoundingClientRect();
        const raw = (r.bottom - cy) / Math.max(1, r.height);
        return Math.max(0, Math.min(100, Math.round(raw * 50) * 2));
      };
      const applyV = v => {
        ch.classList.remove("is-muted");
        ch.dataset.muted = "0";
        fill.style.setProperty("--pct", v + "%");
        pctEl.textContent = v + "%";
        setAppVolume(exe, v);
      };

      // iOS Safari Touch Engine
      pill.addEventListener("touchstart", e => {
        if (e.touches.length !== 1) return;
        const t0 = e.touches[0];
        const sx = t0.clientX, sy = t0.clientY;
        let mode = "";
        let last = calcV(sy);
        const onMove = ev => {
          const t = ev.touches[0];
          if (!t || mode === "scroll") return;
          const dx = Math.abs(t.clientX - sx);
          const dy = Math.abs(t.clientY - sy);
          if (!mode) {
            if (dx > 6 && dx > dy * 1.15) { mode = "scroll"; return; }
            if (ev.cancelable) ev.preventDefault();
            if (dy > 4 && dy >= dx) {
              mode = "drag";
              _mixerDragging = true;
              last = calcV(t.clientY);
              applyV(last);
            }
            return;
          }
          if (mode === "drag") {
            if (ev.cancelable) ev.preventDefault();
            const v = calcV(t.clientY);
            if (v !== last) { last = v; applyV(v); }
          }
        };
        const cleanup = () => {
          pill.removeEventListener("touchmove", onMove);
          pill.removeEventListener("touchend", onEnd);
          pill.removeEventListener("touchcancel", onCancel);
          _mixerDragging = false;
        };
        const onEnd = () => {
          const m = mode;
          cleanup();
          if (m === "drag") setAppVolume(exe, last);
          else if (m === "") toggleAppMute(exe, ch.dataset.muted !== "1");
        };
        const onCancel = () => cleanup();
        pill.addEventListener("touchmove", onMove, { passive: false });
        pill.addEventListener("touchend", onEnd);
        pill.addEventListener("touchcancel", onCancel);
      }, { passive: true });

      // Desktop Mouse Engine
      pill.addEventListener("pointerdown", e => {
        if (e.pointerType === "touch") return;
        e.preventDefault();
        const pid = e.pointerId;
        const sy = e.clientY;
        let moved = false;
        let last = calcV(sy);
        _mixerDragging = true;
        try { pill.setPointerCapture(pid); } catch (_) { }
        const onMove = ev => {
          if (ev.pointerId !== pid) return;
          if (!moved && Math.abs(ev.clientY - sy) > 4) moved = true;
          if (moved) {
            const v = calcV(ev.clientY);
            if (v !== last) { last = v; applyV(v); }
          }
        };
        const cleanup = () => {
          try { pill.releasePointerCapture(pid); } catch (_) { }
          pill.removeEventListener("pointermove", onMove);
          pill.removeEventListener("pointerup", onEnd);
          pill.removeEventListener("pointercancel", onEnd);
          _mixerDragging = false;
        };
        const onEnd = ev => {
          if (ev && ev.pointerId !== pid) return;
          const wasMoved = moved;
          cleanup();
          if (wasMoved) setAppVolume(exe, last);
          else toggleAppMute(exe, ch.dataset.muted !== "1");
        };
        pill.addEventListener("pointermove", onMove);
        pill.addEventListener("pointerup", onEnd);
        pill.addEventListener("pointercancel", onEnd);
      });
    });
  } catch (_) {
    list.innerHTML = `<div class="mixer-empty">Failed to load audio mixer.</div>`;
  }
}

let _appVolTimers = {};
function setAppVolume(exe, vol) {
  clearTimeout(_appVolTimers[exe]);
  _appVolTimers[exe] = setTimeout(() => {
    fetch("/api/audio/session", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ exe, volume: vol }),
    }).catch(() => { });
  }, 45);
}

async function toggleAppMute(exe, muted) {
  await fetch("/api/audio/session", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ exe, muted }),
  }).catch(() => { });
  fetchAudioSessions();
}

function renderAudioOutputs(outs) {
  const sh = $("audioOutputSheet");
  const picker = $("audioOutputPicker");
  if (!sh || !picker) return;
  if (!Array.isArray(outs) || outs.length < 2) {
    sh.classList.remove("has-devs");
    picker.innerHTML = "";
    return;
  }
  const sig = outs.map(o => o.id + ":" + (o.active ? 1 : 0)).join("|");
  if (picker.dataset.sig === sig) return;
  picker.dataset.sig = sig;
  sh.classList.add("has-devs");
  const OUT_ICONS = {
    phone: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="2" width="14" height="20" rx="2.5"/><line x1="12" y1="18" x2="12.01" y2="18"/></svg>`,
    headset: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M3 18v-6a9 9 0 0 1 18 0v6"/><path d="M21 19a2 2 0 0 1-2 2h-1a2 2 0 0 1-2-2v-3a2 2 0 0 1 2-2h3zM3 19a2 2 0 0 0 2 2h1a2 2 0 0 0 2-2v-3a2 2 0 0 0-2-2H3z"/></svg>`,
    monitor: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="3" width="20" height="14" rx="2"/><line x1="8" y1="21" x2="16" y2="21"/><line x1="12" y1="17" x2="12" y2="21"/></svg>`,
    bluetooth: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><polyline points="6.5 6.5 17.5 17.5 12 23 12 1 17.5 6.5 6.5 17.5"/></svg>`,
    speaker: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/></svg>`,
  };
  picker.innerHTML = outs.map(o => {
    const safeId = String(o.id || "").replace(/'/g, "\\'").replace(/"/g, "&quot;");
    const safeNm = String(o.name || "Output").replace(/</g, "&lt;");
    const ico = OUT_ICONS[o.kind] || OUT_ICONS.speaker;
    const isVirt = o.is_virtual ? "true" : "false";
    return `<button type="button" class="mixer-out-card${o.active ? " active" : ""}" onclick="setAudioOutput('${safeId}', ${isVirt})">${ico}<span class="mixer-out-card-name">${safeNm}</span></button>`;
  }).join("");
}

async function setAudioOutput(id, isVirtual = false) {
  if (!id) return;
  const picker = $("audioOutputPicker");
  if (picker) picker.dataset.sig = "";
  // Sync phone speaker immediately on the user's tap gesture (works seamlessly on iOS Safari!)
  if (isVirtual) {
    if (!spkrActive) togglePhoneSpeaker(true, true);
  } else {
    if (spkrActive || spkrPendingRestore) stopPhoneSpeaker(true, false);
  }
  spkrSyncGraceUntil = Date.now() + 3500;
  try {
    const res = await fetch("/api/audio/output", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id }),
    });
    const j = await res.json();
    if (j && Array.isArray(j.outputs)) renderAudioOutputs(j.outputs);
  } catch (_) { }
  setTimeout(fetchAudioSessions, 250);
}
function setKbdBl(lvl) {
  renderControls({ kbd_bl: lvl });
  sendControl("kbd_bl", lvl);
}
function sendMedia(act) { sendControl("media", act, act); }
function sendSysAct(act) { sendControl("sys", act, act); }
let pollMs = 1000, pollTimer = null, inFlight = false, warnTemp = 72, hotTemp = 85;
let curRamStyle = "pie", curTpl = "pure";

const THEMES = {
  msi: { red: "#ff1e38", cyan: "#00e5ff", purple: "#b469ff", green: "#00e676", amber: "#ffb300" },
  cyberpunk: { red: "#ff2a85", cyan: "#00f0ff", purple: "#facc15", green: "#39ff14", amber: "#ff7a00" },
  emerald: { red: "#00ffa3", cyan: "#00d4aa", purple: "#a3e635", green: "#38bdf8", amber: "#fbbf24" },
  arctic: { red: "#60a5fa", cyan: "#22d3ee", purple: "#818cf8", green: "#34d399", amber: "#cbd5e1" },
  mono: { red: "#ffffff", cyan: "#e2e8f0", purple: "#cbd5e1", green: "#94a3b8", amber: "#64748b" },
  acidlime: { red: "#c8ff2e", cyan: "#38f2ff", purple: "#ffffff", green: "#c8ff2e", amber: "#ff9f1c" },
};
let curTheme = THEMES.msi;

let lastCfgSig = "";
let lastSettingsRev = -1;
let cachedCfg = null;
let onShortcutsPage = false;

window.addEventListener("resize", () => {
  lastCfgSig = "";
  if (cachedCfg) applySettings(cachedCfg);
});

// Vertical pager: Page 0 (Scroll Up) = Now Playing, Page 1 (Default) = Monitor, Page 2 (Scroll Down) = Shortcuts
if ("scrollRestoration" in history) {
  try { history.scrollRestoration = "manual"; } catch {}
}
const _pager = document.getElementById("pager");
let _curVertPage = 1;

const _IS_PREVIEW_EARLY = new URLSearchParams(window.location.search).get("preview") === "1";

function openNowPlaying() {
  if (_IS_PREVIEW_EARLY) return;
  if (_pager) _pager.scrollTo({ top: 0, behavior: "smooth" });
}
window.openNowPlaying = openNowPlaying;

if (_pager) {
  const snapToMonitor = () => {
    const mon = $("pageMonitor");
    if (!mon) return;
    if (_IS_PREVIEW_EARLY) {
      const np = $("pageNowPlaying");
      if (np) np.style.display = "none";
      const sc = $("pageShortcuts");
      if (sc) sc.style.display = "none";
      _pager.scrollTop = 0;
      _curVertPage = 1;
      document.body.classList.remove("on-np-page");
      return;
    }
    _pager.style.scrollSnapType = "none";
    _pager.scrollTop = mon.offsetTop;
    _curVertPage = 1;
    document.body.classList.remove("on-np-page");
    requestAnimationFrame(() => {
      _pager.scrollTop = mon.offsetTop;
      _pager.style.scrollSnapType = "";
    });
  };
  window._snapToDashboard = snapToMonitor;
  snapToMonitor();
  window.addEventListener("load", snapToMonitor, { once: true });
  window.addEventListener("pageshow", snapToMonitor);
  window.addEventListener("resize", () => {
    if (_IS_PREVIEW_EARLY) snapToMonitor();
  });

  let _scrollT = null;
  _pager.addEventListener("scroll", () => {
    const h = _pager.clientHeight || window.innerHeight || 1;
    const idx = Math.round(_pager.scrollTop / h);
    _curVertPage = idx;
    document.body.classList.toggle("on-np-page", idx === 0);
    if (_scrollT) clearTimeout(_scrollT);
    _scrollT = setTimeout(() => {
      const awayFromMonitor = idx !== 1;
      if (awayFromMonitor !== onShortcutsPage) {
        onShortcutsPage = awayFromMonitor;
        fetchMetrics();
      }
    }, 180);
  }, { passive: true });
}

let settingsInFlight = false;
async function fetchSettingsIfNeeded(rev) {
  if ((rev === lastSettingsRev && cachedCfg) || settingsInFlight) return;
  settingsInFlight = true;
  try {
    const res = await fetch(SETTINGS_URL + (SETTINGS_URL.includes("?") ? "&" : "?") + "t=" + Date.now(), { cache: "no-store" });
    if (!res.ok) return;
    const cfg = await res.json();
    if (cfg && typeof cfg === "object") {
      lastSettingsRev = rev;
      cachedCfg = cfg;
      applySettings(cfg);
    }
  } catch (e) { }
  finally { settingsInFlight = false; }
}

const FALLBACK_LAND = {
  cpu: { x: 0, y: 0, w: 4, h: 6, z: 1 }, gpu: { x: 4, y: 0, w: 4, h: 6, z: 1 }, ram: { x: 8, y: 0, w: 4, h: 2, z: 1 },
  net: { x: 8, y: 2, w: 4, h: 2, z: 1 }, fan: { x: 8, y: 4, w: 2, h: 2, z: 1 }, power: { x: 10, y: 4, w: 2, h: 2, z: 1 },
  fps: { x: 6, y: 0, w: 2, h: 1, z: 10 }, disk0: { x: 8, y: 4, w: 2, h: 2, z: 1 }, disk1: { x: 10, y: 4, w: 2, h: 2, z: 1 },
};
const FALLBACK_PORT = {
  cpu: { x: 0, y: 0, w: 3, h: 5, z: 1 }, gpu: { x: 3, y: 0, w: 3, h: 5, z: 1 }, ram: { x: 0, y: 5, w: 6, h: 3, z: 1 },
  net: { x: 0, y: 8, w: 6, h: 2, z: 1 }, fan: { x: 0, y: 10, w: 3, h: 2, z: 1 }, power: { x: 3, y: 10, w: 3, h: 2, z: 1 },
  fps: { x: 4, y: 0, w: 2, h: 1, z: 10 }, disk0: { x: 0, y: 10, w: 3, h: 2, z: 1 }, disk1: { x: 3, y: 10, w: 3, h: 2, z: 1 },
};

const FALLBACK_CTRL_LAND = {
  media: { x: 0, y: 0, w: 8, h: 2, z: 1 },
  sys: { x: 0, y: 2, w: 8, h: 4, z: 1 },
  kbd: { x: 0, y: 2, w: 4, h: 4, z: 1 },
  brightness: { x: 8, y: 0, w: 2, h: 6, z: 1 },
  volume: { x: 10, y: 0, w: 2, h: 6, z: 1 },
};
const FALLBACK_CTRL_PORT = {
  media: { x: 0, y: 0, w: 6, h: 2, z: 1 },
  kbd: { x: 0, y: 2, w: 2, h: 6, z: 1 },
  brightness: { x: 0, y: 2, w: 3, h: 6, z: 1 },
  volume: { x: 3, y: 2, w: 3, h: 6, z: 1 },
  sys: { x: 0, y: 8, w: 6, h: 4, z: 1 },
};

function applySettings(cfg) {
  if (!cfg) return;
  if (cfg.speaker_eq) applySpeakerEq(cfg.speaker_eq);
  const isLand = window.matchMedia("(orientation: landscape)").matches;
  const sig = (isLand ? "L|" : "P|") + JSON.stringify(cfg);
  if (sig === lastCfgSig) return;
  lastCfgSig = sig;

  const vis = (id, flag, mode = "flex") => {
    const on = flag !== false;
    _vis[id] = on;
    const el = $(id);
    if (el) {
      el.classList.toggle("is-hidden", !on);
      el.style.display = on ? mode : "none";
    }
  };

  vis("gpuPanel", cfg.show_gpu);
  vis("cpuPanel", cfg.show_cpu);
  const showRam = cfg.show_ram !== false;
  const showNet = cfg.show_network !== false;
  const showDisk = cfg.show_storage === true;
  vis("ramPanel", showRam);
  vis("netPanel", showNet);
  vis("fanPanel", cfg.show_fan !== false);
  vis("powerPanel", cfg.show_power !== false);
  vis("fpsPanel", cfg.show_fps === true);
  vis("disk0Panel", showDisk && cfg.show_disk0 !== false);
  vis("disk1Panel", showDisk && cfg.show_disk1 !== false);

  const tpl = cfg.ui_template || "pure";
  curTpl = tpl;
  ensureTemplateInit(tpl);

  const validDevs = ["auto", "iphone16", "iphonex", "tablet"];
  const devModel = validDevs.includes(cfg.device_model) ? cfg.device_model : "auto";
  document.body.classList.toggle("dev-auto", devModel === "auto");
  document.body.classList.toggle("dev-iphonex", devModel === "iphonex");
  document.body.classList.toggle("dev-tablet", devModel === "tablet");
  document.body.dataset.device = devModel;

  const oriKey = isLand ? "landscape" : "portrait";
  const tplLayouts = cfg.layouts_by_template && cfg.layouts_by_template[tpl];
  const activeLayout = (tplLayouts && tplLayouts[oriKey]) || (isLand ? cfg.layout : (cfg.layout_portrait || cfg.layout)) || {};
  const fbMap = isLand ? FALLBACK_LAND : FALLBACK_PORT;
  const place = (id, key) => {
    const el = $(id);
    const b = activeLayout[key] || fbMap[key];
    if (!el || !b) return;
    el.style.gridColumn = `${b.x + 1} / span ${b.w}`;
    el.style.gridRow = `${b.y + 1} / span ${b.h}`;
    const z = Number(b.z) || 1;
    el.style.zIndex = z;
    el.classList.toggle("on-top", z > 1);
  };
  place("cpuPanel", "cpu");
  place("gpuPanel", "gpu");
  place("ramPanel", "ram");
  place("netPanel", "net");
  place("fanPanel", "fan");
  place("powerPanel", "power");
  place("fpsPanel", "fps");
  place("disk0Panel", "disk0");
  place("disk1Panel", "disk1");

  vis("gpu1Name", cfg.show_gpu_name, "inline");
  vis("gpu1Temp", cfg.show_gpu_temp, "inline");
  vis("gpu1Usage", cfg.show_gpu_load, "inline-block");
  vis("gpuCorePill", cfg.show_gpu_clock);
  vis("gpuVramPill", cfg.show_gpu_vram);
  vis("gpuPowerPill", cfg.show_gpu_power);
  vis("gpuMemClkPill", cfg.show_gpu_memclk === true);
  vis("gpuFanPill", cfg.show_gpu_fan === true);
  const anyGpuPill = _vis.gpuCorePill || _vis.gpuVramPill || _vis.gpuPowerPill || _vis.gpuMemClkPill || _vis.gpuFanPill;
  vis("gpuKvStrip", anyGpuPill, "flex");

  vis("cpuTemp", cfg.show_cpu_temp, "inline");
  vis("cpuUsage", cfg.show_cpu_load, "inline-block");
  vis("cpuClockPill", cfg.show_cpu_clock);
  vis("cpuPowerPill", cfg.show_cpu_power);
  vis("ftPill", cfg.show_frametime === true);
  const anyCpuPill = _vis.cpuClockPill || _vis.cpuPowerPill || _vis.ftPill;
  vis("cpuKvStrip", anyCpuPill, "flex");
  vis("cpuCoresStrip", cfg.show_cpu_cores === true, "grid");

  vis("ramTotal", cfg.show_ram_total, "inline");
  vis("ramPieUsed", cfg.show_ram_used, "inline");
  vis("ramPieFree", cfg.show_ram_free, "inline");

  vis("netDownWrap", cfg.show_net_down, "inline");
  vis("netUpWrap", cfg.show_net_up, "inline");
  vis("batVal", cfg.show_battery, "inline");
  const showEx = cfg.show_igpu === true || cfg.show_system_info === true;
  vis("extraSysStrip", showEx);
  vis("igpuTxt", cfg.show_igpu === true, "inline");
  vis("sysInfoTxt", cfg.show_system_info === true, "inline");

  const allG = cfg.show_graphs !== false;
  const gStyle = cfg.gpu_style || "arc";
  const cStyle = cfg.cpu_style || "arc";
  const rStyle = cfg.ram_style || "pie";
  const nStyle = cfg.net_style || "chart";
  const dStyle = cfg.disk_style || "chart";
  curRamStyle = rStyle;

  vis("gpuArcBox", gStyle !== "chart", "flex");
  if ($("gpuPanel")) $("gpuPanel").classList.toggle("mode-chart", gStyle === "chart");
  vis("gpu1Spark", _vis.gpuPanel && allG && cfg.show_gpu_graph !== false && gStyle !== "compact", "block");

  vis("cpuArcBox", cStyle !== "chart", "flex");
  if ($("cpuPanel")) $("cpuPanel").classList.toggle("mode-chart", cStyle === "chart");
  vis("cpuSpark", _vis.cpuPanel && allG && cfg.show_cpu_graph !== false && cStyle !== "compact", "block");

  vis("ramPieMode", rStyle === "pie", "flex");
  vis("ramArcMode", rStyle === "arc", "flex");
  vis("ramChartMode", rStyle === "chart", "flex");
  vis("ramSpark", _vis.ramPanel && allG && rStyle === "chart", "block");

  vis("netSpark", _vis.netPanel && allG && cfg.show_net_graph !== false && nStyle !== "text", "block");
  vis("disk0Spark", _vis.disk0Panel && allG && dStyle !== "text", "block");
  vis("disk1Spark", _vis.disk1Panel && allG && dStyle !== "text", "block");

  // Control Center v5 synced 1-to-1 with VeloHUD Studio ctrl_layout (12x6 Landscape / 6x12 Portrait)
  const activeCtrlLayout = (isLand ? cfg.ctrl_layout : (cfg.ctrl_layout_portrait || cfg.ctrl_layout)) || {};
  const fbCtrlMap = isLand ? FALLBACK_CTRL_LAND : FALLBACK_CTRL_PORT;
  const ctrlMap = [
    ["volume", "ctrlVolPanel", "show_ctrl_volume", "flex"],
    ["brightness", "ctrlBrightPanel", "show_ctrl_brightness", "flex"],
    ["media", "ctrlMediaPanel", "show_ctrl_media", "flex"],
    ["kbd", "ctrlKbdPanel", "show_ctrl_kbd", "flex"],
    ["sys", "ctrlSysPanel", "show_ctrl_sys", "grid"],
  ];
  ctrlMap.forEach(([key, pid, fk, disp]) => {
    const show = cfg[fk] !== false;
    vis(pid, show, disp);
    const el = $(pid);
    const b = activeCtrlLayout[key] || fbCtrlMap[key];
    if (!el || !b) return;
    el.style.gridColumn = `${b.x + 1} / span ${b.w}`;
    el.style.gridRow = `${b.y + 1} / span ${b.h}`;
    const z = Number(b.z) || 1;
    el.style.zIndex = z;
    el.classList.toggle("on-top", z > 1);
    // Adapt interior orientation to the box's actual aspect ratio
    const ratio = b.w / Math.max(1, b.h);
    if (key === "sys") el.classList.toggle("is-grid2", ratio < 2.4);
    if (key === "kbd") el.classList.toggle("is-horiz", ratio >= 1.5);
    if (key === "volume" || key === "brightness") {
      el.classList.toggle("is-horiz", b.w > b.h);
    }
  });

  if (cfg.card_inner_layout) {
    const applyInnerGrid = (panelId, key) => {
      const p = $(panelId);
      const lay = cfg.card_inner_layout[key];
      if (!p) return;
      if (!lay || typeof lay !== "object") {
        p.classList.remove("custom-inner");
        if (!p.classList.contains("is-hidden")) p.style.display = "flex";
        p.style.gridTemplateRows = "";
        p.querySelectorAll("[data-inner-placed]").forEach(el => {
          el.style.gridColumn = ""; el.style.gridRow = "";
          if (el.dataset.innerHidden === "1") { el.classList.remove("is-hidden"); el.style.display = ""; delete el.dataset.innerHidden; }
          el.removeAttribute("data-inner-placed");
        });
        return;
      }
      p.classList.add("custom-inner");
      if (!p.classList.contains("is-hidden")) p.style.display = "grid";
      // Smart row sizing: rows holding only visible head/stats/graph stay compact; empty rows collapse to 0!
      const visParts = Object.entries(lay).filter(([, b]) => b && !b.hidden);
      const rowTracks = Array(6).fill("0px");
      const visBox = lay.visual && !lay.visual.hidden ? lay.visual : null;
      const inVis = r => visBox && r >= visBox.y && r < visBox.y + visBox.h;
      for (let r = 0; r < 6; r++) {
        const covered = visParts.some(([, b]) => r >= b.y && r < b.y + b.h);
        if (!covered) continue;
        if (inVis(r)) { rowTracks[r] = "minmax(0, 1fr)"; continue; }
        const onlyHead = lay.head && !lay.head.hidden && lay.head.h === 1 && lay.head.y === r;
        const onlyStats = lay.stats && !lay.stats.hidden && lay.stats.h === 1 && lay.stats.y === r;
        const onlyGraph = lay.graph && !lay.graph.hidden && lay.graph.h === 1 && lay.graph.y === r;
        if (onlyHead || onlyStats) rowTracks[r] = "auto";
        else if (onlyGraph && visBox) rowTracks[r] = "minmax(22px, 34px)";
        else rowTracks[r] = "minmax(0, 1fr)";
      }
      p.style.gridTemplateRows = rowTracks.join(" ");
      const put = (el, part) => {
        const b = lay[part];
        if (!el || !b) return;
        el.setAttribute("data-inner-placed", "1");
        if (b.hidden) {
          el.classList.add("is-hidden");
          el.style.display = "none";
          el.dataset.innerHidden = "1";
          el.style.gridColumn = "";
          el.style.gridRow = "";
          return;
        }
        if (el.dataset.innerHidden === "1") {
          el.classList.remove("is-hidden");
          el.style.display = "";
          delete el.dataset.innerHidden;
        }
        el.style.gridColumn = `${b.x + 1} / span ${b.w}`;
        el.style.gridRow = `${b.y + 1} / span ${b.h}`;
        const iz = Number(b.z) || 1;
        el.style.zIndex = iz;
        el.style.position = "relative";
        el.classList.toggle("inner-on-top", iz > 1);
        const fs = Number(b.fs) || 100;
        if (fs !== 100) el.style.setProperty("--fs", (fs / 100).toFixed(2));
        else el.style.removeProperty("--fs");
      };
      put(p.querySelector(".panel-head"), "head");
      put(p.querySelector(".kv-strip, .net-line"), "stats");
      put(p.querySelector(".graph-box"), "graph");
      p.querySelectorAll(".arc-gauge, .tpl-flat, .tpl-tacho, .tpl-min, .tpl-liquid, .tpl-vu, .tpl-aero, .tpl-dots, .tpl-split").forEach(el => put(el, "visual"));
    };
    applyInnerGrid("cpuPanel", "cpu");
    applyInnerGrid("gpuPanel", "gpu");
    applyInnerGrid("netPanel", "net");
    applyInnerGrid("disk0Panel", "disk0");
    applyInnerGrid("disk1Panel", "disk1");
  }

  document.body.classList.toggle("no-accents", cfg.show_corner_accents === false);
  document.body.dataset.tpl = tpl;
  const lockOv = $("pcLockOverlay");
  if (lockOv) {
    lockOv.dataset.lockFont = cfg.lock_font || "bebas";
    lockOv.dataset.lockItalic = cfg.lock_italic === false ? "0" : "1";
    const ls = Math.max(60, Math.min(180, Number(cfg.lock_scale) || 100));
    lockOv.style.setProperty("--lock-sz", (ls / 100).toFixed(2));
  }
  if (window.LockCat) {
    window.LockCat.setConfig({
      enabled: cfg.lock_cat !== false,
      skin: cfg.lock_cat_skin || "classic",
    });
  }

  const th = THEMES[cfg.color_theme] || THEMES.msi;
  curTheme = th;
  document.body.dataset.theme = cfg.color_theme || "msi";
  const rs = document.documentElement.style;
  rs.setProperty("--red", th.red);
  rs.setProperty("--cyan", th.cyan);
  rs.setProperty("--purple", th.purple);
  rs.setProperty("--green", th.green);
  rs.setProperty("--amber", th.amber);

  if (cfg.shortcuts) renderShortcuts(cfg.shortcuts);
  if (cfg.warn_temp) warnTemp = Number(cfg.warn_temp);
  if (cfg.hot_temp) hotTemp = Number(cfg.hot_temp);
  const nextMs = Math.max(500, Number(cfg.refresh_ms) || 1000);
  if (nextMs !== pollMs) pollMs = nextMs;
}

function pushHist(arr, val) {
  arr.push(Number(val) || 0);
  if (arr.length > MAX_PTS) arr.shift();
}

function _getSparkCtx(el) {
  if (el._ctx) return el._ctx;
  const cv = document.createElement("canvas");
  cv.width = 240;
  cv.height = 48;
  el.textContent = "";
  el.appendChild(cv);
  el._ctx = cv.getContext("2d", { alpha: false });
  return el._ctx;
}

function _drawSeries(ctx, data, w, h, top, color, fillAlpha, dashed) {
  const n = data.length;
  const invTop = (h - 6) / top;
  const step = w / (MAX_PTS - 1);

  ctx.beginPath();
  for (let i = 0; i < n; i++) {
    const x = i * step;
    const v = data[i] < 0 ? 0 : (data[i] > top ? top : data[i]);
    const y = h - v * invTop - 3;
    if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
  }
  // Stroke line
  ctx.save();
  ctx.strokeStyle = color;
  ctx.lineWidth = dashed ? 1.6 : 2;
  ctx.lineJoin = "round";
  if (dashed) ctx.setLineDash([4, 3]);
  ctx.stroke();
  ctx.restore();

  // Soft area fill
  ctx.lineTo((n - 1) * step, h);
  ctx.lineTo(0, h);
  ctx.closePath();
  ctx.save();
  ctx.globalAlpha = fillAlpha;
  ctx.fillStyle = color;
  ctx.fill();
  ctx.restore();
}

function renderSpark(elId, data, color, maxVal = 100) {
  if (!_vis[elId] || data.length < 2) return;
  const el = $(elId);
  if (!el) return;
  const col = curTpl === "retro" ? "#33ff66" : color;
  const bg = curTpl === "paper" ? "#f8f7f3" : (curTpl === "retro" ? "#000d03" : "#000000");
  let top = maxVal > 1 ? maxVal : 1;
  for (let i = 0; i < data.length; i++) if (data[i] > top) top = data[i];
  const sig = col + "|" + bg + "|" + top + "|" + data.join(",");
  if (el._sig === sig) return;
  el._sig = sig;
  const ctx = _getSparkCtx(el);
  if (!ctx) return;
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, 240, 48);
  _drawSeries(ctx, data, 240, 48, top, col, 0.2, false);
}

function renderDualSpark(elId, dataA, dataB, colorA, colorB, maxVal = 100) {
  if (!_vis[elId] || dataA.length < 2) return;
  const el = $(elId);
  if (!el) return;
  const cA = curTpl === "retro" ? "#33ff66" : colorA;
  const cB = curTpl === "retro" ? "#33ff66" : colorB;
  const bg = curTpl === "paper" ? "#f8f7f3" : (curTpl === "retro" ? "#000d03" : "#000000");
  let top = maxVal > 1 ? maxVal : 1;
  for (let i = 0; i < dataA.length; i++) if (dataA[i] > top) top = dataA[i];
  for (let i = 0; i < dataB.length; i++) if (dataB[i] > top) top = dataB[i];
  const sig = cA + "|" + cB + "|" + bg + "|" + top + "|" + dataA.join(",") + ";" + dataB.join(",");
  if (el._sig === sig) return;
  el._sig = sig;
  const ctx = _getSparkCtx(el);
  if (!ctx) return;
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, 240, 48);
  _drawSeries(ctx, dataB, 240, 48, top, cB, 0.14, true);
  _drawSeries(ctx, dataA, 240, 48, top, cA, 0.18, false);
}

const _arcPct = Object.create(null);
function setArc(id, pct, color) {
  const p = Math.max(0, Math.min(100, Math.round(Number(pct) || 0)));
  const el = $(id);
  if (!el) return;
  const ck = id + ":c";
  if (color && _sty[ck] !== color) { _sty[ck] = color; el.setAttribute("stroke", color); }
  if (_arcPct[id] === p) return;
  _arcPct[id] = p;
  el.style.strokeDashoffset = (ARC_MAX * (1 - p / 100)).toFixed(1);
}

function tempState(temp) {
  if (temp == null) return ["--°", "t-ok"];
  return [`${Math.round(temp)}°`, temp >= hotTemp ? "t-hot" : (temp >= warnTemp ? "t-warm" : "t-ok")];
}

function fmtRate(kbps) {
  const mbps = (kbps * 8) / 1000;
  return mbps >= 10 ? `${mbps.toFixed(1)} Mbps` : `${mbps.toFixed(2)} Mbps`;
}

function scheduleNext() {
  if (pollTimer) { clearTimeout(pollTimer); pollTimer = null; }
  if (document.hidden) return;
  pollTimer = setTimeout(fetchMetrics, onShortcutsPage ? 1500 : pollMs);
}

let failCount = 0;
let _bootRevealed = false;
async function fetchMetrics() {
  if (document.hidden || inFlight) return;
  inFlight = true;
  const ctrl = typeof AbortController !== "undefined" ? new AbortController() : null;
  const killer = ctrl ? setTimeout(() => ctrl.abort(), 3000) : null;
  try {
    const res = await fetch(API_URL + "?t=" + Date.now(), { cache: "no-store", signal: ctrl ? ctrl.signal : undefined });
    const d = await res.json();
    if (!res.ok || d.error) throw new Error();
    if (failCount >= 2) connectLockStream();
    failCount = 0;
    // Wait for initial settings before first reveal so layout, theme & template are 100% applied (zero broken flash)
    if (!cachedCfg && d.settings_rev != null) {
      await fetchSettingsIfNeeded(d.settings_rev);
    }
    setTxt("liveTag", "LIVE");
    setSty("liveTag", "color", "#00e676");
    updateUI(d);
    if (!_bootRevealed) {
      _bootRevealed = true;
      requestAnimationFrame(() => requestAnimationFrame(() => {
        if (window._dashMarkReady) window._dashMarkReady();
      }));
    } else {
      if (window._dashMarkReady) window._dashMarkReady();
    }
  } catch (err) {
    failCount++;
    if (failCount >= 2) {
      setTxt("liveTag", "OFFLINE");
      setSty("liveTag", "color", "#ff3b30");
      // Stay on Lockscreen ONLY if Windows explicitly notified Sleep/Shutdown before disconnecting
      const isPowerStandby = _pcLocked && (_pcLockReason === "sleep" || _pcLockReason === "shutdown");
      if (!isPowerStandby) {
        if (window._dashShowOffline) window._dashShowOffline("SERVICE OFFLINE", "VeloHUD server stopped or PC is not responding. Waiting to reconnect...");
      }
    }
  } finally {
    if (killer) clearTimeout(killer);
    inFlight = false;
    scheduleNext();
  }
}

document.addEventListener("keydown", e => {
  if (e.key !== "Escape") return;
  if ($("audioMixerOverlay")?.classList.contains("open")) closeAudioMixer();
  if ($("projectOverlay")?.classList.contains("open")) closeProjectMenu();
});

document.addEventListener("visibilitychange", () => {
  if (document.hidden) {
    if (pollTimer) { clearTimeout(pollTimer); pollTimer = null; }
  } else {
    updateClock();
    fetchMetrics();
  }
});

const _IS_PREVIEW = new URLSearchParams(window.location.search).get("preview") === "1";
let _pcLocked = false;
let _pcLockReason = "active";
let _lockShiftIdx = 0;

let _unlockAnimTimer = null;
function updatePcLock(locked, reason) {
    if (_IS_PREVIEW) return;
    if (typeof reason === "string" && reason) _pcLockReason = reason;
    else if (!locked) _pcLockReason = "active";
    const isLocked = !!locked;
    if (isLocked === _pcLocked) return;
    _pcLocked = isLocked;
    const ov = $("pcLockOverlay");
    if (!ov) return;
    if (_unlockAnimTimer) { clearTimeout(_unlockAnimTimer); _unlockAnimTimer = null; }
    if (isLocked) {
      ov.classList.remove("unlocking");
      ov.classList.add("active");
      updateClock();
      if (window.LockCat) window.LockCat.setActive(true);
    } else {
      ov.classList.add("unlocking");
      ov.classList.remove("active", "blackout");
      if (window.LockCat) window.LockCat.setActive(false);
      const inn = $("pcLockInner");
      if (inn) inn.style.transform = "";
      _unlockAnimTimer = setTimeout(() => {
        ov.classList.remove("unlocking");
        _unlockAnimTimer = null;
      }, 560);
    }
  }

  // Block iOS Safari pinch-zoom, double-tap zoom, and accidental text selection
  document.addEventListener("gesturestart", e => e.preventDefault(), { passive: false });
  document.addEventListener("gesturechange", e => e.preventDefault(), { passive: false });
  document.addEventListener("touchstart", e => {
    if (e.touches && e.touches.length > 1) e.preventDefault();
  }, { passive: false });
  let _lastTouchEnd = 0;
  document.addEventListener("touchend", e => {
    const now = Date.now();
    if (now - _lastTouchEnd <= 320 && !e.target.closest("button, a, input, select, .sc-tile, .cc-sq, .cc-mbtn, .cc-vol-pill")) {
      e.preventDefault();
    }
    _lastTouchEnd = now;
  }, { passive: false });
  document.addEventListener("selectstart", e => {
    if (!e.target.closest("input, textarea, select")) e.preventDefault();
  });

  const _lockOvEl = document.getElementById("pcLockOverlay");
  if (_lockOvEl) {
    _lockOvEl.addEventListener("touchstart", e => { if (_pcLocked) e.preventDefault(); }, { passive: false });
    _lockOvEl.addEventListener("touchmove", e => { if (_pcLocked) e.preventDefault(); }, { passive: false });
    _lockOvEl.addEventListener("pointerdown", e => {
      if (!_pcLocked || !window.LockCat) return;
      if (_lockOvEl.setPointerCapture) {
        try { _lockOvEl.setPointerCapture(e.pointerId); } catch (_) { }
      }
      if (window.LockCat.onPointerDown) window.LockCat.onPointerDown(e.clientX, e.clientY);
      else window.LockCat.onTap(e.clientX, e.clientY);
    });
    _lockOvEl.addEventListener("pointermove", e => {
      if (_pcLocked && window.LockCat && window.LockCat.onPointerMove) {
        window.LockCat.onPointerMove(e.clientX, e.clientY);
      }
    });
    const _endCatPtr = () => {
      if (window.LockCat && window.LockCat.onPointerUp) window.LockCat.onPointerUp();
    };
    _lockOvEl.addEventListener("pointerup", _endCatPtr);
    _lockOvEl.addEventListener("pointercancel", _endCatPtr);
  }

  // Instant push lock/unlock via SSE (<80ms latency, zero polling delay)
  let _lockES = null;
  function connectLockStream() {
    if (_IS_PREVIEW || typeof EventSource === "undefined") return;
    if (_lockES && _lockES.readyState !== 2) return;
    try {
      _lockES = new EventSource("/api/lock_stream");
      _lockES.onmessage = ev => {
        try {
          const j = JSON.parse(ev.data);
          if (j && typeof j.locked === "boolean") updatePcLock(j.locked, j.reason);
        } catch (e) { }
      };
    } catch (e) { }
  }
  connectLockStream();
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) connectLockStream();
  });

  function updateUI(d) {
    if (d.settings_rev != null) fetchSettingsIfNeeded(d.settings_rev);
    else if (d.settings) { cachedCfg = d.settings; applySettings(d.settings); }
    updatePcLock(d.pc_locked, d.pc_lock_reason);
    if (_pcLocked) return;
    if (onShortcutsPage) return;
    const tpl = curTpl;

    // GPU1
    if (_vis.gpuPanel) {
      const g1 = (d.gpus && d.gpus[0]) || {};
      setTxt("gpu1Name", (g1.name || "GPU 1").replace("NVIDIA GeForce ", ""));
      const [gTxt, gCls] = tempState(g1.temperature);
      const g1Use = Math.round(g1.usage ?? 0);

      if (tpl === "pure" || tpl === "paper") {
        setTxt("gpu1Temp", gTxt);
        setCls("gpu1Temp", "hero-temp " + gCls);
        setTxt("gpu1Usage", `${g1Use}%`);
        setArc("gpu1Arc", g1Use, g1.temperature >= hotTemp ? "var(--danger)" : "var(--red)");
      } else if (tpl === "flat" || tpl === "cyber" || tpl === "retro") {
        setTxt("gpuFlatTemp", gTxt);
        setCls("gpuFlatTemp", "flat-temp " + gCls);
        setTxt("gpuFlatLoad", `${g1Use}%`);
        setSegs("gpuSegs", g1Use);
      } else if (tpl === "tacho") {
        setTxt("gpuTachoTemp", gTxt);
        setCls("gpuTachoTemp", gCls);
        setTxt("gpuTachoLoad", `${g1Use}%`);
        setSty("gpuNeedle", "transform", `rotate(${(-120 + g1Use * 2.4).toFixed(1)}deg)`);
      } else if (tpl === "minimal" || tpl === "editorial") {
        setTxt("gpuMinTemp", gTxt);
        setCls("gpuMinTemp", "min-temp " + gCls);
        setTxt("gpuMinLoad", `${g1Use}%`);
        setSty("gpuMinBar", "width", `${g1Use}%`);
      } else if (tpl === "liquid") {
        setTxt("gpuLiqTemp", gTxt);
        setTxt("gpuLiqLoad", `LOAD ${g1Use}%`);
        setSty("gpuLiqFill", "height", `${Math.max(12, g1Use)}%`);
      } else if (tpl === "vumeter") {
        setTxt("gpuVuTemp", gTxt);
        setTxt("gpuVuLoad", `${g1Use}%`);
        setVu("gpuVuTempLeds", g1.temperature != null ? Math.min(100, Math.max(0, (g1.temperature - 25) / 70 * 100)) : 0);
        setVu("gpuVuLoadLeds", g1Use);
      } else if (tpl === "avionics") {
        setTxt("gpuAeroTemp", gTxt);
        setTxt("gpuAeroLoad", `L:${g1Use}%`);
        setSty("gpuAeroNeedle", "left", `calc(${g1Use}% - 2px)`);
      } else if (tpl === "dotmatrix") {
        setTxt("gpuDotTemp", gTxt);
        setTxt("gpuDotLoad", `${g1Use}%`);
        setDots("gpuDotGrid", g1Use);
      } else if (tpl === "splitbar") {
        const tp = g1.temperature != null ? Math.round(Math.min(100, Math.max(0, (g1.temperature - 25) / 70 * 100))) : 0;
        setTxt("gpuSbTemp", gTxt);
        setSty("gpuSbTempBar", "width", `${tp}%`);
        setTxt("gpuSbLoad", `${g1Use}%`);
        setSty("gpuSbLoadBar", "width", `${g1Use}%`);
      }

      if (_vis.gpuCorePill) setTxt("gpu1Core", g1.core_clock_mhz != null ? `${Math.round(g1.core_clock_mhz)}M` : "--");
      if (_vis.gpuVramPill) {
        const vram = g1.dedicated_memory_mb ?? g1.memory_usage_mb;
        setTxt("gpu1Vram", vram != null ? `${(vram / 1024).toFixed(1)}G` : "--");
      }
      if (_vis.gpuPowerPill) setTxt("gpu1Power", g1.power_w != null ? `${g1.power_w.toFixed(0)}W` : "--");
      if (_vis.gpuMemClkPill) setTxt("gpu1MemClk", g1.memory_clock_mhz != null ? `${Math.round(g1.memory_clock_mhz)}M` : "--");
      if (_vis.gpuFanPill) setTxt("gpu1Fan", g1.fan_speed_pct != null ? `${Math.round(g1.fan_speed_pct)}%` : "--");

      if (_vis.gpu1Spark) {
        pushHist(hist.gpu, g1Use);
        renderSpark("gpu1Spark", hist.gpu, curTheme.red, 100);
      }
    }

    // CPU
    if (_vis.cpuPanel) {
      const cpu = d.cpu || {};
      const [cTxt, cCls] = tempState(cpu.temperature);
      const cUse = Math.round(cpu.usage ?? 0);

      if (tpl === "pure" || tpl === "paper") {
        setTxt("cpuTemp", cTxt);
        setCls("cpuTemp", "hero-temp " + cCls);
        setTxt("cpuUsage", `${cUse}%`);
        const cpuArcCol = (document.body.dataset.theme === "acidlime") ? "var(--red)" : "var(--cyan)";
        setArc("cpuArc", cUse, cpu.temperature >= hotTemp ? "var(--danger)" : cpuArcCol);
      } else if (tpl === "flat" || tpl === "cyber" || tpl === "retro") {
        setTxt("cpuFlatTemp", cTxt);
        setCls("cpuFlatTemp", "flat-temp " + cCls);
        setTxt("cpuFlatLoad", `${cUse}%`);
        setSegs("cpuSegs", cUse);
      } else if (tpl === "tacho") {
        setTxt("cpuTachoTemp", cTxt);
        setCls("cpuTachoTemp", cCls);
        setTxt("cpuTachoLoad", `${cUse}%`);
        setSty("cpuNeedle", "transform", `rotate(${(-120 + cUse * 2.4).toFixed(1)}deg)`);
      } else if (tpl === "minimal" || tpl === "editorial") {
        setTxt("cpuMinTemp", cTxt);
        setCls("cpuMinTemp", "min-temp " + cCls);
        setTxt("cpuMinLoad", `${cUse}%`);
        setSty("cpuMinBar", "width", `${cUse}%`);
      } else if (tpl === "liquid") {
        setTxt("cpuLiqTemp", cTxt);
        setTxt("cpuLiqLoad", `LOAD ${cUse}%`);
        setSty("cpuLiqFill", "height", `${Math.max(12, cUse)}%`);
      } else if (tpl === "vumeter") {
        setTxt("cpuVuTemp", cTxt);
        setTxt("cpuVuLoad", `${cUse}%`);
        setVu("cpuVuTempLeds", cpu.temperature != null ? Math.min(100, Math.max(0, (cpu.temperature - 25) / 70 * 100)) : 0);
        setVu("cpuVuLoadLeds", cUse);
      } else if (tpl === "avionics") {
        setTxt("cpuAeroTemp", cTxt);
        setTxt("cpuAeroLoad", `L:${cUse}%`);
        setSty("cpuAeroNeedle", "left", `calc(${cUse}% - 2px)`);
      } else if (tpl === "dotmatrix") {
        setTxt("cpuDotTemp", cTxt);
        setTxt("cpuDotLoad", `${cUse}%`);
        setDots("cpuDotGrid", cUse);
      } else if (tpl === "splitbar") {
        const tp = cpu.temperature != null ? Math.round(Math.min(100, Math.max(0, (cpu.temperature - 25) / 70 * 100))) : 0;
        setTxt("cpuSbTemp", cTxt);
        setSty("cpuSbTempBar", "width", `${tp}%`);
        setTxt("cpuSbLoad", `${cUse}%`);
        setSty("cpuSbLoadBar", "width", `${cUse}%`);
      }

      if (_vis.cpuClockPill) setTxt("cpuClock", cpu.clock_mhz != null ? `${(cpu.clock_mhz / 1000).toFixed(2)}G` : "--");
      if (_vis.cpuPowerPill) setTxt("cpuPower", cpu.power_w != null ? `${cpu.power_w.toFixed(0)}W` : "--");
      const fps = d.fps || {};
      if (_vis.ftPill) setTxt("ftVal", fps.frametime_ms != null ? `${fps.frametime_ms.toFixed(1)}ms` : "--");

      if (_vis.cpuCoresStrip) {
        const coreVals = (cpu.cores || []).slice(0, 8).map(c => Math.round(c.usage ?? 0));
        const sig = coreVals.join(",");
        if (_txt.cpuCoresSig !== sig) {
          _txt.cpuCoresSig = sig;
          const el = $("cpuCoresStrip");
          if (el) el.innerHTML = coreVals.map(v => `<div style="background:#06070a;border-radius:4px;padding:2px;"><b>${v}%</b></div>`).join("");
        }
      }

      if (_vis.cpuSpark) {
        pushHist(hist.cpu, cUse);
        renderSpark("cpuSpark", hist.cpu, curTheme.cyan, 100);
      }
    }

    // RAM (only update the active style!)
    if (_vis.ramPanel) {
      const ram = d.ram || {};
      const ramPct = Math.round(ram.percent || 0);
      const usedG = ((ram.used_mb || 0) / 1024).toFixed(1) + "G";
      const freeG = ((ram.available_mb || 0) / 1024).toFixed(1) + "G";
      const totG = ((ram.total_mb || 0) / 1024).toFixed(0) + "G";
      setTxt("ramTotal", totG);

      if (curRamStyle === "pie") {
        setTxt("ramPiePct", `${ramPct}%`);
        setTxt("ramPieUsed", `Used: ${usedG}`);
        setTxt("ramPieFree", `Free: ${freeG}`);
        setSty("ramPieDisc", "background", `conic-gradient(var(--purple) 0% ${ramPct}%, #141824 ${ramPct}% 100%)`);
      } else if (curRamStyle === "arc") {
        setArc("ramArc", ramPct, "var(--purple)");
        setTxt("ramArcPct", `${ramPct}%`);
        setTxt("ramArcUsed", usedG);
      } else {
        setTxt("ramPct", `${ramPct}%`);
        setTxt("ramUsedPill", `${usedG} / ${totG}`);
        if (_vis.ramSpark) {
          pushHist(hist.ram, ramPct);
          renderSpark("ramSpark", hist.ram, curTheme.purple, 100);
        }
      }
    }

    // Network & Battery
    if (_vis.netPanel) {
      const net = d.network || {};
      setTxt("netDown", fmtRate(net.down_kbps || 0));
      setTxt("netUp", fmtRate(net.up_kbps || 0));
      if (_vis.netSpark) {
        pushHist(hist.netDown, net.down_kbps || 0);
        pushHist(hist.netUp, net.up_kbps || 0);
        renderDualSpark("netSpark", hist.netDown, hist.netUp, curTheme.green, curTheme.cyan, 100);
      }
      if (_vis.batVal) {
        const bat = d.battery;
        setTxt("batVal", bat ? `BAT ${Math.round(bat.percent)}%${bat.plugged_in ? "⚡" : ""}` : "AC");
      }
      if (_vis.extraSysStrip) {
        if (_vis.igpuTxt) {
          const g2 = d.gpus && d.gpus[1];
          setTxt("igpuTxt", g2 ? `iGPU ${Math.round(g2.usage ?? 0)}%` : "iGPU --");
        }
        if (_vis.sysInfoTxt) {
          const sys = d.system || {};
          const upH = Math.floor((sys.uptime_sec || 0) / 3600);
          setTxt("sysInfoTxt", `${sys.hostname || "VeloHUD"} • ${upH}h`);
        }
      }
    }

    const nowMs = Date.now();
    if (d.fan_mode && nowMs >= fanLockUntil) renderFanCard(d.fan_mode);
    if (d.power_plan && nowMs >= pwrLockUntil) renderPowerCard(d.power_plan);
    if (d.controls && nowMs >= ctrlLockUntil) renderControls(d.controls);
    // Dedicated FPS Card
    if (_vis.fpsPanel) {
      const f = d.fps || {};
      const fv = f.fps != null ? Math.round(f.fps) : null;
      setTxt("fpsVal", fv != null ? String(fv) : "--");
      setSty("fpsVal", "color", fv == null ? "#5c6980" : (fv >= 60 ? "#34d399" : (fv >= 30 ? "#fbbf24" : "#ff4d4f")));
      setTxt("fpsFt", f.frametime_ms != null ? `${f.frametime_ms.toFixed(1)}ms` : "IDLE");
      setTxt("fpsApp", f.app ? f.app.replace(/\.exe$/i, "") : "IDLE");
    }

    // Landscape Notch-Ear: Top = Vertical Ping Bar (best of 8.8.8.8 / 1.1.1.1), Bottom = Minimal Clock
    if (d.ping) {
      const vals = [d.ping.google_ms, d.ping.cf_ms].filter(v => v != null);
      const ms = vals.length ? Math.min(...vals) : null;
      if (ms == null) {
        setTxt("pingVal", "OFF");
        setCls("pingVal", "ear-ms t-hot");
        setSty("pingBarFill", "height", "12%");
        setSty("pingBarFill", "background", "#ff4d4f");
      } else {
        const pct = ms <= 25 ? 100 : (ms <= 45 ? 82 : (ms <= 85 ? 58 : (ms <= 140 ? 35 : 18)));
        const col = ms >= 100 ? "#ff4d4f" : (ms >= 45 ? "#fbbf24" : "#34d399");
        const cls = ms >= 100 ? "ear-ms t-hot" : (ms >= 45 ? "ear-ms t-warm" : "ear-ms t-ok");
        setTxt("pingVal", `${ms}`);
        setCls("pingVal", cls);
        setSty("pingBarFill", "height", `${pct}%`);
        setSty("pingBarFill", "background", col);
      }
    }

    // Disks (skip completely when hidden)
    if (_vis.disk0Panel || _vis.disk1Panel) {
      const pds = (d.storage && d.storage.physical_disks) || [];
      if (_vis.disk0Panel) {
        const d0 = pds[0] || { write_mb_s: 0, read_mb_s: 0, write_pct: 0, read_pct: 0 };
        setTxt("d0Pct", `R${Math.round(d0.read_pct ?? 0)}% W${Math.round(d0.write_pct ?? 0)}%`);
        setTxt("d0Write", (d0.write_mb_s ?? 0).toFixed(1));
        setTxt("d0Read", `R: ${(d0.read_mb_s ?? 0).toFixed(1)} M/s`);
        if (_vis.disk0Spark) {
          pushHist(hist.d0W, d0.write_mb_s ?? 0);
          pushHist(hist.d0R, d0.read_mb_s ?? 0);
          renderDualSpark("disk0Spark", hist.d0W, hist.d0R, curTheme.amber, "#94a3b8", 2);
        }
      }
      if (_vis.disk1Panel) {
        const d1 = pds[1] || { write_mb_s: 0, read_mb_s: 0, write_pct: 0, read_pct: 0 };
        setTxt("d1Pct", `R${Math.round(d1.read_pct ?? 0)}% W${Math.round(d1.write_pct ?? 0)}%`);
        setTxt("d1Write", (d1.write_mb_s ?? 0).toFixed(1));
        setTxt("d1Read", `R: ${(d1.read_mb_s ?? 0).toFixed(1)} M/s`);
        if (_vis.disk1Spark) {
          pushHist(hist.d1W, d1.write_mb_s ?? 0);
          pushHist(hist.d1R, d1.read_mb_s ?? 0);
          renderDualSpark("disk1Spark", hist.d1W, hist.d1R, curTheme.cyan, "#94a3b8", 2);
        }
      }
    }
  }

  const _LOCK_DAYS = ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"];
  const _LOCK_MONS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"];

  function updateClock() {
    if (document.hidden) return;
    const now = new Date();
    const hh = String(now.getHours()).padStart(2, "0");
    const mm = String(now.getMinutes()).padStart(2, "0");
    setTxt("clockHH", hh);
    setTxt("clockMM", mm);
    setTxt("clockSS", String(now.getSeconds()).padStart(2, "0"));
    setTxt("pcLockHH", hh);
    setTxt("pcLockMM", mm);
    setTxt("pcLockDate", `${_LOCK_DAYS[now.getDay()]} · ${now.getDate()} ${_LOCK_MONS[now.getMonth()]}`);
    if (_pcLocked && now.getSeconds() === 0) {
      _lockShiftIdx = (_lockShiftIdx + 1) % 6;
      const shifts = [[0, 0], [8, -6], [-10, 6], [6, 8], [-8, -6], [10, 4]];
      const [sx, sy] = shifts[_lockShiftIdx];
      const inn = $("pcLockInner");
      if (inn) inn.style.transform = `translate3d(${sx}px, ${sy}px, 0)`;
    }
  }
  updateClock();
  setInterval(updateClock, 1000);

  fetchMetrics();

  // === INTEGRATED IPHONE WEBCAM SENDER (SLIDE 3, BINARY WEBSOCKET) ===
  (function initDashCam() {
    const video = $("dashCamVideo");
    const canvas = $("dashCamCanvas");
    const dot = $("dashCamDot");
    const stat = $("dashCamStat");
    const btnToggle = $("dashCamToggle");
    const stage = $("dashCamStage");
    const pill = $("dashCamPill");
    const idleHint = $("dashCamIdleHint");
    const gridEl = $("dashCamGrid");
    const btnFlip = $("dashCamFlip");
    const btnMirror = $("dashCamMirror");
    const btnGrid = $("dashCamGridBtn");
    const btnFit = $("dashCamFitBtn");
    const btnBlackout = $("dashCamBlackoutBtn");
    const btnCfg = $("dashCamCfgBtn");
    const cfgSheet = $("dashCamCfgSheet");
    const blackout = $("dashCamBlackout");
    const httpsGate = $("dashCamHttpsGate");
    const httpsLink = $("dashCamHttpsLink");
    const dotCam = $("monDotCam");
    if (!video || !canvas || !btnToggle) return;

    const ctx = canvas.getContext("2d", { alpha: false });
    const isSecure = location.protocol === "https:" || location.hostname === "localhost" || location.hostname === "127.0.0.1";
    if (!isSecure && httpsGate && httpsLink) {
      httpsLink.href = `https://${location.hostname}:8781/dash#cam`;
      httpsGate.classList.add("show");
    }

    let curRes = "1280x720", curFps = 30, curQual = 0.55;
    let stream = null, ws = null, streaming = false, facing = "environment", mirrored = false, fitContain = false;
    let wakeLock = null, loopTimer = null, vfcId = null, encoding = false, framesSent = 0, lastStatTs = performance.now(), liveStartTs = 0, lastFrameTs = 0;

    function updateCfgChip() {
      if (!btnCfg) return;
      const shortRes = curRes.split("x")[1] + "p";
      btnCfg.innerHTML = `${shortRes} &middot; ${curFps}`;
    }
    updateCfgChip();

    function fmtDur(ms) {
      const s = Math.max(0, Math.floor(ms / 1000));
      const m = Math.floor(s / 60);
      const r = s % 60;
      return `${String(m).padStart(2, "0")}:${String(r).padStart(2, "0")}`;
    }

    function setStat(cls, txt) {
      if (dot) dot.className = "cam-dot" + (cls ? " " + cls : "");
      if (pill) pill.classList.toggle("is-live", cls === "live");
      if (stat) stat.textContent = txt;
    }

    function connectWs() {
      return new Promise((resolve, reject) => {
        if (ws && ws.readyState === WebSocket.OPEN) { resolve(ws); return; }
        try { if (ws) ws.close(); } catch (_) { }
        const proto = location.protocol === "https:" ? "wss:" : "ws:";
        const sock = new WebSocket(`${proto}//${location.host}/api/cam/ws`);
        sock.binaryType = "arraybuffer";
        const t = setTimeout(() => { try { sock.close(); } catch (_) { } reject(new Error("WS timeout")); }, 3000);
        sock.onopen = () => { clearTimeout(t); ws = sock; resolve(sock); };
        sock.onerror = () => { clearTimeout(t); reject(new Error("WS error")); };
        sock.onclose = () => {
          if (ws === sock) ws = null;
          if (streaming) {
            setStat("", "RECONNECTING...");
            setTimeout(() => { if (streaming) connectWs().catch(() => { }); }, 500);
          }
        };
      });
    }

    async function openCam(retryOrient = true) {
      if (stream) { stream.getTracks().forEach(t => t.stop()); stream = null; }
      const [rw, rh] = curRes.split("x").map(Number);
      const isLand = window.innerWidth >= window.innerHeight;
      const reqW = isLand ? Math.max(rw, rh) : Math.min(rw, rh);
      const reqH = isLand ? Math.min(rw, rh) : Math.max(rw, rh);
      const constraints = {
        audio: false,
        video: {
          facingMode: { ideal: facing },
          width: { ideal: reqW },
          height: { ideal: reqH },
          aspectRatio: { ideal: reqW / reqH },
          frameRate: { ideal: curFps, max: curFps },
        }
      };
      stream = await navigator.mediaDevices.getUserMedia(constraints);
      if (stage && video.parentElement !== stage) {
        video.classList.remove("cam-bg-keeper");
        stage.insertBefore(video, stage.firstChild);
      }
      video.muted = true;
      video.setAttribute("playsinline", "");
      video.srcObject = stream;
      await video.play();

      // Wait briefly for iOS Safari to report actual videoWidth/videoHeight
      for (let i = 0; i < 8 && !video.videoWidth; i++) {
        await new Promise(r => setTimeout(r, 40));
      }

      // iOS Safari bug fix: when phone is already resting in Landscape, the very first
      // getUserMedia() often initializes AVCapture in Portrait (videoHeight > videoWidth).
      // Apply landscape constraints or do a single silent reopen to lock true 16:9 Landscape.
      if (retryOrient && isLand && video.videoWidth > 0 && video.videoHeight > video.videoWidth) {
        const track = stream.getVideoTracks()[0];
        if (track && typeof track.applyConstraints === "function") {
          try {
            await track.applyConstraints({
              width: { ideal: reqW },
              height: { ideal: reqH },
              aspectRatio: { ideal: reqW / reqH },
            });
            await new Promise(r => setTimeout(r, 140));
          } catch (_) { }
        }
        if (video.videoHeight > video.videoWidth) {
          return openCam(false);
        }
      }

      if (idleHint) idleHint.classList.add("hidden");
    }

    let orientReopenTimer = null;
    window.addEventListener("orientationchange", () => {
      if (!streaming) return;
      if (orientReopenTimer) clearTimeout(orientReopenTimer);
      orientReopenTimer = setTimeout(() => { if (streaming) openCam(false).catch(() => { }); }, 320);
    });

    function sendOneFrame() {
      if (!streaming || encoding || !ws || ws.readyState !== WebSocket.OPEN) return;
      // Strict zero-queue backpressure: never pile frames in Wi-Fi send buffer
      if (ws.bufferedAmount > 16000 || video.readyState < 2 || !video.videoWidth) return;
      const minGap = Math.max(14, Math.floor(1000 / curFps) - 4);
      const nowPre = performance.now();
      if (nowPre - lastFrameTs < minGap) return;
      lastFrameTs = nowPre;

      const [tw, th] = curRes.split("x").map(Number);
      let cw = tw, ch = th;
      if (video.videoHeight > video.videoWidth) {
        ch = th;
        cw = Math.max(16, Math.round(th * (video.videoWidth / video.videoHeight)) & ~1);
      }
      if (canvas.width !== cw || canvas.height !== ch) { canvas.width = cw; canvas.height = ch; }
      encoding = true;
      ctx.drawImage(video, 0, 0, cw, ch);
      canvas.toBlob(blob => {
        encoding = false;
        if (!blob || !streaming || !ws || ws.readyState !== WebSocket.OPEN || ws.bufferedAmount > 32000) return;
        ws.send(blob);
        framesSent++;
        const now = performance.now();
        if (now - lastStatTs >= 1000) {
          const fps = Math.round((framesSent * 1000) / (now - lastStatTs));
          setStat("live", `LIVE ${fmtDur(now - liveStartTs)} · ${fps} FPS`);
          framesSent = 0;
          lastStatTs = now;
        }
      }, "image/jpeg", curQual);
    }

    function stopPump() {
      if (loopTimer) { clearInterval(loopTimer); loopTimer = null; }
    }

    function startPump() {
      stopPump();
      framesSent = 0;
      lastFrameTs = 0;
      lastStatTs = performance.now();
      // Always use setInterval (iOS Safari pauses requestVideoFrameCallback when scrolled off-screen)
      loopTimer = setInterval(sendOneFrame, Math.max(15, Math.floor(1000 / curFps)));
    }

    // Keep <video> 2x2px in viewport ONLY after scroll settles on a non-camera slide
    let bgKeepTimer = null;
    function syncBgKeeper() {
      const mp = $("monPager");
      const slideIdx = mp && mp.clientWidth > 0 ? Math.round(mp.scrollLeft / mp.clientWidth) : 2;
      const onCamSlide = slideIdx === 2;
      if (streaming && !onCamSlide) {
        if (video.parentElement !== document.body) {
          video.classList.add("cam-bg-keeper");
          document.body.appendChild(video);
          video.play().catch(() => { });
        }
      } else {
        if (stage && video.parentElement !== stage) {
          video.classList.remove("cam-bg-keeper");
          stage.insertBefore(video, stage.firstChild);
          video.play().catch(() => { });
        }
      }
    }
    const mpEl = $("monPager");
    if (mpEl) {
      mpEl.addEventListener("scroll", () => {
        if (!streaming) return;
        if (bgKeepTimer) clearTimeout(bgKeepTimer);
        bgKeepTimer = setTimeout(syncBgKeeper, 180);
      }, { passive: true });
    }

    async function startCam() {
      try {
        if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
          alert("Open VeloHUD over HTTPS (:8781) to enable the iPhone camera.");
          return;
        }
        if (cfgSheet) cfgSheet.classList.remove("show");
        if (btnCfg) btnCfg.classList.remove("active");
        setStat("", "STARTING...");
        await openCam();
        await connectWs();
        try { if ("wakeLock" in navigator) wakeLock = await navigator.wakeLock.request("screen"); } catch (_) { }
        streaming = true;
        liveStartTs = performance.now();
        btnToggle.classList.add("streaming");
        if (dotCam) dotCam.classList.add("cam-live");
        setStat("live", "LIVE 00:00");
        startPump();
        syncBgKeeper();
      } catch (err) {
        setStat("", "CAM ERROR");
        alert("Failed to open camera: " + err.message);
      }
    }

    async function stopCam() {
      streaming = false;
      stopPump();
      syncBgKeeper();
      encoding = false;
      btnToggle.classList.remove("streaming");
      if (dotCam) dotCam.classList.remove("cam-live");
      if (idleHint) idleHint.classList.remove("hidden");
      if (wakeLock) { try { wakeLock.release(); } catch (_) { } wakeLock = null; }
      if (ws) { try { if (ws.readyState === WebSocket.OPEN) ws.send("stop"); ws.close(); } catch (_) { } ws = null; }
      if (stream) { stream.getTracks().forEach(t => t.stop()); stream = null; video.srcObject = null; }
      try { await fetch("/api/cam/stop", { method: "POST" }); } catch (_) { }
      setStat("", "STANDBY");
    }

    btnToggle.addEventListener("click", () => streaming ? stopCam() : startCam());

    if (btnFlip) btnFlip.addEventListener("click", async () => {
      facing = facing === "environment" ? "user" : "environment";
      if (streaming) { try { await openCam(); } catch (_) { } }
    });

    if (btnMirror) btnMirror.addEventListener("click", async () => {
      mirrored = !mirrored;
      video.classList.toggle("mirrored", mirrored);
      btnMirror.classList.toggle("active", mirrored);
      try {
        await fetch("/api/cam/config", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ mirror: mirrored }) });
      } catch (_) { }
    });

    if (btnGrid && gridEl) btnGrid.addEventListener("click", () => {
      const on = gridEl.classList.toggle("show");
      btnGrid.classList.toggle("active", on);
    });

    if (btnFit) btnFit.addEventListener("click", () => {
      fitContain = !fitContain;
      video.classList.toggle("fit-contain", fitContain);
      btnFit.classList.toggle("active", fitContain);
    });

    if (btnCfg && cfgSheet) {
      btnCfg.addEventListener("click", ev => {
        ev.stopPropagation();
        const open = cfgSheet.classList.toggle("show");
        btnCfg.classList.toggle("active", open);
      });
    }

    // Bind segmented pro settings buttons
    function bindSeg(id, onPick) {
      const box = $(id);
      if (!box) return;
      box.querySelectorAll("button").forEach(b => {
        b.addEventListener("click", ev => {
          ev.stopPropagation();
          box.querySelectorAll("button").forEach(x => x.classList.remove("active"));
          b.classList.add("active");
          onPick(b.dataset.val);
        });
      });
    }
    bindSeg("dashCamResSeg", async v => { curRes = v; updateCfgChip(); if (streaming) { try { await openCam(); } catch (_) { } } });
    bindSeg("dashCamFpsSeg", async v => { curFps = Number(v); updateCfgChip(); if (streaming) { try { await openCam(); } catch (_) { } startPump(); } });
    bindSeg("dashCamQualSeg", v => { curQual = Number(v); });

    // Tap viewfinder to close settings sheet or toggle clean minimal HUD while streaming
    if (stage) {
      stage.addEventListener("click", ev => {
        if (ev.target.closest(".cam-top-overlay, .cam-cfg-sheet, .cam-https-gate")) return;
        if (cfgSheet && cfgSheet.classList.contains("show")) {
          cfgSheet.classList.remove("show");
          if (btnCfg) btnCfg.classList.remove("active");
          return;
        }
        if (streaming) stage.classList.toggle("hud-hidden");
      });
    }

    if (btnBlackout && blackout) {
      btnBlackout.addEventListener("click", () => blackout.classList.add("show"));
      blackout.addEventListener("click", () => blackout.classList.remove("show"));
    }
    window.addEventListener("beforeunload", () => { if (streaming) navigator.sendBeacon("/api/cam/stop"); });

    if (location.hash === "#cam") {
      const jumpCam = () => {
        const mp = $("monPager");
        if (mp && mp.clientWidth > 0) {
          mp.scrollLeft = 2 * mp.clientWidth;
          document.querySelectorAll("#monDots .mon-dot").forEach((d, i) => d.classList.toggle("active", i === 2));
        } else {
          setMonitorPage(2);
        }
      };
      setTimeout(jumpCam, 60);
      setTimeout(jumpCam, 260);
    }
  })();

  /* === SLIDE 4: PRO OLED TASK MANAGER (ANTI-JUMP, GROUPED APPS, 2-TAP KILL) === */
  let procSort = "ram";
  let procGrouped = true;
  let procFrozen = false;
  let procTouchHoldUntil = 0;
  let procArmedKey = "";
  let procArmTimer = null;
  let procBusy = false;
  let procToastTimer = null;

  function showProcToast(msg, isErr) {
    const el = $("procToast");
    if (!el) return;
    el.textContent = msg;
    el.classList.toggle("err", !!isErr);
    el.classList.add("show");
    clearTimeout(procToastTimer);
    procToastTimer = setTimeout(() => { if (el) el.classList.remove("show"); }, 3000);
  }

  function updateProcFreezeUI() {
    const btn = $("procFreezeBtn");
    const dot = $("procLiveDot");
    if (btn) {
      btn.classList.toggle("frozen", procFrozen);
      btn.textContent = procFrozen ? "▶ LIVE" : "⏸ FREEZE";
    }
    if (dot) dot.classList.toggle("frozen", procFrozen);
  }

  function toggleProcFreeze() {
    procFrozen = !procFrozen;
    updateProcFreezeUI();
    if (!procFrozen) fetchProcs(true);
  }

  function toggleProcGroup() {
    procGrouped = !procGrouped;
    const b = $("procGroupBtn");
    if (b) {
      b.classList.toggle("active", procGrouped);
      b.textContent = procGrouped ? "APPS" : "PIDs";
    }
    fetchProcs(true);
  }

  function setProcSort(s) {
    procSort = (s === "cpu") ? "cpu" : "ram";
    const bc = $("procSortCpu"), br = $("procSortRam");
    if (bc) bc.classList.toggle("active", procSort === "cpu");
    if (br) br.classList.toggle("active", procSort === "ram");
    fetchProcs(true);
  }

  function fmtRam(mb) {
    const n = Number(mb) || 0;
    return n >= 1024 ? (n / 1024).toFixed(2) + " GB" : Math.round(n) + " MB";
  }

  function escHtml(s) {
    return String(s || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }

  function renderProcs(list, summary) {
    if (summary) {
      setTxt("procSummary", `${summary.total_procs} procs · RAM ${summary.ram_used_gb}/${summary.ram_total_gb}G (${Math.round(summary.ram_pct)}%)`);
    }
    const box = $("procList");
    if (!box) return;
    if (!Array.isArray(list) || !list.length) {
      box.innerHTML = `<div class="proc-empty">No processes found</div>`;
      return;
    }
    const prevScroll = box.scrollTop;
    box.innerHTML = list.map(p => {
      const rawName = String(p.name || "process");
      const cleanName = escHtml(rawName.replace(/\.exe$/i, ""));
      const wTitle = p.title ? escHtml(p.title) : "";
      const cpu = Number(p.cpu) || 0;
      const cpuCls = cpu >= 30 ? "hot" : (cpu >= 10 ? "warm" : "");
      const ram = Number(p.ram_mb) || 0;
      const ramPct = Number(p.ram_pct) || 0;
      const ramCls = ram >= 1500 ? "hot" : (ram >= 550 ? "warm" : "");
      const barPct = procSort === "cpu" ? Math.min(100, cpu) : Math.min(100, ramPct * 2.5);
      const barCls = procSort === "cpu" ? cpuCls : ramCls;
      const cnt = Number(p.count) || 1;
      const thr = Number(p.threads) || 0;
      const prot = !!p.protected;
      const itemKey = procGrouped ? ("app:" + rawName.toLowerCase()) : ("pid:" + p.pid);
      const isArmed = procArmedKey === itemKey;
      const safeArg = rawName.replace(/\\/g, "\\\\").replace(/'/g, "\\'");
      return `<div class="proc-row ${wTitle ? "has-win" : ""}" data-pkey="${escHtml(itemKey)}">
      <div class="proc-info">
        <div class="proc-name-line">
          <span class="proc-name">${cleanName}</span>
          ${cnt > 1 ? `<span class="proc-cnt">${cnt}×</span>` : ""}
        </div>
        ${wTitle ? `<span class="proc-wtitle">${wTitle}</span>` : ""}
        <div class="proc-sub">
          <span>PID ${p.pid}</span>
          ${thr ? `<span>${thr} thr</span>` : ""}
          <span>${ramPct.toFixed(1)}% RAM</span>
        </div>
      </div>
      <div class="proc-stats">
        <div class="proc-stat-row">
          <span class="proc-stat-lbl">RAM</span>
          <span class="proc-stat-val ${ramCls}">${fmtRam(ram)}</span>
        </div>
        <div class="proc-stat-row">
          <span class="proc-stat-lbl">CPU</span>
          <span class="proc-stat-val ${cpuCls}">${cpu.toFixed(1)}%</span>
        </div>
        <div class="proc-mini-bar"><div class="proc-mini-fill ${barCls}" style="width:${barPct.toFixed(0)}%"></div></div>
      </div>
      <button type="button" class="proc-kill-btn ${isArmed ? "armed" : ""}" ${prot ? "disabled title='Protected System'" : `onclick="onKillTap(${p.pid}, '${safeArg}', this)"`}>${prot ? "SYS" : (isArmed ? "SURE?" : "KILL")}</button>
    </div>`;
    }).join("");
    box.scrollTop = prevScroll;
  }

  async function fetchProcs(force) {
    if (procBusy && !force) return;
    if (!force && (procFrozen || Date.now() < procTouchHoldUntil || procArmedKey)) return;
    const mp = $("monPager");
    const onProcSlide = mp && mp.clientWidth > 0 && Math.round(mp.scrollLeft / mp.clientWidth) === 3;
    if (!force && !onProcSlide) return;
    procBusy = true;
    try {
      const res = await fetch(`/api/procs?sort=${procSort}&grouped=${procGrouped ? 1 : 0}&t=${Date.now()}`, { cache: "no-store" });
      if (res.ok) {
        const d = await res.json();
        if (d && Array.isArray(d.procs)) renderProcs(d.procs, d.summary);
      }
    } catch { }
    procBusy = false;
  }

  async function onKillTap(pid, exeName, btn) {
    const itemKey = procGrouped ? ("app:" + exeName.toLowerCase()) : ("pid:" + pid);
    // First tap: arm button & pause auto-refresh so list CANNOT jump!
    if (procArmedKey !== itemKey) {
      procArmedKey = itemKey;
      procTouchHoldUntil = Date.now() + 4000;
      document.querySelectorAll(".proc-kill-btn.armed").forEach(b => {
        b.classList.remove("armed");
        b.textContent = "KILL";
      });
      if (btn) {
        btn.classList.add("armed");
        btn.textContent = "SURE?";
      }
      clearTimeout(procArmTimer);
      procArmTimer = setTimeout(() => {
        procArmedKey = "";
        document.querySelectorAll(".proc-kill-btn.armed").forEach(b => {
          b.classList.remove("armed");
          b.textContent = "KILL";
        });
      }, 3500);
      return;
    }

    // Second tap: instant kill!
    clearTimeout(procArmTimer);
    procArmedKey = "";
    const row = btn ? btn.closest(".proc-row") : null;
    if (row) row.classList.add("killing");
    if (btn) { btn.disabled = true; btn.classList.remove("armed"); btn.textContent = "..."; }
    try {
      const body = procGrouped
        ? { name: exeName, sort: procSort, grouped: true }
        : { pid: pid, sort: procSort, grouped: false };
      const res = await fetch("/api/procs/kill", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const d = await res.json();
      if (d.ok) {
        showProcToast(d.detail || `Killed ${exeName}`, false);
        if (Array.isArray(d.procs)) renderProcs(d.procs, d.summary);
      } else {
        showProcToast(d.detail || d.error || "Failed to terminate process", true);
        if (row) row.classList.remove("killing");
        if (btn) { btn.disabled = false; btn.textContent = "KILL"; }
      }
    } catch {
      showProcToast("Error koneksi", true);
      if (row) row.classList.remove("killing");
      if (btn) { btn.disabled = false; btn.textContent = "KILL"; }
    }
  }

  window.setProcSort = setProcSort;
  window.toggleProcFreeze = toggleProcFreeze;
  window.toggleProcGroup = toggleProcGroup;
  window.fetchProcs = fetchProcs;
  window.onKillTap = onKillTap;

  // Only poll Task Manager when user is actually viewing Slide 4 (saves phone CPU & battery)
  setInterval(() => {
    if (document.hidden || _curVertPage !== 1) return;
    const mp = $("monPager");
    if (mp && mp.clientWidth > 0 && Math.round(mp.scrollLeft / mp.clientWidth) === 3) {
      fetchProcs(false);
    }
  }, 5000);
  (function hookProcSlide() {
    const listEl = $("procList");
    if (listEl) {
      const hold = () => { procTouchHoldUntil = Date.now() + 6000; };
      listEl.addEventListener("touchstart", hold, { passive: true });
      listEl.addEventListener("pointerdown", hold, { passive: true });
      listEl.addEventListener("scroll", hold, { passive: true });
    }
    const mp = $("monPager");
    if (mp) {
      mp.addEventListener("scroll", () => {
        if (mp.clientWidth > 0 && Math.round(mp.scrollLeft / mp.clientWidth) === 3) {
          fetchProcs(true);
        }
      }, { passive: true });
    }
    fetchProcs(true);
  })();

  /* === LIVE NOW PLAYING (SMTC ALBUM ART + SYNCED LYRICS + DYNAMIC MEDIA CARD) === */
  (function initNowPlaying() {
    const PLAY_PATH = '<path d="M8 5.5v13l11-6.5z"/>';
    const PAUSE_PATH = '<rect x="6" y="5" width="4" height="14" rx="1"/><rect x="14" y="5" width="4" height="14" rx="1"/>';

    let npState = { active: false, playing: false, position: 0, duration: 0, updated_at: 0, track_id: "", art_url: "" };
    let npSyncedAt = 0;
    let npTrackId = "";
    let npArtUrl = "";
    let npAnimUrl = "";
    let npLyrics = { track_id: "", status: "idle", synced: false, lines: [] };
    let npActiveIdx = -1;
    let npManualScrollUntil = 0;

    function syncAnimArtVideo() {
      const vid = $("npCoverVid");
      const wrap = $("npWrap");
      if (!vid || !wrap) return;
      const canHls = !!(vid.canPlayType && (vid.canPlayType("application/vnd.apple.mpegurl") || vid.canPlayType("application/x-mpegURL")));
      const wantUrl = (canHls && npState.active && npAnimUrl) ? npAnimUrl : "";
      const visible = _curVertPage === 0 && !document.hidden;

      if (!wantUrl) {
        wrap.classList.remove("has-anim");
        if (vid.dataset.src) {
          vid.pause();
          vid.removeAttribute("src");
          vid.dataset.src = "";
          vid.load();
        }
        return;
      }

      if (vid.dataset.src !== wantUrl) {
        wrap.classList.remove("has-anim");
        vid.dataset.src = wantUrl;
        vid.src = wantUrl;
        vid.onplaying = () => {
          if (vid.dataset.src === wantUrl && vid.videoWidth > 0) wrap.classList.add("has-anim");
        };
        vid.onerror = () => { wrap.classList.remove("has-anim"); };
      }

      if (visible && npState.playing) {
        if (vid.paused) vid.play().catch(() => {});
      } else {
        if (!vid.paused) vid.pause();
      }
    }

    function fmtSec(s) {
      const n = Math.max(0, Math.floor(Number(s) || 0));
      return `${Math.floor(n / 60)}:${String(n % 60).padStart(2, "0")}`;
    }

    function curPos() {
      if (!npState.active) return 0;
      let p = Number(npState.position) || 0;
      if (npState.playing && npSyncedAt > 0) {
        p += (performance.now() - npSyncedAt) / 1000;
      }
      const dur = Number(npState.duration) || 0;
      return dur > 0 ? Math.min(dur, Math.max(0, p)) : Math.max(0, p);
    }

    function renderLyricsDom() {
      const box = $("npLyrics");
      const wrap = $("npWrap");
      if (!box) return;
      npActiveIdx = -1;
      const hasLines = !!(npState.active && npLyrics.lines && npLyrics.lines.length);
      if (wrap) wrap.classList.toggle("no-lyrics", !hasLines);
      if (!npState.active) {
        box.innerHTML = '<div class="np-lyr-empty">Lyrics will appear automatically when a song plays</div>';
        return;
      }
      if (npLyrics.status === "loading" || npLyrics.status === "idle") {
        box.innerHTML = '<div class="np-lyr-empty">Searching synced lyrics…</div>';
        return;
      }
      if (!hasLines) {
        box.innerHTML = '<div class="np-lyr-empty">No lyrics available for this track</div>';
        return;
      }
      const cls = npLyrics.synced ? "np-lyr-line" : "np-lyr-line plain";
      box.innerHTML = npLyrics.lines.map((ln, i) =>
        `<div class="${cls}" data-li="${i}">${escHtml(ln.text || "♪")}</div>`
      ).join("");
      box.scrollTop = 0;
    }

    async function fetchLyrics(tid) {
      if (!tid) return;
      try {
        const res = await fetch(`/api/media/lyrics?id=${encodeURIComponent(tid)}&t=${Date.now()}`, { cache: "no-store" });
        if (!res.ok) return;
        const data = await res.json();
        if (data.track_id !== npTrackId) return;
        npLyrics = data;
        renderLyricsDom();
        if (data.status === "loading") {
          setTimeout(() => { if (npTrackId === tid) fetchLyrics(tid); }, 1200);
        }
      } catch {}
    }

    function applyMediaSnapshot(d) {
      if (!d) return;
      npState = d;
      npSyncedAt = performance.now();

      const active = !!d.active;
      const playing = !!d.playing;
      const hasArt = !!(active && d.art_url);

      // Dynamic Control Center Media Card
      const ccCard = $("ctrlMediaPanel");
      if (ccCard) {
        ccCard.classList.toggle("has-art", hasArt);
        ccCard.classList.toggle("is-playing", playing);
      }
      setTxt("ccMediaTitle", active ? (d.title || "Playing") : "MEDIA");
      setTxt("ccMediaArtist", active ? (d.artist || d.album || "Playing on PC") : "No media playing");
      const ccSvg = $("ccPlaySvg");
      if (ccSvg) ccSvg.innerHTML = playing ? PAUSE_PATH : PLAY_PATH;

      // Full-Screen Now Playing Slide
      const npWrap = $("npWrap");
      if (npWrap) {
        npWrap.classList.toggle("has-art", hasArt);
        npWrap.classList.toggle("is-playing", playing);
      }
      setTxt("npTitle", active ? (d.title || "Playing") : "Not Playing");
      setTxt("npArtist", active ? ([d.artist, d.album].filter(Boolean).join(" — ") || "Playing on PC") : "Play Spotify or YouTube Music on your PC");
      const npSvg = $("npPlaySvg");
      if (npSvg) npSvg.innerHTML = playing ? PAUSE_PATH : PLAY_PATH;

      const bestArt = (active && (d.hd_art_url || d.art_url)) || "";
      if (bestArt !== npArtUrl) {
        npArtUrl = bestArt;
        const ccBg = $("ccMediaBg");
        const npBg = $("npBg");
        const ccThumb = $("ccMediaThumb");
        const npCover = $("npCover");
        if (npArtUrl) {
          const bgUrl = d.art_url ? (d.art_url + "&mode=bg") : npArtUrl;
          if (ccBg) ccBg.style.backgroundImage = `url("${bgUrl}")`;
          if (npBg) npBg.style.backgroundImage = `url("${bgUrl}")`;
          if (ccThumb) ccThumb.src = d.art_url || npArtUrl;
          if (npCover) npCover.src = npArtUrl;
        } else {
          if (ccBg) ccBg.style.backgroundImage = "";
          if (npBg) npBg.style.backgroundImage = "";
        }
      }

      if (d.anim_art_url !== npAnimUrl) {
        npAnimUrl = d.anim_art_url || "";
      }
      syncAnimArtVideo();

      const newTid = active ? (d.track_id || "") : "";
      if (newTid !== npTrackId) {
        npTrackId = newTid;
        npLyrics = { track_id: newTid, status: newTid ? "loading" : "idle", synced: false, lines: [] };
        renderLyricsDom();
        if (newTid) fetchLyrics(newTid);
      } else if (newTid && npLyrics.status === "loading" && d.lyrics_status && d.lyrics_status !== "loading") {
        fetchLyrics(newTid);
      }
    }

    function tickNowPlaying() {
      if (document.hidden || !npState.active) return;
      const onNp = _curVertPage === 0;
      const onMon = _curVertPage === 1;
      if (!onNp && !onMon) return;

      const pos = curPos();
      const dur = Number(npState.duration) || 0;
      const pct = dur > 0 ? Math.min(100, (pos / dur) * 100) : 0;

      if (onMon) {
        const ccProg = $("ccMediaProgFill");
        if (ccProg) ccProg.style.width = pct.toFixed(1) + "%";
        syncAnimArtVideo();
        return;
      }
      syncAnimArtVideo();

      const npProg = $("npProgFill");
      if (npProg) npProg.style.width = pct.toFixed(1) + "%";
      setTxt("npCurTime", fmtSec(pos));
      setTxt("npDurTime", fmtSec(dur));

      if (!npLyrics.synced || !npLyrics.lines.length) return;
      // Highlight synced lyric line with slight +0.25s visual anticipation
      const t = pos + 0.25;
      let idx = -1;
      for (let i = 0; i < npLyrics.lines.length; i++) {
        if (npLyrics.lines[i].t <= t) idx = i;
        else break;
      }
      if (idx === npActiveIdx) return;
      npActiveIdx = idx;

      const box = $("npLyrics");
      if (!box) return;
      const nodes = box.querySelectorAll(".np-lyr-line");
      nodes.forEach((el, i) => {
        el.classList.toggle("active", i === idx);
        el.classList.toggle("past", i < idx);
      });
      if (idx >= 0 && nodes[idx] && Date.now() > npManualScrollUntil) {
        const el = nodes[idx];
        const targetTop = el.offsetTop - (box.clientHeight * 0.48) + (el.clientHeight * 0.5);
        box.scrollTo({ top: Math.max(0, targetTop), behavior: "smooth" });
      }
    }

    let _mediaPollTimer = null;
    async function pollMedia() {
      if (!document.hidden) {
        try {
          const res = await fetch("/api/media/now?t=" + Date.now(), { cache: "no-store" });
          if (res.ok) applyMediaSnapshot(await res.json());
        } catch {}
      }
      // 2.5s when viewing Now Playing or Controls, 7s when on Telemetry/Shortcuts
      const nextMs = (_curVertPage === 0 || _curVertPage === 1) ? 2500 : 7000;
      _mediaPollTimer = setTimeout(pollMedia, nextMs);
    }

    const lyrBox = $("npLyrics");
    if (lyrBox) {
      const hold = () => { npManualScrollUntil = Date.now() + 4500; };
      lyrBox.addEventListener("touchstart", hold, { passive: true });
      lyrBox.addEventListener("wheel", hold, { passive: true });
    }

    pollMedia();
    setInterval(tickNowPlaying, 450);
  })();