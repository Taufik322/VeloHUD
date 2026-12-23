const CHECKS = [
  "show_gpu", "show_cpu", "show_ram", "show_network", "show_fan", "show_power", "show_storage", "show_disk0", "show_disk1",
  "show_graphs", "show_gpu_graph", "show_cpu_graph", "show_net_graph", "show_corner_accents", "oled_pixel_shift",
  "show_gpu_name", "show_gpu_temp", "show_gpu_load", "show_gpu_clock", "show_gpu_vram", "show_gpu_power", "show_gpu_memclk", "show_gpu_fan",
  "show_cpu_temp", "show_cpu_load", "show_cpu_clock", "show_cpu_power", "show_fps", "show_frametime", "show_cpu_cores",
  "show_ram_total", "show_ram_used", "show_ram_free",
  "show_net_down", "show_net_up", "show_battery", "show_igpu", "show_system_info",
  "show_ctrl_volume", "show_ctrl_brightness", "show_ctrl_media", "show_ctrl_kbd", "show_ctrl_sys"
];
const NUMS = ["refresh_ms", "warn_temp", "hot_temp"];

const flags = {};
CHECKS.forEach(k => { flags[k] = true; });
flags.show_disk0 = false;
flags.show_disk1 = false;
flags.show_fps = false;

const nums = { refresh_ms: 1000, warn_temp: 72, hot_temp: 85 };
const styles = {
  ram_style: "pie", cpu_style: "arc", gpu_style: "arc",
  net_style: "chart", disk_style: "chart", color_theme: "msi", osd_style: "capsule", lock_font: "bebas", lock_italic: true, lock_scale: 100, lock_cat: true, lock_cat_skin: "classic", ui_template: "pure",
  device_model: "auto"
};

const UI_TEMPLATES = {
  pure: "Pure OLED", flat: "Studio Flat", tacho: "Tachometer", minimal: "Minimal",
  cyber: "Cyberpunk", retro: "Retro CRT", paper: "E-Ink Light", liquid: "Liquid Tank",
  vumeter: "VU-Meter", avionics: "Avionics HUD", dotmatrix: "Dot-Matrix", splitbar: "Split-Bar",
  editorial: "Acid Editorial",
};

const THEMES = {
  msi: { label: "Crimson", dots: ["#ff1e38", "#00e5ff", "#b469ff"] },
  cyberpunk: { label: "Cyberpunk", dots: ["#ff2a85", "#00f0ff", "#facc15"] },
  emerald: { label: "Emerald", dots: ["#00ffa3", "#00d4aa", "#a3e635"] },
  arctic: { label: "Arctic", dots: ["#60a5fa", "#22d3ee", "#818cf8"] },
  mono: { label: "Mono", dots: ["#ffffff", "#a1a1aa", "#52525b"] },
  acidlime: { label: "Acid Lime", dots: ["#c8ff2e", "#38f2ff", "#a855f7"] },
};

const DEFAULT_LAYOUT = {
  cpu: { x: 0, y: 0, w: 4, h: 6 }, gpu: { x: 4, y: 0, w: 4, h: 6 },
  ram: { x: 8, y: 0, w: 4, h: 2 }, net: { x: 8, y: 2, w: 4, h: 2 },
  fan: { x: 8, y: 4, w: 2, h: 2 }, power: { x: 10, y: 4, w: 2, h: 2 },
  fps: { x: 6, y: 0, w: 2, h: 1, z: 10 },
  disk0: { x: 8, y: 4, w: 2, h: 2 }, disk1: { x: 10, y: 4, w: 2, h: 2 },
};
const DEFAULT_PORTRAIT = {
  cpu: { x: 0, y: 0, w: 3, h: 5 }, gpu: { x: 3, y: 0, w: 3, h: 5 },
  ram: { x: 0, y: 5, w: 6, h: 3 }, net: { x: 0, y: 8, w: 6, h: 2 },
  fan: { x: 0, y: 10, w: 3, h: 2 }, power: { x: 3, y: 10, w: 3, h: 2 },
  fps: { x: 4, y: 0, w: 2, h: 1, z: 10 },
  disk0: { x: 0, y: 10, w: 3, h: 2 }, disk1: { x: 3, y: 10, w: 3, h: 2 },
};

const DEFAULT_CTRL_LAYOUT = {
  media: { x: 0, y: 0, w: 5, h: 4, z: 1 },
  sys: { x: 0, y: 4, w: 5, h: 2, z: 1 },
  kbd: { x: 5, y: 0, w: 3, h: 6, z: 1 },
  brightness: { x: 8, y: 0, w: 2, h: 6, z: 1 },
  volume: { x: 10, y: 0, w: 2, h: 6, z: 1 },
};
const DEFAULT_CTRL_PORTRAIT = {
  media: { x: 0, y: 0, w: 6, h: 3, z: 1 },
  kbd: { x: 0, y: 3, w: 2, h: 6, z: 1 },
  brightness: { x: 2, y: 3, w: 2, h: 6, z: 1 },
  volume: { x: 4, y: 3, w: 2, h: 6, z: 1 },
  sys: { x: 0, y: 9, w: 6, h: 3, z: 1 },
};

const CTRL_META = {
  volume: { label: "Volume", color: "#00e5ff", flag: "show_ctrl_volume" },
  brightness: { label: "Brightness", color: "#ffb300", flag: "show_ctrl_brightness" },
  media: { label: "Media", color: "#c084fc", flag: "show_ctrl_media" },
  kbd: { label: "KBD Light", color: "#34d399", flag: "show_ctrl_kbd" },
  sys: { label: "Actions", color: "#ff3b5c", flag: "show_ctrl_sys" },
};

const CARD_META = {
  cpu: { label: "CPU", color: "#00e5ff", flag: "show_cpu" },
  gpu: { label: "GPU", color: "#ff3b5c", flag: "show_gpu" },
  ram: { label: "RAM", color: "#c084fc", flag: "show_ram" },
  net: { label: "Network", color: "#22c55e", flag: "show_network" },
  fan: { label: "Fan", color: "#34d399", flag: "show_fan" },
  power: { label: "Power", color: "#fbbf24", flag: "show_power" },
  fps: { label: "FPS", color: "#4ade80", flag: "show_fps" },
  disk0: { label: "SSD", color: "#f59e0b", flag: "show_disk0" },
  disk1: { label: "HDD", color: "#38bdf8", flag: "show_disk1" },
};

const CARD_ICONS = {
  cpu: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6"/><path d="M9 1v3M15 1v3M9 20v3M15 20v3M20 9h3M20 14h3M1 9h3M1 14h3"/></svg>`,
  gpu: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="6" width="20" height="12" rx="2"/><circle cx="9" cy="12" r="3"/><circle cx="16.5" cy="12" r="2.2"/></svg>`,
  ram: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="7" width="20" height="10" rx="2"/><path d="M6 17v3M10 17v3M14 17v3M18 17v3M7 11h2M12 11h2M17 11h1"/></svg>`,
  net: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.55a11 11 0 0 1 14.08 0"/><path d="M8.53 16.11a6 6 0 0 1 6.95 0"/><circle cx="12" cy="20" r="1"/></svg>`,
  fan: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M10.83 16.38a6.08 6.08 0 0 1-8.62-7l5.41 1.45a6.08 6.08 0 0 1 7-8.62l-1.45 5.41a6.08 6.08 0 0 1 8.62 7l-5.41-1.45a6.08 6.08 0 0 1-7 8.62l1.45-5.41Z"/><circle cx="12" cy="12" r="2"/></svg>`,
  power: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>`,
  fps: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 14l4-4"/><path d="M3.34 19a10 10 0 1 1 17.32 0"/></svg>`,
  disk0: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 15h4M16 15h1"/></svg>`,
  disk1: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"/><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"/></svg>`,
  volume: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/><path d="M19.07 4.93a10 10 0 0 1 0 14.14"/></svg>`,
  brightness: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/></svg>`,
  media: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="5 3 19 12 5 21 5 3"/></svg>`,
  kbd: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="4" width="20" height="16" rx="2"/><path d="M6 8h.01M10 8h.01M14 8h.01M18 8h.01M8 12h.01M12 12h.01M16 12h.01M7 16h10"/></svg>`,
  sys: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M18.36 6.64a9 9 0 1 1-12.73 0"/><line x1="12" y1="2" x2="12" y2="12"/></svg>`,
};

const CARD_STYLE_OPTS = {
  cpu: { key: "cpu_style", opts: [["arc", "Arc Gauge"], ["chart", "Chart"], ["compact", "Compact"]] },
  gpu: { key: "gpu_style", opts: [["arc", "Arc Gauge"], ["chart", "Chart"], ["compact", "Compact"]] },
  ram: { key: "ram_style", opts: [["pie", "Pie Ring"], ["arc", "Arc Gauge"], ["chart", "Chart"]] },
  net: { key: "net_style", opts: [["chart", "Chart"], ["text", "Numbers"]] },
  disk0: { key: "disk_style", opts: [["chart", "Chart"], ["text", "Numbers"]] },
  disk1: { key: "disk_style", opts: [["chart", "Chart"], ["text", "Numbers"]] },
};

const CARD_SENSORS = {
  gpu: [
    ["show_gpu_name", "Model"], ["show_gpu_temp", "Temp"], ["show_gpu_load", "Load"],
    ["show_gpu_clock", "Core Clock"], ["show_gpu_vram", "VRAM"], ["show_gpu_power", "Power"],
    ["show_gpu_memclk", "Mem Clock"], ["show_gpu_fan", "Fan"], ["show_gpu_graph", "Chart"]
  ],
  cpu: [
    ["show_cpu_temp", "Temp"], ["show_cpu_load", "Load"], ["show_cpu_clock", "Clock"],
    ["show_cpu_power", "Power"], ["show_frametime", "Frametime"], ["show_cpu_cores", "8 Cores"],
    ["show_cpu_graph", "Chart"]
  ],
  ram: [
    ["show_ram_total", "Total GB"], ["show_ram_used", "Used"], ["show_ram_free", "Free"]
  ],
  net: [
    ["show_net_down", "Download"], ["show_net_up", "Upload"], ["show_net_graph", "Chart"],
    ["show_battery", "Battery"], ["show_igpu", "iGPU"], ["show_system_info", "Host / Uptime"]
  ],
};

const DEFAULT_INNER_LAYOUT = {
  cpu: { head: { x: 0, y: 0, w: 6, h: 1 }, visual: { x: 0, y: 1, w: 6, h: 3 }, stats: { x: 0, y: 4, w: 6, h: 1 }, graph: { x: 0, y: 5, w: 6, h: 1 } },
  gpu: { head: { x: 0, y: 0, w: 6, h: 1 }, visual: { x: 0, y: 1, w: 6, h: 3 }, stats: { x: 0, y: 4, w: 6, h: 1 }, graph: { x: 0, y: 5, w: 6, h: 1 } },
  net: { head: { x: 0, y: 0, w: 6, h: 1 }, stats: { x: 0, y: 1, w: 6, h: 2 }, graph: { x: 0, y: 3, w: 6, h: 3 } },
  disk0: { head: { x: 0, y: 0, w: 6, h: 1 }, stats: { x: 0, y: 1, w: 6, h: 2 }, graph: { x: 0, y: 3, w: 6, h: 3 } },
  disk1: { head: { x: 0, y: 0, w: 6, h: 1 }, stats: { x: 0, y: 1, w: 6, h: 2 }, graph: { x: 0, y: 3, w: 6, h: 3 } },
};

const PART_META = {
  head: { label: "Header", color: "#a1a1aa" },
  visual: { label: "Gauge", color: "#38bdf8" },
  stats: { label: "Metrics", color: "#fbbf24" },
  graph: { label: "Chart", color: "#34d399" },
};

const EYE_ON_SVG = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M1 12s4-7 11-7 11 7 11 7-4 7-11 7-11-7-11-7z"/><circle cx="12" cy="12" r="3"/></svg>`;
const EYE_OFF_SVG = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17.94 17.94A10.94 10.94 0 0 1 12 19c-7 0-11-7-11-7a21.8 21.8 0 0 1 5.06-5.94"/><path d="M9.9 4.24A10.8 10.8 0 0 1 12 4c7 0 11 7 11 7a21.8 21.8 0 0 1-2.16 3.19"/><line x1="1" y1="1" x2="23" y2="23"/></svg>`;

let layout = JSON.parse(JSON.stringify(DEFAULT_LAYOUT));
let layout_portrait = JSON.parse(JSON.stringify(DEFAULT_PORTRAIT));
let ctrl_layout = JSON.parse(JSON.stringify(DEFAULT_CTRL_LAYOUT));
let ctrl_layout_portrait = JSON.parse(JSON.stringify(DEFAULT_CTRL_PORTRAIT));
let layouts_by_template = {};
let saved_grid_presets = [];
let card_inner_order = {};
let card_inner_layout = {};
let shortcuts = [];

let curMonPage = 0; // 0 = Telemetry, 1 = Laptop Controls
let selectedCanvasCard = "cpu";
let selectedCtrlCard = "volume";
let selectedInnerPart = "visual";
let expandedGroups = {};
let layerDragCtx = null;
let curOri = "landscape";
let layoutHistory = [];

function getActiveMeta() { return curMonPage === 1 ? CTRL_META : CARD_META; }
function getActiveSelected() { return curMonPage === 1 ? selectedCtrlCard : selectedCanvasCard; }
function setActiveSelected(id) { if (curMonPage === 1) selectedCtrlCard = id; else selectedCanvasCard = id; }

function setMonPage(p) {
  curMonPage = p === 1 ? 1 : 0;
  const b0 = document.getElementById("monPage0");
  const b1 = document.getElementById("monPage1");
  if (b0) b0.classList.toggle("active", curMonPage === 0);
  if (b1) b1.classList.toggle("active", curMonPage === 1);
  const fr = document.getElementById("liveDashFrame");
  if (fr && fr.contentWindow) {
    if (typeof fr.contentWindow._snapToDashboard === "function") {
      fr.contentWindow._snapToDashboard();
    }
    if (typeof fr.contentWindow.setMonitorPage === "function") {
      fr.contentWindow.setMonitorPage(curMonPage);
    }
  }
  renderAll();
}

document.addEventListener("keydown", e => {
  if (e.key === "Escape") toggleSysDrawer(false);
});

/* === NAVIGATION === */
function switchScreen(btn) {
  document.querySelectorAll(".workspace").forEach(s => s.classList.remove("active"));
  document.querySelectorAll(".nav-item").forEach(b => b.classList.remove("active"));
  document.getElementById(btn.dataset.screen).classList.add("active");
  btn.classList.add("active");
  if (btn.dataset.screen === "screenMonitor") {
    requestAnimationFrame(() => { fitLivePhone(); syncLiveIframe(); });
  } else if (btn.dataset.screen === "screenThemes") {
    renderLookPane();
  } else if (btn.dataset.screen === "screenShortcuts") {
    renderShortcutEditor();
    requestAnimationFrame(() => fitScPhone());
  } else if (btn.dataset.screen === "screenWebcam") {
    pollWebcamState();
  } else if (btn.dataset.screen === "screenLaptop") {
    renderOsdStyleGrid();
    pollHardwareState();
  }
}

function switchDockTab(btn) {
  document.querySelectorAll(".insp-pane").forEach(p => p.classList.remove("active"));
  document.querySelectorAll(".insp-tab").forEach(b => b.classList.remove("active"));
  document.getElementById(btn.dataset.dtab).classList.add("active");
  btn.classList.add("active");
}

function focusCardStudio(id) {
  setActiveSelected(id);
  const tabBtn = document.querySelector('.insp-tab[data-dtab="dtabCard"]');
  if (tabBtn && !tabBtn.classList.contains("active")) switchDockTab(tabBtn);
  renderAll();
}

function toggleSysDrawer(open) {
  const dr = document.getElementById("sysDrawer");
  if (dr) dr.classList.toggle("show", !!open);
}

const DEVICE_PROFILES = {
  auto: { w: 412, h: 915, label: "Universal / Android" },
  iphone16: { w: 393, h: 852, label: "iPhone (Dynamic Island)" },
  iphonex: { w: 375, h: 812, label: "iPhone (Notch)" },
  tablet: { w: 600, h: 1024, label: "Tablet / Mini Display" },
};

/* === LIVE DEVICE SCALING & SYNC === */
function getDeviceDims() {
  return DEVICE_PROFILES[styles.device_model] || DEVICE_PROFILES.auto;
}

function fitLivePhone() {
  const stage = document.getElementById("psStage");
  const scaler = document.getElementById("livePhoneScaler");
  if (!stage || !scaler) return;
  const availW = Math.max(200, stage.clientWidth - 28);
  const availH = Math.max(200, stage.clientHeight - 28);
  const d = getDeviceDims();
  const pw = (curOri === "portrait" ? d.w : d.h) + 10;
  const ph = (curOri === "portrait" ? d.h : d.w) + 10;
  const scale = Math.min(availW / pw, availH / ph, 1.22);
  scaler.style.transform = `scale(${scale.toFixed(4)})`;
}

function fitScPhone() {
  const stage = document.getElementById("scStage");
  const scaler = document.getElementById("scPhoneScaler");
  if (!stage || !scaler) return;
  const availW = Math.max(200, stage.clientWidth - 28);
  const availH = Math.max(200, stage.clientHeight - 28);
  const d = getDeviceDims();
  const pw = (scOri === "portrait" ? d.w : d.h) + 10;
  const ph = (scOri === "portrait" ? d.h : d.w) + 10;
  const scale = Math.min(availW / pw, availH / ph, 1.22);
  scaler.style.transform = `scale(${scale.toFixed(4)})`;
}

function setScOri(o) {
  scOri = o === "portrait" ? "portrait" : "landscape";
  const bL = document.getElementById("scOriLand");
  const bP = document.getElementById("scOriPort");
  if (bL) bL.classList.toggle("active", scOri === "landscape");
  if (bP) bP.classList.toggle("active", scOri === "portrait");
  const ch = document.getElementById("scPhoneChassis");
  if (ch) ch.classList.toggle("portrait", scOri === "portrait");
  const hint = document.getElementById("scGridHint");
  if (hint) hint.innerHTML = scOri === "portrait" ? "6&times;12 Grid" : "12&times;6 Grid";
  renderShortcutEditor();
  requestAnimationFrame(() => fitScPhone());
}

function syncDeviceModelUI() {
  const m = DEVICE_PROFILES[styles.device_model] ? styles.device_model : "auto";
  const sel = document.getElementById("devModelSel");
  if (sel) sel.value = m;
  const scSel = document.getElementById("scDevModelSel");
  if (scSel) scSel.value = m;
  for (const id of ["ipxFrame", "scPhoneChassis"]) {
    const el = document.getElementById(id);
    if (!el) continue;
    el.classList.toggle("dev-auto", m === "auto");
    el.classList.toggle("dev-iphonex", m === "iphonex");
    el.classList.toggle("dev-tablet", m === "tablet");
  }
  const iframe = document.getElementById("liveDashFrame");
  if (iframe) iframe.title = "Live " + DEVICE_PROFILES[m].label + " Dashboard";
}

function setDeviceModel(model) {
  styles.device_model = DEVICE_PROFILES[model] ? model : "auto";
  syncDeviceModelUI();
  fitLivePhone();
  fitScPhone();
  renderAll();
  setTimeout(syncLiveIframe, 60);
  save();
}

window.addEventListener("resize", () => { fitLivePhone(); fitScPhone(); });

function buildSettingsPayload() {
  return {
    layout,
    layout_portrait,
    ctrl_layout,
    ctrl_layout_portrait,
    layouts_by_template,
    saved_grid_presets,
    card_inner_order,
    card_inner_layout,
    shortcuts,
    speaker_eq,
    ...styles,
    ...flags,
    ...nums,
  };
}

function syncLiveIframe() {
  const fr = document.getElementById("liveDashFrame");
  if (!fr || !fr.contentWindow) return;
  try {
    if (typeof fr.contentWindow._snapToDashboard === "function") {
      fr.contentWindow._snapToDashboard();
    }
    if (typeof fr.contentWindow.applySettings === "function") {
      fr.contentWindow.applySettings(buildSettingsPayload());
    }
  } catch (e) { }
}

/* === LAYOUT & STATE HELPERS === */
function getDims() { return curOri === "portrait" ? { cols: 6, rows: 12 } : { cols: 12, rows: 6 }; }

function ensureTplLayout(tpl) {
  if (!layouts_by_template[tpl]) {
    layouts_by_template[tpl] = {
      landscape: JSON.parse(JSON.stringify(layout)),
      portrait: JSON.parse(JSON.stringify(layout_portrait)),
    };
  }
  return layouts_by_template[tpl];
}

function getCurLayout() {
  if (curMonPage === 1) {
    const cur = curOri === "portrait" ? ctrl_layout_portrait : ctrl_layout;
    const def = curOri === "portrait" ? DEFAULT_CTRL_PORTRAIT : DEFAULT_CTRL_LAYOUT;
    for (const k of Object.keys(def)) {
      if (!cur[k]) cur[k] = { ...def[k] };
    }
    return cur;
  }
  const tl = ensureTplLayout(styles.ui_template || "pure");
  const cur = tl[curOri];
  const def = curOri === "portrait" ? DEFAULT_PORTRAIT : DEFAULT_LAYOUT;
  for (const k of Object.keys(def)) {
    if (!cur[k]) cur[k] = { ...def[k] };
  }
  return cur;
}

function setCurLayout(v) {
  if (curMonPage === 1) {
    if (curOri === "portrait") ctrl_layout_portrait = v; else ctrl_layout = v;
    return;
  }
  ensureTplLayout(styles.ui_template || "pure")[curOri] = v;
  if (curOri === "portrait") layout_portrait = v; else layout = v;
}

function getDefaultCurLayout() {
  if (curMonPage === 1) return curOri === "portrait" ? DEFAULT_CTRL_PORTRAIT : DEFAULT_CTRL_LAYOUT;
  return curOri === "portrait" ? DEFAULT_PORTRAIT : DEFAULT_LAYOUT;
}

function isCardActive(id) {
  const meta = getActiveMeta()[id];
  if (!meta) return false;
  if ((id === "disk0" || id === "disk1") && !flags.show_storage) return false;
  return !!flags[meta.flag];
}

function toggleQuickCard(id) {
  const meta = getActiveMeta()[id];
  if (!meta) return;
  const flagKey = meta.flag;
  if (id === "disk0" || id === "disk1") {
    if (!flags.show_storage) {
      flags.show_storage = true;
      flags[flagKey] = true;
    } else {
      flags[flagKey] = !flags[flagKey];
    }
  } else {
    flags[flagKey] = !flags[flagKey];
  }
  renderAll();
  save();
}

function toggleFlag(key) {
  flags[key] = !flags[key];
  renderAll();
  save();
}

function setNum(key, val) {
  nums[key] = Number(val) || nums[key];
  syncLiveIframe();
  save();
}

function setOri(ori) {
  curOri = ori;
  document.getElementById("oriLand").classList.toggle("active", ori === "landscape");
  document.getElementById("oriPort").classList.toggle("active", ori === "portrait");
  document.getElementById("ipxFrame").classList.toggle("portrait", ori === "portrait");
  fitLivePhone();
  renderAll();
  setTimeout(syncLiveIframe, 60);
}

function setStyle(key, val) {
  styles[key] = val;
  renderAll();
  save();
}

function setRefreshMs(ms) {
  nums.refresh_ms = ms;
  syncRateSeg();
  save();
}

function syncRateSeg() {
  document.querySelectorAll("#rateSeg .seg-btn").forEach(b => {
    b.classList.toggle("active", Number(b.dataset.ms) === Number(nums.refresh_ms));
  });
}

function syncPwrSeg(plan) {
  document.querySelectorAll("#pwrSeg .seg-btn").forEach(b => {
    b.classList.toggle("active", b.dataset.pwr === plan);
  });
}

async function setPowerPlan(plan) {
  syncPwrSeg(plan);
  try {
    const res = await fetch("/api/power", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ plan }),
    });
    const j = await res.json();
    if (j && j.power_plan) syncPwrSeg(j.power_plan);
  } catch (e) { }
}

function syncFanSeg(mode) {
  document.querySelectorAll("#fanSeg .seg-btn").forEach(b => {
    b.classList.toggle("active", b.dataset.fan === mode);
  });
}

async function setFanMode(mode) {
  syncFanSeg(mode);
  try {
    const res = await fetch("/api/fan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode }),
    });
    const j = await res.json();
    if (j && j.fan_mode) syncFanSeg(j.fan_mode);
  } catch (e) { }
}

function pushUndo() {
  layoutHistory.push(JSON.stringify({ ori: curOri, data: getCurLayout() }));
  if (layoutHistory.length > 15) layoutHistory.shift();
  const ub = document.getElementById("undoBtn");
  if (ub) ub.style.display = "grid";
}

function undoLayout() {
  if (!layoutHistory.length) return;
  const snap = JSON.parse(layoutHistory.pop());
  ensureTplLayout(styles.ui_template || "pure")[snap.ori] = snap.data;
  if (snap.ori === "portrait") layout_portrait = snap.data; else layout = snap.data;
  if (!layoutHistory.length) {
    const ub = document.getElementById("undoBtn");
    if (ub) ub.style.display = "none";
  }
  renderAll();
  save();
}

function applyLayoutAction(act) {
  if (act === "auto") autoArrange();
  else if (act === "reset") resetLayout();
  else setPresetLayout(act);
}

function resetLayout() {
  pushUndo();
  setCurLayout(JSON.parse(JSON.stringify(getDefaultCurLayout())));
  renderAll();
  save();
}

function setPresetLayout(name) {
  pushUndo();
  if (curOri === "portrait") {
    if (name === "classic") setCurLayout(JSON.parse(JSON.stringify(DEFAULT_PORTRAIT)));
    else if (name === "rows") setCurLayout({ cpu: { x: 0, y: 0, w: 6, h: 3 }, gpu: { x: 0, y: 3, w: 6, h: 3 }, ram: { x: 0, y: 6, w: 6, h: 2 }, net: { x: 0, y: 8, w: 6, h: 2 }, fan: { x: 0, y: 10, w: 3, h: 2 }, power: { x: 3, y: 10, w: 3, h: 2 }, disk0: { x: 0, y: 10, w: 3, h: 2 }, disk1: { x: 3, y: 10, w: 3, h: 2 } });
    else if (name === "gaming") setCurLayout({ cpu: { x: 0, y: 0, w: 3, h: 6 }, gpu: { x: 3, y: 0, w: 3, h: 6 }, ram: { x: 0, y: 6, w: 6, h: 3 }, net: { x: 0, y: 9, w: 6, h: 3 }, fan: { x: 0, y: 10, w: 3, h: 2 }, power: { x: 3, y: 10, w: 3, h: 2 }, disk0: { x: 0, y: 10, w: 3, h: 2 }, disk1: { x: 3, y: 10, w: 3, h: 2 } });
  } else {
    if (name === "classic") setCurLayout(JSON.parse(JSON.stringify(DEFAULT_LAYOUT)));
    else if (name === "rows") setCurLayout({ cpu: { x: 0, y: 0, w: 4, h: 4 }, gpu: { x: 4, y: 0, w: 4, h: 4 }, ram: { x: 8, y: 0, w: 4, h: 4 }, net: { x: 0, y: 4, w: 6, h: 2 }, fan: { x: 6, y: 4, w: 3, h: 2 }, power: { x: 9, y: 4, w: 3, h: 2 }, disk0: { x: 6, y: 4, w: 3, h: 2 }, disk1: { x: 9, y: 4, w: 3, h: 2 } });
    else if (name === "gaming") setCurLayout({ cpu: { x: 0, y: 0, w: 5, h: 6 }, gpu: { x: 5, y: 0, w: 5, h: 6 }, ram: { x: 10, y: 0, w: 2, h: 3 }, net: { x: 10, y: 3, w: 2, h: 3 }, fan: { x: 8, y: 4, w: 2, h: 2 }, power: { x: 10, y: 4, w: 2, h: 2 }, disk0: { x: 0, y: 4, w: 2, h: 2 }, disk1: { x: 2, y: 4, w: 2, h: 2 } });
  }
  renderAll();
  save();
}

function autoArrange() {
  pushUndo();
  const { cols: GCOLS, rows: GROWS } = getDims();
  const active = Object.keys(getActiveMeta()).filter(isCardActive);
  const n = active.length; if (!n) return;
  const cols = curOri === "portrait" ? (n <= 2 ? 1 : 2) : (n <= 3 ? n : Math.ceil(n / 2));
  const rows = Math.ceil(n / cols);
  const w = Math.floor(GCOLS / cols), h = Math.floor(GROWS / rows);
  const cur = getCurLayout();
  active.forEach((id, i) => {
    const r = Math.floor(i / cols), c = i % cols;
    const prevZ = Number((cur[id] || {}).z) || 1;
    cur[id] = { x: c * w, y: r * h, w: (c === cols - 1 ? GCOLS - c * w : w), h: (r === rows - 1 ? GROWS - r * h : h), z: prevZ };
  });
  renderAll();
  save();
}

function hasOverlap(id, activeIds) {
  const cur = getCurLayout();
  const def = getDefaultCurLayout();
  const a = cur[id] || def[id];
  const az = Number(a.z) || 1;
  return activeIds.some(other => {
    if (other === id) return false;
    const b = cur[other] || def[other];
    const bz = Number(b.z) || 1;
    if (az !== bz) return false;
    return a.x < b.x + b.w && a.x + a.w > b.x && a.y < b.y + b.h && a.y + a.h > b.y;
  });
}

/* === LAYER ORDERING === */
function getSortedCardIds() {
  const cur = getCurLayout();
  const keys = Object.keys(getActiveMeta());
  return [...keys].sort((a, b) => {
    const za = Number((cur[a] || {}).z) || 1;
    const zb = Number((cur[b] || {}).z) || 1;
    if (zb !== za) return zb - za;
    return keys.indexOf(a) - keys.indexOf(b);
  });
}

function commitCardOrder(orderedIds) {
  pushUndo();
  const cur = getCurLayout();
  const def = getDefaultCurLayout();
  const n = orderedIds.length;
  orderedIds.forEach((id, idx) => {
    if (!cur[id]) cur[id] = { ...def[id] };
    cur[id].z = n - idx;
  });
  renderAll();
  save();
}

function moveCardLayer(id, dir) {
  const list = getSortedCardIds();
  const i = list.indexOf(id);
  const j = i + dir;
  if (i < 0 || j < 0 || j >= list.length) return;
  [list[i], list[j]] = [list[j], list[i]];
  commitCardOrder(list);
}

function moveCardExtreme(id, toFront) {
  const list = getSortedCardIds().filter(k => k !== id);
  if (toFront) list.unshift(id); else list.push(id);
  commitCardOrder(list);
}

function getInnerLayoutObj(cardId) {
  if (!card_inner_layout[cardId]) {
    card_inner_layout[cardId] = JSON.parse(JSON.stringify(DEFAULT_INNER_LAYOUT[cardId]));
  }
  return card_inner_layout[cardId];
}

function getSortedInnerParts(cardId) {
  const def = DEFAULT_INNER_LAYOUT[cardId];
  if (!def) return [];
  const lay = card_inner_layout[cardId] || def;
  const keys = Object.keys(def);
  return [...keys].sort((a, b) => {
    const za = Number((lay[a] || def[a] || {}).z) || 1;
    const zb = Number((lay[b] || def[b] || {}).z) || 1;
    if (zb !== za) return zb - za;
    return keys.indexOf(a) - keys.indexOf(b);
  });
}

function commitInnerOrder(cardId, orderedParts) {
  const lay = getInnerLayoutObj(cardId);
  const def = DEFAULT_INNER_LAYOUT[cardId];
  const n = orderedParts.length;
  orderedParts.forEach((p, idx) => {
    if (!lay[p]) lay[p] = { ...def[p] };
    lay[p].z = n - idx;
  });
  renderAll();
  save();
}

function moveInnerLayer(cardId, part, dir) {
  const list = getSortedInnerParts(cardId);
  const i = list.indexOf(part);
  const j = i + dir;
  if (i < 0 || j < 0 || j >= list.length) return;
  [list[i], list[j]] = [list[j], list[i]];
  commitInnerOrder(cardId, list);
}

function toggleInnerPart(key, part) {
  const lay = getInnerLayoutObj(key);
  const b = lay[part] || { ...DEFAULT_INNER_LAYOUT[key][part] };
  b.hidden = !b.hidden;
  lay[part] = b;
  renderAll();
  save();
}

function resetInnerLayout(cardId) {
  const key = cardId || selectedCanvasCard;
  if (!DEFAULT_INNER_LAYOUT[key]) return;
  delete card_inner_layout[key];
  renderAll();
  save();
}

function setInnerPartFont(cardId, part, val, commit) {
  const lay = getInnerLayoutObj(cardId);
  const pb = lay[part] || { ...DEFAULT_INNER_LAYOUT[cardId][part] };
  const fs = Math.max(60, Math.min(200, Math.round(Number(val) || 100)));
  pb.fs = fs;
  lay[part] = pb;
  const vEl = document.getElementById("innerFontVal");
  const sEl = document.getElementById("innerFontSlider");
  if (vEl) vEl.textContent = fs + "%";
  if (sEl && Number(sEl.value) !== fs) sEl.value = fs;
  syncLiveIframe();
  if (commit) {
    renderCardStudio();
    save();
  }
}

/* === POINTER-CAPTURE DRAG & RESIZE ENGINE === */
function attachGridDrag(el, grid, box, opts) {
  const { cols, rows, minW = 1, minH = 1, rzAttr, onSelect, onDragStart, onSnap, onDragEnd, onCommit, formatSmall } = opts;
  el.onpointerdown = e => {
    if (e.target && e.target.closest && e.target.closest("[data-idel]")) return;
    if (e.button !== 0 && e.pointerType === "mouse") return;
    e.preventDefault();
    if (onSelect) onSelect();

    const isRz = !!(e.target && e.target.closest && e.target.closest(`[${rzAttr}]`));
    const rect = grid.getBoundingClientRect();
    const colW = rect.width / cols;
    const rowH = rect.height / rows;
    const startX = e.clientX, startY = e.clientY;
    const orig = {
      x: Number(box.x) || 0,
      y: Number(box.y) || 0,
      w: Number(box.w) || minW,
      h: Number(box.h) || minH,
    };
    const pid = e.pointerId;
    try { el.setPointerCapture(pid); } catch (err) { }

    let moved = false;
    let changed = false;
    const smallEl = el.querySelector("small");

    const onMove = ev => {
      if (ev.pointerId !== pid) return;
      if (!moved && Math.hypot(ev.clientX - startX, ev.clientY - startY) < 4) return;
      if (!moved) {
        moved = true;
        el.classList.add("is-dragging");
        if (onDragStart) onDragStart();
      }
      const dx = Math.round((ev.clientX - startX) / colW);
      const dy = Math.round((ev.clientY - startY) / rowH);
      let nx = orig.x, ny = orig.y, nw = orig.w, nh = orig.h;
      if (isRz) {
        nw = Math.max(minW, Math.min(cols - orig.x, orig.w + dx));
        nh = Math.max(minH, Math.min(rows - orig.y, orig.h + dy));
      } else {
        nx = Math.max(0, Math.min(cols - orig.w, orig.x + dx));
        ny = Math.max(0, Math.min(rows - orig.h, orig.y + dy));
      }
      if (nx !== box.x || ny !== box.y || nw !== box.w || nh !== box.h) {
        box.x = nx; box.y = ny; box.w = nw; box.h = nh;
        changed = true;
        el.style.left = (nx / cols * 100) + "%";
        el.style.top = (ny / rows * 100) + "%";
        el.style.width = (nw / cols * 100) + "%";
        el.style.height = (nh / rows * 100) + "%";
        if (smallEl && formatSmall) smallEl.textContent = formatSmall(box);
        if (onSnap) onSnap(box);
      }
    };

    const finish = ev => {
      if (ev && ev.pointerId !== pid) return;
      el.classList.remove("is-dragging");
      if (moved && onDragEnd) onDragEnd();
      try { el.releasePointerCapture(pid); } catch (err) { }
      el.removeEventListener("pointermove", onMove);
      el.removeEventListener("pointerup", finish);
      el.removeEventListener("pointercancel", finish);
      if (changed && onCommit) onCommit(box, orig);
    };

    el.addEventListener("pointermove", onMove);
    el.addEventListener("pointerup", finish);
    el.addEventListener("pointercancel", finish);
  };
}

/* === PANE 1: CARD STUDIO === */
function renderCardStudio() {
  const picker = document.getElementById("dockCardPicker");
  const body = document.getElementById("dockCardBody");
  if (!picker || !body) return;

  const metaMap = getActiveMeta();
  let id = getActiveSelected();
  if (!metaMap[id]) {
    id = Object.keys(metaMap)[0];
    setActiveSelected(id);
  }
  const meta = metaMap[id];
  const active = isCardActive(id);
  const cur = getCurLayout();
  const def = getDefaultCurLayout();
  const b = cur[id] || def[id];

  // Tint subtle stage spotlight to selected card accent
  document.documentElement.style.setProperty("--accent", meta.color);

  // 1. Hardware Card Matrix
  picker.innerHTML = Object.entries(metaMap).map(([cid, cm]) => {
    const on = isCardActive(cid);
    return `<button type="button" class="cm-tile ${cid === id ? "sel" : ""} ${on ? "" : "off"}" style="--c:${cm.color};" onclick="setActiveSelected('${cid}');renderAll();">
      ${CARD_ICONS[cid] || ""}
      <span>${cm.label}</span>
    </button>`;
  }).join("");

  // 2. Hero Card Header + Stack Controls
  let html = `
    <div class="sec-card">
      <div class="hero-card-row">
        <div class="hero-card-id">
          <div class="hero-card-ico" style="--c:${meta.color};">${CARD_ICONS[id] || ""}</div>
          <div>
            <div class="hero-card-name">${meta.label}</div>
            <div class="hero-card-meta">${b.w}&times;${b.h} grid &middot; (${b.x},${b.y})</div>
          </div>
        </div>
        <input class="ios-switch" type="checkbox" ${active ? "checked" : ""} onchange="toggleQuickCard('${id}')" title="Show or hide card" />
      </div>
      <div class="stack-row">
        <button type="button" class="stack-btn" onclick="moveCardExtreme('${id}',true)">Front</button>
        <button type="button" class="stack-btn" onclick="moveCardLayer('${id}',-1)">Forward &uarr;</button>
        <button type="button" class="stack-btn" onclick="moveCardLayer('${id}',1)">Back &darr;</button>
        <button type="button" class="stack-btn" onclick="moveCardExtreme('${id}',false)">Bottom</button>
      </div>
    </div>
  `;

  // 3. Display Style
  if (CARD_STYLE_OPTS[id]) {
    const { key, opts } = CARD_STYLE_OPTS[id];
    const curVal = styles[key];
    html += `
      <div class="sec-card">
        <div class="sec-title">Display Mode</div>
        <div class="seg-track">
          ${opts.map(([v, lbl]) => `<button type="button" class="seg-btn ${curVal === v ? "active" : ""}" onclick="setStyle('${key}','${v}')">${lbl}</button>`).join("")}
        </div>
      </div>
    `;
  }

  // 4. Embedded 6x6 Inner Card Pad + Custom Font Slider
  if (DEFAULT_INNER_LAYOUT[id]) {
    const lay = card_inner_layout[id] || JSON.parse(JSON.stringify(DEFAULT_INNER_LAYOUT[id]));
    const parts = Object.keys(DEFAULT_INNER_LAYOUT[id]);
    if (!parts.includes(selectedInnerPart)) selectedInnerPart = parts[0];
    const selMeta = PART_META[selectedInnerPart] || { label: selectedInnerPart, color: "#fafafa" };
    const selPb = lay[selectedInnerPart] || DEFAULT_INNER_LAYOUT[id][selectedInnerPart];
    const fs = Number(selPb.fs) || 100;

    const partChecks = parts.map(p => {
      const pm = PART_META[p] || { label: p, color: "#fafafa" };
      const on = !(lay[p] && lay[p].hidden);
      return `<button type="button" class="check-tile ${on ? "on" : ""}" style="--c:${pm.color};" onclick="toggleInnerPart('${id}','${p}')">
        <span class="check-mark">&#10003;</span><span>${pm.label}</span>
      </button>`;
    }).join("");

    html += `
      <div class="sec-card">
        <div class="sec-hdr">
          <span class="sec-title">Inner Grid (6&times;6)</span>
          <button type="button" class="btn-ghost-sm" onclick="resetInnerLayout('${id}')">Reset</button>
        </div>
        <div class="inner-pad" id="dockInnerPad"></div>
        <div class="font-box">
          <div class="font-box-top">
            <span>${selMeta.label} Font Size</span>
            <span class="font-val-pill" id="innerFontVal" onclick="setInnerPartFont('${id}','${selectedInnerPart}',100,true)" title="Click to reset to 100%">${fs}%</span>
          </div>
          <div class="font-slider-row">
            <button type="button" class="step-mini" onclick="setInnerPartFont('${id}','${selectedInnerPart}',${fs - 10},true)">&minus;</button>
            <input type="range" class="tactile-range" id="innerFontSlider" min="60" max="200" step="5" value="${fs}"
              oninput="setInnerPartFont('${id}','${selectedInnerPart}',this.value,false)"
              onchange="setInnerPartFont('${id}','${selectedInnerPart}',this.value,true)" />
            <button type="button" class="step-mini" onclick="setInnerPartFont('${id}','${selectedInnerPart}',${fs + 10},true)">+</button>
          </div>
        </div>
        <div class="sec-hdr">
          <div class="check-grid">${partChecks}</div>
          <div style="display:inline-flex;gap:4px;">
            <button type="button" class="layer-mv" title="Bring ${selMeta.label} Forward" onclick="moveInnerLayer('${id}','${selectedInnerPart}',-1)">&uarr;</button>
            <button type="button" class="layer-mv" title="Send ${selMeta.label} Backward" onclick="moveInnerLayer('${id}','${selectedInnerPart}',1)">&darr;</button>
          </div>
        </div>
      </div>
    `;
  }

  // 5. Card Sensors (Checkmark Tiles)
  if (CARD_SENSORS[id]) {
    const tiles = CARD_SENSORS[id].map(([fk, lbl]) => {
      const on = !!flags[fk];
      return `<button type="button" class="check-tile ${on ? "on" : ""}" style="--c:${meta.color};" onclick="toggleFlag('${fk}')">
        <span class="check-mark">&#10003;</span><span>${lbl}</span>
      </button>`;
    }).join("");
    html += `
      <div class="sec-card">
        <div class="sec-title">${meta.label} Sensors</div>
        <div class="check-grid">${tiles}</div>
      </div>
    `;
  }

  body.innerHTML = html;

  // Mount interactive 6x6 blocks inside #dockInnerPad
  const pad = document.getElementById("dockInnerPad");
  if (pad && DEFAULT_INNER_LAYOUT[id]) {
    const lay = card_inner_layout[id] || JSON.parse(JSON.stringify(DEFAULT_INNER_LAYOUT[id]));
    for (const part of Object.keys(DEFAULT_INNER_LAYOUT[id])) {
      const pbOrig = lay[part] || DEFAULT_INNER_LAYOUT[id][part];
      if (pbOrig.hidden) continue;
      const pMeta = PART_META[part] || { label: part, color: "#fafafa" };
      const pb = { ...pbOrig };
      const pz = Number(pb.z) || 1;
      const pfs = Number(pb.fs) || 100;
      const partEl = document.createElement("div");
      partEl.className = "inline-part";
      partEl.style.left = (pb.x / 6 * 100) + "%";
      partEl.style.top = (pb.y / 6 * 100) + "%";
      partEl.style.width = (pb.w / 6 * 100) + "%";
      partEl.style.height = (pb.h / 6 * 100) + "%";
      partEl.style.zIndex = 5 + pz;
      partEl.style.setProperty("--c", pMeta.color);
      const rowFlex = pb.h === 1 ? "flex-direction:row; gap:6px; padding:0 18px;" : "";
      partEl.innerHTML = `<div class="inline-part-in ${part === selectedInnerPart ? "selected" : ""}" style="${rowFlex}">
        <span>${pMeta.label}</span>
        <small>${pb.w}&times;${pb.h}${pfs !== 100 ? " · " + pfs + "%" : ""}</small>
        <button type="button" class="inline-part-del" data-idel="${part}" title="Hide ${pMeta.label}">&times;</button>
        <div class="rz-handle" data-irz="${part}"></div>
      </div>`;
      const delBtn = partEl.querySelector("[data-idel]");
      delBtn.onpointerdown = ev => ev.stopPropagation();
      delBtn.onclick = ev => {
        ev.stopPropagation();
        toggleInnerPart(id, part);
      };
      attachGridDrag(partEl, pad, pb, {
        cols: 6, rows: 6, minW: 1, minH: 1, rzAttr: "data-irz",
        onSelect: () => {
          if (selectedInnerPart !== part) {
            selectedInnerPart = part;
            renderCardStudio();
            renderLayersPanel();
          }
        },
        onSnap: nb => {
          const targetLay = getInnerLayoutObj(id);
          targetLay[part] = { ...nb, z: pz, fs: pfs };
          syncLiveIframe();
        },
        formatSmall: nb => `${nb.w}×${nb.h}${pfs !== 100 ? " · " + pfs + "%" : ""}`,
        onCommit: nb => {
          const targetLay = getInnerLayoutObj(id);
          targetLay[part] = { ...nb, z: pz, fs: pfs };
          renderAll();
          save();
        },
      });
      pad.appendChild(partEl);
    }
  }
}

/* === PANE 2: PHOTOSHOP VISUAL LAYERS === */
function toggleLayerGroup(id) {
  expandedGroups[id] = !expandedGroups[id];
  renderLayersPanel();
}

function renderLayersPanel() {
  const listEl = document.getElementById("psLayersList");
  if (!listEl) return;
  const sortedCards = getSortedCardIds();
  const metaMap = getActiveMeta();
  const curSel = getActiveSelected();
  listEl.innerHTML = "";

  sortedCards.forEach((id, idx) => {
    const meta = metaMap[id];
    const active = isCardActive(id);
    const hasInner = curMonPage === 0 && !!DEFAULT_INNER_LAYOUT[id];
    const isSel = curSel === id;
    const isExp = hasInner && !!expandedGroups[id];

    const grp = document.createElement("div");
    grp.className = "layer-grp";

    const row = document.createElement("div");
    row.className = `layer-row ${isSel ? "selected" : ""} ${active ? "" : "is-hidden"}`;
    row.draggable = true;
    row.innerHTML = `
      <span class="layer-grip" title="Drag to reorder">&#8942;&#8942;</span>
      <button type="button" class="layer-eye" title="${active ? "Hide card" : "Show card"}">${active ? EYE_ON_SVG : EYE_OFF_SVG}</button>
      ${hasInner
        ? `<button type="button" class="layer-caret" title="Expand inner layers">${isExp ? "&#9662;" : "&#9656;"}</button>`
        : `<span class="layer-caret-sp"></span>`}
      <span class="layer-ico" style="--c:${meta.color};">${CARD_ICONS[id] || ""}</span>
      <span class="layer-name">${meta.label}</span>
      <div class="layer-acts">
        <button type="button" class="layer-mv" data-mv="-1" title="Bring Forward" ${idx === 0 ? "disabled" : ""}>&uarr;</button>
        <button type="button" class="layer-mv" data-mv="1" title="Send Backward" ${idx === sortedCards.length - 1 ? "disabled" : ""}>&darr;</button>
      </div>
    `;

    row.querySelector(".layer-eye").onclick = ev => { ev.stopPropagation(); toggleQuickCard(id); };
    const caret = row.querySelector(".layer-caret");
    if (caret) caret.onclick = ev => { ev.stopPropagation(); toggleLayerGroup(id); };
    row.querySelectorAll(".layer-mv").forEach(btn => {
      btn.onclick = ev => { ev.stopPropagation(); moveCardLayer(id, Number(btn.dataset.mv)); };
    });
    row.onclick = () => { setActiveSelected(id); renderAll(); };
    row.ondblclick = () => { setActiveSelected(id); focusCardStudio(id); };

    row.ondragstart = ev => {
      layerDragCtx = { type: "card", id };
      ev.dataTransfer.effectAllowed = "move";
      ev.dataTransfer.setData("text/plain", id);
    };
    row.ondragover = ev => {
      if (!layerDragCtx || layerDragCtx.type !== "card" || layerDragCtx.id === id) return;
      ev.preventDefault();
      const r = row.getBoundingClientRect();
      const above = ev.clientY < r.top + r.height / 2;
      row.classList.toggle("drag-over-top", above);
      row.classList.toggle("drag-over-bot", !above);
    };
    row.ondragleave = () => row.classList.remove("drag-over-top", "drag-over-bot");
    row.ondrop = ev => {
      ev.preventDefault();
      const r = row.getBoundingClientRect();
      const above = ev.clientY < r.top + r.height / 2;
      row.classList.remove("drag-over-top", "drag-over-bot");
      if (!layerDragCtx || layerDragCtx.type !== "card" || layerDragCtx.id === id) return;
      const list = getSortedCardIds().filter(k => k !== layerDragCtx.id);
      let targetIdx = list.indexOf(id);
      if (!above) targetIdx += 1;
      list.splice(targetIdx, 0, layerDragCtx.id);
      layerDragCtx = null;
      commitCardOrder(list);
    };
    row.ondragend = () => {
      layerDragCtx = null;
      listEl.querySelectorAll(".drag-over-top,.drag-over-bot").forEach(n => n.classList.remove("drag-over-top", "drag-over-bot"));
    };

    grp.appendChild(row);

    if (isExp) {
      const chWrap = document.createElement("div");
      chWrap.className = "layer-children";
      const lay = card_inner_layout[id] || DEFAULT_INNER_LAYOUT[id];
      const parts = getSortedInnerParts(id);
      parts.forEach((part, pIdx) => {
        const pMeta = PART_META[part] || { label: part, color: "#fafafa" };
        const pb = lay[part] || DEFAULT_INNER_LAYOUT[id][part];
        const pVis = !(pb && pb.hidden);
        const pSel = selectedCanvasCard === id && selectedInnerPart === part;

        const prow = document.createElement("div");
        prow.className = `layer-row layer-child ${pSel ? "selected" : ""} ${pVis ? "" : "is-hidden"}`;
        prow.draggable = true;
        prow.innerHTML = `
          <span class="layer-grip">&#8942;&#8942;</span>
          <button type="button" class="layer-eye">${pVis ? EYE_ON_SVG : EYE_OFF_SVG}</button>
          <span style="width:8px;height:8px;border-radius:50%;background:${pMeta.color};flex-shrink:0;"></span>
          <span class="layer-name">${pMeta.label}</span>
          <div class="layer-acts">
            <button type="button" class="layer-mv" data-pmv="-1" ${pIdx === 0 ? "disabled" : ""}>&uarr;</button>
            <button type="button" class="layer-mv" data-pmv="1" ${pIdx === parts.length - 1 ? "disabled" : ""}>&darr;</button>
          </div>
        `;
        prow.querySelector(".layer-eye").onclick = ev => { ev.stopPropagation(); toggleInnerPart(id, part); };
        prow.querySelectorAll(".layer-mv").forEach(btn => {
          btn.onclick = ev => { ev.stopPropagation(); moveInnerLayer(id, part, Number(btn.dataset.pmv)); };
        });
        prow.onclick = () => { selectedInnerPart = part; focusCardStudio(id); };
        prow.ondragstart = ev => {
          ev.stopPropagation();
          layerDragCtx = { type: "part", cardId: id, part };
          ev.dataTransfer.effectAllowed = "move";
          ev.dataTransfer.setData("text/plain", part);
        };
        prow.ondragover = ev => {
          if (!layerDragCtx || layerDragCtx.type !== "part" || layerDragCtx.cardId !== id || layerDragCtx.part === part) return;
          ev.preventDefault();
          const r = prow.getBoundingClientRect();
          const above = ev.clientY < r.top + r.height / 2;
          prow.classList.toggle("drag-over-top", above);
          prow.classList.toggle("drag-over-bot", !above);
        };
        prow.ondragleave = () => prow.classList.remove("drag-over-top", "drag-over-bot");
        prow.ondrop = ev => {
          ev.preventDefault();
          ev.stopPropagation();
          const r = prow.getBoundingClientRect();
          const above = ev.clientY < r.top + r.height / 2;
          prow.classList.remove("drag-over-top", "drag-over-bot");
          if (!layerDragCtx || layerDragCtx.type !== "part" || layerDragCtx.cardId !== id || layerDragCtx.part === part) return;
          const plist = getSortedInnerParts(id).filter(k => k !== layerDragCtx.part);
          let tIdx = plist.indexOf(part);
          if (!above) tIdx += 1;
          plist.splice(tIdx, 0, layerDragCtx.part);
          layerDragCtx = null;
          commitInnerOrder(id, plist);
        };
        prow.ondragend = () => {
          layerDragCtx = null;
          chWrap.querySelectorAll(".drag-over-top,.drag-over-bot").forEach(n => n.classList.remove("drag-over-top", "drag-over-bot"));
        };
        chWrap.appendChild(prow);
      });
      grp.appendChild(chWrap);
    }

    listEl.appendChild(grp);
  });
}

/* === PANE 3: THEME & VISUAL PREVIEWS === */
const TPL_PREVIEWS = {
  pure: `<div class="tp-box tp-pure"><span class="tp-arc"></span><div class="tp-lines"><b></b><i></i></div></div>`,
  flat: `<div class="tp-box tp-flat"><div class="tp-flat-top"><b></b><span>64&deg;</span></div><div class="tp-flat-bar"><i></i></div></div>`,
  tacho: `<div class="tp-box tp-tacho"><span class="tp-dial"><i></i></span><b>72%</b></div>`,
  minimal: `<div class="tp-box tp-min"><small>CPU</small><b>58&deg;</b></div>`,
  cyber: `<div class="tp-box tp-cyber"><span class="tp-cy-bar"></span><div class="tp-lines"><b></b><i></i></div></div>`,
  retro: `<div class="tp-box tp-retro"><span>&gt; 62C</span><i></i></div>`,
  paper: `<div class="tp-box tp-paper"><small>CPU</small><b>54&deg;</b><i></i></div>`,
  liquid: `<div class="tp-box tp-liquid"><span class="tp-wave"></span><b>68%</b></div>`,
  vumeter: `<div class="tp-box tp-vu"><span class="g"></span><span class="g"></span><span class="y"></span><span class="r"></span><span></span></div>`,
  avionics: `<div class="tp-box tp-av"><span class="tp-ret"></span><b>65&deg;</b></div>`,
  dotmatrix: `<div class="tp-box tp-dot"><span></span><b>59</b></div>`,
  splitbar: `<div class="tp-box tp-split"><i class="a"></i><i class="b"></i></div>`,
  editorial: `<div class="tp-box tp-editorial"><span class="tp-ed-bar"></span><div class="tp-ed-col"><b>STAND</b><i class="tp-ed-hi">OUT.</i></div></div>`,
};

const LOCK_FONTS = [
  { key: "instrument",   name: "Instrument Serif", tag: "iOS Luxury", sz: "42px", fam: "'Instrument Serif',serif",      wt: 400, trueIt: true },
  { key: "bodoni",       name: "Bodoni Moda",      tag: "Editorial",  sz: "34px", fam: "'Bodoni Moda',serif",           wt: 900, trueIt: true },
  { key: "playfair",     name: "Playfair Display", tag: "Classic",    sz: "34px", fam: "'Playfair Display',serif",      wt: 900, trueIt: true },
  { key: "syne",         name: "Syne",             tag: "Avant-Garde",sz: "30px", fam: "'Syne',sans-serif",             wt: 800, trueIt: false },
  { key: "bebas",        name: "Bebas Neue",       tag: "Tall Nike",  sz: "42px", fam: "'Bebas Neue',sans-serif",       wt: 400, trueIt: false },
  { key: "anton",        name: "Anton",            tag: "Poster",     sz: "38px", fam: "'Anton',sans-serif",            wt: 400, trueIt: false },
  { key: "oswald",       name: "Oswald",           tag: "Tall Bold",  sz: "38px", fam: "'Oswald',sans-serif",           wt: 700, trueIt: false },
  { key: "bigshoulders", name: "Big Shoulders",    tag: "Ultra Tall", sz: "44px", fam: "'Big Shoulders Display',sans-serif", wt: 900, trueIt: false },
  { key: "orbitron",     name: "Orbitron",         tag: "Hypercar",   sz: "26px", fam: "'Orbitron',sans-serif",         wt: 900, trueIt: false },
  { key: "audiowide",    name: "Audiowide",        tag: "Futuristic", sz: "28px", fam: "'Audiowide',sans-serif",        wt: 400, trueIt: false },
  { key: "oxanium",      name: "Oxanium",          tag: "Cyber HUD",  sz: "32px", fam: "'Oxanium',sans-serif",          wt: 800, trueIt: false },
  { key: "michroma",     name: "Michroma",         tag: "Supercar",   sz: "23px", fam: "'Michroma',sans-serif",         wt: 400, trueIt: false },
  { key: "montserrat",   name: "Montserrat Black", tag: "Geometric",  sz: "32px", fam: "'Montserrat',sans-serif",       wt: 900, trueIt: true },
  { key: "unbounded",    name: "Unbounded",        tag: "Wide Art",   sz: "24px", fam: "'Unbounded',sans-serif",        wt: 900, trueIt: false },
  { key: "spacegrotesk", name: "Space Grotesk",    tag: "Swiss Tech", sz: "34px", fam: "'Space Grotesk',sans-serif",    wt: 700, trueIt: false },
  { key: "jetbrains",    name: "JetBrains Mono",   tag: "Nothing OS", sz: "30px", fam: "'JetBrains Mono',monospace",    wt: 800, trueIt: true },
];

function setLockItalic(isIt) {
  styles.lock_italic = !!isIt;
  renderLookPane();
  save();
}

function liveLockScale(val) {
  const n = Math.max(60, Math.min(180, Number(val) || 100));
  styles.lock_scale = n;
  const lbl = document.getElementById("lockScaleVal");
  if (lbl) lbl.textContent = n + "%";
  const rng = document.getElementById("lockScaleRange");
  if (rng && rng.value !== String(n)) rng.value = String(n);
}

function resetLockScale() {
  liveLockScale(100);
  save();
}

function setLockCat(on) {
  styles.lock_cat = !!on;
  renderLookPane();
  save();
}

function renderLookPane() {
  const tp = document.getElementById("themePills");
  if (tp) {
    tp.innerHTML = Object.entries(THEMES).map(([k, t]) => {
      const on = styles.color_theme === k;
      const [c1, c2, c3] = t.dots;
      return `<button type="button" class="pal-card ${on ? "active" : ""}" style="--c1:${c1};--c2:${c2};--c3:${c3};" onclick="setStyle('color_theme','${k}')">
        <div class="pal-preview">
          <div class="pal-p-ring" style="border-color:${c1} ${c2} rgba(255,255,255,0.12) ${c1};"></div>
          <div class="pal-p-bars">
            <span style="width:82%;background:${c1};"></span>
            <span style="width:64%;background:${c2};"></span>
            <span style="width:48%;background:${c3};"></span>
          </div>
        </div>
        <div class="pal-foot">
          <span>${t.label}</span>
          <div class="pal-dots">${t.dots.map(c => `<i style="background:${c};"></i>`).join("")}</div>
        </div>
      </button>`;
    }).join("");
  }

  const tg = document.getElementById("tplGrid");
  if (tg) {
    const tObj = THEMES[styles.color_theme] || THEMES.msi;
    const [c1, c2] = tObj.dots;
    tg.style.setProperty("--tc1", c1);
    tg.style.setProperty("--tc2", c2);
    tg.innerHTML = Object.entries(UI_TEMPLATES).map(([k, name]) => {
      const on = styles.ui_template === k;
      return `<button type="button" class="tpl-card ${on ? "active" : ""}" onclick="setStyle('ui_template','${k}')">
        <div class="tpl-preview">${TPL_PREVIEWS[k] || ""}</div>
        <span class="tpl-name">${name}</span>
      </button>`;
    }).join("");
  }

  const lfg = document.getElementById("lockFontGrid");
  const isIt = styles.lock_italic !== false;
  const itSeg = document.getElementById("lockItalicSeg");
  if (itSeg) {
    itSeg.querySelectorAll(".seg-btn").forEach(b => b.classList.toggle("active", (b.dataset.li === "1") === isIt));
  }
  const curLs = Math.max(60, Math.min(180, Number(styles.lock_scale) || 100));
  const lsLbl = document.getElementById("lockScaleVal");
  if (lsLbl) lsLbl.textContent = curLs + "%";
  const lsRng = document.getElementById("lockScaleRange");
  if (lsRng) lsRng.value = String(curLs);
  const catSw = document.getElementById("lockCatSwitch");
  if (catSw) catSw.checked = styles.lock_cat !== false;
  const tObjSum = THEMES[styles.color_theme] || THEMES.msi;
  const sumDot = document.getElementById("tsPalDot");
  const sumPal = document.getElementById("tsPalName");
  const sumTpl = document.getElementById("tsTplName");
  const sumFont = document.getElementById("tsFontName");
  const catSwAc = document.getElementById("catSwAccent");
  if (sumDot) sumDot.style.background = (tObjSum.dots && tObjSum.dots[0]) || "#38bdf8";
  if (sumPal) sumPal.textContent = tObjSum.label || styles.color_theme;
  if (sumTpl) sumTpl.textContent = UI_TEMPLATES[styles.ui_template] || styles.ui_template;
  if (sumFont) {
    const fObj = LOCK_FONTS.find(f => f.key === (styles.lock_font || "bebas"));
    sumFont.textContent = fObj ? fObj.name : (styles.lock_font || "Bebas Neue");
  }
  if (catSwAc) catSwAc.style.setProperty("--s1", (tObjSum.dots && tObjSum.dots[0]) || "#c8ff2e");

  const catSeg = document.getElementById("lockCatSkinSeg");
  if (catSeg) {
    const curSkin = styles.lock_cat_skin || "classic";
    catSeg.style.display = styles.lock_cat === false ? "none" : "";
    catSeg.querySelectorAll(".seg-btn").forEach(b => b.classList.toggle("active", b.dataset.catskin === curSkin));
  }
  if (lfg) {
    const tObj = THEMES[styles.color_theme] || THEMES.msi;
    const accent = tObj.dots[0] || "#ff1e38";
    const curLf = styles.lock_font || "bebas";
    lfg.style.setProperty("--lf-accent", accent);
    lfg.innerHTML = LOCK_FONTS.map(f => {
      const sl = isIt ? (f.trueIt ? "font-style:italic;" : "transform:skewX(-10deg);") : "font-style:normal;transform:none;";
      const baseCss = `font-family:${f.fam};font-weight:${f.wt};${sl}`;
      return `
      <button type="button" class="lf-card ${curLf === f.key ? "active" : ""}" onclick="setStyle('lock_font','${f.key}')">
        <div class="lf-preview">
          <span class="lf-date" style="${baseCss}">MON &middot; 14 DEC</span>
          <span class="lf-clock" style="${baseCss}font-size:${f.sz};">18<em>30</em></span>
        </div>
        <div class="lf-meta">
          <strong>${f.name}</strong>
          <small>${f.tag}</small>
        </div>
      </button>`;
    }).join("");
  }

  const gr = document.getElementById("globalToggleRows");
  if (gr) {
    const items = [
      ["show_graphs", "Sparkline Charts"],
      ["show_corner_accents", "Card Corner Accents"],
      ["oled_pixel_shift", "OLED Burn-In Protection"],
    ];
    gr.innerHTML = items.map(([k, lbl]) => `
      <div class="opt-row">
        <span>${lbl}</span>
        <input class="ios-switch" type="checkbox" ${flags[k] ? "checked" : ""} onchange="toggleFlag('${k}')" />
      </div>
    `).join("");
  }
}

function applyPreset(mode) {
  if (mode === "all") {
    CHECKS.forEach(k => { flags[k] = true; });
  } else if (mode === "minimal") {
    CHECKS.forEach(k => { flags[k] = false; });
    ["show_gpu", "show_cpu", "show_gpu_temp", "show_gpu_load", "show_cpu_temp", "show_cpu_load", "oled_pixel_shift"].forEach(k => { flags[k] = true; });
  } else if (mode === "gaming") {
    CHECKS.forEach(k => { flags[k] = false; });
    ["show_gpu", "show_cpu", "show_ram", "show_fan", "show_power", "show_fps",
      "show_gpu_name", "show_gpu_temp", "show_gpu_load", "show_gpu_clock", "show_gpu_vram", "show_gpu_power",
      "show_cpu_temp", "show_cpu_load", "show_cpu_clock", "show_frametime", "show_ram_used", "show_ram_total",
      "show_graphs", "show_gpu_graph", "show_cpu_graph", "show_corner_accents", "oled_pixel_shift"].forEach(k => { flags[k] = true; });
  }
  renderAll();
  save();
}

/* === SAVED GRIDS === */
function renderSavedGridBar() {
  const bar = document.getElementById("savedGridBar");
  if (!bar) return;
  if (!saved_grid_presets.length) {
    bar.innerHTML = "";
    return;
  }
  bar.innerHTML = saved_grid_presets.map((p, i) => `
    <span class="saved-pill" onclick="applySavedGrid(${i})" title="Apply saved grid">
      <span>${String(p.name || "Grid").replace(/</g, "&lt;")}</span>
      <button type="button" onclick="event.stopPropagation(); deleteSavedGrid(${i})" title="Delete">&times;</button>
    </span>
  `).join("");
}

function saveGridPreset() {
  const name = prompt("Name for this Grid Template:", "My Grid " + (saved_grid_presets.length + 1));
  if (!name || !name.trim()) return;
  const activeFlags = {};
  ["show_cpu", "show_gpu", "show_ram", "show_network", "show_fan", "show_power", "show_fps", "show_storage", "show_disk0", "show_disk1"].forEach(k => {
    activeFlags[k] = !!flags[k];
  });
  const tl = ensureTplLayout(styles.ui_template || "pure");
  saved_grid_presets.push({
    id: "gp_" + Date.now(),
    name: name.trim(),
    landscape: JSON.parse(JSON.stringify(tl.landscape)),
    portrait: JSON.parse(JSON.stringify(tl.portrait)),
    card_inner_layout: JSON.parse(JSON.stringify(card_inner_layout)),
    flags: activeFlags,
  });
  renderSavedGridBar();
  save();
}

function applySavedGrid(idx) {
  const p = saved_grid_presets[idx];
  if (!p) return;
  pushUndo();
  const tl = ensureTplLayout(styles.ui_template || "pure");
  if (p.landscape) { tl.landscape = JSON.parse(JSON.stringify(p.landscape)); layout = tl.landscape; }
  if (p.portrait) { tl.portrait = JSON.parse(JSON.stringify(p.portrait)); layout_portrait = tl.portrait; }
  if (p.card_inner_layout) card_inner_layout = JSON.parse(JSON.stringify(p.card_inner_layout));
  if (p.flags) {
    for (const [k, v] of Object.entries(p.flags)) flags[k] = !!v;
  }
  renderAll();
  save();
}

function deleteSavedGrid(idx) {
  saved_grid_presets.splice(idx, 1);
  renderSavedGridBar();
  save();
}

/* === LIVE IPHONE 16 OVERLAY === */
function renderCanvas() {
  syncLiveIframe();
  const { cols: GCOLS, rows: GROWS } = getDims();
  const cur = getCurLayout();
  const def = getDefaultCurLayout();
  const metaMap = getActiveMeta();
  const curSel = getActiveSelected();
  const grid = document.getElementById("ipxGrid");
  if (!grid) return;
  grid.innerHTML = "";
  const activeIds = Object.keys(metaMap).filter(isCardActive);

  for (const id of activeIds) {
    const meta = metaMap[id];
    const bOrig = cur[id] || def[id];
    const b = { ...bOrig };
    const ov = hasOverlap(id, activeIds);
    const cz = Number(b.z) || 1;

    const el = document.createElement("div");
    el.className = "live-card-hit";
    el.style.left = (b.x / GCOLS * 100) + "%";
    el.style.top = (b.y / GROWS * 100) + "%";
    el.style.width = (b.w / GCOLS * 100) + "%";
    el.style.height = (b.h / GROWS * 100) + "%";
    el.style.zIndex = 3 + cz;
    el.style.setProperty("--c", meta.color);

    el.innerHTML = `<div class="live-card-box ${ov ? "overlap" : ""} ${id === curSel ? "selected" : ""}">
      <small class="live-card-size">${meta.label} ${b.w}&times;${b.h}${ov ? " !" : ""}</small>
      <div class="rz-handle" data-rz="${id}"></div>
    </div>`;

    el.ondblclick = ev => {
      ev.stopPropagation();
      setActiveSelected(id);
      focusCardStudio(id);
    };

    attachGridDrag(el, grid, b, {
      cols: GCOLS, rows: GROWS, minW: 1, minH: 1, rzAttr: "data-rz",
      onSelect: () => {
        if (getActiveSelected() !== id) {
          setActiveSelected(id);
          grid.querySelectorAll(".live-card-box").forEach(n => n.classList.remove("selected"));
          el.firstElementChild.classList.add("selected");
          renderCardStudio();
          renderLayersPanel();
        }
      },
      onDragStart: () => grid.classList.add("show-grid"),
      onSnap: nb => {
        cur[id] = { ...nb, z: cz };
        syncLiveIframe();
      },
      onDragEnd: () => grid.classList.remove("show-grid"),
      formatSmall: nb => `${meta.label} ${nb.w}×${nb.h}`,
      onCommit: nb => {
        pushUndo();
        cur[id] = { ...nb, z: cz };
        renderAll();
        save();
      },
    });
    grid.appendChild(el);
  }
}

function renderAll() {
  renderSavedGridBar();
  renderCardStudio();
  renderLayersPanel();
  renderLookPane();
  renderCanvas();
}

/* === WORKSPACE 2: APP SHORTCUTS === */
const SC_ICON_OPTS = [
  ["auto", "Real App Icon"],
  ["custom", "Custom Upload"],
  ["app", "Grid Icon"],
  ["globe", "Web / Globe"],
  ["code", "Code"],
  ["music", "Music"],
  ["game", "Game"],
  ["folder", "Folder"],
  ["terminal", "Terminal"],
  ["video", "Video"],
];

let selScIdx = 0;
let curScPage = 0;
let scPageCount = 1;
let scOri = "landscape";

function scGridDims() {
  return scOri === "portrait"
    ? { cols: 6, rows: 12, xk: "px", yk: "py", wk: "pw", hk: "ph" }
    : { cols: 12, rows: 6, xk: "x", yk: "y", wk: "w", hk: "h" };
}

function syncScPageCount() {
  let maxP = curScPage;
  shortcuts.forEach(s => { const p = Number(s.page) || 0; if (p > maxP) maxP = p; });
  scPageCount = Math.max(1, maxP + 1);
}

function setScPage(p) {
  curScPage = p;
  const pageIdxs = shortcuts.map((s, i) => (Number(s.page) || 0) === curScPage ? i : -1).filter(i => i !== -1);
  if (pageIdxs.length && !pageIdxs.includes(selScIdx)) selScIdx = pageIdxs[0];
  renderShortcutEditor();
}

function addScPage() {
  syncScPageCount();
  curScPage = scPageCount;
  scPageCount += 1;
  renderShortcutEditor();
}

function ensureScCoords() {
  const pageCounters = Object.create(null);
  shortcuts.forEach((s, i) => {
    if (s.page == null) s.page = 0;
    const p = Number(s.page) || 0;
    const idxInPage = pageCounters[p] || 0;
    pageCounters[p] = idxInPage + 1;
    if (s.x == null || s.y == null || s.w == null || s.h == null) {
      s.w = 3; s.h = 3;
      s.x = (idxInPage % 4) * 3;
      s.y = Math.floor(idxInPage / 4) * 3;
      if (s.y + s.h > 6) s.y = 3;
    }
    if (s.px == null || s.py == null || s.pw == null || s.ph == null) {
      s.pw = 2; s.ph = 2;
      s.px = (idxInPage % 3) * 2;
      s.py = Math.min(10, Math.floor(idxInPage / 3) * 2);
    }
  });
}

function scHasOverlap(idx) {
  const a = shortcuts[idx];
  if (!a) return false;
  const ap = Number(a.page) || 0;
  const { xk, yk, wk, hk } = scGridDims();
  return shortcuts.some((b, j) => j !== idx && (Number(b.page) || 0) === ap && a[xk] < b[xk] + b[wk] && a[xk] + a[wk] > b[xk] && a[yk] < b[yk] + b[hk] && a[yk] + a[hk] > b[yk]);
}

function autoArrangeShortcuts() {
  const pageItems = shortcuts.filter(s => (Number(s.page) || 0) === curScPage);
  const n = pageItems.length;
  if (!n) return;
  const { cols: GCOLS, rows: GROWS, xk, yk, wk, hk } = scGridDims();
  const cols = scOri === "portrait"
    ? (n <= 2 ? n : (n <= 6 ? 2 : 3))
    : (n <= 3 ? n : (n <= 8 ? 4 : Math.ceil(n / 2)));
  const rows = Math.max(1, Math.ceil(n / cols));
  const w = Math.max(2, Math.floor(GCOLS / cols));
  const h = Math.max(2, Math.floor(GROWS / rows));
  pageItems.forEach((s, i) => {
    const r = Math.floor(i / cols), c = i % cols;
    s[xk] = Math.min(GCOLS - w, c * w);
    s[yk] = Math.min(GROWS - h, r * h);
    s[wk] = (c === cols - 1) ? Math.max(2, GCOLS - s[xk]) : w;
    s[hk] = (r === rows - 1) ? Math.max(2, GROWS - s[yk]) : h;
  });
  renderShortcutEditor();
  save();
}

function selectShortcut(i) {
  selScIdx = Math.max(0, Math.min(shortcuts.length - 1, i));
  curScPage = Number(shortcuts[selScIdx] && shortcuts[selScIdx].page) || 0;
  renderShortcutEditor();
}

function renderShortcutPreview() {
  ensureScCoords();
  syncScPageCount();
  const ptabs = document.getElementById("scPageTabs");
  if (ptabs) {
    ptabs.innerHTML = Array.from({ length: scPageCount }, (_, p) =>
      `<button class="pill-opt ${p === curScPage ? "active" : ""}" onclick="setScPage(${p})">Page ${p + 1}</button>`
    ).join("");
  }
  const grid = document.getElementById("scPreviewGrid");
  const chips = document.getElementById("scQuickChips");
  const pageEntries = shortcuts.map((s, i) => [s, i]).filter(([s]) => (Number(s.page) || 0) === curScPage);
  if (chips) {
    chips.innerHTML = pageEntries.map(([s, i]) => `
      <button class="saved-pill" style="${i === selScIdx ? "border-color:#fafafa;background:var(--elev-3);" : ""}" onclick="selectShortcut(${i})">
        <span style="width:7px;height:7px;border-radius:50%;background:${s.color || "#fafafa"};"></span>
        <span>${String(s.name || "App").replace(/</g, "&lt;")}</span>
      </button>
    `).join("");
  }
  if (!grid) return;
  const { cols: GCOLS, rows: GROWS, xk, yk, wk, hk } = scGridDims();
  grid.innerHTML = "";
  pageEntries.forEach(([s, i]) => {
    const el = document.createElement("div");
    el.className = "sc-box";
    el.dataset.scIdx = String(i);
    el.style.left = (s[xk] / GCOLS * 100) + "%";
    el.style.top = (s[yk] / GROWS * 100) + "%";
    el.style.width = (s[wk] / GCOLS * 100) + "%";
    el.style.height = (s[hk] / GROWS * 100) + "%";
    el.style.setProperty("--sc", s.color || "#fafafa");
    const curIc = s.icon || "auto";
    const fb = `<div class="sc-box-fb">${curIc === "auto" || curIc === "custom" ? (s.name || "AP").slice(0, 2).toUpperCase() : curIc.slice(0, 2).toUpperCase()}</div>`;
    const icoSrc = curIc === "custom" && s.custom_icon
      ? s.custom_icon
      : `/api/icon?id=${encodeURIComponent(s.id)}&icv=2&v=${encodeURIComponent(s.target || "")}`;
    const useImg = curIc === "auto" || (curIc === "custom" && !!s.custom_icon);
    const icoHtml = useImg
      ? `<img src="${icoSrc}" onerror="this.style.display='none';this.nextElementSibling.style.display='grid';" /><div class="sc-box-fb" style="display:none;">${(s.name || "AP").slice(0, 2).toUpperCase()}</div>`
      : fb;
    const safeName = String(s.name || "App").replace(/</g, "&lt;");
    const ov = scHasOverlap(i);
    const hasBg = !!(s.bg_enabled && s.bg_image);
    const hasAmb = !hasBg && !!s.ambient_bg;
    const posCls = s.icon_pos && s.icon_pos !== "center" ? ` pos-${s.icon_pos}` : "";
    const blurPx = Number(s.bg_blur) || 0;
    const bgImg = hasBg
      ? `<img class="sc-box-bg" src="${s.bg_image}" style="${blurPx ? `filter:blur(${blurPx}px);transform:scale(1.1);` : ""}" />`
      : (hasAmb && useImg ? `<img class="sc-box-amb" src="${icoSrc}" onerror="this.style.display='none'" />` : "");
    const icoScale = ((Number(s.icon_scale) || 100) / 100).toFixed(2);
    const fntScale = ((Number(s.font_scale) || 100) / 100).toFixed(2);
    const bgDim = ((s.bg_dim != null ? Number(s.bg_dim) : 35) / 100).toFixed(2);
    const hideLbl = !!s.hide_label;
    const sidStr = String(s.id || "");
    let ambHash = i * 7;
    for (let k = 0; k < sidStr.length; k++) ambHash = (ambHash * 31 + sidStr.charCodeAt(k)) & 255;
    const ambCls = hasAmb ? ` has-amb amb-v${ambHash % 6}` : "";
    el.innerHTML = `<div class="sc-box-in ${i === selScIdx ? "sel" : ""} ${ov ? "ov" : ""}${hasBg ? " has-bg" : ""}${ambCls}${hideLbl ? " no-label" : ""}${posCls}" style="--is:${icoScale};--fs:${fntScale};--bg-dim:${bgDim};">
      ${bgImg}
      ${icoHtml}
      ${hideLbl ? "" : `<span>${safeName}</span>`}
      <small>${s[wk]}×${s[hk]}</small>
      <div class="rz-handle" data-srz="${i}"></div>
    </div>`;

    el.onpointerdown = e => {
      e.preventDefault();
      if (selScIdx !== i) {
        selScIdx = i;
        renderShortcutInspector();
        grid.querySelectorAll(".sc-box").forEach(b => b.firstElementChild.classList.toggle("sel", b.dataset.scIdx === String(i)));
      }
      const isRz = !!(e.target && e.target.closest && e.target.closest("[data-srz]"));
      const rect = grid.getBoundingClientRect();
      const colW = rect.width / GCOLS, rowH = rect.height / GROWS;
      const startX = e.clientX, startY = e.clientY;
      const orig = { x: Number(s[xk]) || 0, y: Number(s[yk]) || 0, w: Number(s[wk]) || 2, h: Number(s[hk]) || 2 };
      let changed = false;
      const onMove = ev => {
        const dx = Math.round((ev.clientX - startX) / colW);
        const dy = Math.round((ev.clientY - startY) / rowH);
        if (isRz) {
          s[wk] = Math.max(2, Math.min(GCOLS - orig.x, orig.w + dx));
          s[hk] = Math.max(1, Math.min(GROWS - orig.y, orig.h + dy));
        } else {
          s[xk] = Math.max(0, Math.min(GCOLS - orig.w, orig.x + dx));
          s[yk] = Math.max(0, Math.min(GROWS - orig.h, orig.y + dy));
        }
        if (s[xk] !== orig.x || s[yk] !== orig.y || s[wk] !== orig.w || s[hk] !== orig.h) changed = true;
        el.style.left = (s[xk] / GCOLS * 100) + "%";
        el.style.top = (s[yk] / GROWS * 100) + "%";
        el.style.width = (s[wk] / GCOLS * 100) + "%";
        el.style.height = (s[hk] / GROWS * 100) + "%";
        el.querySelector("small").textContent = `${s[wk]}×${s[hk]}`;
      };
      const onUp = () => {
        window.removeEventListener("pointermove", onMove);
        window.removeEventListener("pointerup", onUp);
        if (changed) { renderShortcutEditor(); save(); }
      };
      window.addEventListener("pointermove", onMove);
      window.addEventListener("pointerup", onUp);
    };
    grid.appendChild(el);
  });
}

function renderShortcutInspector() {
  const box = document.getElementById("scInspector");
  if (!box) return;
  const pageIdxs = shortcuts.map((s, i) => (Number(s.page) || 0) === curScPage ? i : -1).filter(i => i !== -1);
  if (!pageIdxs.length) {
    box.innerHTML = `<div style="color:var(--ink-3);font-size:12.5px;text-align:center;padding:36px 12px;">Page ${curScPage + 1} is empty.<br/>Click <b>+ Add App</b> above to create a tile.</div>`;
    return;
  }
  if (!pageIdxs.includes(selScIdx)) selScIdx = pageIdxs[0];
  const i = selScIdx;
  const s = shortcuts[i];
  const curIc = s.icon || "auto";
  const icoPrev = curIc === "custom" && s.custom_icon
    ? `<img src="${s.custom_icon}" onerror="this.style.opacity='0.25'" />`
    : (curIc === "auto"
      ? `<img src="/api/icon?id=${encodeURIComponent(s.id)}&icv=2&v=${encodeURIComponent(s.target || "")}" onerror="this.style.opacity='0.25'" />`
      : `<span style="font-family:var(--mono);font-weight:800;font-size:13px;color:${s.color || "#fafafa"};">${curIc.slice(0, 2).toUpperCase()}</span>`);

  box.innerHTML = `
    <div class="sec-card">
      <div class="sc-insp-head">
        <div class="sc-insp-ico">${icoPrev}</div>
        <div style="flex:1;min-width:0;">
          <div style="font-size:14px;font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${String(s.name || "App").replace(/</g, "&lt;")}</div>
          <div style="font-family:var(--mono);font-size:10.5px;color:var(--ink-3);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${String(s.target || "No target set").replace(/</g, "&lt;")}</div>
        </div>
        <span class="banner-hint">${scOri === "portrait" ? `${s.pw}&times;${s.ph}` : `${s.w}&times;${s.h}`}</span>
      </div>
      <div class="sc-field">
        <label>App Name</label>
        <input class="txt-input" type="text" value="${(s.name || "").replace(/"/g, "&quot;")}" placeholder="App name" onchange="updSc(${i},'name',this.value)" />
      </div>
      <div class="sc-field">
        <label>Target (.exe / .lnk / URL / URI)</label>
        <input class="txt-input" type="text" value="${(s.target || "").replace(/"/g, "&quot;")}" placeholder="Paste path or https://..." onchange="updSc(${i},'target',this.value)" style="font-family:var(--mono);font-size:11.5px;" />
      </div>
      <div class="sc-field-row">
        <div class="sc-field">
          <label>Icon Style</label>
          <select class="sel-input" onchange="updSc(${i},'icon',this.value)">
            ${SC_ICON_OPTS.map(([v, lbl]) => `<option value="${v}" ${curIc === v ? "selected" : ""}>${lbl}</option>`).join("")}
          </select>
        </div>
        <div class="sc-field">
          <label>Accent</label>
          <input type="color" value="${s.color || "#00e5ff"}" onchange="updSc(${i},'color',this.value)" style="width:44px;height:36px;border:1px solid var(--line);border-radius:9px;background:#09090b;cursor:pointer;padding:3px;" />
        </div>
      </div>
      <div class="preset-row">
        <button class="btn-glass" id="btnExtractIco" onclick="extractScIcon(${i})">Extract Icon</button>
        <button class="btn-primary-sm" onclick="uploadScIcon(${i})">${s.custom_icon ? "Change Icon" : "Custom Icon"}</button>
        ${s.custom_icon ? `<button class="btn-danger-sm" onclick="clearScIcon(${i})">Reset</button>` : ""}
      </div>
    </div>

    <div class="sec-card">
      <div class="sc-field">
        <label>Page</label>
        <div class="seg-track">
          ${Array.from({ length: scPageCount }, (_, p) => `<button class="seg-btn ${(Number(s.page) || 0) === p ? "active" : ""}" onclick="moveScToPage(${i},${p})">P${p + 1}</button>`).join("")}
        </div>
      </div>
      <div class="sc-field">
        <div class="sc-align-head">
          <label>Icon Alignment</label>
          <span class="sc-align-badge">${({
            tl: "Top Left", tc: "Top Center", tr: "Top Right",
            ml: "Mid Left", center: "Center", mr: "Mid Right",
            bl: "Bottom Left", bc: "Bottom Center", br: "Bottom Right"
          })[s.icon_pos || "center"] || "Center"}</span>
        </div>
        <div class="sc-align-grid">
          ${[
            ["tl", "Top Left"], ["tc", "Top Center"], ["tr", "Top Right"],
            ["ml", "Mid Left"], ["center", "Center"], ["mr", "Mid Right"],
            ["bl", "Bottom Left"], ["bc", "Bottom Center"], ["br", "Bottom Right"]
          ].map(([p, title]) => `<button type="button" class="sc-align-cell p-${p} ${(s.icon_pos || "center") === p ? "active" : ""}" title="${title}" onclick="updSc(${i},'icon_pos','${p}')"><span class="al-ico"></span><span class="al-bar"></span></button>`).join("")}
        </div>
      </div>
      <div class="sc-slider-row">
        <div class="sc-slider-head">
          <label>Icon Size</label>
          <span class="sc-slider-val" id="scIcoScaleVal" title="Click to reset to 100%" onclick="updSc(${i},'icon_scale',100)">${Number(s.icon_scale) || 100}%</span>
        </div>
        <input class="sc-range" type="range" min="50" max="180" step="5" value="${Number(s.icon_scale) || 100}" oninput="liveScScale(${i},'icon_scale',this.value,'scIcoScaleVal','--is')" onchange="save()" />
      </div>
      <div class="sc-slider-row">
        <div class="sc-slider-head">
          <label>Font Size</label>
          <span class="sc-slider-val" id="scFontScaleVal" title="Click to reset to 100%" onclick="updSc(${i},'font_scale',100)">${Number(s.font_scale) || 100}%</span>
        </div>
        <input class="sc-range" type="range" min="60" max="180" step="5" value="${Number(s.font_scale) || 100}" oninput="liveScScale(${i},'font_scale',this.value,'scFontScaleVal','--fs')" onchange="save()" />
      </div>
      <div class="opt-row">
        <span>Hide App Name (Icon Only)</span>
        <input class="ios-switch" type="checkbox" ${s.hide_label ? "checked" : ""} onchange="updSc(${i},'hide_label',this.checked)" />
      </div>
      <div class="opt-row">
        <span>Ambient Icon Glow</span>
        <input class="ios-switch" type="checkbox" ${s.ambient_bg ? "checked" : ""} onchange="updSc(${i},'ambient_bg',this.checked)" />
      </div>
      <div class="opt-row">
        <span>Hero Background Image</span>
        <input class="ios-switch" type="checkbox" ${s.bg_enabled ? "checked" : ""} onchange="updSc(${i},'bg_enabled',this.checked)" />
      </div>
      ${(s.ambient_bg || s.bg_enabled) ? `
      <div class="sc-slider-row">
        <div class="sc-slider-head">
          <label>Background Dim</label>
          <span class="sc-slider-val" id="scBgDimVal" title="Click to reset to 35%" onclick="updSc(${i},'bg_dim',35)">${s.bg_dim != null ? Number(s.bg_dim) : 35}%</span>
        </div>
        <input class="sc-range" type="range" min="0" max="90" step="5" value="${s.bg_dim != null ? Number(s.bg_dim) : 35}" oninput="liveScScale(${i},'bg_dim',this.value,'scBgDimVal','--bg-dim')" onchange="save()" />
      </div>` : ""}
      ${s.bg_enabled ? `
      <div class="preset-row">
        <button class="btn-glass" onclick="uploadScBg(${i})">${s.bg_image ? "Change Image" : "Upload Image"}</button>
        ${s.bg_image ? `<button class="btn-danger-sm" onclick="clearScBg(${i})">Remove BG</button>` : ""}
      </div>
      <div class="sc-field">
        <label>Background Blur</label>
        <div class="seg-track">
          ${[[0, "Off"], [3, "Soft"], [6, "Med"], [12, "Heavy"]].map(([px, lbl]) => `<button class="seg-btn ${(Number(s.bg_blur) || 0) === px ? "active" : ""}" onclick="updSc(${i},'bg_blur',${px})">${lbl}</button>`).join("")}
        </div>
      </div>` : ""}
      <div class="sc-field">
        <label>Quick Size</label>
        <div class="seg-track">
          ${(scOri === "portrait"
            ? [[2, 2], [3, 2], [3, 3], [6, 2], [6, 3]]
            : [[2, 2], [3, 2], [3, 3], [4, 3], [6, 3]]
          ).map(([w, h]) => {
            const cw = scOri === "portrait" ? s.pw : s.w;
            const ch = scOri === "portrait" ? s.ph : s.h;
            return `<button class="seg-btn ${cw === w && ch === h ? "active" : ""}" onclick="setScSize(${i},${w},${h})">${w}&times;${h}</button>`;
          }).join("")}
        </div>
      </div>
    </div>

    <div class="preset-row">
      <button class="btn-primary-sm" onclick="testShortcut('${s.id}')">Test Launch</button>
      <button class="btn-glass" onclick="dupShortcut(${i})">Duplicate</button>
      <button class="btn-danger-sm" onclick="delShortcut(${i})">Delete</button>
    </div>
  `;
}

function liveScScale(i, key, val, lblId, cssVar) {
  if (!shortcuts[i]) return;
  const n = (val === "" || val == null) ? 100 : Number(val);
  shortcuts[i][key] = n;
  const lbl = document.getElementById(lblId);
  if (lbl) lbl.textContent = n + "%";
  const box = document.querySelector(`#scPreviewGrid .sc-box[data-sc-idx="${i}"] .sc-box-in`);
  if (box) box.style.setProperty(cssVar, (n / 100).toFixed(2));
}

function clearScIcon(i) { if (!shortcuts[i]) return; shortcuts[i].custom_icon = ""; shortcuts[i].icon = "auto"; renderShortcutEditor(); save(); }

async function extractScIcon(i) {
  const s = shortcuts[i];
  if (!s || !s.target) { alert("Isi Target (.exe / .lnk / URL) terlebih dahulu."); return; }
  const btn = document.getElementById("btnExtractIco");
  if (btn) { btn.disabled = true; btn.textContent = "Extracting..."; }
  try {
    const res = await fetch("/api/extract_icon", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id: s.id, target: s.target }),
    });
    const d = await res.json();
    if (d.ok && d.url) {
      s.icon = "custom";
      s.custom_icon = d.url;
      renderShortcutEditor();
      save();
    } else {
      alert("Failed to extract icon: " + (d.error || "File is not accessible."));
      if (btn) { btn.disabled = false; btn.textContent = "Extract Icon"; }
    }
  } catch (err) {
    alert("Icon extraction error: " + err);
    if (btn) { btn.disabled = false; btn.textContent = "Extract Icon"; }
  }
}

function uploadScIcon(i) {
  const s = shortcuts[i]; if (!s) return;
  const inp = document.createElement("input");
  inp.type = "file"; inp.accept = "image/*";
  inp.onchange = () => {
    const file = inp.files[0]; if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const img = new Image();
      img.onload = async () => {
        const maxS = 192;
        const scale = Math.max(img.width, img.height) > maxS ? maxS / Math.max(img.width, img.height) : 1;
        const cv = document.createElement("canvas");
        cv.width = Math.round(img.width * scale); cv.height = Math.round(img.height * scale);
        cv.getContext("2d").drawImage(img, 0, 0, cv.width, cv.height);
        try {
          const res = await fetch("/api/upload_bg", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ id: "ico_" + s.id, data_url: cv.toDataURL("image/png") }),
          });
          const j = await res.json();
          if (j && j.ok && j.url) {
            shortcuts[i].custom_icon = j.url;
            shortcuts[i].icon = "custom";
            renderShortcutEditor(); save();
          }
        } catch (e) { }
      };
      img.src = reader.result;
    };
    reader.readAsDataURL(file);
  };
  inp.click();
}

function clearScBg(i) { if (!shortcuts[i]) return; shortcuts[i].bg_image = ""; renderShortcutEditor(); save(); }

function uploadScBg(i) {
  const s = shortcuts[i]; if (!s) return;
  const inp = document.createElement("input");
  inp.type = "file"; inp.accept = "image/*";
  inp.onchange = () => {
    const file = inp.files[0]; if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const img = new Image();
      img.onload = async () => {
        const maxW = 800;
        const scale = img.width > maxW ? maxW / img.width : 1;
        const cv = document.createElement("canvas");
        cv.width = Math.round(img.width * scale); cv.height = Math.round(img.height * scale);
        cv.getContext("2d").drawImage(img, 0, 0, cv.width, cv.height);
        try {
          const res = await fetch("/api/upload_bg", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ id: s.id, data_url: cv.toDataURL("image/jpeg", 0.85) }),
          });
          const j = await res.json();
          if (j && j.ok && j.url) {
            shortcuts[i].bg_image = j.url;
            shortcuts[i].bg_enabled = true;
            renderShortcutEditor(); save();
          }
        } catch (e) { }
      };
      img.src = reader.result;
    };
    reader.readAsDataURL(file);
  };
  inp.click();
}

function setScSize(i, w, h) {
  const s = shortcuts[i]; if (!s) return;
  const { cols, rows, xk, yk, wk, hk } = scGridDims();
  s[wk] = Math.min(cols, w); s[hk] = Math.min(rows, h);
  if (s[xk] + s[wk] > cols) s[xk] = Math.max(0, cols - s[wk]);
  if (s[yk] + s[hk] > rows) s[yk] = Math.max(0, rows - s[hk]);
  renderShortcutEditor(); save();
}

function dupShortcut(i) {
  const s = shortcuts[i]; if (!s) return;
  shortcuts.push({ ...s, id: "sc_" + Date.now(), name: (s.name || "App") + " Copy", x: Math.min(12 - s.w, (s.x + s.w) % 12), y: s.y });
  selScIdx = shortcuts.length - 1;
  renderShortcutEditor(); save();
}

function renderShortcutEditor() { renderShortcutPreview(); renderShortcutInspector(); }

function updSc(i, field, val) {
  if (!shortcuts[i]) return;
  shortcuts[i][field] = val;
  renderShortcutEditor();
  save().then(() => { if (field === "icon" || field === "target") renderShortcutEditor(); });
}

function moveScToPage(i, p) {
  if (!shortcuts[i]) return;
  shortcuts[i].page = p; curScPage = p;
  renderShortcutEditor(); save();
}

function addShortcut() {
  const n = shortcuts.filter(s => (Number(s.page) || 0) === curScPage).length;
  shortcuts.push({ id: "sc_" + Date.now(), name: "New App", target: "", icon: "auto", color: "#00e5ff", page: curScPage, x: (n % 4) * 3, y: Math.min(3, Math.floor(n / 4) * 3), w: 3, h: 3 });
  selScIdx = shortcuts.length - 1;
  renderShortcutEditor(); save();
}

function delShortcut(i) {
  shortcuts.splice(i, 1);
  if (selScIdx >= shortcuts.length) selScIdx = Math.max(0, shortcuts.length - 1);
  renderShortcutEditor(); save();
}

async function testShortcut(id) {
  try { await fetch("/api/launch", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id }) }); } catch (e) { }
}

/* === LOAD / SAVE / BACKUP / HARDWARE SYNC === */
async function load() {
  const res = await fetch("/api/settings?t=" + Date.now());
  const cfg = await res.json();
  if (cfg.layout) layout = { ...JSON.parse(JSON.stringify(DEFAULT_LAYOUT)), ...cfg.layout };
  if (cfg.layout_portrait) layout_portrait = { ...JSON.parse(JSON.stringify(DEFAULT_PORTRAIT)), ...cfg.layout_portrait };
  if (cfg.ctrl_layout) ctrl_layout = { ...JSON.parse(JSON.stringify(DEFAULT_CTRL_LAYOUT)), ...cfg.ctrl_layout };
  if (cfg.ctrl_layout_portrait) ctrl_layout_portrait = { ...JSON.parse(JSON.stringify(DEFAULT_CTRL_PORTRAIT)), ...cfg.ctrl_layout_portrait };
  if (cfg.layouts_by_template && typeof cfg.layouts_by_template === "object") layouts_by_template = cfg.layouts_by_template;
  if (Array.isArray(cfg.saved_grid_presets)) saved_grid_presets = cfg.saved_grid_presets;
  if (cfg.card_inner_order && typeof cfg.card_inner_order === "object") card_inner_order = cfg.card_inner_order;
  if (cfg.card_inner_layout && typeof cfg.card_inner_layout === "object") card_inner_layout = cfg.card_inner_layout;
  if (Array.isArray(cfg.shortcuts)) shortcuts = cfg.shortcuts;
  if (cfg.speaker_eq && typeof cfg.speaker_eq === "object") {
    speaker_eq = {
      enabled: cfg.speaker_eq.enabled !== false,
      preset: String(cfg.speaker_eq.preset || "flat"),
      gain: Number(cfg.speaker_eq.gain) || 0,
      bands: Array.isArray(cfg.speaker_eq.bands) && cfg.speaker_eq.bands.length === 7
        ? cfg.speaker_eq.bands.map(v => Math.max(-12, Math.min(12, Number(v) || 0)))
        : [0, 0, 0, 0, 0, 0, 0],
    };
  }

  for (const k of Object.keys(styles)) { if (cfg[k]) styles[k] = cfg[k]; }
  if (!UI_TEMPLATES[styles.ui_template]) styles.ui_template = "pure";
  if (!DEVICE_PROFILES[styles.device_model]) styles.device_model = "auto";
  syncDeviceModelUI();

  for (const k of CHECKS) { if (cfg[k] !== undefined) flags[k] = cfg[k] !== false; }
  for (const k of NUMS) {
    if (cfg[k] != null) nums[k] = Number(cfg[k]);
    const el = document.getElementById(k);
    if (el) el.value = nums[k];
  }

  syncRateSeg();
  renderOsdStyleGrid();
  renderSpeakerEq();
  fitLivePhone();
  renderAll();
  renderShortcutEditor();

  const fr = document.getElementById("liveDashFrame");
  if (fr) {
    fr.onload = () => {
      fitLivePhone();
      syncLiveIframe();
      if (fr.contentWindow && typeof fr.contentWindow._snapToDashboard === "function") {
        fr.contentWindow._snapToDashboard();
      }
      if (curMonPage === 1 && fr.contentWindow && typeof fr.contentWindow.setMonitorPage === "function") {
        fr.contentWindow.setMonitorPage(1);
      }
    };
  }
}

async function save() {
  const badge = document.getElementById("saveStatus");
  if (badge) { badge.textContent = "Saving"; badge.classList.add("saving"); }
  const payload = buildSettingsPayload();
  syncLiveIframe();
  await fetch("/api/settings", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (badge) { badge.textContent = "Synced"; badge.classList.remove("saving"); }
}

function exportConfig() {
  const payload = buildSettingsPayload();
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" }));
  a.download = "velohud-settings.json";
  a.click();
}

function importConfig() {
  const inp = document.createElement("input");
  inp.type = "file"; inp.accept = ".json";
  inp.onchange = async () => {
    const file = inp.files[0]; if (!file) return;
    const cfg = JSON.parse(await file.text());
    await fetch("/api/settings", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(cfg) });
    load();
  };
  inp.click();
}

async function resetAll() {
  if (!confirm("Reset all settings to defaults?")) return;
  layout = JSON.parse(JSON.stringify(DEFAULT_LAYOUT));
  layout_portrait = JSON.parse(JSON.stringify(DEFAULT_PORTRAIT));
  layouts_by_template = {};
  card_inner_layout = {};
  Object.assign(styles, { ram_style: "pie", cpu_style: "arc", gpu_style: "arc", net_style: "chart", disk_style: "chart", color_theme: "msi", osd_style: "capsule", ui_template: "pure" });
  applyPreset("all");
}

/* === PHONE SPEAKER 7-BAND EQUALIZER === */
const EQ_FREQS = ["60Hz", "150Hz", "400Hz", "1kHz", "2.4kHz", "6kHz", "12kHz"];
const EQ_PRESETS = {
  flat:   { label: "Flat",       gain: 0, bands: [0, 0, 0, 0, 0, 0, 0] },
  bass:   { label: "Bass Boost", gain: 1, bands: [6, 5, 2, 0, 0, 1, 2] },
  vocal:  { label: "Vocal",      gain: 1, bands: [-2, -1, 2, 4, 4, 2, 0] },
  cinema: { label: "Cinema",     gain: 2, bands: [5, 3, 0, 1, 2, 3, 4] },
  gaming: { label: "Gaming",     gain: 2, bands: [3, 2, -1, 1, 4, 5, 3] },
  crisp:  { label: "Crisp",      gain: 0, bands: [1, 0, 0, 1, 3, 5, 6] },
  night:  { label: "Late Night", gain: -1, bands: [-4, -2, 1, 3, 2, 0, -2] },
};
let speaker_eq = { enabled: true, preset: "flat", gain: 0, bands: [0, 0, 0, 0, 0, 0, 0] };
let _eqSaveTimer = null;

function _fmtDb(v) {
  const n = Math.round(Number(v) * 10) / 10;
  return (n > 0 ? "+" : "") + n + " dB";
}

function _scheduleEqSave() {
  clearTimeout(_eqSaveTimer);
  _eqSaveTimer = setTimeout(() => save(), 180);
}

function renderSpeakerEq() {
  const chk = document.getElementById("eqEnabledChk");
  const board = document.getElementById("eqBoard");
  if (chk) chk.checked = speaker_eq.enabled !== false;
  if (board) board.classList.toggle("disabled", speaker_eq.enabled === false);

  const pBar = document.getElementById("eqPresetBar");
  if (pBar) {
    const pills = Object.entries(EQ_PRESETS).map(([k, p]) =>
      `<button type="button" class="eq-preset-btn ${speaker_eq.preset === k ? "active" : ""}" onclick="setEqPreset('${k}')">${p.label}</button>`
    );
    if (speaker_eq.preset === "custom") {
      pills.push(`<button type="button" class="eq-preset-btn active" disabled>Custom</button>`);
    }
    pBar.innerHTML = pills.join("");
  }

  const gEl = document.getElementById("eqGainRange");
  const gVal = document.getElementById("eqGainVal");
  if (gEl) gEl.value = String(speaker_eq.gain || 0);
  if (gVal) {
    gVal.textContent = _fmtDb(speaker_eq.gain || 0);
    gVal.className = "eq-db" + (speaker_eq.gain > 0 ? " pos" : speaker_eq.gain < 0 ? " neg" : "");
  }

  const grid = document.getElementById("eqBandsGrid");
  if (grid) {
    grid.innerHTML = EQ_FREQS.map((lbl, i) => {
      const v = Number(speaker_eq.bands[i]) || 0;
      const cls = v > 0 ? " pos" : v < 0 ? " neg" : "";
      return `<div class="eq-col">
        <span class="eq-db${cls}" id="eqBandVal${i}">${_fmtDb(v)}</span>
        <div class="eq-slider-wrap">
          <input type="range" class="eq-vslider" min="-12" max="12" step="0.5" value="${v}" oninput="onEqBandInput(${i}, this.value)" />
        </div>
        <span class="eq-freq">${lbl}</span>
      </div>`;
    }).join("");
  }
}

function toggleEqEnabled(on) {
  speaker_eq.enabled = !!on;
  renderSpeakerEq();
  save();
}

function setEqPreset(key) {
  const p = EQ_PRESETS[key];
  if (!p) return;
  speaker_eq.preset = key;
  speaker_eq.gain = p.gain;
  speaker_eq.bands = p.bands.slice();
  renderSpeakerEq();
  save();
}

function resetSpeakerEq() {
  setEqPreset("flat");
}

function onEqGainInput(val) {
  const n = Math.max(-6, Math.min(12, Number(val) || 0));
  speaker_eq.gain = n;
  speaker_eq.preset = "custom";
  const gVal = document.getElementById("eqGainVal");
  if (gVal) {
    gVal.textContent = _fmtDb(n);
    gVal.className = "eq-db" + (n > 0 ? " pos" : n < 0 ? " neg" : "");
  }
  _scheduleEqSave();
}

function onEqBandInput(idx, val) {
  const n = Math.max(-12, Math.min(12, Number(val) || 0));
  speaker_eq.bands[idx] = n;
  speaker_eq.preset = "custom";
  const lbl = document.getElementById("eqBandVal" + idx);
  if (lbl) {
    lbl.textContent = _fmtDb(n);
    lbl.className = "eq-db" + (n > 0 ? " pos" : n < 0 ? " neg" : "");
  }
  const pBar = document.getElementById("eqPresetBar");
  if (pBar) pBar.querySelectorAll(".eq-preset-btn").forEach(b => b.classList.remove("active"));
  _scheduleEqSave();
}

async function pollHardwareState() {
  if (document.hidden) return;
  try {
    const res = await fetch("/api/metrics?t=" + Date.now());
    const d = await res.json();
    if (d.fan_mode) syncFanSeg(d.fan_mode);
    if (d.power_plan) syncPwrSeg(d.power_plan);
    const eqRes = await fetch("/api/audio/stream_status?t=" + Date.now());
    const eqSt = await eqRes.json();
    const pill = document.getElementById("eqStreamBadge");
    if (pill) {
      const live = !!(eqSt && eqSt.active && eqSt.clients > 0);
      pill.classList.toggle("live", live);
      pill.textContent = live ? `Live (${eqSt.clients})` : "Standby";
    }
  } catch (e) { }
}

load();
pollHardwareState();
setInterval(pollHardwareState, 3000);

/* === NATIVE WEBCAM WORKSPACE CONTROLLER === */
let wcState = { vcam_enabled: true, mirror: false };
let wcStreamOn = false;
let wcLastUrl = "";

async function pollWebcamState() {
  if (document.hidden) return;
  try {
    const r = await fetch("/api/cam/status?t=" + Date.now());
    const d = await r.json();
    wcState = d;

    const navDot = document.getElementById("wcNavDot");
    if (navDot) navDot.classList.toggle("on", !!d.streaming);

    const url = `https://${d.ip || location.hostname}:${d.https_port || 8781}/dash#cam`;
    if (url !== wcLastUrl) {
      wcLastUrl = url;
      const uEl = document.getElementById("wcPhoneUrl");
      const qEl = document.getElementById("wcQrImg");
      if (uEl) uEl.textContent = url;
      if (qEl) qEl.src = window.VeloQR ? window.VeloQR.toDataUrl(url) : "";
    }

    const screenActive = document.getElementById("screenWebcam")?.classList.contains("active");
    const mjpeg = document.getElementById("wcMjpeg");
    const empty = document.getElementById("wcEmpty");
    const livePill = document.getElementById("wcLivePill");
    const liveTxt = document.getElementById("wcLiveTxt");
    const fpsEl = document.getElementById("wcFps");
    const resEl = document.getElementById("wcRes");
    const devHint = document.getElementById("wcDevHint");
    const btnVcam = document.getElementById("wcBtnVcam");
    const btnMirror = document.getElementById("wcBtnMirror");
    const errEl = document.getElementById("wcErr");

    if (d.streaming) {
      if (livePill) livePill.classList.add("live");
      if (liveTxt) liveTxt.textContent = `LIVE • ${d.fps} FPS`;
      if (fpsEl) fpsEl.textContent = String(d.fps);
      if (resEl) resEl.textContent = d.width ? `${d.width}×${d.height}` : "Active";
      if (screenActive && !wcStreamOn && mjpeg) {
        mjpeg.src = "/api/cam/mjpeg?t=" + Date.now();
        mjpeg.classList.add("active");
        if (empty) empty.style.display = "none";
        wcStreamOn = true;
      }
    } else {
      if (livePill) livePill.classList.remove("live");
      if (liveTxt) liveTxt.textContent = "WAITING";
      if (fpsEl) fpsEl.textContent = "0";
      if (resEl) resEl.textContent = "--";
      if (wcStreamOn && mjpeg) {
        mjpeg.src = "";
        mjpeg.classList.remove("active");
        if (empty) empty.style.display = "";
        wcStreamOn = false;
      }
    }

    if (mjpeg) mjpeg.classList.toggle("mirrored", !!d.mirror);
    if (btnVcam) {
      btnVcam.textContent = `Virtual Cam: ${d.vcam_enabled ? "ON" : "OFF"}`;
      btnVcam.classList.toggle("active", !!d.vcam_enabled);
    }
    if (btnMirror) {
      btnMirror.textContent = `Mirror: ${d.mirror ? "ON" : "OFF"}`;
      btnMirror.classList.toggle("active", !!d.mirror);
    }
    if (devHint) {
      devHint.textContent = d.vcam_active ? (d.vcam_device || "OBS Virtual Camera") : (d.vcam_enabled ? "Standby" : "Disabled");
    }
    if (errEl) {
      errEl.textContent = d.vcam_error ? ("Virtual Cam: " + d.vcam_error) : "";
      errEl.classList.toggle("show", !!d.vcam_error);
    }
  } catch (_) { }
}

async function toggleWebcamVcam() {
  await fetch("/api/cam/config", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ vcam_enabled: !wcState.vcam_enabled })
  });
  pollWebcamState();
}

async function toggleWebcamMirror() {
  await fetch("/api/cam/config", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ mirror: !wcState.mirror })
  });
  pollWebcamState();
}

function fullscreenWebcam() {
  const box = document.getElementById("wcPreviewBox");
  if (!box) return;
  if (!document.fullscreenElement) box.requestFullscreen().catch(() => { });
  else document.exitFullscreen().catch(() => { });
}

async function stopWebcamStream() {
  await fetch("/api/cam/stop", { method: "POST" });
  pollWebcamState();
}

function copyWebcamUrl() {
  const txt = document.getElementById("wcPhoneUrl")?.textContent || "";
  if (!txt) return;
  navigator.clipboard.writeText(txt).then(() => {
    const btn = document.getElementById("wcCopyBtn");
    if (btn) {
      btn.textContent = "Copied!";
      setTimeout(() => btn.textContent = "Copy Dashboard HTTPS URL", 1200);
    }
  });
}

pollWebcamState();
setInterval(pollWebcamState, 1200);

/* === LAPTOP OSD STYLE SELECTOR & LIVE PREVIEW === */
const OSD_STYLES = [
  {
    key: "capsule",
    name: "Obsidian Capsule",
    pos: "Bottom",
    html: `<div class="osd-mini-stage"><div class="om-capsule"><span class="om-cap-ico">&#10042;</span><div class="om-cap-txt"><i></i><b></b></div><div class="om-cap-dots"><span class="on"></span><span class="cur"></span><span></span></div></div></div>`,
  },
  {
    key: "rog",
    name: "ROG Tactical",
    pos: "Bottom",
    html: `<div class="osd-mini-stage"><div class="om-rog"><span class="om-rog-bar"></span><div class="om-rog-txt"><i></i><b></b></div><div class="om-rog-bars"><span style="height:6px"></span><span style="height:9px"></span><span style="height:12px"></span></div></div></div>`,
  },
  {
    key: "minimal",
    name: "Apple Minimal",
    pos: "Bottom",
    html: `<div class="osd-mini-stage"><div class="om-minimal"><div class="om-min-top"><span class="om-min-ico"></span><div class="om-min-txt"><b></b><i></i></div></div><div class="om-min-bar"><span class="on"></span><span class="on"></span><span></span></div></div></div>`,
  },
  {
    key: "notch",
    name: "Top Notch",
    pos: "Top",
    html: `<div class="osd-mini-stage top-align"><div class="om-notch"><span class="om-notch-ico"></span><b></b><span class="om-notch-dot"></span></div></div>`,
  },
];

function renderOsdStyleGrid() {
  const el = document.getElementById("osdStyleGrid");
  if (!el) return;
  const cur = styles.osd_style || "capsule";
  el.innerHTML = OSD_STYLES.map(s => `
    <button type="button" class="osd-card ${cur === s.key ? "active" : ""}" onclick="selectOsdStyle('${s.key}')">
      ${s.html}
      <div class="osd-card-meta">
        <strong>${s.name}</strong>
        <small>${s.pos}</small>
      </div>
    </button>
  `).join("");
}

function selectOsdStyle(key) {
  styles.osd_style = key;
  renderOsdStyleGrid();
  save();
  previewOsd("fan", "turbo", key);
}

function previewOsd(type, value, styleOverride) {
  const st = styleOverride || styles.osd_style || "capsule";
  fetch(`/api/osd/test?type=${encodeURIComponent(type)}&value=${encodeURIComponent(value)}&style=${encodeURIComponent(st)}&t=${Date.now()}`).catch(() => { });
}

/* === OFFLINE QR CODE PHONE PAIRING MODAL === */
let pairInfo = null;
let pairTab = "http";

async function openPairModal() {
  const modal = document.getElementById("pairModal");
  if (!modal) return;
  modal.classList.add("open");
  try {
    const r = await fetch("/api/pairing?t=" + Date.now(), { cache: "no-store" });
    if (r.ok) pairInfo = await r.json();
  } catch (e) { }
  if (!pairInfo) {
    const host = location.hostname || "127.0.0.1";
    pairInfo = {
      ip: host,
      hostname: host,
      https_active: false,
      ca_available: false,
      urls: {
        http_hud: `http://${host}:8780/dash`,
        https_hud: `https://${host}:8781/dash`,
        ca_cert: `http://${host}:8780/ca.crt`,
      },
    };
  }
  const sub = document.getElementById("pairSub");
  if (sub) sub.textContent = `Host: ${pairInfo.hostname || "PC"} (${pairInfo.ip}) — keep phone on the same Wi-Fi`;
  setPairTab(pairInfo.https_active ? "https" : "http");
}

function closePairModal() {
  const modal = document.getElementById("pairModal");
  if (modal) modal.classList.remove("open");
  if (location.hash === "#connect") history.replaceState(null, "", location.pathname);
}

function setPairTab(tab) {
  pairTab = tab;
  document.querySelectorAll(".pair-tab").forEach(b => b.classList.toggle("active", b.dataset.ptab === tab));
  const urls = (pairInfo && pairInfo.urls) || {};
  const qrBox = document.getElementById("pairQrBox");
  const urlEl = document.getElementById("pairUrlText");
  const badge = document.getElementById("pairStatusBadge");
  const steps = document.getElementById("pairSteps");
  if (!qrBox || !urlEl || !badge || !steps) return;

  let url = urls.http_hud || `http://${location.hostname}:8780/dash`;
  let badgeTxt = "HTTP :8780 Ready";
  let warn = false;
  let stepHtml = "";

  if (tab === "http") {
    url = urls.http_hud || url;
    badgeTxt = "Instant — Android & iOS";
    stepHtml = `
      <li>Point your phone camera at the QR code and open the link.</li>
      <li><b>Android Chrome:</b> Menu &rarr; <b>Add to Home screen / Install app</b> for full-screen OLED mode.</li>
      <li><b>iPhone Safari:</b> Share &rarr; <b>Add to Home Screen</b>.</li>
    `;
  } else if (tab === "https") {
    url = urls.https_hud || `https://${location.hostname}:8781/dash`;
    badgeTxt = pairInfo && pairInfo.https_active ? "HTTPS :8781 Active" : "HTTPS Inactive (Need OpenSSL)";
    warn = !(pairInfo && pairInfo.https_active);
    stepHtml = `
      <li>Required for <b>Wireless Phone Webcam</b> and trusted iOS PWA mode.</li>
      <li>On iPhone, install the <b>iOS Local CA</b> tab once first so Safari trusts the local certificate.</li>
      <li>Open the link, then tap <b>Share &rarr; Add to Home Screen</b>.</li>
    `;
  } else {
    url = urls.ca_cert || `http://${location.hostname}:8780/ca.crt`;
    badgeTxt = pairInfo && pairInfo.ca_available ? "Local CA Ready" : "CA Not Generated Yet";
    warn = !(pairInfo && pairInfo.ca_available);
    stepHtml = `
      <li>Scan with iPhone Safari and tap <b>Allow</b> to download the <b>VeloHUD Local CA</b> profile.</li>
      <li>Open iOS <b>Settings &rarr; Profile Downloaded &rarr; Install</b>.</li>
      <li>Enable trust at <b>Settings &rarr; General &rarr; About &rarr; Certificate Trust Settings</b>.</li>
    `;
  }

  urlEl.textContent = url;
  badge.textContent = badgeTxt;
  badge.classList.toggle("warn", warn);
  steps.innerHTML = stepHtml;
  qrBox.innerHTML = window.VeloQR ? window.VeloQR.toSvg(url) : "";
}

function copyPairUrl() {
  const txt = document.getElementById("pairUrlText")?.textContent || "";
  if (!txt) return;
  navigator.clipboard.writeText(txt).then(() => {
    const btn = document.getElementById("pairCopyBtn");
    if (btn) {
      btn.textContent = "Copied!";
      setTimeout(() => (btn.textContent = "Copy"), 1200);
    }
  });
}

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") closePairModal();
});
if (location.hash === "#connect") {
  setTimeout(openPairModal, 180);
}
