// All URLs are relative so the UI works behind Ingress (/api/hassio_ingress/<token>/).
const state = { space: "personal", view: "home", path: "", kind: "all", layout: savedLayout(), sort: savedSort(), user: null, items: [], viewerIndex: -1 };
const $ = (id) => document.getElementById(id);

// Files layout (list, icons, grid): a per-browser preference.
function savedLayout() {
  try { return ["list", "icons", "grid"].includes(localStorage.getItem("nas-layout")) ? localStorage.getItem("nas-layout") : "list"; }
  catch { return "list"; }
}

// How lists are sorted: name, size, date added to the NAS, or creation date (photos: when shot).
function savedSort() {
  try {
    const saved = JSON.parse(localStorage.getItem("nas-sort") || "null");
    if (saved && ["name", "size", "added", "created"].includes(saved.by)) return saved;
  } catch { /* the default */ }
  return { by: "name", desc: false };
}

// --- Icons (outline, SF Symbols-like) -----------------------------------------

const ICON_PATHS = {
  photos: '<rect x="3" y="5" width="18" height="14" rx="3"/><circle cx="15.5" cy="9.5" r="1.6"/><path d="M3.5 17l5-5.5 4 4 2.5-2.5 5.5 5"/>',
  folder: '<path d="M3 7.5A2.5 2.5 0 0 1 5.5 5H9l2 2.2h7.5A2.5 2.5 0 0 1 21 9.7v7.8a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 17.5z"/>',
  family: '<circle cx="9" cy="8" r="3"/><circle cx="17" cy="9.5" r="2.3"/><path d="M3.5 19c.6-3.2 2.8-5 5.5-5s4.9 1.8 5.5 5M14.5 14.6c.7-.4 1.6-.6 2.5-.6 2.3 0 3.9 1.5 4.4 4"/>',
  share: '<path d="M8 12h-1.5A2.5 2.5 0 0 0 4 14.5v3A2.5 2.5 0 0 0 6.5 20h11a2.5 2.5 0 0 0 2.5-2.5v-3a2.5 2.5 0 0 0-2.5-2.5H16M12 15V3.5M8.5 7 12 3.5 15.5 7"/>',
  disk: '<rect x="5" y="3" width="14" height="18" rx="3"/><circle cx="12" cy="10" r="3.5"/><path d="M14.5 17.5 12.8 13"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  upload: '<path d="M12 16V4M7.5 8.5 12 4l4.5 4.5M4.5 15v2.5A2.5 2.5 0 0 0 7 20h10a2.5 2.5 0 0 0 2.5-2.5V15"/>',
  download: '<path d="M12 4v12M7.5 11.5 12 16l4.5-4.5M4.5 15v2.5A2.5 2.5 0 0 0 7 20h10a2.5 2.5 0 0 0 2.5-2.5V15"/>',
  sparkle: '<path d="M12 3.5l1.9 5.1 5.1 1.9-5.1 1.9L12 17.5l-1.9-5.1L5 10.5l5.1-1.9z"/><path d="M18.5 15.5l.8 2.2 2.2.8-2.2.8-.8 2.2-.8-2.2-2.2-.8 2.2-.8z"/>',
  trash: '<path d="M4.5 6.5h15M9.5 6.5V4.8c0-.7.5-1.3 1.2-1.3h2.6c.7 0 1.2.6 1.2 1.3v1.7M6.5 6.5l.8 12.2c.1 1 .9 1.8 1.9 1.8h5.6c1 0 1.8-.8 1.9-1.8l.8-12.2"/>',
  close: '<path d="M6 6l12 12M18 6 6 18"/>',
  search: '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/>',
  person: '<circle cx="12" cy="8.5" r="3.5"/><path d="M5 20c.8-3.6 3.6-5.5 7-5.5s6.2 1.9 7 5.5"/>',
  merge: '<path d="M6 3.5v4.5a6 6 0 0 0 6 6h6.5M15 10.5l3.5 3.5-3.5 3.5M18 3.5v4.5a6 6 0 0 1-2 4.5"/>',
  hide: '<path d="M3 12s3.5-6 9-6 9 6 9 6-3.5 6-9 6-9-6-9-6z"/><circle cx="12" cy="12" r="2.5"/><path d="M4 4l16 16"/>',
  blank: '',
  sort: '<path d="M7 4.5v15M3.5 16 7 19.5l3.5-3.5M14 6.5h6.5M14 11h4.5M14 15.5h2.5"/>',
  check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
  up: '<path d="M6 15l6-6 6 6"/>',
  down: '<path d="M6 9l6 6 6-6"/>',
  left: '<path d="M15 5l-7 7 7 7"/>',
  right: '<path d="M9 5l7 7-7 7"/>',
  play: '<path d="M8 5.5v13l10.5-6.5z" fill="currentColor"/>',
  file: '<path d="M7 3h6.5L19 8.5V19a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z"/><path d="M13 3v6h6"/>',
  video: '<rect x="3" y="6" width="13" height="12" rx="2.5"/><path d="M16 10.5l5-3v9l-5-3"/>',
  audio: '<path d="M9 18V6l11-2v12"/><circle cx="6.5" cy="18" r="2.5"/><circle cx="17.5" cy="16" r="2.5"/>',
  document: '<path d="M7 3h6.5L19 8.5V19a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z"/><path d="M13 3v6h6M8.5 13h7M8.5 16.5h5"/>',
  archive: '<rect x="3.5" y="4" width="17" height="5" rx="1.5"/><path d="M5 9v9.5A1.5 1.5 0 0 0 6.5 20h11a1.5 1.5 0 0 0 1.5-1.5V9M10 13h4"/>',
  more: '<circle cx="5.5" cy="12" r="1.3" fill="currentColor"/><circle cx="12" cy="12" r="1.3" fill="currentColor"/><circle cx="18.5" cy="12" r="1.3" fill="currentColor"/>',
  rename: '<path d="M14.5 5.5l4 4M4 20l1-4.5L15.8 4.7a1.8 1.8 0 0 1 2.5 0l1 1a1.8 1.8 0 0 1 0 2.5L8.5 19z"/>',
  homeAssistant: '<path fill="currentColor" stroke="none" d="M21.8,13H20V21H13V17.67L15.79,14.88L16.5,15C17.66,15 18.6,14.06 18.6,12.9C18.6,11.74 17.66,10.8 16.5,10.8A2.1,2.1 0 0,0 14.4,12.9L14.5,13.61L13,15.13V9.65C13.66,9.29 14.1,8.6 14.1,7.8A2.1,2.1 0 0,0 12,5.7A2.1,2.1 0 0,0 9.9,7.8C9.9,8.6 10.34,9.29 11,9.65V15.13L9.5,13.61L9.6,12.9A2.1,2.1 0 0,0 7.5,10.8A2.1,2.1 0 0,0 5.4,12.9A2.1,2.1 0 0,0 7.5,15L8.21,14.88L11,17.67V21H4V13H2.25C1.83,13 1.42,13 1.42,12.79C1.43,12.57 1.85,12.15 2.28,11.72L11,3C11.33,2.67 11.67,2.33 12,2.33C12.33,2.33 12.67,2.67 13,3L17,7V6H19V9L21.78,11.78C22.18,12.18 22.59,12.59 22.6,12.8C22.6,13 22.2,13 21.8,13M7.5,12A0.9,0.9 0 0,1 8.4,12.9A0.9,0.9 0 0,1 7.5,13.8A0.9,0.9 0 0,1 6.6,12.9A0.9,0.9 0 0,1 7.5,12M16.5,12C17,12 17.4,12.4 17.4,12.9C17.4,13.4 17,13.8 16.5,13.8A0.9,0.9 0 0,1 15.6,12.9A0.9,0.9 0 0,1 16.5,12M12,6.9C12.5,6.9 12.9,7.3 12.9,7.8C12.9,8.3 12.5,8.7 12,8.7C11.5,8.7 11.1,8.3 11.1,7.8C11.1,7.3 11.5,6.9 12,6.9Z"/>',
  // The current Home Assistant logo: blue house with the white circuit "tree".
  haLogo: '<path d="M12 2.6 21 10.3V20a1.6 1.6 0 0 1-1.6 1.6H4.6A1.6 1.6 0 0 1 3 20v-9.7z" fill="#18BCF2" stroke="#18BCF2" stroke-width="1.6" stroke-linejoin="round"/><g stroke="#fff" stroke-width="1.35" fill="none" stroke-linecap="round"><path d="M12 21.6V10.6M12 17.2 8.9 14.1M12 14.9l3.1-3.1"/></g><g fill="#fff" stroke="none"><circle cx="12" cy="9.4" r="1.45"/><circle cx="8.1" cy="13.3" r="1.3"/><circle cx="15.9" cy="11" r="1.3"/></g>',
  tv: '<rect x="3" y="4.5" width="18" height="12.5" rx="2.5"/><path d="M8.5 20.5h7M12 17v3.5"/>',
  bell: '<path d="M6 16.5V11a6 6 0 0 1 12 0v5.5l1.5 2h-15z"/><path d="M10 20.5a2 2 0 0 0 4 0"/>',
  link: '<path d="M10 14a4.5 4.5 0 0 0 6.4 0l3-3a4.5 4.5 0 0 0-6.4-6.4l-1.2 1.2"/><path d="M14 10a4.5 4.5 0 0 0-6.4 0l-3 3a4.5 4.5 0 0 0 6.4 6.4l1.2-1.2"/>',
  warn: '<path d="M12 3.5 21.5 20h-19z"/><path d="M12 10v4.5"/><circle cx="12" cy="17.3" r=".6" fill="currentColor"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5.5"/><circle cx="12" cy="7.8" r=".7" fill="currentColor"/>',
  eject: '<path d="M12 4.5 4.5 13h15z"/><path d="M5 17.5h14"/>',
  album: '<rect x="3" y="7" width="14" height="13" rx="2.5"/><path d="M7 4h11.5A2.5 2.5 0 0 1 21 6.5V16"/><path d="M3.5 17l4-4 3 3 2-2 4 4"/>',
  dossier: '<path d="M3 8a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><path d="M8 13h8M8 16.5h5"/>',
  sidebar: '<rect x="3.5" y="4.5" width="17" height="15" rx="3"/><path d="M9.5 4.5v15"/>',
  layoutList: '<path d="M8.5 6.5h11M8.5 12h11M8.5 17.5h11"/><circle cx="4.8" cy="6.5" r=".9" fill="currentColor"/><circle cx="4.8" cy="12" r=".9" fill="currentColor"/><circle cx="4.8" cy="17.5" r=".9" fill="currentColor"/>',
  layoutIcons: '<rect x="4" y="4" width="6.5" height="6.5" rx="1.6"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.6"/><rect x="4" y="13.5" width="6.5" height="6.5" rx="1.6"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.6"/>',
  layoutGrid: '<rect x="3.5" y="4" width="17" height="10" rx="2"/><path d="M3.5 18h7M13.5 18h7"/>',
  phone: '<rect x="6.5" y="2.5" width="11" height="19" rx="2.6"/><path d="M10.5 18.5h3"/>',
  computer: '<rect x="4" y="4.5" width="16" height="11" rx="2"/><path d="M2 19.5h20"/>',
  copy: '<rect x="8" y="8" width="12" height="12" rx="2.4"/><path d="M16 8V6.4A2.4 2.4 0 0 0 13.6 4H6.4A2.4 2.4 0 0 0 4 6.4v7.2A2.4 2.4 0 0 0 6.4 16H8"/>',
  lock: '<rect x="5" y="10.5" width="14" height="10" rx="2.5"/><path d="M8.5 10.5V8a3.5 3.5 0 0 1 7 0v2.5"/>',
  backup: '<path d="M7 18.5h-.5a4 4 0 0 1-.6-7.96A5.5 5.5 0 0 1 16.6 9a3.8 3.8 0 0 1 .9 7.5"/><path d="M12 20.5v-8M9 15.5l3-3 3 3"/>',
  home: '<path d="M4 10.5 12 4l8 6.5V19a1.5 1.5 0 0 1-1.5 1.5H15v-6H9v6H5.5A1.5 1.5 0 0 1 4 19z"/>',
  heart: '<path d="M12 20s-7.5-4.6-7.5-10.2A4.3 4.3 0 0 1 12 7.2a4.3 4.3 0 0 1 7.5 2.6C19.5 15.4 12 20 12 20z"/>',
  heartFill: '<path fill="currentColor" d="M12 20s-7.5-4.6-7.5-10.2A4.3 4.3 0 0 1 12 7.2a4.3 4.3 0 0 1 7.5 2.6C19.5 15.4 12 20 12 20z"/>',
  restore: '<path d="M4 12a8 8 0 1 0 2.4-5.7M4 4.5v3.8h3.8"/><path d="M12 8v4.2l2.8 1.8"/>',
  move: '<path d="M3 7.5A2.5 2.5 0 0 1 5.5 5H9l2 2.2h7.5A2.5 2.5 0 0 1 21 9.7v7.8a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 17.5z"/><path d="M9 13.5h6M12.5 11l2.5 2.5-2.5 2.5"/>',
};

// File types, as catalogued by the server (app/kinds.py).
const KIND_ICONS = {
  favorite: "heart", image: "photos", video: "video", audio: "audio", document: "document", archive: "archive", other: "file",
};
const KIND_FILTERS = ["all", "favorite", "image", "video", "audio", "document", "archive", "other"];
const GALLERY_FILTERS = ["all", "favorite"];

function icon(name) {
  return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">${ICON_PATHS[name] || ""}</svg>`;
}

function paintIcons(root = document) {
  root.querySelectorAll("i[data-icon]").forEach((i) => { if (!i.innerHTML) i.innerHTML = icon(i.dataset.icon); });
}

// The "back to Home Assistant" buttons show Home Assistant's own icon, served by Home Assistant
// itself (inside Home Assistant the page runs through ingress, on its address): the very logo of
// the app they go back to, not a copy. Opened elsewhere, or if it can't load, the drawn one stays.
function useHomeAssistantIcon() {
  if (!location.pathname.startsWith("/api/hassio_ingress/")) return;
  const probe = new Image();
  probe.onload = () => document.querySelectorAll("#ha-menu i, #ha-menu-fab i").forEach((i) => {
    const img = el("img", "ha-logo");
    img.src = probe.src;
    img.alt = "";
    i.replaceChildren(img);
  });
  probe.src = "/static/icons/favicon-192x192.png";
}

// --- Helpers ------------------------------------------------------------------

async function api(url, opts) {
  const res = await fetch(url, opts);
  if (!res.ok) {
    const detail = (await res.json().catch(() => ({}))).detail;
    const message = tError(detail || res.statusText);
    throw Object.assign(new Error(message), { status: res.status, detail });
  }
  return res.json();
}

const qs = (params) => new URLSearchParams(params).toString();
const join = (...parts) => parts.filter(Boolean).join("/");
const IMAGE = /\.(jpe?g|png|gif|webp|heic|heif|bmp|tiff?)$/i;
const VIDEO = /\.(mp4|mov|m4v|webm|mkv|avi|3gp)$/i;
const kindOf = (name) => (IMAGE.test(name) ? "image" : VIDEO.test(name) ? "video" : null);

// "Other files on the disk": space "disk" lists the disks, "disk:nas" / "disk:storage" browse one (read only).
const isDisk = (space) => typeof space === "string" && space.startsWith("disk");
const thumbUrl = (path, v, size = "s", space = state.space) => `api/thumb?${qs({ space, path, size, v })}`;
// Downloads and video playback go straight to the add-on (see downloads.py): through
// Ingress big files crawl. A link costs one request; it is kept for a few minutes.
const fastLinks = new Map();
async function fastUrl(path, inline = false, space = state.space) {
  const key = `${space}|${path}`;
  const cached = fastLinks.get(key);
  let link = cached && cached.until > Date.now() ? cached.link : null;
  if (!link) {
    link = await post("api/download/link", { space, path });
    fastLinks.set(key, { link, until: Date.now() + 30 * 60 * 1000 });
  }
  const base = await downloadBase();
  return `${base ? base + "/" : ""}dl/${link.token}/${encodeURIComponent(link.name)}${inline ? "?inline=1" : ""}`;
}

// The fastest address of the add-on that answers from here (the same choice as uploads).
let baseCheck = null;
function downloadBase() {
  if (!baseCheck || baseCheck.until < Date.now()) {
    baseCheck = { until: Date.now() + 5 * 60 * 1000, base: (async () => {
      let session;
      try { session = await api("api/upload/session", { method: "POST" }); } catch { return ""; }
      const routes = [];
      if (location.protocol === "http:" && session.lan) routes.push(session.lan);
      if (session.public && session.public !== location.origin) routes.push(session.public);
      for (const base of routes) {
        try {
          if ((await fetch(`${base}/api/upload/ping`, { signal: AbortSignal.timeout(2500) })).ok) return base;
        } catch { /* not from here */ }
      }
      return "";
    })() };
  }
  return baseCheck.base;
}

function saveFrom(url) {
  const a = el("a");
  a.href = url;
  a.download = "";
  document.body.append(a);
  a.click();
  a.remove();
}

async function downloadItem(path, space = state.space) {
  try {
    saveFrom(await fastUrl(path, false, space));
  } catch (err) {
    showAlert(err.message);
  }
}

const fileUrl = (path, inline = false, space = state.space) =>
  `api/download?${qs({ space, path, ...(inline ? { inline: 1 } : {}) })}`;

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function iconEl(name) {
  const i = el("i");
  i.dataset.icon = name;
  i.innerHTML = icon(name);
  return i;
}

function formatSize(bytes) {
  const units = ["B", "KB", "MB", "GB", "TB"];
  let i = 0;
  while (bytes >= 1024 && i < units.length - 1) { bytes /= 1024; i++; }
  return `${bytes.toFixed(i ? 1 : 0)} ${units[i]}`;
}

const capitalize = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const monthFmt = new Intl.DateTimeFormat(LOCALE, { month: "long", year: "numeric" });
const dayFmt = new Intl.DateTimeFormat(LOCALE, { day: "numeric", month: "long", year: "numeric" });
const timeFmt = new Intl.DateTimeFormat(LOCALE, { hour: "2-digit", minute: "2-digit" });
const shortFmt = new Intl.DateTimeFormat(LOCALE, { day: "numeric", month: "short", year: "numeric" });

function fadeIn(img) {
  img.onload = () => img.classList.add("loaded");
  img.onerror = () => img.classList.add("loaded");
}

// --- Navigation ---------------------------------------------------------------

function go(space, view, path = "", kind = "all") {
  Object.assign(state, { space, view, path, kind, find: null });
  closeMenu();
  const navView = view === "collection" ? "collections" : view;
  document.querySelectorAll(".nav-item").forEach((b) =>
    b.classList.toggle("active", b.dataset.space === (view === "collection" ? "personal" : isDisk(space) ? "disk" : space)
      && b.dataset.view === navView));
  showActiveTab();
  render();
}

// On phones the menu is a bar at the bottom that scrolls sideways: the page you are on is
// brought into view, and the edges fade where there are more buttons to see.
const phoneLayout = matchMedia("(max-width: 760px)");

function showActiveTab() {
  const active = document.querySelector(".nav-item.active");
  if (phoneLayout.matches && active) active.scrollIntoView({ inline: "center", block: "nearest", behavior: "smooth" });
}

function paintTabEdges() {
  const nav = $("nav");
  const scrollable = phoneLayout.matches && nav.scrollWidth > nav.clientWidth + 1;
  nav.classList.toggle("more-left", scrollable && nav.scrollLeft > 2);
  nav.classList.toggle("more-right", scrollable && nav.scrollLeft + nav.clientWidth < nav.scrollWidth - 2);
}
$("nav").addEventListener("scroll", paintTabEdges, { passive: true });
window.addEventListener("resize", paintTabEdges);

function setHeader(title, subtitle) {
  $("title").textContent = title;
  $("subtitle").textContent = subtitle;
  $("new-folder").hidden = state.view !== "files";
  $("layout-switch").hidden = state.view !== "files";
  document.querySelectorAll("#layout-switch button").forEach((b) => b.classList.toggle("active", b.dataset.layout === state.layout));
  $("upload-btn").hidden = ["trash", "disks", "phone", "computer", "collections", "collection", "cleanup"].includes(state.view) || isDisk(state.space);
  $("folder-btn").hidden = $("upload-btn").hidden || state.view !== "files";
  $("empty-trash").hidden = true;
  $("tv-btn").hidden = true;  // shown by the photo views once they have items
  $("select-btn").hidden = true;  // shown by the galleries and the files once they have items
  $("sort-btn").hidden = !["files", "collection"].includes(state.view);
  paintSortButton();
}

function showEmpty(title, text) {
  $("empty").hidden = !title;
  if (title) { $("empty-title").textContent = title; $("empty-text").textContent = text; }
}

// Each render gets a number; a slower, older render that finishes later must not
// draw over the newer one (e.g. switching folder while the previous one loads).
let renderSeq = 0;
const stale = (seq) => seq !== renderSeq;

function render() {
  renderSeq++;
  stopPicking();
  if (!state.find || state.find.type !== "person") { document.body.classList.remove("face-picking"); facePick.find = null; }
  // No NAS disk yet: the Disks page still works, every other page is the setup screen.
  if (lastDiskState && lastDiskState !== "mounted") {
    showSetup(state.view !== "disks", lastDiskState);
    if (state.view !== "disks") return;
  }
  $("gallery").innerHTML = "";
  $("files").innerHTML = "";
  $("crumbs").innerHTML = "";
  $("chips").innerHTML = "";
  $("home").replaceChildren();
  $("disks").replaceChildren();
  $("disks").hidden = !["disks", "phone", "computer"].includes(state.view);
  $("collections").replaceChildren();
  $("collections").hidden = state.view !== "collections";
  $("cleanup").replaceChildren();
  $("cleanup").hidden = state.view !== "cleanup";
  showEmpty(null);
  document.body.classList.toggle("on-home", state.view === "home");
  $("home").hidden = state.view !== "home";
  if (state.view === "home") return renderHome();
  if (state.view === "disks") return renderDisks();
  if (state.view === "phone") return renderPhone();
  if (state.view === "computer") return renderComputer();
  if (state.view === "collections") return renderCollections();
  if (state.view === "collection") return renderCollection();
  if (state.view === "trash") return renderTrash();
  if (state.view === "cleanup") return renderCleanup();
  return isGalleryView() ? renderGallery() : renderFiles();
}

// --- Gallery ------------------------------------------------------------------

// The gallery comes a page at a time (a library can hold tens of thousands of photos):
// the newest months first, the next page when the end of the page gets close.
const GALLERY_PAGE = 300;
const monthKey = (taken) => new Date(taken * 1000).toISOString().slice(0, 7);  // as the NAS counts them (UTC)
const monthTitle = (key) => capitalize(new Intl.DateTimeFormat(LOCALE, { month: "long", year: "numeric", timeZone: "UTC" })
  .format(new Date(`${key}-15T00:00:00Z`)));

const isGalleryView = () => state.view === "photos" || state.view === "videos";

async function renderGallery() {
  if (state.find) return renderFound();
  const where = t(state.space === "personal" ? "mySpace" : "family");
  const onlyVideos = state.view === "videos";
  setHeader(t(onlyVideos ? (state.space === "personal" ? "videos" : "familyVideos") : state.space === "personal" ? "photos" : "familyPhotos"), where);
  const seq = renderSeq;
  const query = (offset) => `api/photos?${qs({ space: state.space, offset, limit: GALLERY_PAGE,
    ...(state.kind === "favorite" ? { favorite: 1 } : {}), ...(onlyVideos ? { kind: "video" } : {}) })}`;
  let first;
  try {
    first = await api(query(0));
  } catch (err) {
    return stale(seq) || showEmpty(t(onlyVideos ? "videosLoadError" : "photosLoadError"), err.message);
  }
  if (stale(seq)) return;
  renderChips(GALLERY_FILTERS);
  state.items = [];
  // Picking works on the whole gallery, also on the pages not loaded yet.
  picking.load = async () => {
    const { items } = await api(`api/photos?${qs({ space: state.space, ...(state.kind === "favorite" ? { favorite: 1 } : {}), ...(onlyVideos ? { kind: "video" } : {}) })}`);
    return items.map((i) => ({ path: i.path, size: i.size, fav: i.fav, day: new Date(i.taken * 1000).toISOString().slice(0, 10) }));
  };
  $("tv-btn").hidden = !first.total;
  setHeader($("title").textContent,
    [where, onlyVideos ? "" : t("photoCount", { n: first.images }), first.videos || onlyVideos ? t("videoCount", { n: first.videos }) : ""].filter(Boolean).join(" · "));
  $("select-btn").hidden = !first.total;
  if (!first.total) {
    return state.kind === "favorite"
      ? showEmpty(t("noFavTitle"), t("noFavText"))
      : onlyVideos
        ? showEmpty(t("noVideosTitle"), t("noVideosText"))
        : showEmpty(t("noPhotosTitle"), t("noPhotosText"));
  }

  const gallery = $("gallery");
  const sections = new Map();
  const add = (items) => {
    for (const item of items) {
      const key = monthKey(item.taken);
      let tiles = sections.get(key);
      if (!tiles) {
        const section = el("section", "month");
        const h2 = el("h2", "", monthTitle(key));
        h2.append(el("span", "", String(first.months[key] || "")));
        const pickMonth = el("button", "month-pick");
        pickMonth.onclick = () => toggleMonth(key);
        picking.monthButtons.set(key, pickMonth);
        h2.append(pickMonth);
        tiles = el("div", "tiles");
        section.append(h2, tiles);
        gallery.insertBefore(section, sentinel);
        sections.set(key, tiles);
      }
      state.items.push(item);
      tiles.append(tile(item, state.items.length - 1));
    }
    paintPicking();
  };
  const sentinel = el("div", "gallery-more");
  gallery.append(sentinel);
  add(first.items);
  // Search and the people Immich found, above the photos (own space, all photos).
  if (state.view === "photos" && state.space === "personal" && state.kind === "all") discoverBar(seq);
  // Memories: this day in the years before (own space and Family, all photos).
  if (state.view === "photos" && state.kind === "all") memoriesRow(seq);

  let loading = false;
  const more = async () => {
    if (loading || stale(seq) || state.items.length >= first.total) return false;
    loading = true;
    try {
      const page = await api(query(state.items.length));
      if (!stale(seq)) add(page.items);
    } catch { /* try again on the next scroll */ }
    loading = false;
    return !stale(seq) && state.items.length < first.total;
  };
  // Load ahead: the next page starts when the end is still a few screens away.
  const watcher = new IntersectionObserver(async (entries) => {
    if (!entries.some((e) => e.isIntersecting)) return;
    while (await more() && sentinel.getBoundingClientRect().top < innerHeight * 3) { /* fill the screen */ }
    if (stale(seq) || state.items.length >= first.total) watcher.disconnect();
  }, { rootMargin: "2500px 0px" });
  watcher.observe(sentinel);

  // Opened from Home on a given photo: load pages until it's there.
  if (state.openPath) {
    const wanted = state.openPath;
    state.openPath = null;
    let index = state.items.findIndex((i) => i.path === wanted);
    for (let n = 0; index < 0 && n < 30 && await more(); n++) index = state.items.findIndex((i) => i.path === wanted);
    if (index >= 0) setTimeout(() => openViewer(index));
  }
}

// --- People and search: Immich's machine learning, shown in Photos --------------------------
//
// Immich reads each photo of the Immich folder: who is in it, and what it shows. Here that
// becomes a search field ("spiaggia", "Natale", "cane") and a row of faces; what they find
// are the same photos of the gallery, so the viewer, the TV, favorites and deleting work.

const PEOPLE_LINK_NEEDED = "Link your Immich account again to see the people in your photos here";

async function discoverBar(seq) {
  let info;
  try { info = await api("api/immich/discover"); } catch { return; }
  if (stale(seq)) return;
  if (!info.active) {
    // Immich is installed but not for this person yet: faces and search come with it.
    if (!info.can_activate) return;
    const offer = el("div", "discover people-offer");
    const text = el("div", "people-offer-text");
    text.append(el("strong", "", t("facesOfferTitle")), el("span", "card-sub wrap", t("facesOfferText")));
    const go2 = el("button", "btn primary small", t("facesOfferButton"));
    go2.onclick = () => go("personal", "phone");
    offer.append(iconEl("search"), text, go2);
    $("gallery").prepend(offer);
    return;
  }
  const bar = el("div", "discover");
  const line = el("div", "discover-row");
  const form = el("form", "find-form");
  const input = el("input", "find-input");
  Object.assign(input, { type: "search", enterKeyHint: "search", autocomplete: "off",
    placeholder: t(info.search ? "findPlaceholder" : "findNamePlaceholder") });
  input.setAttribute("aria-label", input.placeholder);
  form.append(iconEl("search"), input);
  form.onsubmit = (e) => {
    e.preventDefault();
    const q = input.value.trim();
    if (!q) return;
    state.find = { type: "search", q };
    render();
  };
  line.append(form);
  bar.append(line);
  if (!info.search) bar.append(el("p", "find-note", t("findOff")));
  if (info.link_needed) {
    const note = el("div", "people-link");
    const link = el("button", "btn small", t("peopleLinkButton"));
    link.onclick = async () => {
      if (!await ask(t("peopleLinkConfirm"))) return;
      link.disabled = true;
      try { await post("api/immich/link", {}); } catch (err) { link.disabled = false; return showAlert(err.message); }
      if (state.immich) state.immich.can_delete = true;
      render();
    };
    note.append(iconEl("person"), el("span", "", t("peopleLink")), link);
    bar.append(note);
  } else if (info.people && info.people.length) {
    // The photos stay first: the faces are one tap away, on a page of their own, from a
    // button in the row of filters (All, Favorites, People).
    const people = el("button", "chip people-button");
    const stack = el("span", "face-stack");
    for (const person of info.people.slice(0, 3)) {
      const mini = el("span", "mini-face");
      const img = el("img");
      img.alt = "";
      img.src = faceUrl(person.id);
      mini.append(img);
      stack.append(mini);
    }
    people.append(stack, el("span", "", t("people")), el("span", "people-count", String(info.people.length)));
    people.onclick = () => { state.find = { type: "people" }; render(); };
    $("chips").append(people);
  }
  $("gallery").prepend(bar);
}

const faceUrl = (id) => `api/immich/people/${id}/thumb${faceVersions[id] ? `?v=${faceVersions[id]}` : ""}`;

// The People page: every face Immich found, to open someone's photos.
async function renderPeople(seq) {
  let info;
  try { info = await api("api/immich/discover"); } catch (err) { return stale(seq) || showEmpty(t("findError"), err.message); }
  if (stale(seq)) return;
  const people = info.people || [];
  setHeader(t("people"), t("peopleCount", { n: people.length }));
  if (!people.length) return showEmpty(t("findNothingTitle"), t("peopleNone"));
  const grid = el("div", "people-grid");
  for (const person of people) grid.append(personChip(person));
  $("gallery").append(grid);
}

// A question with two answers of its own ("Yes, merge them" / "No, someone else"): true, false,
// or null if closed without answering.
// --- Dialogs: glass sheets instead of the browser's grey boxes ----------------------------
//
// showAlert(message): a message with OK (doesn't block: the page goes on).
// ask(message, {ok, cancel, danger}): yes or no, as a promise (true / false).
// askText(message, value, {ok}): a line of text, or null.

function glassDialog({ message, title = "", tone = "", ok = t("ok"), cancel = null, input = null, danger = false }) {
  return new Promise((resolve) => {
    const dialog = el("dialog", `glass-dialog ${tone ? `tone-${tone}` : ""}`);
    if (tone) {
      const badge = el("div", "glass-badge");
      badge.append(iconEl(tone === "error" ? "warn" : tone === "danger" ? "trash" : "info"));
      dialog.append(badge);
    }
    if (title) dialog.append(el("h2", "", title));
    dialog.append(el("p", "glass-text", message));
    let field = null;
    if (input !== null) {
      field = el("input", "glass-input");
      field.type = "text";
      field.value = input;
      field.autocomplete = "off";
      dialog.append(field);
    }
    const actions = el("div", "glass-actions");
    let answer = cancel === null ? true : null;
    const yes = el("button", `btn ${danger ? "danger" : "primary"}`, ok);
    yes.onclick = () => { answer = field ? field.value : true; dialog.close(); };
    if (cancel !== null) {
      const no = el("button", "btn", cancel);
      no.onclick = () => { answer = field ? null : false; dialog.close(); };
      actions.append(no);
    }
    actions.append(yes);
    dialog.append(actions);
    if (field) field.onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); yes.click(); } };
    dialog.addEventListener("cancel", () => { answer = field ? null : cancel === null ? true : false; });
    dialog.addEventListener("close", () => {
      dialog.classList.add("leaving");
      setTimeout(() => dialog.remove(), 180);
      resolve(answer === null && !field ? false : answer);
    });
    document.body.append(dialog);
    dialog.showModal();
    if (field) { field.focus(); field.select(); } else yes.focus();
  });
}

function showAlert(message, title = "") {
  return glassDialog({ message: String(message), title, tone: "error" });
}

function ask(message, { ok = t("ok"), cancel = t("cancel"), danger = null, title = "" } = {}) {
  // A question that deletes, erases or stops something gets the red button.
  const risky = danger === true || danger !== false && /(delet|elimin|cancell|borr|efface|supprim|lösch|stop|ferm|detén|arrêt|format|rimuov|quita|retir|entfern|eject|espell|expuls|éject|auswerf)/i.test(message);
  return glassDialog({ message, title, ok, cancel, danger: risky, tone: risky ? "danger" : "" });
}

function askText(message, value = "", { ok = t("ok"), cancel = t("cancel"), title = "" } = {}) {
  return glassDialog({ message, title, ok, cancel, input: value ?? "" });
}

function choose(message, yes, no) {
  return new Promise((resolve) => {
    const dialog = el("dialog", "choose-dialog");
    dialog.append(el("p", "", message));
    const actions = el("div", "dialog-actions");
    const noBtn = el("button", "btn", no);
    const yesBtn = el("button", "btn primary", yes);
    let answer = null;
    noBtn.onclick = () => { answer = false; dialog.close(); };
    yesBtn.onclick = () => { answer = true; dialog.close(); };
    actions.append(noBtn, yesBtn);
    dialog.append(actions);
    dialog.addEventListener("close", () => { dialog.remove(); resolve(answer); });
    document.body.append(dialog);
    dialog.showModal();
    yesBtn.focus();
  });
}

// People calls that need a right an older Immich key lacks (merging): link once, then again.
async function withPeopleLink(call) {
  try {
    return await call();
  } catch (err) {
    if (err.detail !== PEOPLE_LINK_NEEDED || !await ask(t("peopleLinkConfirm"))) throw err;
    await post("api/immich/link", {});
    if (state.immich) state.immich.can_delete = true;
    return call();
  }
}

// The other faces, to pick the ones that are this same person.
async function mergePicker(find) {
  let info;
  try { info = await api("api/immich/discover"); } catch (err) { return showAlert(err.message); }
  const others = (info.people || []).filter((p) => p.id !== find.id);
  const name = find.name || t("personUnnamed");
  const dialog = el("dialog", "move-dialog merge-dialog");
  dialog.append(el("h2", "", t("personMergeTitle", { name })));
  if (!others.length) {
    dialog.append(el("p", "", t("personMergeNone")));
  } else {
    dialog.append(el("p", "card-sub merge-text", t("personMergeText")));
  }
  const grid = el("div", "merge-grid");
  const picked = new Set();
  const actions = el("div", "dialog-actions");
  const cancel = el("button", "btn", t("cancel"));
  const go = el("button", "btn primary", t("personMergeButton"));
  go.disabled = true;
  for (const person of others) {
    const chip = personChip(person);
    chip.classList.add("pickable");
    chip.onclick = () => {
      if (picked.has(person.id)) picked.delete(person.id); else picked.add(person.id);
      chip.classList.toggle("picked", picked.has(person.id));
      go.disabled = !picked.size;
    };
    grid.append(chip);
  }
  cancel.onclick = () => dialog.close();
  go.onclick = async () => {
    if (!await ask(t("personMergeConfirm", { name }))) return;
    go.disabled = true;
    let done;
    try { done = await withPeopleLink(() => post(`api/immich/people/${find.id}/merge`, { ids: [...picked].join(",") })); }
    catch (err) { go.disabled = false; return showAlert(err.message); }
    dialog.close();
    find.name = done.person.name || find.name;
    snack(t("personMerged", { name: find.name || t("personUnnamed") }));
    render();
  };
  actions.append(cancel);
  if (others.length) actions.append(go);
  dialog.append(grid, actions);
  dialog.addEventListener("close", () => dialog.remove());
  document.body.append(dialog);
  dialog.showModal();
}

// People whose face was just chosen again: their circle is fetched anew, not from the cache.
const faceVersions = {};

// Pick, among a person's photos, the one their face circle comes from (a sharp one).
function startFacePick(find, chip) {
  const on = !document.body.classList.contains("face-picking");
  document.body.classList.toggle("face-picking", on);
  chip.classList.toggle("active", on);
  if (on) snack(t("personFacePickHint"));
  facePick.find = on ? find : null;
}

const facePick = { find: null };

async function useAsFace(item) {
  const find = facePick.find;
  document.body.classList.remove("face-picking");
  facePick.find = null;
  try {
    await withPeopleLink(() => post(`api/immich/people/${find.id}/face`, { path: item.path }));
  } catch (err) {
    render();
    return showAlert(err.message);
  }
  faceVersions[find.id] = Date.now();
  snack(t("personFaceDone", { name: find.name || t("personUnnamed") }));
  render();
}

function personChip(person) {
  const chip = el("button", "person");
  const face = el("span", "person-face");
  const img = el("img");
  img.loading = "lazy";
  img.alt = "";
  fadeIn(img);
  img.src = faceUrl(person.id);
  face.append(img);
  chip.append(face, el("span", person.name ? "person-name" : "person-name unnamed", person.name || t("personAddName")));
  chip.title = person.name || t("personUnnamed");
  chip.onclick = () => {
    const from = state.find && state.find.type === "people" ? "people" : null;
    state.find = { type: "person", id: person.id, name: person.name, from };
    render();
  };
  return chip;
}

async function renderFound() {
  const find = state.find;
  const seq = renderSeq;
  const chips = $("chips");
  // Back to all photos (or to the People page, for someone opened from there).
  const back = el("button", "chip active");
  const toPeople = find.type === "person" && find.from === "people";
  back.append(iconEl(toPeople ? "back" : "close"), el("span", "", t(toPeople ? "people" : "findClear")));
  back.onclick = () => { state.find = toPeople ? { type: "people" } : null; render(); };
  chips.append(back);
  if (find.type === "people") {
    setHeader(t("people"), t("findSearching"));
    return renderPeople(seq);
  }
  if (find.type === "memory") return renderMemory(find, seq);
  const title = find.type === "search" ? `“${find.q}”` : find.name || t("personUnnamed");
  setHeader(title, t("findSearching"));
  if (find.type === "person") {
    const rename = el("button", "chip");
    rename.append(iconEl("rename"), el("span", "", t("personRename")));
    rename.onclick = async () => {
      const name = await askText(t("personNamePrompt"), find.name || "");
      if (name === null || name.trim() === (find.name || "")) return;
      // Someone already has that name: maybe it's the same person, seen as two faces.
      let same = null;
      if (name.trim()) {
        try { same = (await api(`api/immich/people/named?${qs({ name: name.trim(), except_id: find.id })}`)).person; }
        catch { same = null; }
      }
      if (same) {
        const answer = await choose(t("personSameQuestion", { name: same.name }), t("personSameYes"), t("personSameNo"));
        if (answer === null) return;
        if (answer) {
          try { await withPeopleLink(() => post(`api/immich/people/${same.id}/merge`, { ids: find.id })); }
          catch (err) { return showAlert(err.message); }
          state.find = { type: "person", id: same.id, name: same.name };
          snack(t("personMerged", { name: same.name }));
          return render();
        }
      }
      try { await post(`api/immich/people/${find.id}`, { name: name.trim() }); } catch (err) { return showAlert(err.message); }
      find.name = name.trim();
      render();
    };
    const merge = el("button", "chip");
    merge.append(iconEl("merge"), el("span", "", t("personMerge")));
    merge.onclick = () => mergePicker(find);
    const face = el("button", "chip face-chip");
    face.append(iconEl("photos"), el("span", "", t("personFace")));
    face.onclick = () => startFacePick(find, face);
    const hide = el("button", "chip");
    hide.append(iconEl("hide"), el("span", "", t("personHide")));
    hide.onclick = async () => {
      if (!await ask(t("personHideConfirm", { name: find.name || t("personUnnamed") }))) return;
      try { await post(`api/immich/people/${find.id}`, { hidden: "1" }); } catch (err) { return showAlert(err.message); }
      state.find = null;
      render();
    };
    chips.append(rename, merge, face, hide);
  }
  let data;
  try {
    data = await api(find.type === "search" ? `api/immich/search?${qs({ q: find.q })}` : `api/immich/people/${find.id}/photos`);
  } catch (err) {
    return stale(seq) || showEmpty(t("findError"), err.message);
  }
  if (stale(seq)) return;
  setHeader(title, find.type === "search" ? t("foundCount", { n: data.total })
    : [t("photoCount", { n: data.images }), data.videos ? t("videoCount", { n: data.videos }) : ""].filter(Boolean).join(" · "));
  $("tv-btn").hidden = !data.total;
  $("select-btn").hidden = !data.total;
  state.items = [];
  picking.load = async () => data.items.map((i) => ({ path: i.path, size: i.size, fav: i.fav, day: new Date(i.taken * 1000).toISOString().slice(0, 10) }));
  if (!data.total) {
    return showEmpty(t("findNothingTitle"), t(find.type === "search" ? "findNothingText" : "personNothingText"));
  }
  const tiles = el("div", "tiles");
  for (const item of data.items) {
    state.items.push(item);
    tiles.append(tile(item, state.items.length - 1));
  }
  const section = el("section", "month found");
  section.append(tiles);
  $("gallery").append(section);
  paintPicking();
}

// --- Memories ----------------------------------------------------------------------------

const memoryTitle = (m) => m.kind === "day" ? t("memoryYearsAgo", { n: m.years_ago })
  : monthFmt.format(new Date(m.cover.taken * 1000)).replace(/^./, (c) => c.toUpperCase());
const memorySub = (m) => m.kind === "day" ? dayFmt.format(new Date(m.date * 1000)) : t("memoryYearsAgo", { n: m.years_ago });

async function memoriesRow(seq) {
  let found;
  try { ({ memories: found } = await api(`api/memories?${qs({ space: state.space })}`)); } catch { return; }
  if (stale(seq) || !found.length) return;
  const row = el("section", "memories");
  row.append(el("h3", "memories-title", t(found[0].kind === "day" ? "memoriesToday" : "memoriesMonth")));
  const strip = el("div", "memory-strip");
  for (const m of found) {
    const card = el("button", "memory-card");
    const img = el("img");
    img.alt = "";
    img.loading = "lazy";
    img.src = thumbUrl(m.cover.path, m.cover.v, "l", state.space);
    const text = el("div", "memory-text");
    text.append(el("strong", "", memoryTitle(m)), el("span", "", memorySub(m)));
    card.append(img, text);
    card.onclick = () => { state.find = { type: "memory", id: m.id, name: memoryTitle(m) }; render(); };
    strip.append(card);
  }
  row.append(strip);
  $("gallery").prepend(row);
}

async function renderMemory(find, seq) {
  setHeader(find.name, t("findSearching"));
  let found;
  try { ({ memories: found } = await api(`api/memories?${qs({ space: state.space })}`)); }
  catch (err) { return stale(seq) || showEmpty(t("findError"), err.message); }
  if (stale(seq)) return;
  const m = found.find((x) => x.id === find.id);
  if (!m) { state.find = null; return render(); }
  setHeader(memoryTitle(m), [memorySub(m), t("photoCount", { n: m.images })].join(" · "));
  const chips = $("chips");
  const film = el("button", "chip film-chip");
  const tvChip = el("button", "chip");
  tvChip.append(iconEl("tv"), el("span", "", t("memoryOnTv")));
  tvChip.onclick = async () => {
    const player = await chooseTv();
    if (!player) return;
    try {
      const done = await post("api/memories/tv", { entity_id: player.id, space: state.space, id: m.id });
      tvPlaying = player;
      $("tv-bar-text").textContent = t(done.film ? "tvPlaying" : "tvSlideshow", { name: memoryTitle(m), tv: player.name });
      $("tv-bar").hidden = false;
    } catch (err) { showAlert(err.message); }
  };
  const save = el("button", "chip");
  save.append(iconEl("download"), el("span", "", t("memorySave")));
  save.hidden = true;
  let ownMusic = false, lastFilm = null;
  save.onclick = async () => {
    try {
      const kept = await post("api/memories/film/save", { space: state.space, id: m.id, name: `${memoryTitle(m)} - ${memorySub(m)}`, folder: t("memoriesFolder") });
      if (ownMusic) glassDialog({ message: t("memoryOwnMusicNote"), title: t("memorySaved", { name: kept.name }), tone: "info" });
      else snack(t("memorySaved", { name: kept.name }));
    } catch (err) { showAlert(err.message); }
  };
  const redo = el("button", "chip");
  redo.append(iconEl("rename"), el("span", "", t("memoryRedo")));
  redo.hidden = true;
  const startFilm = async () => {
    const picked = await filmChoices(m, lastFilm);
    if (!picked) return;
    try {
      showFilm(await post("api/memories/film", { space: state.space, id: m.id, title: memoryTitle(m), subtitle: memorySub(m), ...picked }));
    } catch (err) { showAlert(tError(err.message)); }
  };
  redo.onclick = startFilm;
  chips.append(film, tvChip, save, redo);
  let timer;
  const showFilm = (st) => {
    film.replaceChildren();
    film.disabled = st.state === "making";
    save.hidden = st.state !== "ready";
    redo.hidden = st.state !== "ready";
    ownMusic = !!st.own_music;
    lastFilm = st;
    if (st.state === "ready") {
      film.append(iconEl("play"), el("span", "", t("memoryWatch")));
      film.onclick = () => playFilm(m);
    } else if (st.state === "making") {
      film.append(iconEl("play"), el("span", "", t("memoryMaking", { n: st.percent || 0 })));
      clearTimeout(timer);
      timer = setTimeout(async () => {
        if (stale(seq)) return;
        try { showFilm(await api(`api/memories/film?${qs({ space: state.space, id: m.id })}`)); } catch { /* next time */ }
      }, 3000);
    } else {
      film.append(iconEl("play"), el("span", "", t(st.state === "failed" ? "memoryRetry" : "memoryMake")));
      film.hidden = st.can === false && st.state !== "failed";
      film.onclick = startFilm;
    }
  };
  try { showFilm(await api(`api/memories/film?${qs({ space: state.space, id: m.id })}`)); } catch { film.hidden = true; }
  $("tv-btn").hidden = true;
  $("select-btn").hidden = false;
  state.items = [];
  picking.load = async () => m.items.map((i) => ({ path: i.path, size: i.size, fav: i.fav, day: new Date(i.taken * 1000).toISOString().slice(0, 10) }));
  const tiles = el("div", "tiles");
  for (const item of m.items) {
    state.items.push(item);
    tiles.append(tile(item, state.items.length - 1));
  }
  const section = el("section", "month found");
  section.append(tiles);
  $("gallery").append(section);
  paintPicking();
}

// How the film is made: the style (slow, or cut on the beat) and the music (NAS Assistant's own
// tracks, free to use anywhere, or a song of your own, for films watched at home).
async function filmChoices(m, st) {
  let list;
  try { list = await api("api/music"); } catch (err) { showAlert(err.message); return null; }
  return new Promise((resolve) => {
    const dialog = el("dialog", "film-dialog");
    // A new film starts on the beat; changing one starts from what it was made with.
    const made = st && st.state !== "none";
    let style = made ? st.style : "rhythm", music = made ? st.music : "builtin:allegra", result = null;
    const styles = el("div", "film-styles");
    const styleCard = (id, icon, title, text) => {
      const b = el("button", "film-style");
      b.append(iconEl(icon), el("strong", "", title), el("span", "", text));
      b.onclick = () => {
        style = id;
        if (id === "classic" && music === "builtin:allegra") pick("builtin:calma");
        if (id === "rhythm" && music === "builtin:calma") pick("builtin:allegra");
        paint();
      };
      b.dataset.style = id;
      return b;
    };
    styles.append(styleCard("rhythm", "play", t("filmRhythm"), t("filmRhythmText")),
      styleCard("classic", "photos", t("filmClassic"), t("filmClassicText")));
    const tracks = el("div", "film-tracks");
    const player = new Audio();
    const rows = [];
    const row = (id, label, sub, preview) => {
      const r = el("div", "film-track");
      const b = el("button", "film-track-pick");
      b.append(el("strong", "", label), el("span", "", sub));
      b.onclick = () => pick(id);
      r.append(b);
      if (preview) {
        const play = el("button", "icon-btn");
        play.append(iconEl("play"));
        play.onclick = () => {
          if (!player.paused && player.dataset.id === id) { player.pause(); return; }
          player.src = preview; player.dataset.id = id; player.play().catch(() => {});
        };
        r.append(play);
      }
      r.dataset.id = id;
      rows.push(r);
      return r;
    };
    for (const tr of list.builtin) tracks.append(row(`builtin:${tr.id}`, t(`music_${tr.id}`), t("musicFree"), `api/music/preview/${tr.id}`));
    const mine = el("div", "film-tracks");
    for (const song of list.mine.slice(0, 60)) mine.append(row(`mine:${song.space}:${song.path}`, song.name, t(song.space === "family" ? "family" : "mySpace")));
    const pick = (id) => { music = id; paint(); };
    const note = el("p", "card-sub wrap film-note");
    const paint = () => {
      for (const b of styles.children) b.classList.toggle("on", b.dataset.style === style);
      for (const r of rows) r.classList.toggle("on", r.dataset.id === music);
      note.textContent = music.startsWith("mine:") ? t("memoryOwnMusicNote") : "";
      note.hidden = !music.startsWith("mine:");
    };
    const actions = el("div", "dialog-actions");
    const cancel = el("button", "btn", t("cancel"));
    cancel.onclick = () => dialog.close();
    const ok = el("button", "btn primary", t("memoryMake"));
    ok.onclick = () => { result = { style, music }; dialog.close(); };
    actions.append(cancel, ok);
    dialog.append(el("h2", "", t("filmTitle")), styles, el("h3", "film-sub", t("filmMusic")), tracks);
    if (list.mine.length) dialog.append(el("h3", "film-sub", t("filmYourSongs")), mine);
    dialog.append(note, actions);
    dialog.addEventListener("close", () => { player.pause(); dialog.remove(); resolve(result); });
    document.body.append(dialog);
    paint();
    dialog.showModal();
  });
}

// The film, full screen, with its music.
function playFilm(m) {
  const layer = el("div", "film-layer");
  const video = el("video");
  video.src = `api/memories/film/file?${qs({ space: state.space, id: m.id })}`;
  video.controls = true;
  video.autoplay = true;
  video.playsInline = true;
  const close = el("button", "icon-btn film-close");
  close.append(iconEl("close"));
  const done = () => { video.pause(); layer.remove(); document.removeEventListener("keydown", onKey); };
  const onKey = (e) => { if (e.key === "Escape") done(); };
  close.onclick = done;
  video.onended = () => setTimeout(done, 800);
  document.addEventListener("keydown", onKey);
  layer.append(video, close);
  document.body.append(layer);
}

function tile(item, index) {
  const node = el("div", "tile");
  const img = el("img");
  img.loading = "lazy";
  img.alt = item.name;
  fadeIn(img);
  img.src = thumbUrl(item.path, item.v, "s", item.space || state.space);
  node.append(img);
  if (item.kind === "video") {
    const badge = el("span", "badge");
    badge.append(iconEl("play"));
    node.append(badge);
  }
  if (item.fav) {
    const heart = el("span", "fav-badge");
    heart.append(iconEl("heartFill"));
    node.append(heart);
  }
  pickable(node, item.path, () => (facePick.find ? useAsFace(item) : openViewer(index)));
  return node;
}

// --- Picking many items, to act on them together --------------------------------------

const picking = { on: false, busy: false, load: null, items: [], picked: new Set(), nodes: new Map(), monthButtons: new Map() };
const pickMonthOf = (item) => item.day.slice(0, 7);

// A tile or a row: while picking, a click picks it instead of opening it.
function pickable(node, path, open) {
  picking.nodes.set(path, node);
  const mark = el("span", "pick-mark");
  mark.append(iconEl("check"));
  node.append(mark);
  node.classList.toggle("picked", picking.picked.has(path));
  node.onclick = () => {
    if (!picking.on) return open();
    if (!picking.busy) setPicked([path], !picking.picked.has(path));
  };
}

function setPicked(paths, on) {
  for (const path of paths) {
    if (on) picking.picked.add(path); else picking.picked.delete(path);
    const node = picking.nodes.get(path);
    if (node) node.classList.toggle("picked", on);
  }
  paintPicking();
}

function toggleMonth(key) {
  const paths = picking.items.filter((i) => i.day && pickMonthOf(i) === key).map((i) => i.path);
  setPicked(paths, !paths.every((p) => picking.picked.has(p)));
}

function stopPicking() {
  picking.on = false;
  picking.busy = false;
  picking.load = null;
  picking.items = [];
  picking.picked.clear();
  picking.nodes.clear();
  picking.monthButtons.clear();
  document.body.classList.remove("picking");
  $("select-bar").hidden = true;
  $("select-bar").classList.remove("busy");
  $("select-btn").disabled = false;
}

// Out of picking, with the page and its scroll position as they are.
function leavePicking() {
  setPicked([...picking.picked], false);
  picking.on = false;
  document.body.classList.remove("picking");
  $("select-bar").hidden = true;
  $("select-btn").hidden = false;
  $("select-btn").disabled = false;
}

async function startPicking() {
  const seq = renderSeq;
  $("select-btn").disabled = true;
  let items;
  try {
    items = await picking.load();
  } catch (err) {
    $("select-btn").disabled = false;
    return showAlert(err.message);
  }
  if (stale(seq)) return;
  Object.assign(picking, { on: true, items });
  document.body.classList.add("picking");
  $("select-btn").hidden = true;
  drawPickingBar();
  paintPicking();
}

function drawPickingBar() {
  const bar = $("select-bar");
  const all = el("button", "btn", t("selectAll"));
  all.id = "pick-all";
  all.onclick = () => setPicked(picking.items.map((i) => i.path), picking.picked.size < picking.items.length);

  const months = new Map();
  for (const item of picking.items) if (item.day) months.set(pickMonthOf(item), (months.get(pickMonthOf(item)) || 0) + 1);
  const month = el("select", "pick-field");
  month.id = "pick-month";
  month.append(new Option(t("pickMonth"), ""));
  for (const key of [...months.keys()].sort().reverse()) month.append(new Option(`${monthTitle(key)} (${months.get(key)})`, key));
  month.onchange = () => {
    setPicked(picking.items.filter((i) => i.day && pickMonthOf(i) === month.value).map((i) => i.path), true);
    month.value = "";
  };

  // One date alone means that day.
  const dateField = (label, id) => {
    const input = el("input", "pick-field");
    input.type = "date";
    input.id = id;
    const wrap = el("label", "pick-date", label);
    wrap.append(input);
    return [wrap, input];
  };
  const [fromWrap, from] = dateField(t("pickFrom"), "pick-from");
  const [toWrap, to] = dateField(t("pickTo"), "pick-to");
  const add = el("button", "btn", t("pickAdd"));
  add.id = "pick-add";
  add.onclick = () => {
    const [low, high] = [from.value || to.value, to.value || from.value].sort();
    if (!low) return;
    const found = picking.items.filter((i) => i.day && i.day >= low && i.day <= high).map((i) => i.path);
    if (!found.length) return snack(t("pickNoneInRange"));
    setPicked(found, true);
  };

  const count = el("span", "pick-count");
  count.id = "pick-count";
  const cancel = el("button", "btn", t("cancel"));
  cancel.id = "pick-cancel";
  cancel.onclick = leavePicking;

  const action = (id, iconName, label, onclick, kind = "") => {
    const b = el("button", `btn pick-action ${kind}`);
    b.id = id;
    b.append(iconEl(iconName), el("span", "", label));
    b.onclick = onclick;
    return b;
  };
  const tools = el("div", "pick-row");
  tools.append(all, month, fromWrap, toWrap, add);
  const summary = el("div", "pick-row");
  summary.append(count, cancel);
  const actions = el("div", "pick-actions");
  actions.append(action("pick-save", "download", t("download"), downloadPicked, "primary"));
  // The other files on a disk are read only: they can only be downloaded.
  if (!isDisk(state.space)) {
    actions.append(
      action("pick-move", "move", t("pickMove"), openMovePicked),
      action("pick-collection", "album", t("pickCollection"), collectPicked),
      action("pick-link", "link", t("linkShort"), linkPicked),
      action("pick-fav", "heart", t("kind_favorite"), favoritePicked),
      action("pick-trash", "trash", t("pickDelete"), trashChosen, "danger"));
  }
  bar.replaceChildren(tools, summary, actions);
  bar.hidden = false;
}

const pickedItems = () => picking.items.filter((i) => picking.picked.has(i.path));

// The photos (or files) picked, in one link; one folder alone is shared as a folder.
function linkPicked() {
  const chosen = pickedItems();
  if (chosen.length === 1 && chosen[0].is_dir) return shareEntry(chosen[0]);
  const files = chosen.filter((i) => !i.is_dir);
  if (!files.length) return;
  shareLink({ kind: "files", items: files.map((i) => ({ space: i.space || state.space, path: i.path })),
    title: files.length === 1 ? files[0].name : "" });
}

function paintPicking() {
  if (!picking.on) return;
  const sizes = new Map(picking.items.map((i) => [i.path, i.size || 0]));
  const bytes = [...picking.picked].reduce((sum, path) => sum + (sizes.get(path) || 0), 0);
  $("pick-count").textContent = `${t("pickCount", { n: picking.picked.size })} · ${formatSize(bytes)}`;
  document.querySelectorAll(".pick-action").forEach((b) => { b.disabled = !picking.picked.size; });
  const chosen = pickedItems();
  // Collections only take files; the heart says what the button will do.
  if ($("pick-collection")) $("pick-collection").disabled = !chosen.some((i) => !i.is_dir);
  if ($("pick-fav")) $("pick-fav").firstChild.replaceWith(iconEl(chosen.length && chosen.every((i) => i.fav) ? "heartFill" : "heart"));
  $("pick-all").textContent = t(picking.picked.size === picking.items.length ? "deselectAll" : "selectAll");
  for (const [key, button] of picking.monthButtons) {
    const paths = picking.items.filter((i) => i.day && pickMonthOf(i) === key);
    button.textContent = t(paths.length && paths.every((i) => picking.picked.has(i.path)) ? "deselect" : "select");
  }
}

// One file downloads as itself; more come in one .zip, through the same fast link.
async function downloadPicked() {
  const paths = [...picking.picked];
  if (paths.length === 1) return downloadItem(paths[0]);
  $("pick-save").disabled = true;
  try {
    const link = await api("api/download/selection", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ space: state.space, paths }) });
    const base = await downloadBase();
    saveFrom(`${base ? base + "/" : ""}dl/${link.token}/${encodeURIComponent(link.name)}`);
    snack(t("pickDownloading", { n: paths.length }));
  } catch (err) {
    showAlert(err.message);
  }
  paintPicking();
}

// One at a time, like the single actions, saying how far along it is: a failed item
// (a name already there, say) doesn't stop the others.
async function eachPicked(items, work) {
  const done = [], failed = [];
  picking.busy = true;
  $("select-bar").classList.add("busy");
  for (const [index, item] of items.entries()) {
    if (picking.on) $("pick-count").textContent = t("pickProgress", { done: index + 1, total: items.length });
    try {
      done.push(await work(item));
    } catch (err) {
      failed.push(err.message);
    }
  }
  picking.busy = false;
  $("select-bar").classList.remove("busy");
  if (failed.length) showAlert(t("pickFailed", { n: failed.length, error: failed[0] }));
  return done;
}

// To Recently deleted, as everywhere: Undo brings them all back.
async function trashChosen() {
  const seq = renderSeq;
  const space = state.space;
  const items = pickedItems();
  if (!(await immichLinkFor(space, items.map((i) => i.path)))) return;
  const ids = await eachPicked(items, async (item) => (await deleteFile(space, item.path)).id);
  loadStatus();
  if (ids.length) {
    snack(t("pickTrashed", { n: ids.length }), t("undo"), async () => {
      for (const id of ids) await post("api/trash/restore", { id }).catch(() => {});
      loadStatus();
      if ($("viewer").hidden) render();
    });
  }
  if (!stale(seq)) render();
}

function openMovePicked() {
  const entries = pickedItems();
  Object.assign(picker, { space: state.space, path: state.kind === "all" ? state.path : "", entries, from: state.space, copy: false, many: true });
  $("move-title").textContent = t("moveManyTitle", { n: entries.length });
  $("move-ok").textContent = t("moveHere");
  $("move-dialog").showModal();
  renderPicker();
}

async function movePicked(toSpace, toPath) {
  const seq = renderSeq;
  const from = picker.from;
  // Those already in that folder stay where they are.
  const items = picker.entries.filter((i) => from !== toSpace || parentOf(i.path) !== toPath);
  const moved = await eachPicked(items, (item) => post("api/move", { space: from, path: item.path, to_space: toSpace, to_path: toPath }));
  if (moved.length) snack(t("pickMoved", { n: moved.length }));
  if (!stale(seq)) render();
}

async function collectPicked() {
  const files = pickedItems().filter((i) => !i.is_dir);
  const space = state.space;
  const seq = renderSeq;
  const newOnes = [{ label: t("newAlbum"), kind: "album" }, { label: t("newDossier"), kind: "dossier" }];
  await chooseCollection(space, t("addManyTitle", { n: files.length }), newOnes, async (id, name) => {
    $("collection-dialog").close();
    const added = await eachPicked(files, (item) => post("api/collections/items", { id, space, path: item.path }));
    if (added.length) snack(t("pickAdded", { n: added.length, name }));
    if (!stale(seq)) leavePicking();
  });
}

// All of them become favorites; if they all are already, none of them stays one.
async function favoritePicked() {
  const seq = renderSeq;
  const space = state.space;
  const chosen = pickedItems();
  const on = !chosen.every((i) => i.fav);
  const changed = await eachPicked(chosen.filter((i) => !i.fav === on), (item) =>
    post("api/favorites", { space, path: item.path, favorite: on ? "1" : "0" }));
  if (changed.length) snack(t(on ? "pickFavAdded" : "pickFavRemoved", { n: changed.length }));
  if (!stale(seq)) render();
}

$("select-btn").onclick = startPicking;

// --- Files --------------------------------------------------------------------

// --- Sorting ---------------------------------------------------------------------

const SORTS = ["name", "size", "added", "created"];
const sortDate = (e) => (state.sort.by === "added" ? e.added : state.sort.by === "created" ? e.created : e.modified) || e.modified || 0;

function sortEntries(entries) {
  const { by, desc } = state.sort;
  const key = by === "size" ? (e) => e.size || 0 : by === "name" ? null : sortDate;
  const byName = (a, b) => a.name.localeCompare(b.name, LOCALE, { numeric: true, sensitivity: "base" });
  return [...entries].sort((a, b) => {
    if (a.is_dir !== b.is_dir) return a.is_dir ? -1 : 1;  // folders first, as in Finder
    const order = key ? key(a) - key(b) || byName(a, b) : byName(a, b);
    return desc ? -order : order;
  });
}

function paintSortButton() {
  const button = $("sort-btn");
  button.replaceChildren(iconEl("sort"), el("span", "", `${t(`sort_${state.sort.by}`)} ${state.sort.desc ? "↓" : "↑"}`));
}

$("sort-btn").onclick = (e) => {
  e.stopPropagation();
  const menu = $("menu");
  menu.innerHTML = "";
  const item = (label, on, action) => {
    const b = el("button", on ? "on" : "");
    b.append(iconEl(on ? "check" : "blank"), el("span", "", label));
    b.onclick = () => { closeMenu(); action(); };
    menu.append(b);
  };
  const apply = (sort) => {
    state.sort = sort;
    try { localStorage.setItem("nas-sort", JSON.stringify(sort)); } catch { /* not remembered */ }
    render();
  };
  // A new order starts the useful way round: A→Z, the biggest, the newest.
  for (const by of SORTS) item(t(`sort_${by}`), state.sort.by === by, () => apply({ by, desc: by !== "name" }));
  menu.append(el("div", "menu-sep"));
  item(t(state.sort.by === "name" ? "sortAZ" : state.sort.by === "size" ? "sortSmallFirst" : "sortOldFirst"),
    !state.sort.desc, () => apply({ ...state.sort, desc: false }));
  item(t(state.sort.by === "name" ? "sortZA" : state.sort.by === "size" ? "sortBigFirst" : "sortNewFirst"),
    state.sort.desc, () => apply({ ...state.sort, desc: true }));
  placeMenu(menu, e.currentTarget.getBoundingClientRect());
};

// Folder sizes come after the list (adding up a big folder takes a moment): each folder
// then shows how much it holds, and "by size" puts the biggest folders first.
async function fillFolderSizes(entries, seq) {
  const dirs = entries.filter((e) => e.is_dir && !e.volume);
  if (!dirs.length) return;
  let info;
  try {
    info = await api(`api/folder-sizes?${qs({ space: state.space, path: state.path })}`);
  } catch { return; }
  if (stale(seq)) return;
  for (const entry of dirs) {
    const found = info.folders[entry.name];
    if (!found) continue;
    entry.size = found.size;
    if (entry.sizeEl) {
      const text = `${formatSize(found.size)} · ${t("fileCount", { n: found.files })}`;
      entry.sizeEl.textContent = state.layout === "list" ? formatSize(found.size) : text;
      entry.sizeEl.title = text;
    }
  }
  if (state.sort.by === "size") {
    const list = $("files");
    for (const entry of sortEntries(entries)) if (entry.row) list.append(entry.row);
  }
}

async function renderFiles() {
  if (isDisk(state.space)) return renderDiskFiles();
  const root = t(state.space === "personal" ? "files" : "sharedFiles");
  setHeader(root, t(state.space === "personal" ? "mySpace" : "family"));
  renderChips();
  if (state.kind === "all") renderCrumbs(root);
  $("new-folder").hidden = state.kind !== "all";
  const seq = renderSeq;
  let entries;
  try {
    ({ entries } = state.kind === "all"
      ? await api(`api/files?${qs({ space: state.space, path: state.path })}`)
      : state.kind === "favorite"
        ? await api(`api/favorites?${qs({ space: state.space })}`)
        : await api(`api/files/by-kind?${qs({ space: state.space, kind: state.kind })}`));
  } catch (err) {
    return stale(seq) || showEmpty(t("folderOpenError"), err.message);
  }
  if (stale(seq)) return;
  for (const e of entries) e.path = e.path || join(state.path, e.name);
  entries = sortEntries(entries);
  // The viewer browses the photos and videos of this list.
  state.items = entries.filter((e) => !e.is_dir && kindOf(e.name))
    .map((e) => ({ path: e.path, name: e.name, kind: kindOf(e.name), taken: e.modified, v: e.v, fav: e.fav }));
  if (!entries.length) {
    return state.kind === "all"
      ? showEmpty(t("emptyFolderTitle"), t("emptyFolderText"))
      : state.kind === "favorite"
        ? showEmpty(t("noFavTitle"), t("noFavText"))
        : showEmpty(t("noKindTitle"), t("noKindText"));
  }
  offerPicking(entries);
  const list = $("files");
  list.className = `file-list layout-${state.layout}`;
  for (const entry of entries) list.append(fileRow(entry));
  if (state.kind === "all") fillFolderSizes(entries, seq);
}

// In a list, month and dates pick files by the date the list shows; folders only with "select all".
function offerPicking(entries) {
  picking.load = async () => entries.map((e) => ({ path: e.path, get size() { return e.size || 0; },
    is_dir: e.is_dir, fav: e.fav, day: e.is_dir || !sortDate(e) ? "" : localDay(sortDate(e)) }));
  $("select-btn").hidden = false;
}

const localDay = (seconds) => {
  const date = new Date(seconds * 1000);
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
};

const DISK_NAMES = { nas: "roleNas", storage: "roleStorage" };
const diskName = (space) => t(DISK_NAMES[space.slice(5)] || "diskFiles");

async function renderDiskFiles() {
  setHeader(t("diskFiles"), state.space === "disk" ? t("diskFilesSub") : diskName(state.space));
  $("new-folder").hidden = true;
  const seq = renderSeq;
  let entries;
  try {
    if (state.space === "disk") {
      const { disks: found } = await api("api/disk/roots");
      if (stale(seq)) return;
      if (found.length === 1) return go(found[0].space, "files");
      entries = found.map((d) => ({ name: t(DISK_NAMES[d.role]), is_dir: true, volume: true, open: d.space, modified: 0, size: 0 }));
    } else {
      ({ entries } = await api(`api/files?${qs({ space: state.space, path: state.path })}`));
    }
  } catch (err) {
    return stale(seq) || showEmpty(t("folderOpenError"), err.message);
  }
  if (stale(seq)) return;
  if (state.space !== "disk") renderCrumbs(diskName(state.space));
  for (const e of entries) e.path = e.path || join(state.path, e.name);
  if (state.space !== "disk") entries = sortEntries(entries);
  state.items = entries.filter((e) => !e.is_dir && kindOf(e.name))
    .map((e) => ({ path: e.path, name: e.name, kind: kindOf(e.name), taken: e.modified, v: e.v }));
  if (!entries.length) return showEmpty(t(state.space === "disk" ? "noDiskFilesTitle" : "emptyFolderTitle"), t(state.space === "disk" ? "noDiskFilesText" : "diskFilesEmpty"));
  if (state.space !== "disk") offerPicking(entries);
  const list = $("files");
  list.className = `file-list layout-${state.layout}`;
  for (const entry of entries) list.append(fileRow(entry));
  if (state.space !== "disk") fillFolderSizes(entries, seq);
}

function renderChips(filters = KIND_FILTERS) {
  const chips = $("chips");
  for (const kind of filters) {
    const chip = el("button", kind === state.kind ? "chip active" : "chip");
    if (kind !== "all") chip.append(iconEl(KIND_ICONS[kind]));
    // In the gallery "All" means all photos and videos.
    chip.append(el("span", "", t(kind === "all" && state.view === "photos" ? "allMedia" : `kind_${kind}`)));
    chip.onclick = () => go(state.space, state.view, kind === "all" ? state.path : "", kind);
    chips.append(chip);
  }
}

async function toggleFavorite(item) {
  await post("api/favorites", { space: item.space || state.space, path: item.path, favorite: item.fav ? "0" : "1" });
  item.fav = !item.fav;
}

function renderCrumbs(root) {
  if (!state.path) return;
  const parts = state.path.split("/");
  const crumbs = $("crumbs");
  [root, ...parts].forEach((label, i) => {
    if (i) crumbs.append(iconEl("right"));
    const a = el("a", "", label);
    a.onclick = () => go(state.space, "files", parts.slice(0, i).join("/"));
    if (i < parts.length && !isDisk(state.space)) dropTarget(a, parts.slice(0, i).join("/"));
    crumbs.append(a);
  });
  crumbs.querySelectorAll("i").forEach((i) => { i.style.width = i.style.height = "14px"; });
}

function fileRow(entry) {
  const path = entry.path;
  const kind = entry.is_dir ? null : kindOf(entry.name);
  const listLayout = state.layout === "list";
  const row = el("div", listLayout ? "row" : "cell");

  const thumb = el("div", entry.is_dir ? "thumb folder" : "thumb");
  if (kind) {
    const img = el("img");
    img.loading = "lazy";
    img.src = thumbUrl(path, entry.v, "s", entry.space || state.space);
    img.onerror = () => { thumb.innerHTML = ""; thumb.append(iconEl(KIND_ICONS[kind])); };
    thumb.append(img);
  } else {
    thumb.append(iconEl(entry.volume ? "disk" : entry.is_dir ? "folder" : KIND_ICONS[entry.kind] || "file"));
  }

  const actions = el("div", "row-actions");
  const more = el("button", "icon-btn");
  more.title = t("more");
  more.append(iconEl("more"));
  more.onclick = (e) => { e.stopPropagation(); openMenu(entry, more.getBoundingClientRect()); };
  // The extra disk's folder can't be renamed, moved or deleted.
  if (!entry.volume) actions.append(more);
  row.oncontextmenu = (e) => {
    if (entry.volume) return;
    e.preventDefault();
    openMenu(entry, { left: e.clientX, right: e.clientX, top: e.clientY, bottom: e.clientY });
  };
  onLongPress(row, (x, y) => openMenu(entry, { left: x, right: x, top: y, bottom: y }));

  entry.row = row;
  const name = el("div", "name");
  const title = el("div", "", entry.name);
  if (entry.fav) title.prepend(Object.assign(iconEl("heartFill"), { className: "fav-mark" }));
  name.append(title);
  entry.nameEl = name;
  if (state.kind !== "all") {
    // Catalogue view: say which folder the file is in.
    const folder = path.includes("/") ? path.slice(0, path.lastIndexOf("/")) : t(state.space === "personal" ? "files" : "sharedFiles");
    name.append(el("div", "where", folder));
  } else if (!listLayout) {
    const where = el("div", "where", entry.is_dir ? t("folder") : formatSize(entry.size));
    if (entry.is_dir) entry.sizeEl = where;
    name.append(where);
  }
  if (listLayout) {
    const size = el("div", "meta", entry.is_dir ? "—" : formatSize(entry.size));
    if (entry.is_dir) entry.sizeEl = size;
    row.append(
      thumb,
      name,
      el("div", "meta", entry.modified ? shortFmt.format(sortDate(entry) * 1000) : "—"),
      size,
      actions,
    );
  } else {
    row.append(thumb, name, actions);
  }

  if (entry.open) {
    row.onclick = () => go(entry.open, "files");
    return row;
  }
  // Drag a row onto a folder (or a breadcrumb) to move it. The disk's own files stay put.
  row.draggable = !isDisk(state.space);
  row.ondragstart = (e) => {
    e.dataTransfer.setData(DRAG_TYPE, JSON.stringify({ space: state.space, path }));
    e.dataTransfer.effectAllowed = "move";
  };
  if (entry.is_dir && !isDisk(state.space)) dropTarget(row, path);
  pickable(row, path, () => {
    if (entry.is_dir) return go(state.space, "files", path);
    if (kind) return openViewer(state.items.findIndex((i) => i.path === path));
    const tab = window.open("", "_blank");  // opened now: a popup blocker allows it only on the click
    fastUrl(path, true, entry.space || state.space).then((url) => { tab.location = url; }, () => tab.close());
  });
  return row;
}

// One Delete for every file. The photos Immich keeps (the Immich folder) go to Immich's own
// trash, through Immich, with the user's own Immich key; the others to NAS Assistant's.
// Both show in Recently deleted. Accounts made before 1.2.14 have no key: it is made once.
const LINK_NEEDED = "Link your Immich account to delete its photos from here";

async function immichLinkFor(space, paths) {
  if (space !== "personal") return true;
  const folder = ((state.immich && state.immich.folder) || "Immich").toLowerCase();
  if (!paths.some((p) => p.split("/")[0].toLowerCase() === folder)) return true;
  let info = state.immich;
  if (!info || info.can_delete === undefined) {
    try { info = state.immich = await api("api/immich"); } catch { return true; }  // the server says
  }
  if (!info.active || info.can_delete) return true;
  if (!await ask(t("immichLinkConfirm"))) return false;
  try {
    await post("api/immich/link", {});
  } catch (err) {
    showAlert(err.message);
    return false;
  }
  state.immich = { ...info, can_delete: true };
  return true;
}

async function deleteFile(space, path) {
  const once = () => api(`api/files?${qs({ space, path })}`, { method: "DELETE" });
  try {
    return await once();
  } catch (err) {
    if (err.detail !== LINK_NEEDED) throw err;
    if (state.immich) state.immich.can_delete = false;  // e.g. its key was deleted in Immich
    if (!(await immichLinkFor(space, [path]))) throw err;
    return once();
  }
}

// Deleting is safe: items go to Recently deleted, and the snack bar offers Undo.
async function removeItem(path) {
  if (!(await immichLinkFor(state.space, [path]))) return false;
  let id;
  try {
    ({ id } = await deleteFile(state.space, path));
  } catch (err) {
    showAlert(err.message);
    return false;
  }
  loadStatus();
  snack(t("movedToTrash", { name: path.split("/").pop() }), t("undo"), async () => {
    await post("api/trash/restore", { id });
    if ($("viewer").hidden) render();
    loadStatus();
  });
  return true;
}

let snackTimer;
function snack(text, actionLabel, action) {
  clearTimeout(snackTimer);
  $("snack-text").textContent = text;
  const button = $("snack-action");
  button.hidden = !action;
  button.textContent = actionLabel || "";
  button.onclick = async () => {
    $("snack").hidden = true;
    try { await action(); } catch (err) { showAlert(err.message); }
  };
  $("snack").hidden = false;
  snackTimer = setTimeout(() => { $("snack").hidden = true; }, 6000);
}

// Touch screens have no right click: a long press opens the same menu.
function onLongPress(node, callback) {
  let timer = null;
  let fired = false;
  node.addEventListener("touchstart", (e) => {
    fired = false;
    const { clientX, clientY } = e.touches[0];
    timer = setTimeout(() => { fired = true; callback(clientX, clientY); }, 550);
  }, { passive: true });
  const cancel = () => clearTimeout(timer);
  node.addEventListener("touchmove", cancel, { passive: true });
  node.addEventListener("touchend", (e) => {
    cancel();
    if (fired) e.preventDefault();  // no click after a long press
  });
}

// --- Welcome page (iCloud-style) ------------------------------------------------

const APP_COLORS = {
  photos: "linear-gradient(135deg, #ffb340, #ff375f 50%, #af52de)",
  files: "linear-gradient(135deg, #64d2ff, #0a84ff)",
  family: "linear-gradient(135deg, #30d158, #30b0c7)",
  favorite: "linear-gradient(135deg, #ff6482, #ff2d55)",
  trash: "linear-gradient(135deg, #aeaeb2, #636366)",
  backup: "linear-gradient(135deg, #5e5ce6, #0a84ff)",
  devices: "linear-gradient(135deg, #64d2ff, #30d158)",
  collections: "linear-gradient(135deg, #ffd60a, #ff9f0a)",
  immich: "linear-gradient(135deg, #fa2921, #ed79b5 40%, #ffb400 70%, #1e83f7)",
  computer: "linear-gradient(135deg, #8e8e93, #3a3a3c)",
  links: "linear-gradient(135deg, #5ac8fa, #5e5ce6)",
};

async function renderHome() {
  const seq = renderSeq;
  let data, status;
  try {
    [data, status, state.backup, state.devices, state.collections, state.immich, state.links] = await Promise.all(
      [api("api/home"), api("api/status"), api("api/backup"), api("api/devices"), api("api/collections"),
        api("api/immich").catch(() => null), api("api/links").catch(() => ({ links: [] }))]);
  } catch (err) {
    return stale(seq) || showEmpty(t("homeLoadError"), err.message);
  }
  if (stale(seq)) return;  // the user moved on while loading
  // Phone backup up and running: its card leaves the home for the menu (System).
  const settled = immichSettled(state.immich);
  paintPhoneNav();
  if (settled && immichOnHome) snack(t("immichInMenu"), t("show"), () => go("personal", "phone"));
  immichOnHome = !settled;
  $("home").replaceChildren(
    profileCard(status.usage),
    photosCard(data.photos),
    settled ? document.createDocumentFragment() : immichCard(state.immich),
    filesCard(data.recent),
    familyCard(data.family),
    backupCard(state.backup),
    trashCard(data.trash),
    collectionsCard(state.collections.collections),
    state.links.links.some((l) => l.alive) ? linksCard(state.links) : document.createDocumentFragment(),
    state.user && state.user.is_admin ? tailscaleCard() : document.createDocumentFragment(),
    // With Immich on, the phone is backed up by the Immich app: the other ways are in Phone backup.
    state.immich && state.immich.active ? document.createDocumentFragment() : devicesCard(state.devices),
    favoritesCard(data.favorites),
  );
}

// --- Phones: background uploads with an iOS Shortcut ---------------------------

function devicesCard(info) {
  const node = card("devices-card", "phone", APP_COLORS.devices, t("devicesTitle"),
    info.devices.length ? t("deviceCount", { n: info.devices.length }) : t("devicesSub"));
  const body = el("div", "card-body");
  if (info.devices.length) {
    const list = el("div", "device-list");
    for (const device of info.devices) {
      const row = el("div", "device-row");
      const text = el("div", "home-text");
      text.append(el("div", "home-name", device.name),
        el("div", "card-sub", device.last_used ? t("lastUsed", { when: when(device.last_used) }) : t("neverUsed")));
      const revoke = el("button", "icon-btn danger-icon");
      revoke.title = t("revoke");
      revoke.append(iconEl("close"));
      revoke.onclick = async () => {
        if (!await ask(t("confirmRevoke", { name: device.name }))) return;
        await api(`api/devices?${qs({ id: device.id })}`, { method: "DELETE" });
        render();
      };
      row.append(iconEl("phone"), text, revoke);
      list.append(row);
    }
    body.append(list);
  } else {
    body.append(el("p", "card-sub wrap", t("devicesHow")));
  }
  const add = el("button", "btn link subtle", t("connectPhone"));
  add.onclick = pairPhone;
  const shortcut = el("button", "btn link subtle", t("shortcutAdvanced"));
  shortcut.onclick = connectPhone;
  body.append(add, shortcut);
  if (state.user && state.user.is_admin) {
    const review = el("button", "btn link subtle", t("reviewButton"));
    review.onclick = reviewCode;
    body.append(review);
  }
  node.append(body);
  return node;
}

// --- Photos and videos from the phone, with Immich ------------------------------
// The free Immich app backs the phone up. NAS Assistant installs Immich, makes each person's
// account and shows their photos, read only, in the Immich folder of their space.

const IMMICH_STEPS = ["repository", "database", "immich", "starting", "account"];
let immichPoll;
let guidePoll;

function immichSubtitle(info) {
  if (info.setup === "installing") return t("immichInstalling");
  if (info.setup === "failed") return t("immichFailedSub");
  if (info.setup !== "ready") return t("immichSub");
  if (!info.active) return t("immichReadySub");
  if (!info.running) return t("immichNotRunning");
  const p = info.progress || {};
  if (p.photos || p.videos) return t("immichBackedUp", { photos: p.photos, videos: p.videos });
  return t(p.phone ? "immichPhoneLinked" : "immichWaitingPhone");
}

// Set up, the phone connected and photos already in: nothing left to do on this card.
// While Immich isn't answering it stays in front, so the problem is seen.
function immichSettled(info) {
  const p = (info && info.progress) || {};
  return !!(info && info.setup === "ready" && info.active && info.running && (p.photos || p.videos));
}

let immichOnHome = false;

// In the menu, under System, once the user has Immich on: to connect another phone, see
// what was backed up, or turn things on and off. (Everyone has it, not just administrators.)
function paintPhoneNav() {
  const show = !!(state.immich && state.immich.setup === "ready" && state.immich.active);
  document.querySelectorAll(".nav-phone").forEach((node) => { node.hidden = !show; });
  document.querySelectorAll(".nav-system").forEach((node) => { node.hidden = false; });  // Computer is for everyone
  paintTabEdges();
}

async function renderPhone() {
  setHeader(t("immichTitle"), t("immichSub"));
  const seq = renderSeq;
  try {
    state.immich = await api("api/immich");
  } catch (err) {
    return stale(seq) || showEmpty(t("homeLoadError"), err.message);
  }
  if (stale(seq)) return;
  paintPhoneNav();
  $("disks").append(immichCard(state.immich));
  // The other ways, without Immich (the NAS Assistant app, the iOS Shortcut), and the devices paired that way.
  try {
    state.devices = await api("api/devices");
  } catch { return; }
  if (stale(seq)) return;
  $("disks").append(el("h2", "section-title", t("devicesOtherWays")), devicesCard(state.devices));
}

function immichCard(info) {
  if (!info) return document.createDocumentFragment();
  const admin = state.user && state.user.is_admin;
  const node = card("immich-card", "phone", APP_COLORS.immich, t("immichTitle"), immichSubtitle(info),
    info.active ? () => go("personal", "files", info.folder) : null);
  const body = el("div", "card-body");
  clearTimeout(immichPoll);

  if (info.setup === "none" || info.setup === "failed") {
    body.append(el("p", "card-sub wrap", t("immichPitch", { folder: info.folder })));
    if (info.setup === "failed") body.append(el("p", "notice", tError(info.error || "")));
    if (!info.can_install) {
      body.append(el("p", "card-sub wrap", t("askAdmin")));
    } else {
      if (!info.disk_ok) body.append(el("p", "notice", t("immichDiskBad", { fstype: info.fstype || "?" })));
      const search = el("input");
      search.type = "checkbox";
      search.checked = info.search_default;
      const label = el("label", "check-row");
      const gb = info.memory ? Math.round(info.memory / 1024 ** 3) : 0;
      label.append(search, el("span", "", t("immichSearch")));
      body.append(label, el("p", "card-sub wrap", gb ? t("immichSearchHint", { gb }) : t("immichSearchHintNoRam")));
      const install = el("button", "btn primary", t(info.setup === "failed" ? "immichRetry" : "immichInstall"));
      install.disabled = !info.disk_ok;
      install.onclick = async () => {
        if (!await ask(t("immichConfirmInstall"))) return;
        install.disabled = true;
        try { await post("api/immich/setup", { search: search.checked ? "1" : "0" }); }
        catch (err) { install.disabled = false; return showAlert(err.message); }
        refreshImmich();
      };
      if (info.can_take_over) {
        // An Immich already there: NAS Assistant takes charge of it, only if the administrator says so.
        install.className = "btn";
        const take = el("button", "btn primary", t("immichTakeOver"));
        take.disabled = !info.disk_ok;
        take.onclick = async () => {
          if (!await ask(t("immichConfirmTakeOver"))) return;
          take.disabled = install.disabled = true;
          try { await post("api/immich/setup", { search: search.checked ? "1" : "0", take_over: "1" }); }
          catch (err) { take.disabled = install.disabled = false; return showAlert(err.message); }
          refreshImmich();
        };
        body.append(take);
      }
      body.append(install);
    }
  } else if (info.setup === "installing") {
    const steps = el("ol", "steps immich-steps");
    const at = IMMICH_STEPS.indexOf(info.step);
    IMMICH_STEPS.forEach((step, i) => {
      const li = el("li", i < at ? "done" : i === at ? "now" : "", t("immichStep_" + step));
      steps.append(li);
    });
    body.append(steps, el("p", "card-sub wrap", t("immichInstallTime")));
    immichPoll = setTimeout(refreshImmich, 4000);
  } else if (!info.active) {
    body.append(el("p", "card-sub wrap", t("immichActivateText", { folder: info.folder })));
    if (!info.running) body.append(el("p", "notice", t("immichNotRunningText")));
    const go_ = el("button", "btn primary", t("immichActivate"));
    go_.disabled = !info.running;
    go_.onclick = async () => {
      go_.disabled = true;
      try { immichGuide(await post("api/immich/activate", {})); }
      catch (err) { go_.disabled = false; showAlert(err.message); }
    };
    body.append(go_);
  } else {
    const facts = el("ul", "facts");
    facts.append(el("li", "", t("immichAccount", { email: info.email })),
      el("li", "", t("immichFolderFact", { folder: info.folder })));
    body.append(facts);
    if (!info.running) body.append(el("p", "notice", t("immichNotRunningText")));
    // A phone already logged in to Immich: the button is for one more (a new phone, an iPad).
    const linked = !!(info.progress || {}).phone;
    const guide = el("button", "btn primary", t(linked ? "immichGuideAnother" : "immichGuideButton"));
    guide.onclick = () => immichGuide(null);
    const open = el("button", "btn link subtle", t("immichOpenFolder", { folder: info.folder }));
    open.onclick = () => go("personal", "files", info.folder);
    body.append(guide, open);
  }
  if (info.setup === "ready" && admin) body.append(immichSearchRow(info));
  if (info.setup === "ready" && admin && info.search) body.append(allPhotosRow());
  if (info.setup === "ready" && admin) body.append(immichRemoteRow(info));
  node.append(body);
  return node;
}

// Search and faces, on or off at any time (administrators): the full Immich comes in place of
// the light one when needed; photos, accounts and albums stay as they are.
function immichSearchRow(info) {
  const wrap = el("div", "immich-search");
  const box = el("input");
  box.type = "checkbox";
  box.checked = !!info.search;
  box.disabled = !!info.busy;
  const label = el("label", "check-row");
  label.append(box, el("span", "", t("immichSearch")));
  wrap.append(label);
  if (info.busy) {
    wrap.append(el("p", "card-sub wrap", t("immichSearchWorking")));
    clearTimeout(immichPoll);
    immichPoll = setTimeout(refreshImmich, 4000);
  } else if (info.busy_error) {
    wrap.append(el("p", "notice", tError(info.busy_error)));
  }
  box.onchange = async () => {
    const on = box.checked;
    const gb = info.memory ? Math.round(info.memory / 1024 ** 3) : "?";
    if (!await ask(t(on ? "immichSearchConfirmOn" : "immichSearchConfirmOff", { gb }))) { box.checked = !on; return; }
    box.disabled = true;
    try { await post("api/immich/search", { on: on ? "1" : "0" }); }
    catch (err) { box.checked = !on; box.disabled = false; return showAlert(err.message); }
    refreshImmich();
  };
  return wrap;
}

// Faces and search on all the photos of everyone's space, not only the phone's: Immich reads
// links to them, never the photos' own folders (see immich_photos.py). Only on an ext4 disk.
function allPhotosRow() {
  const wrap = el("div", "immich-search");
  api("api/immich/all-photos").then((st) => {
    const box = el("input");
    box.type = "checkbox";
    box.checked = st.on;
    box.disabled = !st.possible && !st.on;
    const label = el("label", "check-row");
    label.append(box, el("span", "", t("allPhotos")));
    wrap.append(label, el("p", "card-sub wrap", t(st.possible || st.on ? "allPhotosText" : "allPhotosNeedsExt4",
      { fs: FS_NAMES[st.fstype] || st.fstype || "?" })));
    box.onchange = async () => {
      const on = box.checked;
      if (!await ask(t(on ? "allPhotosConfirmOn" : "allPhotosConfirmOff"), { danger: false })) { box.checked = !on; return; }
      box.disabled = true;
      try { await post("api/immich/all-photos", { on: on ? "1" : "0" }); snack(t(on ? "allPhotosOn" : "allPhotosOff")); }
      catch (err) { box.checked = !on; showAlert(tError(err.message)); }
      box.disabled = false;
    };
  }).catch(() => wrap.remove());
  return wrap;
}

// From outside home, for houses that use Cloudflare: NAS Assistant adds foto.<their domain> to
// their tunnel (or says what to add on Cloudflare's site), then the phone guide shows both addresses.
function immichRemoteRow(info) {
  const r = info.remote || {};
  const wrap = el("div", "immich-remote");
  if (r.mode === "none" || !r.mode) return wrap;
  wrap.append(el("div", "card-sub wrap", t("immichRemoteTitle")));
  if (info.remote_url) {
    wrap.append(el("p", "card-sub wrap", t("immichRemoteActive", { url: info.remote_url })));
    const phone = el("button", "btn", t("immichRemotePhone"));
    phone.onclick = () => immichGuide(null);
    wrap.append(phone);
    return wrap;
  }
  const askHost = async () => {
    const host = (r.suggested || await askText(t("immichRemoteAsk"), "foto.") || "").trim();
    return host && host !== "foto." ? host : "";
  };
  if (r.mode === "manual") {
    const host = r.suggested || "foto.example.com";
    wrap.append(el("p", "card-sub wrap", t("immichRemoteManual")),
      copyField(t("immichRemoteHost"), host), copyField(t("immichRemoteService"), r.service || ""));
    const added = el("button", "btn", t("immichRemoteAdded"));
    added.onclick = async () => {
      const name = await askHost();
      if (!name) return;
      try { await post("api/immich/remote", { hostname: name, manual: "1" }); }
      catch (err) { return showAlert(err.message); }
      refreshImmich();
    };
    wrap.append(added);
    return wrap;
  }
  wrap.append(el("p", "card-sub wrap", t("immichRemotePitch")));
  const on = el("button", "btn", t("immichRemoteOn"));
  on.onclick = async () => {
    const host = await askHost();
    if (!host || !await ask(t("immichConfirmRemote", { host }))) return;
    on.disabled = true;
    on.textContent = t("wait");
    try { await post("api/immich/remote", { hostname: host }); }
    catch (err) { on.disabled = false; on.textContent = t("immichRemoteOn"); return showAlert(err.message); }
    await refreshImmich();
    immichGuide(null);
  };
  wrap.append(on);
  return wrap;
}

async function refreshImmich() {
  if (state.view !== "home" && state.view !== "phone") return;
  try {
    state.immich = await api("api/immich");
    paintPhoneNav();
    const old = document.querySelector(".immich-card");
    if (old && (state.view === "home" || state.view === "phone")) old.replaceWith(immichCard(state.immich));
  } catch { immichPoll = setTimeout(refreshImmich, 8000); }
}

// The phone, step by step: get the app, type the address, log in, turn backup on.
// The last steps tick themselves off: Immich tells when the phone logged in and sent photos.
function immichGuide(creds) {
  const info = state.immich || {};
  const dialog = $("device-dialog");
  clearInterval(guidePoll);
  const qr = el("div", "qr");
  qr.innerHTML = (creds && creds.app_qr_svg) || info.app_qr_svg || "";  // SVG made by the server
  const stores = el("div", "store-links");
  for (const [key, label] of [["ios", "App Store"], ["android", "Google Play"]]) {
    const link = el("a", "btn", label);
    link.href = (info.apps || {})[key] || "#";
    link.target = "_blank";
    link.rel = "noopener";
    stores.append(link);
  }
  const steps = el("ol", "steps guide-steps");
  const step = (text, ...extra) => {
    const li = el("li");
    li.append(el("div", "", text), ...extra);
    steps.append(li);
    return li;
  };
  step(t("immichGuide1"), qr, stores);
  step(t("immichGuide2"), copyField(t("immichServer"), (creds && creds.server) || info.server || ""));
  if (info.remote_url) {
    // Outside home too: the app switches by itself between the home address and this one.
    step(t("immichGuideRemote"), copyField(t("immichRemoteOutside"), info.remote_url));
  }
  const email = (creds && creds.email) || info.email || "";
  if (creds && creds.password) {
    step(t("immichGuide3"), copyField(t("immichEmail"), email), copyField(t("immichPassword"), creds.password));
  } else {
    const again = el("button", "btn", t("immichNewPassword"));
    again.onclick = async () => {
      if (!await ask(t("immichConfirmNewPassword"))) return;
      try { immichGuide(await post("api/immich/password", {})); } catch (err) { showAlert(err.message); }
    };
    step(t("immichGuide3Again"), copyField(t("immichEmail"), email), again);
  }
  const phoneStep = step(t("immichGuide4"));
  const status = el("p", "pair-status", t("immichWaitingPhone"));
  const done = el("button", "btn primary", t("done"));
  done.onclick = () => dialog.close();
  done.autofocus = true;
  const another = !(creds && creds.password) && !!(info.progress || {}).phone;
  dialog.replaceChildren(
    el("h2", "", t(another ? "immichGuideAnother" : "immichGuideTitle")),
    el("p", "card-sub wrap", t(creds && creds.password ? "immichPasswordOnce" : "immichGuideLead")),
    steps, status, done,
  );
  dialog.onclose = () => { clearInterval(guidePoll); render(); };
  if (!dialog.open) dialog.showModal();

  const tick = async () => {
    let now;
    try { now = await api("api/immich"); } catch { return; }
    state.immich = now;
    const p = now.progress || {};
    if (p.photos || p.videos) {
      status.textContent = t("immichSuccess", { photos: p.photos, videos: p.videos, folder: now.folder });
      status.classList.add("ok");
      phoneStep.classList.add("done");
      steps.querySelectorAll("li").forEach((li) => li.classList.add("done"));
      clearInterval(guidePoll);
    } else if (p.phone) {
      status.textContent = t("immichPhoneLinkedLong");
      steps.querySelectorAll("li:not(:last-child)").forEach((li) => li.classList.add("done"));
    } else {
      status.textContent = now.running === false ? t("immichNotRunning") : t("immichWaitingPhone");
    }
  };
  tick();
  guidePoll = setInterval(tick, 4000);
}

// Pair the mobile app: a one-time QR code (10 minutes). The key it is exchanged
// for goes straight to the phone and never appears here.
let pairTimer;

async function pairPhone() {
  const dialog = $("device-dialog");
  let pairing;
  try {
    pairing = await post("api/devices/pairing", {});
  } catch (err) {
    return showAlert(err.message);
  }
  clearInterval(pairTimer);
  const qr = el("div", "qr");
  qr.innerHTML = pairing.qr_svg;  // SVG made by the server from the code
  const status = el("p", "pair-status");
  const close = el("button", "btn", t("cancel"));
  close.onclick = () => dialog.close();
  const steps = el("ol", "steps");
  steps.append(el("li", "", t("pairStep1")), el("li", "", t("pairStep2")));
  dialog.replaceChildren(el("h2", "", t("pairTitle")), qr, steps, status, close);
  dialog.onclose = () => { clearInterval(pairTimer); render(); };
  if (!dialog.open) dialog.showModal();

  const tick = async () => {
    const left = pairing.expires - Math.floor(Date.now() / 1000);
    if (left <= 0) {
      clearInterval(pairTimer);
      qr.classList.add("expired");
      const again = el("button", "btn primary", t("newCode"));
      again.onclick = pairPhone;
      status.replaceChildren(el("span", "", t("pairExpired") + " "), again);
      return;
    }
    status.textContent = t("pairValid", { time: `${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}` });
    try {
      const { paired } = await api(`api/devices/paired?${qs({ since: pairing.started })}`);
      if (paired) {
        clearInterval(pairTimer);
        qr.classList.add("done");
        status.textContent = t("pairDone");
        close.textContent = t("done");
      }
    } catch { /* keep waiting */ }
  };
  tick();
  pairTimer = setInterval(tick, 2000);
}

// The code for app store reviewers: long-lived, for a separate upload-only user.
async function reviewCode() {
  const dialog = $("device-dialog");
  const close = el("button", "btn", t("cancel"));
  close.onclick = () => dialog.close();
  const create = el("button", "btn primary", t("reviewNew"));
  const stop = el("button", "btn", t("reviewStop"));
  const show = (review) => {
    const parts = [el("h2", "", t("reviewTitle"))];
    if (review.qr_svg) {
      const qr = el("div", "qr");
      qr.innerHTML = review.qr_svg;  // SVG made by the server from the code
      parts.push(qr);
    }
    parts.push(el("p", "card-sub wrap", t("reviewHow")));
    if (review.expires) {
      parts.push(el("p", "pair-status", t("reviewUntil", { date: new Date(review.expires * 1000).toLocaleDateString(LOCALE) })));
    }
    parts.push(create);
    if (review.expires) parts.push(stop);
    parts.push(close);
    dialog.replaceChildren(...parts);
  };
  create.onclick = async () => {
    try {
      show(await post("api/devices/review", {}));
    } catch (err) {
      showAlert(err.message);
    }
  };
  stop.onclick = async () => {
    if (!await ask(t("reviewStopConfirm"))) return;
    await api("api/devices/review", { method: "DELETE" });
    dialog.close();
  };
  dialog.onclose = () => render();
  try {
    show(await api("api/devices/review"));
  } catch (err) {
    return showAlert(err.message);
  }
  if (!dialog.open) dialog.showModal();
}

async function connectPhone() {
  const name = await askText(t("deviceNamePrompt"), "iPhone");
  if (!name) return;
  let info;
  try {
    info = await post("api/devices", { name });
  } catch (err) {
    return showAlert(err.message);
  }
  showConnect($("device-dialog"), copyField, info, name);
}

// A value to copy into a phone: shown in full, copied with one tap.
function copyField(label, value) {
  const wrap = el("div", "copy-field");
  const input = el("input");
  input.readOnly = true;
  input.value = value;
  input.onclick = () => input.select();
  const copy = el("button", "icon-btn");
  copy.title = t("copy");
  copy.append(iconEl("copy"));
  copy.onclick = async () => {
    input.select();
    try { await navigator.clipboard.writeText(value); copy.classList.add("done"); }
    catch { document.execCommand("copy"); }
  };
  wrap.append(input, copy);
  const box = el("label", "copy-label");
  box.append(el("span", "", label), wrap);
  return box;
}

// --- Share links: for someone without Home Assistant -----------------------------

// what: {kind: "album", album, title} | {kind: "folder", space, path, title} | {kind: "files", items, title}
function shareLink(what) {
  const dialog = $("collection-dialog");
  const days = el("select", "pick-field");
  for (const [value, label] of [[1, "linkDay"], [7, "linkWeek"], [30, "linkMonth"], [0, "linkNever"]]) days.append(new Option(t(label), value));
  days.value = "7";
  const withPassword = el("input");
  withPassword.type = "checkbox";
  const check = el("label", "check-row");
  check.append(withPassword, el("span", "", t("linkPassword")));
  const password = el("input");
  password.type = "text";
  password.placeholder = t("linkPasswordField");
  password.hidden = true;
  password.autocomplete = "off";
  withPassword.onchange = () => { password.hidden = !withPassword.checked; if (withPassword.checked) password.focus(); };
  const daysRow = el("label", "link-days");
  daysRow.append(el("span", "", t("linkLasts")), days);
  const ok = el("button", "btn primary", t("linkMake"));
  const cancel = el("button", "btn", t("cancel"));
  cancel.onclick = () => dialog.close();
  ok.onclick = async () => {
    if (withPassword.checked && !password.value.trim()) return password.focus();
    ok.disabled = true;
    try {
      const link = await api("api/links", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...what, days: Number(days.value), password: withPassword.checked ? password.value.trim() : "" }) });
      linkMade(link, withPassword.checked ? password.value.trim() : "");
    } catch (err) {
      ok.disabled = false;
      showAlert(err.message);
    }
  };
  const actions = el("div", "dialog-actions");
  actions.append(cancel, ok);
  dialog.replaceChildren(el("h2", "", t("linkTitle", { name: what.title || t("linkThese") })),
    el("p", "card-sub wrap", t("linkIntro")), daysRow, check, password, actions);
  dialog.showModal();
}

function linkMade(link, password) {
  const dialog = $("collection-dialog");
  const actions = el("div", "dialog-actions");
  const done = el("button", "btn", t("close"));
  done.onclick = () => dialog.close();
  if (navigator.share) {
    const send = el("button", "btn primary", t("linkSend"));
    send.onclick = () => navigator.share({ title: link.title || "NAS Assistant", url: link.url }).catch(() => {});
    actions.append(done, send);
  } else {
    actions.append(done);
  }
  const notes = [link.expires ? t("linkUntil", { date: dayFmt.format(new Date(link.expires * 1000)) }) : t("linkForever")];
  if (password) notes.push(t("linkWithPassword", { password }));
  dialog.replaceChildren(el("h2", "", t("linkReady")), copyField(t("linkAddress"), link.url),
    el("p", "card-sub wrap", notes.join(" ")),
    link.outside ? document.createDocumentFragment() : el("p", "notice", t("linkHomeOnly")), actions);
}

// Tailscale, recommended, never required: a private road from the family's devices to home.
function tailscaleCard() {
  const slot = el("div");
  api("api/tailscale").then((ts) => {
    if (ts.on && !ts.error) return;  // all set: it shows on the Computer page
    if (!ts.installed && !ts.installing && ts.dismissed) return;
    const node = card("tailscale-card", "lock", APP_COLORS.computer, t("tsTitle"), t(ts.installed ? "tsSignInSub" : "tsSub"));
    const body = el("div", "card-body");
    const actions = el("div", "part-actions");
    if (ts.error) body.append(el("p", "notice", tError(ts.error)));
    if (ts.installing) {
      body.append(el("p", "card-sub wrap", t("tsInstalling")));
      setTimeout(() => { if (state.view === "home") render(); }, 5000);
    } else if (!ts.installed) {
      body.append(el("p", "card-sub wrap", t("tsWhy")));
      const how = el("button", "btn primary", t("tsHow"));
      how.onclick = () => tailscaleSteps(ts);
      const later = el("button", "btn", t("tsLater"));
      later.onclick = async () => { await post("api/tailscale/dismiss", {}); slot.remove(); };
      actions.append(how, later);
    } else {
      body.append(el("p", "card-sub wrap", t("tsSignIn")));
      const open = el("a", "btn primary", t("tsOpen"));
      open.href = ts.panel;
      open.target = "_top";  // Home Assistant's own page for the add-on, where the sign-in is
      const steps = el("button", "btn", t("tsHow"));
      steps.onclick = () => tailscaleSteps(ts);
      actions.append(open, steps);
    }
    if (actions.children.length) body.append(actions);
    node.append(body);
    slot.replaceWith(node);
  }).catch(() => slot.remove());
  return slot;
}

function tailscaleSteps(ts) {
  const dialog = $("collection-dialog");
  const list = el("ol", "ts-steps");
  for (const key of ["tsStep1", "tsStep2", "tsStep3", "tsStep4"]) list.append(el("li", "", t(key)));
  const actions = el("div", "dialog-actions");
  const close = el("button", "btn", t("close"));
  close.onclick = () => dialog.close();
  actions.append(close);
  if (!ts.installed) {
    const go2 = el("button", "btn primary", t("tsInstall"));
    go2.onclick = async () => {
      go2.disabled = true;
      try { await post("api/tailscale/install", {}); dialog.close(); render(); }
      catch (err) { go2.disabled = false; showAlert(tError(err.message)); }
    };
    actions.append(go2);
  }
  dialog.replaceChildren(el("h2", "", t("tsTitle")), el("p", "card-sub wrap", t("tsWhy")), list,
    el("p", "card-sub wrap", t("tsNote")), actions);
  dialog.showModal();
}

const shortDay = new Intl.DateTimeFormat(LOCALE, { day: "numeric", month: "short" });

function linksCard(info) {
  const alive = info.links.filter((l) => l.alive);
  const node = card("links-card", "link", APP_COLORS.links, t("linksTitle"), t("linkCount", { n: alive.length }));
  const body = el("div", "card-body");
  const list = el("div", "device-list");
  body.append(list);
  for (const link of alive.slice(0, 8)) {
    const row = el("div", "device-row");
    const text = el("div", "home-text");
    const facts = [link.expires ? t("linkTill", { date: shortDay.format(new Date(link.expires * 1000)) }) : t("linkNoEnd"),
      t("linkViews", { n: link.views })];
    text.append(el("div", "home-name", link.title || t("linkThese")), el("div", "card-sub", facts.join(" · ")));
    const copy = el("button", "icon-btn");
    copy.title = t("copy");
    copy.append(iconEl("copy"));
    copy.onclick = async () => {
      try { await navigator.clipboard.writeText(link.url); snack(t("linkCopied")); } catch { await askText(t("linkAddress"), link.url); }
    };
    const stop = el("button", "icon-btn danger-icon");
    stop.title = t("linkStop");
    stop.append(iconEl("close"));
    stop.onclick = async () => {
      if (!await ask(t("linkStopConfirm", { name: link.title || t("linkThese") }))) return;
      await api(`api/links?${qs({ token: link.token })}`, { method: "DELETE" });
      render();
    };
    row.append(iconEl(link.password ? "lock" : "link"), text, copy, stop);  // a padlock: it asks for a password
    list.append(row);
  }
  node.append(body);
  return node;
}

// --- Computers: the network drive at home, WebDAV from outside ------------------

async function renderComputer(fresh) {
  setHeader(t("computerTitle"), t("computerSub"));
  const seq = renderSeq;
  let info;
  try {
    info = await api("api/computer");
  } catch (err) {
    return stale(seq) || showEmpty(t("homeLoadError"), err.message);
  }
  if (stale(seq)) return;
  $("disks").replaceChildren(computerCard(info, fresh));
}

async function computerPassword() {
  const made = await api("api/computer/password", { method: "POST" });
  renderSeq++;
  renderComputer(made);
}

function computerSteps(title, lines, address) {
  const part = el("div", "computer-way");
  part.append(el("h3", "", title));
  const steps = el("ol", "steps");
  for (const line of lines) steps.append(el("li", "", line));
  part.append(steps);
  if (address) part.append(copyField(t("computerAddress"), address));
  return part;
}

function computerCard(info, fresh) {
  const node = card("computer-card", "computer", APP_COLORS.computer, t("computerTitle"),
    info.on ? t("computerOnSub", { login: info.login }) : t("computerOffSub"));
  const body = el("div", "card-body");
  if (info.blocked) body.append(el("p", "notice", t("computerBlocked")));
  if (!info.on) {
    body.append(el("p", "", t("computerIntro", { family: info.family })));
    const on = el("button", "btn primary", t("computerTurnOn"));
    on.onclick = () => computerPassword().catch((err) => showAlert(tError(err.message)));
    body.append(on);
    node.append(body);
    return node;
  }
  body.append(copyField(t("computerLogin"), info.login));
  if (fresh && fresh.password) {
    body.append(copyField(t("computerPassword"), fresh.password), el("p", "computer-once", t("computerPasswordOnce")));
  }
  const again = el("button", "btn", t("computerNewPassword"));
  again.onclick = async () => {
    if (!await ask(t("computerNewPasswordConfirm"))) return;
    computerPassword().catch((err) => showAlert(tError(err.message)));
  };
  body.append(again);
  const folders = t("computerFolders", { share: info.share, family: info.family });
  body.append(computerSteps(t("computerHome"), [t("computerHome1", { name: info.name }), t("computerHome2"), folders],
    info.smb));
  if (info.tailscale) {
    // Tailscale on: the same network drive from anywhere, full speed, no size limit.
    body.append(computerSteps(t("computerTailscale"), [t("computerTailscale1"), t("computerHome2"), folders], info.tailscale));
  }
  if (info.webdav) {
    body.append(computerSteps(t("computerAway"), [t("computerAway1"), t("computerAway2"), folders], info.webdav));
    body.append(el("p", "card-sub computer-note", t("computerAwayBig")));
  } else {
    body.append(computerSteps(t("computerAway"), [t("computerAwayNone")]));
  }
  body.append(computerSteps(t("computerWindows"), [t("computerWindows1")], info.windows));
  body.append(computerSteps(t("computerIphone"), [t("computerIphone1")], info.smb));
  const off = el("button", "btn link subtle", t("computerTurnOff"));
  off.onclick = async () => {
    if (!await ask(t("computerTurnOffConfirm"))) return;
    try { await api("api/computer", { method: "DELETE" }); renderSeq++; renderComputer(); }
    catch (err) { showAlert(tError(err.message)); }
  };
  body.append(off);
  node.append(body);
  return node;
}

function showConnect(dialog, field, info, name) {
  const url = `${info.public_url || info.lan_url}/api/device/upload`;
  const steps = el("ol", "steps");
  for (const key of ["step1", "step2", "step3", "step4", "step5"]) steps.append(el("li", "", t(key)));
  const done = el("button", "btn primary", t("done"));
  done.onclick = () => { dialog.close(); render(); };
  dialog.replaceChildren(
    el("h2", "", t("connectTitle", { name })),
    el("p", "card-sub wrap", t("keyOnce")),
    field(t("fieldUrl"), url),
    field(t("fieldHeader"), `Bearer ${info.key}`),
    steps,
    el("p", "card-sub wrap", info.public_url ? t("homeUrlTip", { url: `${info.lan_url}/api/device/upload` }) : t("noPublicUrl")),
    done,
  );
  dialog.showModal();
}

// The user's Home Assistant picture, or their initial when they have none.
function avatarEl(className, name) {
  const node = el("div", className, (name || "?").charAt(0).toUpperCase());
  const img = new Image();
  img.alt = "";
  img.onload = () => node.replaceChildren(img);
  img.src = "api/avatar";
  return node;
}

const timeOnly = new Intl.DateTimeFormat(LOCALE, { hour: "2-digit", minute: "2-digit" });

function when(seconds) {
  const date = new Date(seconds * 1000);
  const days = Math.round((new Date(date).setHours(0, 0, 0, 0) - new Date().setHours(0, 0, 0, 0)) / 86400000);
  const day = days === 0 ? t("today") : days === -1 ? t("yesterday") : days === 1 ? t("tomorrow") : shortFmt.format(date);
  return t("dayAtTime", { day, time: timeOnly.format(date) });
}

let backupPoll;

function backupCard(info) {
  const admin = state.user && state.user.is_admin;
  const ready = info.state === "mounted";
  let subtitle;
  if (!ready) subtitle = t(info.state === "none" ? "backupLocked" : info.state === "same" ? "backupSame" : "backupMissing");
  else if (info.running) subtitle = t("backupRunning", { n: info.percent });
  else if (info.last && !info.last.ok) subtitle = t("backupFailed");
  else subtitle = info.last_ok ? t("backupLast", { when: when(info.last_ok) }) : t("backupNever");
  const node = card("backup-card" + (ready ? "" : " locked"), ready ? "backup" : "lock",
    ready ? APP_COLORS.backup : APP_COLORS.trash, t("backup"), subtitle);
  const body = el("div", "card-body");

  if (!ready) {
    body.append(el("p", "", t(info.state === "none" ? "backupHow" : "backupFix")));
    if (admin) {
      // The Disks page lists every disk NAS Assistant sees, a new one first, with "Use for backups":
      // no trip to the add-on's configuration.
      const choose = el("button", "btn primary", t("backupChoose"));
      choose.onclick = () => go("personal", "disks");
      body.append(choose);
    } else {
      body.append(el("p", "card-sub", t("askAdmin")));
    }
    node.append(body);
    return node;
  }

  if (info.running) {
    const bar = el("div", "bar");
    const fill = el("div", "bar-fill");
    fill.style.width = `${info.percent}%`;
    bar.append(fill);
    body.append(bar);
  }
  const facts = el("ul", "facts");
  facts.append(
    el("li", "", t("backupNext", { when: when(info.next) })),
    el("li", "", t("backupDisk", { free: formatSize(info.usage.free), total: formatSize(info.usage.total) })),
    el("li", "", t("backupKeep", { n: info.keep_days })),
  );
  body.append(facts);
  // The check after each backup: some files read back and compared with the originals.
  const v = info.verified;
  if (v && v.files && v.ok) {
    const line = el("div", "backup-verified");
    line.append(iconEl("check"), el("span", "", t("backupVerified", { when: when(v.at), n: v.files })));
    body.append(line);
  } else if (v && v.bad && v.bad.length) {
    body.append(el("p", "notice", t("backupVerifyBad", { n: v.bad.length, total: v.files })));
  }
  if (info.last && !info.last.ok && info.last.message) body.append(el("p", "notice", info.last.message));
  if (info.same_disk) body.append(el("p", "notice", t("backupSameDisk")));
  if (admin) {
    const now = el("button", "btn primary", t(info.running ? "backupRunningShort" : "backupNow"));
    now.disabled = info.running;
    now.onclick = async () => {
      now.disabled = true;
      try { await post("api/backup/run", {}); } catch (err) { showAlert(err.message); }
      setTimeout(refreshBackup, 800);
    };
    body.append(now);
    if (info.last_ok && !info.running) {
      const check = el("button", "btn link subtle", t("backupVerifyNow"));
      check.onclick = async () => {
        check.disabled = true;
        check.textContent = t("backupVerifying");
        try { await post("api/backup/verify", {}); } catch (err) { showAlert(err.message); }
        refreshBackup();
      };
      body.append(check);
    }
  }
  node.append(body);
  clearTimeout(backupPoll);
  if (info.running) backupPoll = setTimeout(refreshBackup, 3000);
  return node;
}

async function refreshBackup() {
  if (state.view !== "home") return;
  try {
    const info = await api("api/backup");
    const old = document.querySelector(".backup-card");
    if (old && state.view === "home") old.replaceWith(backupCard(info));
  } catch { /* try again on the next visit */ }
}

function card(className, iconName, color, title, subtitle, open) {
  const node = el("section", `card ${className}`);
  const head = el("header", "card-head");
  const appIcon = el("div", "app-icon");
  appIcon.style.background = color;
  appIcon.append(iconEl(iconName));
  const titles = el("div", "card-titles");
  titles.append(el("h2", "", title), el("div", "card-sub", subtitle));
  head.append(appIcon, titles);
  if (open) {
    head.classList.add("link");
    head.onclick = open;
  }
  node.append(head);
  return node;
}

function profileCard(usage) {
  const node = el("section", "card profile");
  const name = (state.user && state.user.display_name) || "";
  const cloud = el("div", "cloud");
  cloud.append(avatarEl("big-avatar", name));
  const info = el("div", "profile-info");
  info.append(el("h1", "", name), el("div", "profile-plan", "NAS Assistant"));
  if (usage) {
    const bar = el("div", "bar");
    const fill = el("div", "bar-fill");
    fill.style.width = `${fullness(usage) * 100}%`;
    bar.append(fill);
    info.append(bar, el("div", "card-sub", t("diskFree", { free: formatSize(usage.free), total: formatSize(usage.total) })));
  }
  node.append(cloud, info);
  if (usage) node.append(diskRing(usage));
  return node;
}

// How full the disk is, from 0 to 1, as df counts it (the blocks kept for the system are not space you can fill).
function fullness(usage) {
  const room = usage.used + usage.free;
  return room > 0 ? Math.min(1, Math.max(0, usage.used / room)) : 0;
}

// How full the disk is, as a ring like the battery widget of an iPhone (shown on phones, next to the name).
function diskRing(usage) {
  const used = fullness(usage);
  const ring = el("div", "disk-ring" + (used >= 0.95 ? " full" : used >= 0.85 ? " warn" : ""));
  const around = 2 * Math.PI * 19;
  const arc = Math.max(used, 0.015) * around;  // a dot even on an empty disk
  ring.innerHTML = `<svg viewBox="0 0 44 44" aria-hidden="true"><circle class="track" cx="22" cy="22" r="19"/>`
    + `<circle class="arc" cx="22" cy="22" r="19" stroke-dasharray="${arc.toFixed(1)} ${around.toFixed(1)}" transform="rotate(-90 22 22)"/></svg>`
    + icon("disk");
  ring.setAttribute("role", "img");
  ring.title = t("diskFree", { free: formatSize(usage.free), total: formatSize(usage.total) });
  ring.setAttribute("aria-label", ring.title);
  return ring;
}

// Open a photo or video in the gallery viewer, or any other file in a new tab.
function openFrom(space, entry) {
  if (entry.is_dir) {
    return go(space, "files", entry.path);
  }
  if (kindOf(entry.name)) {
    state.openPath = entry.path;
    return go(space, "photos");
  }
  const tab = window.open("", "_blank");
  fastUrl(entry.path, true, space).then((url) => { tab.location = url; }, () => tab.close());
}

function photosCard(photos) {
  const subtitle = [t("library"), t("photoCount", { n: photos.images }),
    photos.videos ? t("videoCount", { n: photos.videos }) : ""].filter(Boolean).join(" · ");
  const node = card("photos-card", "photos", APP_COLORS.photos, t("photos"), subtitle, () => go("personal", "photos"));
  if (!photos.recent.length) {
    node.append(el("p", "card-empty", t("noPhotosText")));
    return node;
  }
  const grid = el("div", "mosaic");
  for (const item of photos.recent) {
    const cell = el("button", "mosaic-cell");
    const img = el("img");
    img.loading = "lazy";
    img.alt = item.name;
    fadeIn(img);
    img.src = thumbUrl(item.path, item.v, "s", "personal");
    cell.append(img);
    if (item.kind === "video") {
      const badge = el("span", "badge");
      badge.append(iconEl("play"));
      cell.append(badge);
    }
    cell.onclick = () => openFrom("personal", item);
    grid.append(cell);
  }
  node.append(grid);
  return node;
}

const typeLabel = (entry) => {
  if (entry.is_dir) return t("folder");
  const dot = entry.name.lastIndexOf(".");
  return dot > 0 ? entry.name.slice(dot + 1).toUpperCase() : t(`kind_${entry.kind || "other"}`);
};

function itemRow(space, entry, detail) {
  const row = el("button", "home-row");
  const thumb = el("div", "home-thumb");
  if (!entry.is_dir && kindOf(entry.name)) {
    const img = el("img");
    img.loading = "lazy";
    img.src = thumbUrl(entry.path, entry.v, "s", space);
    img.onerror = () => thumb.replaceChildren(iconEl(KIND_ICONS[entry.kind] || "file"));
    thumb.append(img);
  } else {
    thumb.append(iconEl(entry.is_dir ? "folder" : KIND_ICONS[entry.kind] || "file"));
  }
  const text = el("div", "home-text");
  text.append(el("div", "home-name", entry.name), el("div", "card-sub", detail || typeLabel(entry)));
  row.append(thumb, text);
  row.onclick = () => openFrom(space, entry);
  return row;
}

function listCard(className, iconName, color, title, subtitle, open, space, entries, detail) {
  const node = card(className, iconName, color, title, subtitle, open);
  if (!entries.length) {
    node.append(el("p", "card-empty", t("nothingYet")));
    return node;
  }
  const list = el("div", "home-list");
  for (const entry of entries) list.append(itemRow(space, entry, detail && detail(entry)));
  node.append(list);
  return node;
}

function filesCard(recent) {
  return listCard("files-card", "folder", APP_COLORS.files, t("files"), t("recent"),
    () => go("personal", "files"), "personal", recent);
}

function familyCard(recent) {
  return listCard("family-card", "family", APP_COLORS.family, t("family"), t("recentShared"),
    () => go("family", "photos"), "family", recent,
    (e) => `${shortFmt.format(e.modified * 1000)} · ${typeLabel(e)}`);
}

function favoritesCard(favs) {
  return listCard("fav-card", "heartFill", APP_COLORS.favorite, t("kind_favorite"), t("mySpace"),
    () => go("personal", "files", "", "favorite"), "personal", favs);
}

function trashCard(count) {
  const node = card("trash-card", "trash", APP_COLORS.trash, t("recentlyDeleted"),
    count ? t("itemCount", { n: count }) : t("trashEmptyTitle"), () => go("personal", "trash"));
  return node;
}

// --- Collections: albums and dossiers --------------------------------------------

async function renderCollections() {
  setHeader(t("collections"), t("collectionsSub"));
  const seq = renderSeq;
  let list;
  try {
    ({ collections: list } = await api("api/collections"));
  } catch (err) {
    return stale(seq) || showEmpty(t("collectionsLoadError"), err.message);
  }
  if (stale(seq)) return;
  const page = $("collections");
  const bar = el("div", "collection-bar");
  for (const kind of ["album", "dossier"]) {
    const b = el("button", "btn" + (kind === "album" ? " primary" : ""));
    b.append(iconEl(kind), el("span", "", t(kind === "album" ? "newAlbum" : "newDossier")));
    b.onclick = () => newCollection(kind);
    bar.append(b);
  }
  page.append(bar);
  if (!list.length) {
    page.append(el("p", "notice hint", t("collectionsHow")));
    return;
  }
  const grid = el("div", "collection-grid");
  for (const col of list) grid.append(collectionCard(col));
  page.append(grid);
}

function collectionCard(col) {
  const node = el("button", "collection-card");
  const cover = el("div", "collection-cover" + (col.covers.length ? "" : " empty"));
  if (col.covers.length) {
    for (const c of col.covers.slice(0, col.covers.length >= 4 ? 4 : 1)) {
      const img = el("img");
      img.loading = "lazy";
      fadeIn(img);
      img.src = thumbUrl(c.path, c.v, "s", c.space);
      cover.append(img);
    }
    cover.classList.toggle("quad", col.covers.length >= 4);
  } else {
    cover.append(iconEl(col.kind));
  }
  const meta = [t("itemCount", { n: col.count }), col.shared ? t("sharedBadge") : ""].filter(Boolean).join(" · ");
  node.append(cover, el("div", "collection-name", col.name), el("div", "card-sub", meta));
  node.onclick = () => openCollection(col.id);
  return node;
}

function openCollection(id) {
  state.collection = id;
  go("personal", "collection");
}

async function renderCollection() {
  const seq = renderSeq;
  let col;
  try {
    col = await api(`api/collections/items?${qs({ id: state.collection })}`);
  } catch (err) {
    return stale(seq) || showEmpty(t("collectionsLoadError"), err.message);
  }
  if (stale(seq)) return;
  setHeader(col.name, [t(col.kind === "album" ? "albumKind" : "dossierKind"), t("itemCount", { n: col.items.length }),
    col.shared ? t("sharedBadge") : ""].filter(Boolean).join(" · "));
  const crumbs = $("crumbs");
  const back = el("a", "", t("collections"));
  back.onclick = () => go("personal", "collections");
  const rename = el("a", "", t("rename"));
  rename.onclick = async () => {
    const name = await askText(t("collectionName"), col.name);
    if (!name || name === col.name) return;
    try { await post("api/collections/rename", { id: col.id, name }); } catch (err) { showAlert(err.message); }
    render();
  };
  const share = el("a", "", t("linkShort"));
  share.onclick = () => shareLink({ kind: "album", album: col.id, title: col.name });
  crumbs.append(back, iconEl("right"), el("a", "", col.name), el("span", "crumb-gap"), share, rename);
  if (col.mine || (state.user && state.user.is_admin)) {
    const del = el("a", "danger-link", t("deleteCollection"));
    del.onclick = async () => {
      if (!await ask(t("confirmDeleteCollection", { name: col.name }))) return;
      await api(`api/collections?${qs({ id: col.id })}`, { method: "DELETE" });
      go("personal", "collections");
    };
    crumbs.append(del);
  }
  crumbs.querySelectorAll("i").forEach((i) => { i.style.width = i.style.height = "14px"; });
  col.items = sortEntries(col.items);
  state.items = col.items.filter((i) => kindOf(i.name))
    .map((i) => ({ ...i, taken: i.created || i.modified }));
  $("tv-btn").hidden = !state.items.length;
  if (!col.items.length) return showEmpty(t("collectionEmptyTitle"), t(col.kind === "album" ? "albumEmptyText" : "dossierEmptyText"));
  if (col.kind === "album") {
    const tiles = el("div", "tiles");
    col.items.forEach((item) => {
      const index = state.items.findIndex((i) => i.space === item.space && i.path === item.path);
      if (index >= 0) tiles.append(tile(state.items[index], index));
    });
    const others = col.items.filter((i) => !kindOf(i.name));
    $("gallery").append(tiles);
    if (others.length) {
      $("files").className = "file-list layout-list";
      for (const entry of others) $("files").append(fileRow(entry));
    }
  } else {
    $("files").className = `file-list layout-${state.layout}`;
    for (const entry of col.items) $("files").append(fileRow(entry));
  }
}

async function removeFromCollection(entry) {
  await api(`api/collections/items?${qs({ id: state.collection, space: entry.space, path: entry.path })}`,
    { method: "DELETE" });
}

// New collection: a name, and whether the whole family sees it.
function collectionForm(kind, onDone) {
  const dialog = $("collection-dialog");
  const name = el("input");
  name.placeholder = t("collectionName");
  const shared = el("input");
  shared.type = "checkbox";
  const label = el("label", "check-row");
  label.append(shared, el("span", "", t("shareWithFamily")));
  const ok = el("button", "btn primary", t("create"));
  const cancel = el("button", "btn", t("cancel"));
  cancel.onclick = () => dialog.close();
  ok.onclick = async () => {
    if (!name.value.trim()) return name.focus();
    try {
      const { id } = await post("api/collections", { name: name.value, kind, shared: shared.checked ? "1" : "0" });
      dialog.close();
      onDone(id, name.value.trim());
    } catch (err) {
      showAlert(err.message);
    }
  };
  const actions = el("div", "dialog-actions");
  actions.append(cancel, ok);
  dialog.replaceChildren(el("h2", "", t(kind === "album" ? "newAlbum" : "newDossier")), name, label,
    el("p", "card-sub wrap", t("shareHint")), actions);
  dialog.showModal();
  name.focus();
}

function newCollection(kind) {
  collectionForm(kind, (id) => openCollection(id));
}

// "Add to collection…": pick one, or make a new one on the spot.
function addToCollection(entry) {
  const space = entry.space || state.space;
  const newOne = { label: t("newCollection"), kind: kindOf(entry.name) ? "album" : "dossier" };
  return chooseCollection(space, t("addToCollectionTitle", { name: entry.name }), [newOne], async (id, name) => {
    await post("api/collections/items", { id, space, path: entry.path });
    $("collection-dialog").close();
    snack(t("addedToCollection", { name }));
  });
}

async function chooseCollection(space, title, newOnes, onPick) {
  let list;
  try {
    ({ collections: list } = await api("api/collections"));
  } catch (err) {
    return showAlert(err.message);
  }
  // Private files can't go into a shared collection.
  const fits = list.filter((c) => space === "family" || !c.shared);
  const dialog = $("collection-dialog");
  const picks = el("div", "pick-list");
  const add = async (id, name) => {
    try {
      await onPick(id, name);
    } catch (err) {
      showAlert(err.message);
    }
  };
  if (!fits.length) picks.append(el("p", "muted", t("noCollections")));
  for (const col of fits) {
    const b = el("button", "pick");
    b.append(iconEl(col.kind), el("span", "", col.name), el("span", "card-sub", col.shared ? t("sharedBadge") : ""));
    b.onclick = () => add(col.id, col.name);
    picks.append(b);
  }
  const cancel = el("button", "btn", t("cancel"));
  cancel.onclick = () => dialog.close();
  const actions = el("div", "dialog-actions");
  for (const { label, kind } of newOnes) {
    const create = el("button", "btn", label);
    create.onclick = () => collectionForm(kind, add);
    actions.append(create);
  }
  actions.append(cancel);
  dialog.replaceChildren(el("h2", "", title), picks, actions);
  dialog.showModal();
}

function collectionsCard(list) {
  const node = card("collections-card", "album", APP_COLORS.collections, t("collections"),
    list.length ? t("collectionCount", { n: list.length }) : t("collectionsSub"), () => go("personal", "collections"));
  const grid = el("div", "collection-grid mini");
  for (const col of list.slice(0, 4)) grid.append(collectionCard(col));
  if (!list.length) node.append(el("p", "card-empty", t("collectionsHow")));
  else node.append(grid);
  return node;
}

// --- Disks (administrators) -----------------------------------------------------

const ROLE_LABELS = { nas: "roleNas", backup: "roleBackup", storage: "roleStorage", system: "roleSystem", free: "roleFree",
  move: "roleMove" };
const MOVING = ["waiting", "copying", "final", "switching", "switched"];

let disksPoll;

async function renderDisks() {
  setHeader(t("disksTitle"), t("disksSub"));
  const seq = renderSeq;
  let info, moving;
  try {
    [info, moving] = await Promise.all([api("api/disks/overview"), api("api/disks/move").catch(() => ({ phase: null }))]);
  } catch (err) {
    return stale(seq) || showEmpty(t("disksLoadError"), err.message);
  }
  if (stale(seq)) return;
  const page = $("disks");
  info.moving = MOVING.includes(moving.phase) || !!moving.erase;
  if (moving.phase) page.append(moveCard(moving, info, seq));
  const taken = (role) => info.disks.some((d) => d.partitions.some((p) => p.role === role));
  // No backup disk and nothing to choose yet: say what to do, and show the disk as soon as it is plugged in.
  const choosable = (i) => i.disks.reduce((n, d) => n + d.partitions.filter((p) => p.id && (!p.role || p.role === "free")
    && !p.service && !p.same_disk_as_nas).length, 0);
  clearTimeout(disksPoll);
  if (!taken("backup") && !choosable(info) && !moving.phase) {
    page.append(el("p", "notice", t("plugBackupDisk")));
    const look = async () => {
      if (state.view !== "disks" || stale(seq)) return;
      try {
        if (choosable(await api("api/disks/overview"))) return render();
      } catch { /* try again */ }
      disksPoll = setTimeout(look, 5000);
    };
    disksPoll = setTimeout(look, 5000);
  }
  const nasPart = info.disks.flatMap((d) => d.partitions).find((p) => p.role === "nas");
  info.nasUsed = nasPart && nasPart.usage ? nasPart.usage.used : 0;
  for (const disk of info.disks) page.append(diskCard(disk, info, { backup: taken("backup"), storage: taken("storage") }));
  for (const disk of info.away || []) page.append(awayCard(disk));
  const checkNow = el("button", "btn link subtle", t("healthCheckNow"));
  checkNow.onclick = async () => {
    checkNow.disabled = true;
    checkNow.textContent = t("healthChecking");
    try { await api("api/disks/health", { method: "POST" }); } catch (err) { showAlert(err.message); }
    render();
  };
  page.append(checkNow);
  // Unreadable health with protection mode on: the add-on only has the partitions.
  if (info.disks.some((d) => d.health && d.health.state === "unknown")) {
    const allow = el("button", "btn", t("healthAllow"));
    allow.onclick = () => diskAction(t("healthAllowConfirm"), () => post("api/disks/health/allow", {}));
    page.append(el("p", "card-sub", t("healthAllowText")), allow);
  }
  page.append(el("p", "notice hint", t("diskNotListed")));
  const [tvCard, phones] = await Promise.all([dlnaCard(), alertsCard()]);
  if (stale(seq)) return;
  if (phones) page.append(phones);
  if (tvCard) page.append(tvCard);
}

// Alerts on the phones: a disk that may be failing, a backup that didn't work reach the phones
// with the Home Assistant app, even with NAS Assistant closed. Every phone, unless switched off here.
async function alertsCard() {
  let phones;
  try { ({ phones } = await api("api/alerts/phones")); } catch { return null; }
  const node = el("section", "card disk-card-big alerts-card");
  const head = el("header", "card-head");
  const appIcon = el("div", "app-icon");
  appIcon.style.background = APP_COLORS.trash;
  appIcon.append(iconEl("bell"));
  const titles = el("div", "card-titles");
  titles.append(el("h2", "", t("alertsTitle")), el("div", "card-sub", t("alertsSub")));
  head.append(appIcon, titles);
  const body = el("div", "card-body");
  if (!phones.length) body.append(el("p", "card-sub", t("alertsNoPhones")));
  for (const phone of phones) {
    const row = el("div", "phone-alert");
    const name = el("label", "phone-alert-name");
    const box = el("input");
    box.type = "checkbox";
    box.checked = phone.on;
    box.onchange = async () => {
      box.disabled = true;
      try { await post("api/alerts/phones", { id: phone.id, on: box.checked ? "1" : "0" }); }
      catch (err) { box.checked = !box.checked; showAlert(err.message); }
      box.disabled = false;
    };
    name.append(box, iconEl("phone"), el("span", "", phone.name));
    const test = el("button", "btn link subtle", t("alertsTest"));
    test.onclick = async () => {
      test.disabled = true;
      try { await post("api/alerts/test", { id: phone.id }); test.textContent = t("alertsTestSent"); }
      catch (err) { showAlert(err.message); }
      test.disabled = false;
    };
    row.append(name, test);
    body.append(row);
  }
  node.append(head, body);
  return node;
}

// TVs of the house: the DLNA media server, Family only, on or off.
async function dlnaCard() {
  let info;
  try { info = await api("api/dlna"); } catch { return null; }
  const node = el("section", "card disk-card-big");
  const head = el("header", "card-head");
  const appIcon = el("div", "app-icon");
  appIcon.style.background = APP_COLORS.family || APP_COLORS.files;
  appIcon.append(iconEl("tv"));
  const titles = el("div", "card-titles");
  titles.append(el("h2", "", t("dlnaTitle")),
    el("div", "card-sub", t(!info.enabled ? "dlnaOff" : info.running ? "dlnaOn" : "dlnaStarting", { name: info.name })));
  head.append(appIcon, titles);
  const body = el("div", "card-body");
  body.append(el("p", "card-sub", t("dlnaText")));
  const actions = el("div", "part-actions");
  const toggle = el("button", info.enabled ? "btn" : "btn primary", t(info.enabled ? "dlnaTurnOff" : "dlnaTurnOn"));
  toggle.onclick = () => diskAction(t(info.enabled ? "dlnaConfirmOff" : "dlnaConfirmOn"),
    () => post("api/dlna", { on: info.enabled ? "0" : "1" }));
  actions.append(toggle);
  body.append(actions);
  node.append(head, body);
  return node;
}

// Disk health (SMART): a word, the temperature and the hours on; what is wrong, when something is.
function healthLine(h) {
  const line = el("div", "health");
  if (!h) {
    line.append(el("span", "health-dot"), el("span", "", t("healthPending")));
    return line;
  }
  line.classList.add(`health-${h.state}`);
  const facts = [t(`health_${h.state}`)];
  if (h.temperature) facts.push(`${h.temperature} °C`);
  if (h.hours) facts.push(t("healthHours", { n: h.hours.toLocaleString(LOCALE) }));
  if (h.worn) facts.push(t("healthWorn", { n: h.worn }));
  const why = (h.reasons || []).filter((r) => r !== "unreadable").map((r) => t(`healthWhy_${r}`));
  line.append(el("span", "health-dot"), el("span", "", [...facts, ...why].join(" · ")));
  return line;
}

// A disk that had a role and is unplugged: it stays listed, and comes back by itself.
function awayCard(disk) {
  const node = el("section", "card disk-card-big away");
  const head = el("header", "card-head");
  const appIcon = el("div", "app-icon");
  appIcon.style.background = APP_COLORS.trash;
  appIcon.append(iconEl("disk"));
  const titles = el("div", "card-titles");
  titles.append(el("h2", "", disk.name), el("div", "card-sub", t("notConnected")));
  head.append(appIcon, titles);
  const body = el("div", "card-body");
  const row = el("div", "part");
  const top = el("div", "part-top");
  top.append(el("span", `role role-${disk.role}`, t(ROLE_LABELS[disk.role])));
  row.append(top, el("div", "card-sub", t("awayText")));
  body.append(row);
  node.append(head, body);
  return node;
}

const setRole = (id, role) => post("api/disks/role", { id, role });

function diskCard(disk, info, taken) {
  const node = el("section", "card disk-card-big" + (disk.system ? " system" : ""));
  const head = el("header", "card-head");
  const appIcon = el("div", "app-icon");
  appIcon.style.background = disk.system ? APP_COLORS.trash : APP_COLORS.files;
  appIcon.append(iconEl("disk"));
  const titles = el("div", "card-titles");
  titles.append(el("h2", "", disk.model),
    el("div", "card-sub", [formatSize(disk.size), disk.transport, disk.path].filter(Boolean).join(" · ")));
  head.append(appIcon, titles);
  // A USB 2 link works, just slower: say so gently, once.
  if (disk.usb_speed && disk.usb_speed <= 480) titles.append(el("div", "card-sub", t("slowUsb")));
  titles.append(healthLine(disk.health));
  // Eject sits next to the disk's name, so it is clear which disk gets unplugged.
  const used = disk.partitions.find((p) => ["nas", "backup", "storage"].includes(p.role) && p.state === "mounted");
  if (used) {
    const eject = el("button", "btn eject-btn");
    eject.append(iconEl("eject"), el("span", "", t("eject")));
    eject.onclick = () => ejectDisk(disk, used.role);
    head.append(eject);
  }
  node.append(head);

  const body = el("div", "card-body");
  for (const part of disk.partitions) {
    const row = el("div", "part");
    const top = el("div", "part-top");
    top.append(el("span", `role role-${part.role}`, t(ROLE_LABELS[part.role])),
      el("span", "part-name", [part.label || part.path.split("/").pop(),
        FS_NAMES[part.fstype] || part.fstype || t("fsUnknown"), formatSize(part.size)].join(" · ")));
    row.append(top);
    if (part.usage) {
      const bar = el("div", "bar");
      const fill = el("div", "bar-fill");
      fill.style.width = `${(part.usage.used / part.usage.total) * 100}%`;
      bar.append(fill);
      row.append(bar, el("div", "card-sub", t("diskFree", { free: formatSize(part.usage.free), total: formatSize(part.usage.total) })));
      if (part.files != null) row.append(el("div", "card-sub", t("nasFiles", { n: part.files })));
    }
    const actions = el("div", "part-actions");
    if (part.role === "nas") {
      row.append(el("div", "card-sub", t("nasProtected")));
    } else if (part.role === "backup" || part.role === "storage") {
      row.append(el("div", "card-sub", t(part.role === "backup" ? "backupRoleText" : "storageRoleText", { name: info.storage_name })));
      if (part.state === "uninitialized") {
        row.append(el("p", "notice", t("needsInit", { fs: FS_NAMES[part.fstype] || part.fstype || t("fsNone") })));
        const init = el("button", "btn danger", t("initialize"));
        init.onclick = () => askInitialize(disk, part);
        actions.append(init);
      }
      // Change your mind later: switch role, or stop using the disk. Nothing is erased.
      const other = part.role === "backup" ? "storage" : "backup";
      if (!taken[other]) {
        const swap = el("button", "btn", t(other === "backup" ? "switchToBackup" : "switchToStorage"));
        swap.onclick = () => diskAction(t("confirmSwitch"), () => setRole(part.id, other));
        actions.append(swap);
      }
      const stop = el("button", "btn", t("stopUsing"));
      stop.onclick = () => diskAction(t(part.role === "backup" ? "confirmStopBackup" : "confirmStopStorage"),
        () => setRole(part.id, "none"));
      actions.append(stop);
    } else if (part.role === "move") {
      if (info.moving) row.append(el("div", "card-sub", t("moveRoleText")));
      if (part.state === "uninitialized") {
        row.append(el("p", "notice", t("needsInit", { fs: FS_NAMES[part.fstype] || part.fstype || t("fsNone") })));
        const init = el("button", "btn danger", t("initialize"));
        init.onclick = () => askInitialize(disk, part);
        actions.append(init);
      }
    } else if (info.moving && part.role === "free") {
      row.append(el("div", "card-sub", t("moveBusy")));
    } else if (part.service) {
      row.append(el("div", "card-sub", t("servicePartition")));
    } else if (part.same_disk_as_nas && info.nas !== "mounted" && part.id) {
      // The NAS disk was set to the wrong partition of this disk: this one can take its place.
      const nas = el("button", "btn primary", t("useAsNas"));
      nas.onclick = () => diskAction(t("confirmUseAsNas", { name: disk.model }), () => setRole(part.id, "nas"));
      actions.append(nas);
    } else if (part.same_disk_as_nas) {
      row.append(el("div", "card-sub", t("sameDiskAsNas")));
    } else if (part.id && part.was && !taken[part.was]) {
      // Ejected earlier: one tap puts it back where it was.
      row.append(el("div", "card-sub", t("wasRole", { role: t(ROLE_LABELS[part.was]) })));
      const back = el("button", "btn primary", t("reattach", { role: t(ROLE_LABELS[part.was]) }));
      back.onclick = () => diskAction(t("confirmSwitch"), () => setRole(part.id, part.was));
      actions.append(back);
    } else if (part.id) {
      // No working NAS disk yet: making it the NAS disk comes first.
      const noNas = info.nas !== "mounted";
      if (noNas) {
        const nas = el("button", "btn primary", t("useAsNas"));
        nas.onclick = () => diskAction(t("confirmUseAsNas", { name: disk.model }), () => setRole(part.id, "nas"));
        actions.append(nas);
      }
      if (!taken.backup) {
        const use = el("button", noNas ? "btn" : "btn primary", t("useForBackup"));
        use.onclick = () => diskAction(t("confirmUseBackup", { name: disk.model }), () => setRole(part.id, "backup"));
        actions.append(use);
      }
      if (!taken.storage) {
        const more = el("button", "btn" + (taken.backup && !noNas ? " primary" : ""), t("useForStorage"));
        more.onclick = () => diskAction(t("confirmUseStorage", { name: disk.model }), () => setRole(part.id, "storage"));
        actions.append(more);
      }
      // A bigger disk: everything on the NAS moves there, and it becomes the NAS disk.
      if (!noNas) {
        const big = !info.nasUsed || !part.size || part.size >= info.nasUsed * 1.03;
        const here = el("button", "btn", t("moveHere"));
        here.disabled = !big;
        here.onclick = () => askMove(disk, part);
        actions.append(here);
        if (!big) row.append(el("div", "card-sub", t("moveTooSmall", { size: formatSize(info.nasUsed) })));
      }
      if (!taken.backup && !taken.storage && !noNas) row.append(el("div", "card-sub", t("chooseRole")));
      if (!noNas) row.append(el("div", "card-sub", t("chooseRoleMove")));
    }
    if (actions.children.length) row.append(actions);
    body.append(row);
  }
  node.append(body);
  return node;
}

async function ejectDisk(disk, role) {
  if (!await ask(t(role === "nas" ? "confirmEjectNas" : "confirmEject", { name: disk.model }))) return;
  // The NAS disk holds everything: ask twice.
  if (role === "nas" && !await ask(t("confirmEjectNas2"))) return;
  try {
    await post("api/disks/eject", { role });
  } catch (err) {
    return showAlert(err.message);
  }
  snack(t("ejected", { name: disk.model }));
  if (role === "nas") return loadStatus();
  render();
}

// Changing disks restarts the add-on: wait for it to come back, then reload the page.
async function diskAction(question, action) {
  if (!await ask(question)) return;
  try {
    await action();
  } catch (err) {
    return showAlert(err.message);
  }
  showEmpty(t("restarting"), t("restartingText"));
  $("disks").hidden = true;
  await sleep(6000);
  for (let i = 0; i < 60; i++) {
    try { await api("api/status"); return location.reload(); } catch { await sleep(2000); }
  }
}

function askMove(disk, part) {
  const name = part.size ? `${disk.model} (${formatSize(part.size)})` : disk.model;
  diskAction(t("confirmMove", { name }), () => post("api/disks/move", { id: part.id }));
}

// The move, from start to end, on top of the Disks page.
function moveCard(m, info, seq) {
  const node = el("section", "card move-card");
  const head = el("header", "card-head");
  const appIcon = el("div", "app-icon");
  appIcon.style.background = APP_COLORS.files;
  appIcon.append(iconEl("disk"));
  const titles = el("div", "card-titles");
  const name = m.name || t("moveNewDisk");
  const erasing = !!m.erase;
  const title = m.phase === "done" ? t(m.erased ? "moveErasedTitle" : "moveDoneTitle", { name })
    : m.phase === "failed" ? t("moveFailedTitle") : erasing ? t("moveErasingTitle") : t("moveTitle", { name });
  titles.append(el("h2", "", title));
  head.append(appIcon, titles);
  node.append(head);
  const body = el("div", "card-body");
  const actions = el("div", "part-actions");
  const button = (label, cls, run) => {
    const b = el("button", cls, label);
    b.onclick = run;
    actions.append(b);
    return b;
  };
  if (erasing) {
    body.append(el("p", "", t("moveErasingText", { name: m.old_name || t("moveOldDisk") })));
    button(t("cancel"), "btn", () => diskAction(t("moveEraseCancelConfirm"), () => api("api/disks/move", { method: "DELETE" })));
  } else if (MOVING.includes(m.phase)) {
    const step = m.phase === "waiting" ? (m.disk_state === "uninitialized" ? t("moveStepInit") : t("moveStepWait"))
      : m.phase === "copying" ? t("moveStepCopy") : t("moveStepFinal");
    body.append(el("p", "", step));
    if (m.phase === "copying" || m.phase === "final") {
      const bar = el("div", "bar");
      const fill = el("div", "bar-fill");
      fill.style.width = `${m.percent || 0}%`;
      bar.append(fill);
      body.append(bar, el("div", "card-sub", [`${m.percent || 0}%`, m.total ? formatSize(m.total) : "", m.speed].filter(Boolean).join(" · ")));
    }
    body.append(el("div", "card-sub", t("moveSafe")));
    if (m.phase === "waiting" || m.phase === "copying") {
      button(t("moveCancel"), "btn", () => diskAction(t("moveCancelConfirm"), () => api("api/disks/move", { method: "DELETE" })));
    }
  } else if (m.phase === "failed") {
    body.append(el("p", "notice", tError(m.error || "")), el("div", "card-sub", t("moveFailedText")));
    button(t("moveRetry"), "btn primary", () => diskAction(t("moveRetryConfirm"), () => post("api/disks/move", { id: m.device })));
    button(t("moveGiveUp"), "btn", () => diskAction(t("moveCancelConfirm"), () => api("api/disks/move", { method: "DELETE" })));
  } else if (m.phase === "done") {
    const old = m.old_name || t("moveOldDisk");
    if (m.erased) {
      body.append(el("p", "", t("moveErasedText", { name: old })));
    } else {
      body.append(el("p", "", t("moveDoneText", { name, n: m.files || 0 })));
      if (m.error) body.append(el("p", "notice", tError(m.error)));
      body.append(el("p", "", t("moveOldText", { name: old })));
      const taken = (role) => info.disks.some((d) => d.partitions.some((p) => p.role === role));
      if (!taken("backup")) button(t("moveEraseBackup"), "btn primary", () => askErase(old, "backup"));
      if (!taken("storage")) button(t("moveEraseStorage"), "btn", () => askErase(old, "storage"));
    }
    button(t(m.erased ? "close" : "moveKeepOld"), "btn", async () => {
      try { await post("api/disks/move/close", {}); } catch (err) { return showAlert(err.message); }
      render();
    });
  }
  if (actions.children.length) body.append(actions);
  node.append(body);
  // While it goes on, the card follows; a restart in between just waits.
  if (MOVING.includes(m.phase) || erasing) {
    clearTimeout(movePoll);
    movePoll = setTimeout(async function follow() {
      if (state.view !== "disks" || stale(seq)) return;
      try {
        const now = await api("api/disks/move");
        if (now.phase !== m.phase || !!now.erase !== erasing || now.disk_state !== m.disk_state) return render();
        node.replaceWith(moveCard(now, info, seq));
        return;
      } catch { /* restarting */ }
      movePoll = setTimeout(follow, 3000);
    }, 3000);
  }
  return node;
}
let movePoll;

// Erase the old disk after a move: the same typed word as any erase, and a clear warning.
function askErase(name, role) {
  const dialog = $("format-dialog");
  $("format-text").innerHTML = t("moveEraseText", { name: el("span", "", name).innerHTML });
  $("format-word").innerHTML = t("formatConfirm", { word: t("formatWord") });
  $("format-confirm").value = "";
  dialog.onclose = () => {
    const typed = $("format-confirm").value.trim().toUpperCase();
    if (dialog.returnValue !== "ok") return;
    if (typed !== t("formatWord")) return showAlert(tError("Formatting not confirmed"));
    diskAction(t(role === "backup" ? "moveEraseBackupConfirm" : "moveEraseStorageConfirm", { name }),
      () => post("api/disks/move/erase", { role, confirm: "FORMAT" }));
  };
  dialog.showModal();
}

function askInitialize(disk, part) {
  const dialog = $("format-dialog");
  const name = el("span", "", part.size ? `${disk.model} (${formatSize(part.size)})` : disk.model).innerHTML;
  $("format-text").innerHTML = t("initText", { name });
  // A filesystem the NAS can't use (a Mac's, an old FAT…) usually means files someone wants:
  // said plainly before the word is typed.
  if (part.fstype && part.fstype !== "none") {
    const fs = el("span", "", FS_NAMES[part.fstype] || part.fstype).innerHTML;
    $("format-text").innerHTML += `<br><br>${t("initHasFiles", { fs })}`;
  }
  $("format-word").innerHTML = t("formatConfirm", { word: t("formatWord") });
  $("format-confirm").value = "";
  dialog.onclose = () => {
    const typed = $("format-confirm").value.trim().toUpperCase();
    if (dialog.returnValue !== "ok") return;
    if (typed !== t("formatWord")) return showAlert(tError("Formatting not confirmed"));
    diskAction(t("confirmInitialize"), () => post("api/disks/initialize", { role: part.role, confirm: "FORMAT" }));
  };
  dialog.showModal();
}

// --- Home Assistant sidebar and our own collapsible sidebar ---------------------

// Inside Home Assistant (Ingress) ask it to hide its own sidebar and header, like
// Music Assistant does; the Home Assistant button brings its menu back.
if (window.parent !== window) {
  document.documentElement.classList.add("in-ha");  // Home Assistant keeps clear of the notch and home bar
  window.parent.postMessage({ type: "home-assistant/subscribe-properties", kioskMode: true }, "*");
  for (const id of ["ha-menu", "ha-menu-fab"]) {
    $(id).hidden = false;
    $(id).onclick = () => window.parent.postMessage({ type: "home-assistant/toggle-menu" }, "*");
  }
}

function setCollapsed(collapsed) {
  document.body.classList.toggle("nav-collapsed", collapsed);
  try { localStorage.setItem("nas-sidebar", collapsed ? "collapsed" : "open"); } catch { /* not remembered */ }
}
try { setCollapsed(localStorage.getItem("nas-sidebar") === "collapsed"); } catch { /* default: open */ }
$("collapse").onclick = () => setCollapsed(!document.body.classList.contains("nav-collapsed"));

// --- Recently deleted ---------------------------------------------------------

// --- Cleanup: duplicates and similar photos ------------------------------------------

const cleanupState = { space: "personal", picked: new Set() };

async function renderCleanup() {
  setHeader(t("cleanup"), t("cleanupSub"));
  const seq = renderSeq;
  const page = $("cleanup");
  let info;
  try {
    info = await api(`api/cleanup?${qs({ space: cleanupState.space })}`);
  } catch (err) {
    return stale(seq) || showEmpty(t("cleanupError"), err.message);
  }
  if (stale(seq)) return;
  page.replaceChildren();

  const spaces = el("div", "segmented");
  for (const space of ["personal", "family"]) {
    const b = el("button", space === cleanupState.space ? "active" : "", t(space === "personal" ? "mySpace" : "family"));
    b.onclick = () => { cleanupState.space = space; cleanupState.picked.clear(); cleanupState.ready = false; render(); };
    spaces.append(b);
  }
  const scan = el("button", "btn primary", t(info.state === "ready" ? "cleanupScanAgain" : "cleanupScan"));
  scan.onclick = async () => {
    cleanupState.ready = false;
    await post("api/cleanup/scan", { space: cleanupState.space });
    render();
  };
  const top = el("div", "cleanup-top");
  top.append(spaces, scan);
  page.append(top);

  if (info.state === "idle") {
    page.append(el("p", "card-sub", t("cleanupIntro")));
    return;
  }
  if (info.state === "scanning") {
    scan.disabled = true;
    const part = info.total ? Math.floor((info.done / info.total) * 100) : 0;
    const bar = el("div", "bar");
    const fill = el("div", "bar-fill");
    fill.style.width = `${part}%`;
    bar.append(fill);
    page.append(el("p", "card-sub", t(`cleanupPhase_${info.phase || "listing"}`, { done: info.done, total: info.total })), bar);
    setTimeout(() => { if (!stale(seq)) render(); }, 1500);
    return;
  }
  if (info.state === "error") {
    page.append(el("p", "notice", info.error));
    return;
  }

  const dupWaste = info.duplicates.reduce((n, g) => n + g.waste, 0);
  page.append(el("p", "card-sub", t("cleanupSummary", { files: info.files, dups: info.duplicates.length,
    waste: formatSize(dupWaste), similar: info.similar.length })));
  // Duplicates: every copy but the oldest is picked; similar photos: nothing is picked.
  if (!cleanupState.ready) {
    cleanupState.picked = new Set(info.duplicates.flatMap((g) => g.files.slice(1).map((f) => f.path)));
    cleanupState.ready = true;
  }
  page.append(cleanupSection(t("cleanupDuplicates"), info.duplicates, "dup"),
    cleanupSection(t("cleanupSimilar"), info.similar, "similar"));

  const bar = el("div", "cleanup-bar");
  const sizes = new Map([...info.duplicates, ...info.similar].flatMap((g) => g.files.map((f) => [f.path, f.size])));
  const label = el("span");
  const go = el("button", "btn danger", t("moveToTrash"));
  const paint = () => {
    const n = cleanupState.picked.size;
    const bytes = [...cleanupState.picked].reduce((s, p) => s + (sizes.get(p) || 0), 0);
    label.textContent = t("cleanupPicked", { n, size: formatSize(bytes) });
    go.disabled = !n;
  };
  go.onclick = () => trashPicked(info);
  bar.append(label, go);
  page.append(bar);
  cleanupState.paint = paint;
  paint();
}

function cleanupSection(title, groups, kind) {
  const section = el("section", "card cleanup-section");
  section.append(el("h2", "", `${title} · ${groups.length}`));
  if (!groups.length) section.append(el("p", "card-sub", t(kind === "dup" ? "cleanupNoDuplicates" : "cleanupNoSimilar")));
  for (const group of groups) {
    const box = el("div", "cleanup-group");
    box.append(el("div", "card-sub", kind === "dup"
      ? t("cleanupDupGroup", { n: group.files.length, size: formatSize(group.size), waste: formatSize(group.waste) })
      : t("cleanupSimilarGroup", { n: group.files.length })));
    const items = el("div", "cleanup-items");
    group.files.forEach((file, index) => {
      const row = el("label", "cleanup-item");
      const check = el("input");
      check.type = "checkbox";
      check.checked = cleanupState.picked.has(file.path);
      check.onchange = () => {
        if (check.checked) cleanupState.picked.add(file.path); else cleanupState.picked.delete(file.path);
        cleanupState.paint();
      };
      const thumb = el("div", "thumb");
      if (kindOf(file.name)) {
        const img = el("img");
        img.loading = "lazy";
        img.src = thumbUrl(file.path, file.v, "s", cleanupState.space);
        thumb.append(img);
      } else thumb.append(iconEl(KIND_ICONS[file.kind] || "file"));
      const text = el("div", "name");
      text.append(el("div", "", file.name),
        el("div", "where", [file.path.includes("/") ? file.path.slice(0, file.path.lastIndexOf("/")) : t("files"),
          shortFmt.format(file.modified * 1000), formatSize(file.size)].join(" · ")));
      if (index === 0) text.append(el("div", "cleanup-keep", t(kind === "dup" ? "cleanupOldest" : "cleanupBiggest")));
      row.append(check, thumb, text);
      items.append(row);
    });
    box.append(items);
    section.append(box);
  }
  return section;
}

// The picked files go to Recently deleted, all at once; Undo brings them all back.
async function trashPicked() {
  const paths = [...cleanupState.picked];
  if (!(await immichLinkFor(cleanupState.space, paths))) return;
  const ids = [];
  for (const path of paths) {
    try {
      const { id } = await deleteFile(cleanupState.space, path);
      ids.push(id);
    } catch { /* already gone */ }
  }
  cleanupState.picked.clear();
  cleanupState.ready = false;
  await post("api/cleanup/scan", { space: cleanupState.space });
  snack(t("cleanupTrashed", { n: ids.length }), t("undo"), async () => {
    for (const id of ids) await post("api/trash/restore", { id }).catch(() => {});
    await post("api/cleanup/scan", { space: cleanupState.space });
    render();
  });
  loadStatus();
  render();
}

async function renderTrash() {
  setHeader(t("recentlyDeleted"), "");
  const seq = renderSeq;
  let items, days, immichOk;
  try {
    ({ items, days, immich_ok: immichOk } = await api("api/trash"));
  } catch (err) {
    return stale(seq) || showEmpty(t("trashLoadError"), err.message);
  }
  if (stale(seq)) return;
  $("subtitle").textContent = days ? t("trashNote", { n: days }) : t("trashNoteForever");
  $("empty-trash").hidden = !items.length;
  $("empty-trash").onclick = async () => {
    if (!await ask(t("confirmEmptyTrash", { n: items.length }))) return;
    await api("api/trash?all=1", { method: "DELETE" });
    render();
    loadStatus();
  };
  const list = $("files");
  if (immichOk === false) list.append(el("p", "notice", t("trashImmichDown")));
  if (!items.length) return showEmpty(t("trashEmptyTitle"), t("trashEmptyText"));
  for (const item of items) list.append(trashRow(item));
}

function trashRow(item) {
  const row = el("div", "row trash-row");
  const thumb = el("div", item.is_dir ? "thumb folder" : "thumb");
  const fallback = iconEl(item.is_dir ? "folder" : KIND_ICONS[item.kind] || "file");
  if (item.kind === "image" || item.kind === "video") {
    const img = el("img");
    img.loading = "lazy";
    img.src = `api/trash/thumb?${qs({ id: item.id, v: item.v })}`;
    img.onerror = () => thumb.replaceChildren(fallback);
    thumb.append(img);
  } else {
    thumb.append(fallback);
  }

  const folder = item.path.includes("/") ? item.path.slice(0, item.path.lastIndexOf("/")) : "";
  const origin = [t(item.space === "family" ? "sharedFiles" : "files"), ...(folder ? folder.split("/") : [])].join(" › ");
  const name = el("div", "name");
  name.append(el("div", "", item.name), el("div", "where", t("deletedFrom", { place: origin })));

  const left = item.expires ? Math.max(1, Math.ceil((item.expires * 1000 - Date.now()) / 86400000)) : null;
  const actions = el("div", "row-actions");
  const back = el("button", "btn small");
  back.append(iconEl("restore"), el("span", "", t("restore")));
  back.onclick = async (e) => {
    e.stopPropagation();
    try {
      const where = await post("api/trash/restore", { id: item.id });
      snack(t("restored", { name: item.name }), t("show"), async () => {
        const parent = where.path.includes("/") ? where.path.slice(0, where.path.lastIndexOf("/")) : "";
        go(where.space, "files", parent);
      });
    } catch (err) {
      showAlert(err.message);
    }
    render();
    loadStatus();
  };
  const del = el("button", "icon-btn danger-icon");
  del.title = t("deleteForever");
  del.append(iconEl("trash"));
  del.onclick = async (e) => {
    e.stopPropagation();
    if (!await ask(t("confirmDeleteForever", { name: item.name }))) return;
    await api(`api/trash?${qs({ id: item.id })}`, { method: "DELETE" });
    render();
    loadStatus();
  };
  actions.append(back, del);

  row.append(
    thumb,
    name,
    el("div", "meta", shortFmt.format(item.deleted * 1000)),
    el("div", "meta", left ? t("daysLeft", { n: left }) : item.is_dir ? "—" : formatSize(item.size)),
    actions,
  );
  return row;
}

const post = (url, fields) => {
  const form = new FormData();
  for (const [key, value] of Object.entries(fields)) form.append(key, value);
  return api(url, { method: "POST", body: form });
};

// --- Rename, move, context menu ----------------------------------------------

const DRAG_TYPE = "application/x-nas-item";

function dropTarget(node, folder) {
  const ours = (e) => e.dataTransfer.types.includes(DRAG_TYPE);
  node.addEventListener("dragover", (e) => {
    if (!ours(e)) return;
    e.preventDefault();
    e.stopPropagation();
    node.classList.add("drop");
  });
  node.addEventListener("dragleave", () => node.classList.remove("drop"));
  node.addEventListener("drop", (e) => {
    if (!ours(e)) return;
    e.preventDefault();
    e.stopPropagation();
    node.classList.remove("drop");
    const item = JSON.parse(e.dataTransfer.getData(DRAG_TYPE));
    if (item.path === folder) return;
    moveItem(item.space, item.path, state.space, folder);
  });
}

async function moveItem(space, path, toSpace, toPath) {
  try {
    await post("api/move", { space, path, to_space: toSpace, to_path: toPath });
  } catch (err) {
    showAlert(err.message);
  }
  render();
}

function renameItem(entry) {
  inlineRename(entry.nameEl, entry, async (name) => {
    await post("api/rename", { space: state.space, path: entry.path, name });
    render();
  });
}

const extOf = (name) => {
  const dot = name.lastIndexOf(".");
  return dot > 0 ? name.slice(dot) : "";
};

// Rename in place, like the Finder: the name turns into a text field with the
// name selected (not the extension). Enter or clicking away saves, Esc cancels.
function inlineRename(host, entry, save) {
  const before = [...host.childNodes];
  const input = el("input", "rename-input");
  const error = el("div", "rename-error");
  input.value = entry.name;
  input.spellcheck = false;
  input.autocapitalize = "off";
  host.replaceChildren(input, error);
  for (const type of ["click", "dblclick", "mousedown", "touchstart", "contextmenu"]) {
    input.addEventListener(type, (e) => e.stopPropagation());
  }
  const row = host.closest(".row, .cell");
  if (row) { row.draggable = false; row.classList.add("editing"); }
  input.focus();
  const ext = entry.is_dir ? "" : extOf(entry.name);
  input.setSelectionRange(0, entry.name.length - ext.length);

  let busy = false;
  let finished = false;
  let failedValue = null;
  const finish = () => {
    finished = true;
    if (row) { row.draggable = true; row.classList.remove("editing"); }
    host.replaceChildren(...before);
  };
  const fail = (message) => {
    busy = false;
    failedValue = input.value;
    error.textContent = message;
    input.classList.add("invalid");
    input.focus();
  };

  async function commit() {
    if (busy || finished) return;
    let name = input.value.trim();
    if (!name || name === entry.name) return finish();
    if (/[\/\\]/.test(name) || name.startsWith(".")) return fail(t("badName"));
    busy = true;
    const newExt = extOf(name);
    if (ext && newExt.toLowerCase() !== ext.toLowerCase()
        && !await ask(t("changeExt", { old: ext, ext: newExt || t("noExt") }))) {
      name = name.slice(0, name.length - newExt.length) + ext;  // keep the old extension
      input.value = name;
    }
    try {
      await save(name);
      finished = true;
    } catch (err) {
      fail(err.message);
    }
  }

  input.addEventListener("keydown", (e) => {
    e.stopPropagation();
    if (e.key === "Enter") { e.preventDefault(); commit(); }
    if (e.key === "Escape") { e.preventDefault(); finish(); }
  });
  input.addEventListener("input", () => { error.textContent = ""; input.classList.remove("invalid"); });
  // Clicking away saves; if that name was already refused, clicking away cancels.
  input.addEventListener("blur", () => (input.value === failedValue ? finish() : commit()));
}

function closeMenu() {
  $("menu").hidden = true;
}

function openMenu(entry, rect) {
  const menu = $("menu");
  menu.innerHTML = "";
  const item = (iconName, label, action, danger) => {
    const b = el("button", danger ? "danger" : "");
    b.append(iconEl(iconName), el("span", "", label));
    b.onclick = () => { closeMenu(); action(); };
    menu.append(b);
  };
  if (isDisk(state.space)) {
    // Other files on the disk: read only, they can be copied into a space.
    item("move", t("copyTo"), () => openCopyDialog(entry));
    item("download", t(entry.is_dir ? "downloadZip" : "download"), () => downloadItem(entry.path));
    return placeMenu(menu, rect);
  }
  if (state.view === "collection") {
    // Inside a collection: the file stays where it is, only the grouping changes.
    const folder = entry.path.includes("/") ? entry.path.slice(0, entry.path.lastIndexOf("/")) : "";
    item("folder", t("showInFolder"), () => go(entry.space, "files", folder));
    item("download", t("download"), () => downloadItem(entry.path, entry.space));
    item("link", t("linkShort"), () => shareEntry(entry));
    item("close", t("removeFromCollection"), async () => { await removeFromCollection(entry); render(); }, true);
    return placeMenu(menu, rect);
  }
  if (!entry.is_dir) item("album", t("addToCollection"), () => addToCollection(entry));
  item(entry.fav ? "heartFill" : "heart", t(entry.fav ? "unfavorite" : "favorite"), async () => {
    await toggleFavorite(entry);
    render();
  });
  item("rename", t("rename"), () => renameItem(entry));
  item("move", t("moveTo"), () => openMoveDialog(entry));
  item("download", t(entry.is_dir ? "downloadZip" : "download"), () => downloadItem(entry.path));
  item("link", t("linkShort"), () => shareEntry(entry));
  if (!entry.is_dir) item("restore", t("versionsShort"), () => showVersions(entry));
  item("trash", t("moveToTrash"), async () => {
    await removeItem(entry.path);
    render();
  }, true);
  placeMenu(menu, rect);
}

// Earlier versions of a file, from the nightly backup: like Time Machine.
async function showVersions(entry) {
  const space = entry.space || state.space;
  const dialog = $("collection-dialog");
  const close = el("button", "btn", t("close"));
  close.onclick = () => dialog.close();
  const actions = el("div", "dialog-actions");
  actions.append(close);
  dialog.replaceChildren(el("h2", "", t("versionsTitle", { name: entry.name })), el("p", "muted", "…"), actions);
  dialog.showModal();
  let info;
  try { info = await api(`api/versions?${qs({ space, path: entry.path })}`); }
  catch (err) { return dialog.replaceChildren(el("h2", "", t("versionsShort")), el("p", "notice", err.message), actions); }
  const body = [];
  if (!info.backup) body.push(el("p", "card-sub wrap", t("versionsNoBackup")));
  else if (!info.versions.length) body.push(el("p", "card-sub wrap", t("versionsNone", { n: info.keep_days })));
  else {
    body.push(el("p", "card-sub wrap", t("versionsIntro", { n: info.keep_days })));
    const list = el("div", "version-list");
    for (const v of info.versions) {
      const row = el("div", "version-row");
      const when = new Date(v.modified * 1000);
      const text = el("div", "home-text");
      text.append(el("div", "home-name", `${dayFmt.format(when)}, ${timeFmt.format(when)}`), el("div", "card-sub", formatSize(v.size)));
      const buttons = el("div", "version-buttons");
      const restore = (mode) => async () => {
        if (mode === "replace" && !await ask(t("versionsReplaceConfirm", { name: entry.name }))) return;
        try {
          const done = await post("api/versions/restore", { space, path: entry.path, id: v.id, mode });
          dialog.close();
          snack(t(mode === "replace" ? "versionsReplaced" : "versionsCopied", { name: done.name }));
          render();
        } catch (err) { showAlert(err.message); }
      };
      if (!info.kept_by_immich) {
        const back = el("button", "btn primary small", t("versionsRestore"));
        back.onclick = restore("replace");
        const copy = el("button", "btn small", t("versionsCopy"));
        copy.onclick = restore("copy");
        buttons.append(back, copy);
      }
      const save = el("a", "btn small", t("download"));
      save.href = `api/versions/file?${qs({ space, path: entry.path, id: v.id })}`;
      buttons.append(save);
      row.append(iconEl("restore"), text, buttons);
      list.append(row);
    }
    body.push(list);
  }
  dialog.replaceChildren(el("h2", "", t("versionsTitle", { name: entry.name })), ...body, actions);
}

function shareEntry(entry) {
  const space = entry.space || state.space;
  if (entry.is_dir) return shareLink({ kind: "folder", space, path: entry.path, title: entry.name });
  shareLink({ kind: "files", items: [{ space, path: entry.path }], title: entry.name });
}

function placeMenu(menu, rect) {
  menu.hidden = false;
  // Open below the button, or above it near the bottom of the screen.
  const { offsetWidth: w, offsetHeight: h } = menu;
  menu.style.left = `${Math.max(8, Math.min(rect.right - w, innerWidth - w - 8))}px`;
  menu.style.top = `${rect.bottom + h + 8 > innerHeight ? Math.max(8, rect.top - h - 4) : rect.bottom + 4}px`;
}

document.addEventListener("click", (e) => { if (!$("menu").contains(e.target)) closeMenu(); });
document.addEventListener("scroll", closeMenu, true);
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeMenu(); });

// Folder picker: browse My space and Family, then "Move here".
const picker = { space: "personal", path: "", entries: [], from: null, many: false };
const parentOf = (path) => (path.includes("/") ? path.slice(0, path.lastIndexOf("/")) : "");

function openMoveDialog(entry) {
  Object.assign(picker, { space: state.space, path: state.kind === "all" ? state.path : "", entries: [entry], from: state.space, copy: false, many: false });
  $("move-title").textContent = t("moveTitle", { name: entry.name });
  $("move-ok").textContent = t("moveHere");
  $("move-dialog").showModal();
  renderPicker();
}

async function renderPicker() {
  document.querySelectorAll("#move-spaces button").forEach((b) => b.classList.toggle("active", b.dataset.space === picker.space));
  const crumbs = $("move-crumbs");
  crumbs.innerHTML = "";
  const parts = picker.path ? picker.path.split("/") : [];
  [t(picker.space === "personal" ? "files" : "sharedFiles"), ...parts].forEach((label, i) => {
    if (i) crumbs.append(iconEl("right"));
    const a = el("a", "", label);
    a.onclick = () => { picker.path = parts.slice(0, i).join("/"); renderPicker(); };
    crumbs.append(a);
  });
  const list = $("move-list");
  list.replaceChildren(el("p", "muted", "…"));
  let entries = [];
  try {
    ({ entries } = await api(`api/files?${qs({ space: picker.space, path: picker.path })}`));
  } catch (err) {
    return list.replaceChildren(el("p", "muted", err.message));
  }
  // A folder can't go inside itself.
  const moving = new Set(picker.space === picker.from ? picker.entries.filter((e) => e.is_dir).map((e) => e.path) : []);
  const folders = entries.filter((e) => e.is_dir && !moving.has(join(picker.path, e.name)));
  list.innerHTML = "";
  if (!folders.length) list.append(el("p", "muted", t("noSubfolders")));
  for (const folder of folders) {
    const b = el("button", "pick");
    b.append(iconEl("folder"), el("span", "", folder.name), iconEl("right"));
    b.onclick = () => { picker.path = join(picker.path, folder.name); renderPicker(); };
    list.append(b);
  }
  $("move-ok").disabled = picker.space === picker.from && picker.entries.every((e) => parentOf(e.path) === picker.path);
}

document.querySelectorAll("#move-spaces button").forEach((b) => {
  b.onclick = () => { picker.space = b.dataset.space; picker.path = ""; renderPicker(); };
});
$("move-ok").onclick = () => {
  $("move-dialog").close();
  if (picker.copy) return startCopy(picker.from, picker.entries[0], picker.space, picker.path);
  if (picker.many) return movePicked(picker.space, picker.path);
  moveItem(picker.from, picker.entries[0].path, picker.space, picker.path);
};

// "Copy to…" for the other files on the disk: pick a folder of My space or Family.
function openCopyDialog(entry) {
  Object.assign(picker, { space: "personal", path: "", entries: [entry], from: state.space, copy: true, many: false });
  $("move-title").textContent = t("copyTitle", { name: entry.name });
  $("move-ok").textContent = t("copyHere");
  $("move-dialog").showModal();
  renderPicker();
}

async function startCopy(from, entry, space, path) {
  try {
    await post("api/disk/copy", { space: from, path: entry.path, to_space: space, to_path: path });
  } catch (err) {
    return showAlert(err.message);
  }
  snack(t("copyStarted", { name: entry.name }));
  watchCopies();
}

// Copies run on the NAS: follow them, and say when each one is done.
let copyWatch = null;
const copiesSeen = new Set();
function watchCopies() {
  if (copyWatch) return;
  copyWatch = setInterval(async () => {
    let jobs = [];
    try { ({ jobs } = await api("api/disk/jobs")); } catch { return; }
    const running = jobs.filter((j) => j.state === "copying");
    for (const job of jobs.filter((j) => j.state !== "copying" && !copiesSeen.has(j.id))) {
      copiesSeen.add(job.id);
      if (job.state === "error") showAlert(t("copyFailed", { name: job.name, error: job.error }));
      else snack(t("copyDone", { name: job.name, where: t(job.space === "personal" ? "mySpace" : "family") }),
        t("open"), () => go(job.space, "files", job.path));
      loadStatus();
    }
    if (running.length) {
      const done = running.reduce((n, j) => n + j.done, 0);
      const total = running.reduce((n, j) => n + j.total, 0) || 1;
      snack(t("copying", { name: running[0].name, pct: Math.floor((done / total) * 100) }));
    } else {
      clearInterval(copyWatch);
      copyWatch = null;
    }
  }, 2000);
}
$("move-cancel").onclick = () => $("move-dialog").close();

// --- Viewer -------------------------------------------------------------------

function openViewer(index) {
  if (index < 0) return;
  state.viewerIndex = index;
  $("viewer").hidden = false;
  document.body.style.overflow = "hidden";
  showViewerItem();
}

let viewerChanged = false;  // favorites toggled in the viewer: refresh the list on close

function closeViewer() {
  if (viewerChanged) { viewerChanged = false; render(); }
  $("viewer").hidden = true;
  $("v-stage").innerHTML = "";
  document.body.style.overflow = "";
}

function showViewerItem() {
  const item = state.items[state.viewerIndex];
  if (!item) return closeViewer();
  const stage = $("v-stage");
  stage.innerHTML = "";
  if (item.kind === "video") {
    const video = el("video");
    // The poster shows at once; the video itself comes the fast way.
    fastUrl(item.path, true, item.space || state.space).then((url) => { video.src = url; },
      () => { video.src = fileUrl(item.path, true, item.space || state.space); });
    video.controls = true;
    // While the TV is in use the sound comes only from the TV: here it stays still and silent.
    video.autoplay = !tvPlaying;
    video.muted = !!tvPlaying;
    video.playsInline = true;
    video.poster = thumbUrl(item.path, item.v, "l", item.space || state.space);
    stage.append(video);
  } else {
    const img = el("img");
    img.src = thumbUrl(item.path, item.v, "l", item.space || state.space);
    img.alt = item.name;
    stage.append(img);
    // Preload the neighbours so swiping feels instant.
    for (const n of [state.items[state.viewerIndex + 1], state.items[state.viewerIndex - 1]]) {
      if (n && n.kind === "image") new Image().src = thumbUrl(n.path, n.v, "l", n.space || state.space);
    }
  }
  const date = new Date(item.taken * 1000);
  $("v-date").textContent = `${dayFmt.format(date)} · ${timeFmt.format(date)}`;
  $("v-name").textContent = item.name;
  $("v-download").href = fileUrl(item.path, false, item.space || state.space);
  $("v-download").onclick = (e) => { e.preventDefault(); downloadItem(item.path, item.space || state.space); };
  $("v-delete").title = t(state.view === "collection" ? "removeFromCollection" : "moveToTrash");
  for (const id of ["v-fav", "v-rename", "v-album", "v-delete"]) $(id).hidden = viewerReadOnly();
  paintFavButton(item);
  $("v-prev").hidden = state.viewerIndex === 0;
  $("v-next").hidden = state.viewerIndex === state.items.length - 1;
  followOnTv(item);
}

function step(delta) {
  const next = state.viewerIndex + delta;
  if (next < 0 || next >= state.items.length) return;
  state.viewerIndex = next;
  showViewerItem();
}

$("v-close").onclick = closeViewer;
$("v-prev").onclick = () => step(-1);
$("v-next").onclick = () => step(1);
const viewerReadOnly = () => isDisk((state.items[state.viewerIndex] || {}).space || state.space);

function paintFavButton(item) {
  const button = $("v-fav");
  button.replaceChildren(iconEl(item.fav ? "heartFill" : "heart"));
  button.title = t(item.fav ? "unfavorite" : "favorite");
  button.classList.toggle("on", !!item.fav);
}

$("v-fav").onclick = async () => {
  if (viewerReadOnly()) return;
  const item = state.items[state.viewerIndex];
  try {
    await toggleFavorite(item);
    viewerChanged = true;
    paintFavButton(item);
  } catch (err) {
    showAlert(err.message);
  }
};

$("v-rename").onclick = () => {
  if (viewerReadOnly()) return;
  const item = state.items[state.viewerIndex];
  inlineRename($("v-name"), { name: item.name, is_dir: false }, async (name) => {
    const { name: saved } = await post("api/rename", { space: item.space || state.space, path: item.path, name });
    const folder = item.path.includes("/") ? item.path.slice(0, item.path.lastIndexOf("/") + 1) : "";
    Object.assign(item, { name: saved, path: folder + saved });
    showViewerItem();
    render();
  });
};
$("v-name").onclick = () => $("v-rename").click();
$("v-album").onclick = () => addToCollection(state.items[state.viewerIndex]);
$("v-tv").onclick = async () => {
  const item = state.items[state.viewerIndex];
  const video = $("v-stage").querySelector("video");
  if (video) { video.pause(); video.muted = true; }  // it plays on the TV now: the sound comes from there
  const player = await playOnTv([{ space: item.space || state.space, path: item.path }], item.name);
  if (!player && video) video.muted = false;
  if (!player) return;
  // From now on the TV follows the viewer, like AirPlay: swipe on the phone or the Mac and
  // the TV shows the same photo or video, until Stop.
  tvFollow = true;
  tvShown = tvKey(item);
  $("tv-bar-text").textContent = t("tvFollowing", { tv: player.name });
};
// "On the TV" at the top: a slideshow of what the page shows, in order.
$("tv-btn").onclick = async () => {
  const player = await playOnTv((state.items || []).map((i) => ({ space: i.space || state.space, path: i.path })),
    $("title").textContent);
  if (player) tvFollow = false;  // the slideshow goes by itself
};

let tvFollow = false, tvShown = "", tvFollowTimer;
const tvKey = (item) => `${item.space || state.space}\n${item.path}`;
const tvFollowing = () => tvFollow && !!tvPlaying;

function followOnTv(item) {
  if (!tvFollowing() || tvKey(item) === tvShown) return;
  clearTimeout(tvFollowTimer);  // swiping fast: only where it stops goes to the TV
  tvFollowTimer = setTimeout(async () => {
    if (!tvFollowing()) return;
    tvShown = tvKey(item);
    try {
      await api("api/tv/play", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ entity_id: tvPlaying.id, items: [{ space: item.space || state.space, path: item.path }] }),
      });
    } catch (err) {
      snack(err.message);
    }
  }, 350);
}

// --- Watch on the TV ------------------------------------------------------------

function remembered(key) {
  try { return localStorage.getItem(key); } catch { return null; }
}

async function chooseTv() {
  let info;
  try {
    info = await api("api/tv/players");
  } catch (err) {
    showAlert(err.message);
    return null;
  }
  const dialog = $("tv-dialog");
  const picks = el("div", "pick-list");
  return new Promise((resolve) => {
    let chosen = null;
    dialog.onclose = () => resolve(chosen);
    if (!info.players.length) picks.append(el("p", "muted", t("noTvs")));
    const last = remembered("nas-tv");
    const players = [...info.players].sort((a, b) => (b.id === last) - (a.id === last));
    for (const player of players) {
      const b = el("button", "pick");
      const name = el("span", "", player.name);
      if (player.detail) name.append(el("div", "card-sub", player.detail));
      b.append(iconEl("tv"), name, el("span", "card-sub", t(player.state === "off" ? "tvOff" : player.id === last ? "tvLast" : "tvReady")));
      b.onclick = () => {
        chosen = player;
        try { localStorage.setItem("nas-tv", player.id); } catch { /* not remembered */ }
        dialog.close();
      };
      picks.append(b);
    }
    const cancel = el("button", "btn", t("cancel"));
    cancel.onclick = () => dialog.close();
    const actions = el("div", "dialog-actions");
    actions.append(cancel);
    dialog.replaceChildren(el("h2", "", t("chooseTv")), el("p", "muted", t("chooseTvText")), picks, actions);
    dialog.showModal();
  });
}

let tvPlaying = null;
async function playOnTv(items, label) {
  if (!items.length) return;
  const player = await chooseTv();
  if (!player) return;
  try {
    await api("api/tv/play", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ entity_id: player.id, items }),
    });
  } catch (err) {
    showAlert(err.message);
    return null;
  }
  tvPlaying = player;
  const here = $("v-stage").querySelector("video");
  if (here) { here.pause(); here.muted = true; }  // only the TV plays, with its sound
  $("tv-bar-text").textContent = t(items.length > 1 ? "tvSlideshow" : "tvPlaying", { name: label, tv: player.name });
  $("tv-bar").hidden = false;
  return player;
}

$("tv-stop").onclick = async () => {
  $("tv-bar").hidden = true;
  clearTimeout(tvFollowTimer);
  tvFollow = false;
  tvShown = "";
  const video = $("v-stage").querySelector("video");
  if (video) video.muted = false;  // the TV is off duty: the sound is back here
  if (tvPlaying) await post("api/tv/stop", { entity_id: tvPlaying.id }).catch(() => {});
  tvPlaying = null;
};
$("v-delete").onclick = async () => {
  if (viewerReadOnly()) return;
  const item = state.items[state.viewerIndex];
  // In an album the bin icon takes the photo out of the album; the file stays.
  if (state.view === "collection") {
    await removeFromCollection(item);
    state.items.splice(state.viewerIndex, 1);
    if (state.viewerIndex >= state.items.length) state.viewerIndex--;
    viewerChanged = true;
    return state.items.length ? showViewerItem() : closeViewer();
  }
  if (!(await removeItem(item.path))) return;
  state.items.splice(state.viewerIndex, 1);
  if (state.viewerIndex >= state.items.length) state.viewerIndex--;
  state.items.length ? showViewerItem() : closeViewer();
  render();
};
document.addEventListener("keydown", (e) => {
  if ($("viewer").hidden) return;
  if (e.key === "Escape") closeViewer();
  if (e.key === "ArrowLeft") step(-1);
  if (e.key === ".") $("v-fav").click();  // same shortcut as Apple Photos
  if (e.key === "ArrowRight") step(1);
});
let touchX = null;
$("v-stage").addEventListener("touchstart", (e) => { touchX = e.touches[0].clientX; }, { passive: true });
$("v-stage").addEventListener("touchend", (e) => {
  if (touchX === null) return;
  const dx = e.changedTouches[0].clientX - touchX;
  if (Math.abs(dx) > 50) step(dx < 0 ? 1 : -1);
  touchX = null;
});

// --- Upload -------------------------------------------------------------------
//
// Uploads must survive a flaky Wi-Fi, a locked phone and a closed page:
// - files travel in pieces (1-16 MB, smaller while the network is bad); no request goes
//   over the 100 MB limit of tunnels such as Cloudflare;
// - a lost piece is sent again, for minutes if needed, from what really reached the disk;
// - before a file starts, the NAS says if it is already there (skipped), half sent
//   (resumed) or if another file has its name (the new one gets "name (2)");
// - the queue is remembered: after a reload, choosing the same files again goes on from
//   where it stopped.

const STALL_MS = 20 * 1000;
const GIVE_UP_MS = 10 * 60 * 1000;  // a file waits this long for the network before "not uploaded"
const QUEUE_KEY = "nas-upload-queue";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const uploads = { jobs: [], running: false, started: 0, wakeLock: null, status: "", open: true, base: "", pass: "" };

// Through Home Assistant's Ingress uploads crawl: send them straight to the add-on when it can
// be reached — its home address (60 MB/s at home; only from a page opened with http://, browsers
// block http calls from https pages), else its public address — with a pass that only uploads.
async function pickUploadRoute() {
  uploads.base = "";
  uploads.pass = "";
  let session;
  try { session = await api("api/upload/session", { method: "POST" }); } catch { return; }
  const routes = [];
  if (location.protocol === "http:" && session.lan) routes.push(session.lan);
  if (session.public && session.public !== location.origin) routes.push(session.public);
  for (const base of routes) {
    try {
      const res = await fetch(`${base}/api/upload/ping`, { signal: AbortSignal.timeout(2500) });
      if (res.ok) { uploads.base = base; uploads.pass = session.token; return; }
    } catch { /* not reachable from here: try the next */ }
  }
}

// Why a piece failed, told to the NAS (it shows in its log): only the browser knows it.
function reportFailure(job, start, error) {
  const route = uploads.base || "Ingress";
  post("api/upload/report", { route, error: `${error.message} (${error.phase || "?"}, status ${error.status || 0})`,
    name: job.name, offset: String(start), size: String(job.size), agent: navigator.userAgent }).catch(() => {});
}

// The upload pass expired (12 hours) or the add-on restarted: go on through Ingress.
function passRefused(err) {
  if (err.status !== 401 || !uploads.pass) return false;
  uploads.base = uploads.pass = "";
  return true;
}

// After a few failures in a row on the direct route, go back to Ingress.
function directFailed() {
  if (!uploads.base) return;
  uploads.directFailures = (uploads.directFailures || 0) + 1;
  if (uploads.directFailures >= 3) { uploads.base = ""; uploads.pass = ""; }
}

const uploadHeaders = () => (uploads.pass ? { Authorization: `Bearer ${uploads.pass}` } : {});

// A piece is "stuck" after 20 s without progress while it is being sent. Once all of it is
// sent, the answer may take longer: through Ingress, Home Assistant first receives the
// whole piece and only then hands it to the NAS. Then it waits up to 5 minutes.
const ANSWER_MS = 5 * 60 * 1000;

function putChunk(url, blob, onProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    let last = Date.now();
    let sent = false;
    const watchdog = setInterval(() => {
      if (Date.now() - last > (sent ? ANSWER_MS : STALL_MS)) xhr.abort();
    }, 5000);
    const fail = (message, extra = {}) => {
      clearInterval(watchdog);
      reject(Object.assign(new Error(message), { phase: sent ? "waiting for the answer" : "sending", ...extra }));
    };
    xhr.open("PUT", url);
    for (const [key, value] of Object.entries(uploadHeaders())) xhr.setRequestHeader(key, value);
    xhr.upload.onprogress = (e) => { last = Date.now(); onProgress(e.loaded); };
    xhr.upload.onload = () => { sent = true; last = Date.now(); };
    xhr.onload = () => {
      clearInterval(watchdog);
      let body = {};
      try { body = JSON.parse(xhr.responseText || "{}"); } catch { /* not JSON */ }
      if (xhr.status < 300) return resolve(body);
      const detail = body.detail || {};
      if (xhr.status === 409 && typeof detail.offset === "number") return fail("resume", { offset: detail.offset });
      // 4xx: the NAS refused this file (name, space, disk full…): trying again won't help.
      const permanent = xhr.status >= 400 && xhr.status < 500 && ![408, 429].includes(xhr.status) || xhr.status === 507;
      fail(typeof detail === "string" ? tError(detail) : t("httpError", { status: xhr.status }), { permanent, status: xhr.status });
    };
    xhr.onerror = () => fail(t("connectionLost"));
    xhr.onabort = () => fail(t("connectionStalled"));
    xhr.send(blob);
  });
}

const uploadUrl = (job, extra) =>
  `${uploads.base ? uploads.base + "/" : ""}api/upload?${qs({ space: job.space, path: job.path, name: job.name, ...extra })}`;
const uploadApi = (url) => api(url, { headers: uploadHeaders() });

// Waits out a bad network before trying again: a few seconds first, then up to 30.
async function waitToRetry(attempt) {
  if (!navigator.onLine) {
    setUploadStatus(t("uploadPaused"));
    return untilOnline();
  }
  for (let s = Math.min(30, 2 ** Math.min(attempt, 5)); s > 0; s--) {
    setUploadStatus(t("retryingIn", { s, i: attempt }));
    await sleep(1000);
  }
}

// Already there, half sent, or another file with this name? Asked again until the NAS answers.
async function uploadPlan(job) {
  const since = Date.now();
  for (let attempt = 1; ; attempt++) {
    try {
      return await uploadApi(uploadUrl(job, { size: job.size }));
    } catch (err) {
      if (passRefused(err)) continue;
      if (!err.status) directFailed();
      if (err.status && err.status < 500 && ![408, 429].includes(err.status)) throw err;  // refused: name, space…
      if (Date.now() - since > GIVE_UP_MS) throw err;
      await waitToRetry(attempt);
    }
  }
}

// A file goes in 8 MB pieces, a few at the same time; the NAS puts each where it belongs
// and keeps what arrived even of a piece cut half way (see pieces.py). A frozen connection
// only delays its own piece, and after a failure only the missing stretches are sent again.
const PIECE = 8 * 1024 * 1024;  // well under the 100 MB a tunnel such as Cloudflare accepts
const PIECES_AT_ONCE = 3;       // per file
// In all. Browsers open at most 6 connections to one address (Safari queues the rest
// silently); keep two for the page itself and the checks between pieces.
const MAX_CONNECTIONS = 4;

async function takeConnection() {
  while (uploads.connections >= MAX_CONNECTIONS) await sleep(100);
  uploads.connections = (uploads.connections || 0) + 1;
}
const releaseConnection = () => { uploads.connections--; };

// The stretches of [0, size) not in `ranges`, cut in pieces of at most `piece` bytes.
function missingPieces(ranges, size, piece = PIECE) {
  const out = [];
  let pos = 0;
  const gap = (from, to) => { for (let a = from; a < to; a += piece) out.push([a, Math.min(a + piece, to)]); };
  for (const [a, b] of [...ranges].sort((x, y) => x[0] - y[0])) {
    if (a > pos) gap(pos, Math.min(a, size));
    pos = Math.max(pos, b);
  }
  if (pos < size) gap(pos, size);
  return out;
}

function countSent(job) {
  job.sent = Math.min(job.size, job.stored + [...job.inflight.values()].reduce((n, v) => n + v, 0));
  paintUploads();
}

async function uploadJob(job) {
  // An empty file may really be a folder or a package the browser couldn't read (a Mac
  // app), or a file the browser zips on the fly: never send nothing in its place.
  if (job.size === 0) {
    let bytes;
    try { bytes = await job.file.arrayBuffer(); } catch { throw new Error(t("upIsFolder")); }
    if (bytes.byteLength) {
      job.file = new File([bytes], job.file.name, { lastModified: job.file.lastModified });
      job.size = bytes.byteLength;
    }
  }
  let plan = await uploadPlan(job);
  setUploadStatus("");
  job.name = plan.name;
  if (plan.complete) { job.sent = job.size; job.state = "skipped"; return; }
  job.state = "uploading";
  job.inflight = new Map();
  for (let round = 0; ; round++) {
    const todo = missingPieces(plan.ranges || [], job.size);
    job.stored = job.size - todo.reduce((n, [a, b]) => n + b - a, 0);
    countSent(job);
    // All there but not named yet (e.g. the last answer got lost): an empty piece finishes it.
    if (!todo.length) todo.push([job.size, job.size]);
    const failing = { since: 0 };
    const worker = async () => {
      let piece;
      while (job.state === "uploading" && (piece = todo.shift())) {
        if (await sendPiece(job, piece, todo, failing)) job.state = "done";
      }
    };
    await Promise.all(Array.from({ length: Math.min(PIECES_AT_ONCE, todo.length) }, worker));
    if (job.state === "done") { job.sent = job.size; return; }
    // Every piece went, yet the NAS doesn't have the whole file: ask what is missing.
    plan = await uploadPlan(job);
    if (plan.complete) { job.sent = job.size; job.state = "done"; return; }
    if (round >= 20) throw new Error(t("connectionLost"));
  }
}

// One piece, again and again until it is on the NAS. True when the NAS says the file is whole.
async function sendPiece(job, piece, todo, failing) {
  let [start, end] = piece;
  for (let attempt = 1; ; attempt++) {
    let error = null;
    await takeConnection();
    try {
      const answer = await putChunk(uploadUrl(job, { offset: start, size: job.size, piece: 1 }), job.file.slice(start, end),
        (loaded) => { job.inflight.set(piece, loaded); countSent(job); });
      job.inflight.delete(piece);
      job.stored += end - start;
      countSent(job);
      failing.since = 0;
      uploads.directFailures = 0;
      setUploadStatus("");
      return answer.done;
    } catch (err) {
      error = err;
    } finally {
      releaseConnection();
    }
    job.inflight.delete(piece);
    reportFailure(job, start, error);
    if (passRefused(error)) continue;
    if (error.permanent) throw error;
    directFailed();
    // Phone locked, app in the background or offline: waiting doesn't count as failing.
    if (document.hidden || !navigator.onLine) failing.since = 0;
    else {
      failing.since = failing.since || Date.now();
      if (Date.now() - failing.since > GIVE_UP_MS) throw error;
    }
    await waitToRetry(attempt);
    // The NAS kept what arrived of this piece: send only the rest of it.
    try {
      const plan = await uploadApi(uploadUrl(job, { size: job.size }));
      if (plan.complete) return true;
      const rest = missingPieces(plan.ranges || [], job.size, Infinity)
        .map(([a, b]) => [Math.max(a, start), Math.min(b, end)]).filter(([a, b]) => b > a);
      job.stored = job.size - missingPieces(plan.ranges || [], job.size, Infinity).reduce((n, [a, b]) => n + b - a, 0);
      countSent(job);
      if (!rest.length) return false;  // it all arrived after all
      [start, end] = rest[0];
      todo.push(...rest.slice(1));
    } catch { /* still offline: the same piece again */ }
  }
}

// Resolves when the device is online again. (A locked phone just freezes the page: it goes
// on by itself when unlocked; a background tab on a computer keeps uploading.)
function untilOnline() {
  return new Promise((resolve) => {
    const check = () => {
      if (!navigator.onLine) return;
      window.removeEventListener("online", check);
      setTimeout(resolve, 1000);  // let the network come back up
    };
    window.addEventListener("online", check);
    check();
  });
}

// Keep the screen on while uploading, where the browser allows it, so the phone doesn't lock mid-way.
async function keepAwake() {
  try { return await navigator.wakeLock.request("screen"); } catch { return null; }
}
document.addEventListener("visibilitychange", async () => {
  if (!document.hidden && uploads.running && (!uploads.wakeLock || uploads.wakeLock.released)) uploads.wakeLock = await keepAwake();
});
window.addEventListener("beforeunload", (e) => {
  if (uploads.running) { e.preventDefault(); e.returnValue = ""; }
});

// --- The queue, remembered across reloads ---------------------------------------

const fileKey = (f, dir = "") => `${dir ? dir + "/" : ""}${f.name}|${f.size}|${f.lastModified}`;
const dirOf = (relative) => (relative && relative.includes("/") ? relative.slice(0, relative.lastIndexOf("/")) : "");
// Hidden files and folders (.DS_Store, .git…) are left out, as everywhere in NAS Assistant.
const visible = ({ file, dir }) => !file.name.startsWith(".") && !dir.split("/").some((part) => part.startsWith("."));

function saveQueue() {
  const left = uploads.jobs.filter((j) => !["done", "skipped"].includes(j.state))
    .map((j) => ({ key: j.key, name: j.original, size: j.size, space: j.space, path: j.path }));
  try {
    if (left.length) localStorage.setItem(QUEUE_KEY, JSON.stringify(left));
    else localStorage.removeItem(QUEUE_KEY);
  } catch { /* not remembered */ }
}

function savedQueue() {
  try { return JSON.parse(localStorage.getItem(QUEUE_KEY) || "[]"); } catch { return []; }
}

// Files, or { file, dir } for the files of a folder: dir is where they go under this folder.
function upload(items) {
  const files = items.map((item) => (item instanceof File ? { file: item, dir: dirOf(item.webkitRelativePath) } : item))
    .filter(visible);
  if (!files.length) return;
  // Files of an unfinished upload go back where they were going; new ones to this folder.
  const saved = new Map(savedQueue().map((s) => [s.key, s]));
  const now = new Date();
  const here = isGalleryView()
    ? join(t("photosFolder"), String(now.getFullYear()), String(now.getMonth() + 1).padStart(2, "0"))
    : state.path;
  const space = isDisk(state.space) ? "personal" : state.space;
  const queued = new Set(uploads.jobs.filter((j) => !["done", "skipped", "failed"].includes(j.state)).map((j) => j.key));
  for (const { file, dir } of files) {
    const key = fileKey(file, dir);
    if (queued.has(key)) continue;
    const before = saved.get(key);
    uploads.jobs = uploads.jobs.filter((j) => j.key !== key);  // choosing a failed file again retries it
    uploads.jobs.push({ key, file, original: file.name, name: file.name, size: file.size, sent: 0, state: "waiting", error: "",
      space: before ? before.space : space, path: before ? before.path : join(here, dir) });
  }
  uploads.open = true;
  saveQueue();
  runUploads();
}

async function runUploads() {
  paintUploads();
  if (uploads.running) return;
  uploads.running = true;
  uploads.started = Date.now();
  uploads.startBytes = sum(uploads.jobs, "sent");
  uploads.wakeLock = await keepAwake();
  await pickUploadRoute();
  // A few files at once: many photos go much faster, and one slow file doesn't hold the rest.
  await Promise.all(Array.from({ length: UPLOAD_LANES }, () => uploadLane()));
  uploads.running = false;
  if (uploads.wakeLock) uploads.wakeLock.release().catch(() => {});
  paintUploads();
  render();
  loadStatus();
}

const UPLOAD_LANES = 3;

// The next file for a lane. Two files that would get the same name in the same folder never
// go at the same time: they would grow the same temporary file (the second becomes "name (2)").
const sameTarget = (a, b) => a.space === b.space && a.path === b.path && a.original === b.original;
const nextJob = () => uploads.jobs.find((j) => j.state === "waiting"
  && !uploads.jobs.some((o) => o.state === "uploading" && sameTarget(o, j)));

// Small files go many at a time, in one request (see /api/upload/batch): with thousands of
// tiny files (a Mac app, a code folder) the trips back and forth cost more than the bytes.
const SMALL_FILE = 2 * 1024 * 1024;
const BATCH_FILES = 300;
const BATCH_BYTES = 8 * 1024 * 1024;

function takeBatch(first) {
  const batch = [first];
  let bytes = first.size;
  const taken = new Set([`${first.space}|${first.path}|${first.original}`]);
  for (const job of uploads.jobs) {
    if (batch.length >= BATCH_FILES || bytes >= BATCH_BYTES) break;
    const key = `${job.space}|${job.path}|${job.original}`;
    if (job === first || job.state !== "waiting" || job.noBatch || job.size === 0 || job.size > SMALL_FILE
        || job.space !== first.space || taken.has(key) || bytes + job.size > BATCH_BYTES
        || uploads.jobs.some((o) => o.state === "uploading" && sameTarget(o, job))) continue;
    taken.add(key);
    job.state = "uploading";
    batch.push(job);
    bytes += job.size;
  }
  return batch;
}

function postForm(url, form, onProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    let last = Date.now();
    let sent = false;
    const watchdog = setInterval(() => { if (Date.now() - last > (sent ? ANSWER_MS : STALL_MS)) xhr.abort(); }, 5000);
    const fail = (message, extra = {}) => { clearInterval(watchdog); reject(Object.assign(new Error(message), extra)); };
    xhr.open("POST", url);
    xhr.upload.onprogress = (e) => { last = Date.now(); onProgress(e.loaded, e.total); };
    xhr.upload.onload = () => { sent = true; last = Date.now(); };
    xhr.onload = () => {
      clearInterval(watchdog);
      let body = {};
      try { body = JSON.parse(xhr.responseText || "{}"); } catch { /* not JSON */ }
      if (xhr.status < 300) return resolve(body);
      fail(typeof body.detail === "string" ? tError(body.detail) : t("httpError", { status: xhr.status }),
        { status: xhr.status, permanent: xhr.status >= 400 && xhr.status < 500 && ![401, 408, 429].includes(xhr.status) });
    };
    xhr.onerror = () => fail(t("connectionLost"));
    xhr.onabort = () => fail(t("connectionStalled"));
    xhr.send(form);
  });
}

async function uploadBatch(batch) {
  for (let attempt = 1; attempt <= 4; attempt++) {
    const form = new FormData();
    if (uploads.pass) form.append("pass", uploads.pass);  // in the form, not a header: no preflight
    form.append("space", batch[0].space);
    form.append("items", JSON.stringify(batch.map((job, i) => ({ field: `f${i}`, name: job.name, path: job.path, size: job.size }))));
    batch.forEach((job, i) => form.append(`f${i}`, job.file, job.name));
    const total = batch.reduce((n, j) => n + j.size, 0) || 1;
    await takeConnection();
    try {
      const { results } = await postForm(`${uploads.base ? uploads.base + "/" : ""}api/upload/batch`, form, (loaded, size) => {
        const share = Math.min(1, loaded / (size || total));
        for (const job of batch) job.sent = Math.floor(job.size * share);
        paintUploads();
      });
      batch.forEach((job, i) => {
        const result = results[i] || { state: "failed", error: "missing" };
        job.name = result.name || job.name;
        job.sent = job.size;
        if (result.state === "failed") { job.state = "waiting"; job.noBatch = true; }  // once more, on its own
        else job.state = result.state;
      });
      uploads.directFailures = 0;
      setUploadStatus("");
      return;
    } catch (err) {
      reportFailure(batch[0], 0, err);
      if (!passRefused(err)) directFailed();
      if (err.permanent) break;
      await waitToRetry(attempt);
    } finally {
      releaseConnection();
    }
  }
  // The batch way keeps failing: each file goes on its own (the usual, patient way).
  for (const job of batch) Object.assign(job, { state: "waiting", noBatch: true, sent: 0 });
}

async function uploadLane() {
  let job;
  while ((job = nextJob()) || uploads.jobs.some((j) => j.state === "waiting")) {
    if (!job) { await sleep(500); continue; }  // only same-name files left: wait for their twin
    job.state = "uploading";  // taken by this lane before any await
    if (job.size > 0 && job.size <= SMALL_FILE && !job.noBatch) {
      if (!uploads.base && !uploads.picking) {
        uploads.picking = true;
        await pickUploadRoute();
        uploads.picking = false;
      }
      await uploadBatch(takeBatch(job));
      saveQueue();
      paintUploads();
      continue;
    }
    // Back on Ingress after a hiccup (e.g. NAS Assistant restarting): try the direct way again.
    if (!uploads.base && !uploads.picking) {
      uploads.picking = true;
      uploads.directFailures = 0;
      await pickUploadRoute();
      uploads.picking = false;
    }
    paintUploads();
    try {
      await uploadJob(job);
    } catch (err) {
      job.state = "failed";
      job.error = err.message;
    }
    if (!uploads.jobs.some((j) => j.state === "uploading")) setUploadStatus("");
    saveQueue();
    paintUploads();
  }
}

const sum = (jobs, field) => jobs.reduce((n, j) => n + j[field], 0);

function setUploadStatus(text) {
  uploads.status = text;
  paintUploads();
}

// --- The upload panel: how much, how much is left, what didn't make it -----------

const UPLOAD_ICONS = { waiting: "clock", uploading: "upload", done: "check", skipped: "check", failed: "close" };
let paintQueued = false;

function paintUploads() {
  if (paintQueued) return;
  paintQueued = true;
  // A timer, not requestAnimationFrame: the panel must be right when coming back to the tab.
  setTimeout(() => { paintQueued = false; drawUploads(); }, 100);
}

function drawUploads() {
  const panel = $("upload-panel");
  const jobs = uploads.jobs;
  const saved = uploads.running ? [] : savedQueue().filter((s) => !jobs.some((j) => j.key === s.key));
  panel.hidden = !jobs.length && !saved.length;
  if (panel.hidden) return;
  const total = sum(jobs, "size") || 1;
  const sent = sum(jobs, "sent");
  const count = (state) => jobs.filter((j) => j.state === state).length;
  const failed = jobs.filter((j) => j.state === "failed");
  const finished = count("done") + count("skipped");
  const seconds = (Date.now() - uploads.started) / 1000;
  const speed = uploads.running && seconds > 3 ? (sent - uploads.startBytes) / seconds : 0;
  const left = total - sent - sum(failed, "size") + sum(failed, "sent");

  const head = el("div", "up-head");
  const title = jobs.length
    ? t(uploads.running ? "upTitle" : failed.length ? "upTitleFailed" : "upTitleDone", { i: finished, n: jobs.length })
    : t("upResumeTitle", { n: saved.length });
  head.append(el("strong", "", title));
  const toggle = el("button", "icon-btn");
  toggle.append(iconEl(uploads.open ? "down" : "up"));
  toggle.title = t(uploads.open ? "upHide" : "upShow");
  toggle.onclick = () => { uploads.open = !uploads.open; drawUploads(); };
  head.append(toggle);
  if (!uploads.running) {
    const close = el("button", "icon-btn");
    close.append(iconEl("close"));
    close.title = t("close");
    // Files not uploaded stay remembered: the panel then offers to choose them again.
    close.onclick = () => {
      if (!jobs.length) try { localStorage.removeItem(QUEUE_KEY); } catch { /* nothing to forget */ }
      uploads.jobs = [];
      drawUploads();
    };
    head.append(close);
  }
  const nodes = [head];

  if (jobs.length) {
    const bar = el("div", "bar");
    const fill = el("div", "bar-fill");
    fill.style.width = `${Math.min(100, (sent / total) * 100)}%`;
    bar.append(fill);
    const figures = [t("upSent", { sent: formatSize(sent), total: formatSize(total) })];
    if (uploads.running && left > 0) figures.push(t("upLeft", { left: formatSize(left) }));
    if (speed > 0) {
      figures.push(`${formatSize(speed)}/s`);
      figures.push(t("upEta", { time: duration(left / speed) }));
    }
    const chips = el("div", "up-chips");
    if (count("done")) chips.append(el("span", "up-chip ok", t("upDone", { n: count("done") })));
    if (count("skipped")) chips.append(el("span", "up-chip ok", t("upSkipped", { n: count("skipped") })));
    if (count("waiting") + count("uploading")) chips.append(el("span", "up-chip", t("upWaiting", { n: count("waiting") + count("uploading") })));
    if (failed.length) chips.append(el("span", "up-chip bad", t("upFailed", { n: failed.length })));
    nodes.push(bar, el("div", "up-figures", figures.join(" · ")), chips);
    if (uploads.status) nodes.push(el("div", "up-status", uploads.status));
  }

  if (uploads.open) {
    const list = el("div", "up-list");
    // Failed files first, then the one going up, then the rest (the last 150).
    const order = { failed: 0, uploading: 1, waiting: 2, done: 3, skipped: 3 };
    const rows = [...jobs].sort((a, b) => order[a.state] - order[b.state]).slice(0, 150);
    for (const job of rows) {
      const row = el("div", `up-row ${job.state}`);
      row.append(iconEl(UPLOAD_ICONS[job.state]));
      const text = el("div", "up-name");
      text.append(el("div", "", job.name));
      const sub = job.state === "failed" ? job.error
        : job.state === "skipped" ? t("upAlready")
          : job.state === "uploading" ? `${Math.floor((job.sent / (job.size || 1)) * 100)}% · ${formatSize(job.size)}`
            : formatSize(job.size);
      text.append(el("div", "card-sub", sub));
      row.append(text);
      list.append(row);
    }
    if (rows.length) nodes.push(list);
    if (saved.length) {
      nodes.push(el("p", "up-hint", t("upResumeText", { n: saved.length,
        size: formatSize(saved.reduce((n, s) => n + s.size, 0)) })));
    }
  }

  const actions = el("div", "up-actions");
  if (!uploads.running && failed.length) {
    const retry = el("button", "btn primary", t("upRetry"));
    retry.onclick = () => {
      for (const job of failed) Object.assign(job, { state: "waiting", error: "" });
      runUploads();
    };
    actions.append(retry);
  }
  if (!uploads.running && saved.length) {
    const pick = el("button", "btn primary", t("upPickAgain"));
    pick.onclick = () => $("file-input").click();
    const forget = el("button", "btn", t("upForget"));
    forget.onclick = () => { try { localStorage.removeItem(QUEUE_KEY); } catch { /* nothing */ } drawUploads(); };
    actions.append(pick, forget);
  }
  if (actions.children.length) nodes.push(actions);
  panel.classList.toggle("collapsed", !uploads.open);
  panel.replaceChildren(...nodes);
}

function duration(seconds) {
  if (!isFinite(seconds)) return "…";
  if (seconds < 60) return t("secondsShort", { n: Math.max(1, Math.round(seconds)) });
  if (seconds < 3600) return t("minutesShort", { n: Math.round(seconds / 60) });
  return t("hoursShort", { h: Math.floor(seconds / 3600), m: Math.round((seconds % 3600) / 60) });
}

drawUploads();  // an upload left unfinished last time

$("file-input").onchange = (e) => { upload([...e.target.files]); e.target.value = ""; };
$("folder-input").onchange = (e) => { upload([...e.target.files]); e.target.value = ""; };

// Dropped folders (and Mac apps, which are folders) go up whole, with their subfolders.
// The entries must be taken during the drop event itself, before anything is awaited.
async function droppedFiles(dataTransfer) {
  const entries = [...dataTransfer.items].filter((i) => i.kind === "file")
    .map((i) => (i.webkitGetAsEntry ? i.webkitGetAsEntry() : null));
  if (!entries.length || entries.some((e) => !e)) return [...dataTransfer.files];
  const out = [];
  const walk = async (entry, dir) => {
    if (entry.name.startsWith(".")) return;
    if (entry.isFile) {
      try { out.push({ file: await new Promise((ok, fail) => entry.file(ok, fail)), dir }); } catch { /* unreadable: skip */ }
      return;
    }
    const reader = entry.createReader();
    const inside = join(dir, entry.name);
    for (;;) {
      const batch = await new Promise((ok, fail) => reader.readEntries(ok, fail)).catch(() => []);
      if (!batch.length) break;
      for (const child of batch) await walk(child, inside);
    }
  };
  for (const entry of entries) await walk(entry, "");
  return out;
}
const main = $("main");
const draggingFiles = (e) => e.dataTransfer.types.includes("Files") && state.view !== "trash";
main.ondragover = (e) => {
  if (!draggingFiles(e)) return;
  e.preventDefault();
  if ($("setup").hidden) main.classList.add("dragging");
};
main.ondragleave = (e) => { if (!main.contains(e.relatedTarget)) main.classList.remove("dragging"); };
main.ondrop = (e) => {
  if (!draggingFiles(e)) return;
  e.preventDefault();
  main.classList.remove("dragging");
  if (!$("setup").hidden) return;
  const pending = droppedFiles(e.dataTransfer);
  setUploadStatus(t("upReadingFolder"));
  pending.then((files) => { setUploadStatus(""); upload(files); });
};

$("new-folder").onclick = async () => {
  const name = await askText(t("newFolderPrompt"));
  if (!name) return;
  try { await post("api/folders", { space: state.space, path: state.path, name }); render(); }
  catch (err) { showAlert(err.message); }
};

// --- Disk status and setup wizard --------------------------------------------

let lastDiskState = null;

async function loadStatus() {
  try {
    const { disk, usage, new_disks: newDisks, alerts } = await api("api/status");
    lastDiskState = disk;
    showDiskBanner(newDisks || [], alerts || []);
    showSetup(disk !== "mounted", disk);
    if (disk !== "mounted") {
      $("disk-label").textContent = t(disk === "missing" ? "diskMissing" : disk === "ejected" ? "diskEjectedShort" : "diskNone");
      $("disk-bar").style.width = "0";
      return false;
    }
    $("disk-label").textContent = t("diskFree", { free: formatSize(usage.free), total: formatSize(usage.total) });
    $("disk-bar").style.width = `${fullness(usage) * 100}%`;
    return true;
  } catch {
    return false;
  }
}

const FS_NAMES = { ext4: "ext4", exfat: "exFAT", ntfs: "NTFS", vfat: "FAT32", apfs: "APFS (Mac)", hfsplus: "Mac OS (HFS+)",
  btrfs: "Btrfs", xfs: "XFS", ext3: "ext3", ext2: "ext2" };

function showSetup(visible, disk) {
  $("setup").hidden = !visible;
  for (const id of ["gallery", "files", "crumbs", "topbar", "home", "disks", "collections", "cleanup", "chips"]) $(id).hidden = visible;
  if (visible) showEmpty(null);
  if (!visible) return;
  if (disk === "ejected") {
    // The NAS disk was ejected on purpose: everything pauses until it is reactivated.
    $("disk-list").innerHTML = "";
    $("disk-refresh").hidden = true;
    $("setup").querySelector("h1").textContent = t("nasEjectedTitle");
    const admin = state.user && state.user.is_admin;
    $("setup-lead").textContent = t(admin ? "nasEjected" : "nasEjectedUser");
    if (admin) {
      const again = el("button", "btn primary", t("reactivate"));
      again.onclick = () => diskAction(t("confirmReactivate"), () => post("api/disks/reactivate", {}));
      $("disk-list").append(again);
    }
    return;
  }
  $("setup").querySelector("h1").textContent = t("setupTitle");
  $("disk-refresh").hidden = false;
  if (!state.user || !state.user.is_admin) {
    $("setup-lead").textContent = t("setupNoAdmin");
    $("disk-list").innerHTML = "";
    $("disk-refresh").hidden = true;
    return;
  }
  if (disk === "uninitialized") {
    // The chosen NAS disk is brand new (no filesystem): preparing it is the user's call.
    $("setup-lead").textContent = t("nasNeedsInit");
    const init = el("button", "btn danger", t("initialize"));
    init.onclick = () => askInitialize({ model: t("roleNas") }, { role: "nas", size: 0 });
    $("disk-list").replaceChildren(init);
    return;
  }
  $("setup-lead").textContent = t(disk === "missing" ? "nasUnplugged" : "setupLead");
  loadNasCandidates();
}

// No NAS disk (unplugged, or never set): plugging it back is enough, or pick another
// disk to be the NAS disk, used as it is.
async function loadNasCandidates() {
  const list = $("disk-list");
  list.replaceChildren(el("p", "lead", t("searchingDisks")));
  let info;
  try {
    info = await api("api/disks/overview");
  } catch {
    return loadDisks();  // the classic setup (protection mode off)
  }
  list.replaceChildren();
  // The chosen NAS disk didn't open: say why, and offer the others below.
  if (info.nas_error) list.append(el("p", "notice", t("nasMountFailed", { error: info.nas_error })));
  for (const disk of info.disks) {
    for (const part of disk.partitions) {
      // The data partition only: never the small service one a Mac or Windows adds.
      if (part.role !== "free" || !part.id || part.service) continue;
      const card = el("div", "disk-item");
      const badge = el("div", "disk-icon");
      badge.append(iconEl("disk"));
      const text = el("div", "disk-info");
      text.append(el("div", "disk-title", disk.model),
        el("div", "disk-sub", [part.label, FS_NAMES[part.fstype] || part.fstype, formatSize(part.size)].filter(Boolean).join(" · ")));
      const use = el("button", "btn primary", t("useAsNas"));
      use.onclick = () => diskAction(t("confirmUseAsNas", { name: disk.model }), () => post("api/disks/role", { id: part.id, role: "nas" }));
      text.append(use);
      card.append(badge, text);
      list.append(card);
    }
  }
  if (!list.children.length) list.append(el("p", "lead", t("diskNotListed")));
  // The classic setup needs every disk readable: only offered with protection mode off.
  try {
    const { disks: all } = await api("api/disks");
    if (all.length && all.every((d) => d.accessible)) {
      const more = el("button", "btn link subtle", t("moreOptions"));
      more.onclick = loadDisks;
      list.append(more);
    }
  } catch { /* not offered */ }
}

// "New disk connected": the user decides what it is for.
function showDiskBanner(newDisks, alerts = []) {
  const banner = $("disk-banner");
  banner.hidden = !newDisks.length && !alerts.length;
  banner.replaceChildren();
  // A disk that may be failing, a backup that didn't work: on top, until "Got it".
  for (const alert of alerts) {
    const row = el("div", `disk-banner-row alert-${alert.level}`);
    row.append(iconEl("warn"), el("span", "", alert.message));
    const look = el("button", "btn primary", t("alertSee"));
    look.onclick = () => go("personal", alert.key.startsWith("backup") ? "home" : "disks");
    const ok = el("button", "btn", t("alertGotIt"));
    ok.onclick = async () => { await post("api/alerts/seen", { key: alert.key }); loadStatus(); };
    const actions = el("div", "alert-actions");
    actions.append(look, ok);
    row.append(actions);
    banner.append(row);
  }
  for (const disk of newDisks) {
    const row = el("div", "disk-banner-row");
    row.append(iconEl("disk"), el("span", "", t("newDiskBanner", { name: disk.name })));
    const choose = el("button", "btn primary", t("chooseUse"));
    choose.onclick = () => go("personal", "disks");
    const later = el("button", "btn", t("notNow"));
    later.onclick = async () => { await post("api/disks/dismiss", { id: disk.id }); loadStatus(); };
    row.append(choose, later);
    banner.append(row);
  }
}

// Plug and play: notice disks coming and going without reloading the page.
setInterval(async () => {
  if (!$("viewer").hidden) return;
  try {
    const { disk, new_disks: newDisks, alerts } = await api("api/status");
    showDiskBanner(newDisks || [], alerts || []);
    if (disk === lastDiskState) return;
    if (disk === "mounted" && lastDiskState !== null) return location.reload();  // the NAS is back
    loadStatus();
  } catch { /* restarting: try again at the next tick */ }
}, 10000);

async function loadDisks() {
  const list = $("disk-list");
  list.replaceChildren(el("p", "lead", t("searchingDisks")));
  try {
    const { disks } = await api("api/disks");
    list.innerHTML = "";
    if (disks.some((d) => !d.accessible)) {
      list.append(el("p", "notice", t("protectionNotice")));
    }
    if (!disks.length) list.append(el("p", "lead", t("noDisks")));
    for (const disk of disks) list.append(diskItem(disk));
  } catch (err) {
    list.replaceChildren(el("p", "lead", err.message));
  }
}

function diskItem(disk) {
  const card = el("div", "disk-item");
  const badge = el("div", "disk-icon");
  badge.append(iconEl("disk"));
  const info = el("div", "disk-info");
  const kind = [disk.transport, disk.removable ? t("removable") : ""].filter(Boolean).join(" · ");
  info.append(el("div", "disk-title", disk.model), el("div", "disk-sub", [formatSize(disk.size), kind, disk.path].filter(Boolean).join(" · ")));
  card.append(badge, info);

  if (!disk.accessible) {
    info.append(el("div", "disk-sub", t("diskLocked")));
    return card;
  }
  for (const part of disk.partitions) {
    const row = el("div", "part-row");
    const desc = [part.label || t("unnamed"), FS_NAMES[part.fstype] || part.fstype || t("unformatted"), formatSize(part.size)].join(" · ");
    row.append(el("span", "", desc));
    if (part.usable) {
      const use = el("button", "btn primary", t("useAsIs"));
      use.title = t("useAsIsTitle");
      use.onclick = () => runDiskAction(use, "api/disks/use", { uuid: part.uuid });
      row.append(use);
    } else {
      row.append(el("span", "disk-sub", t("unsupported")));
    }
    info.append(row);
  }
  const actions = el("div", "disk-actions");
  const format = el("button", disk.partitions.some((p) => p.usable) ? "btn link" : "btn danger",
    t(disk.partitions.length ? "eraseAndFormat" : "prepareDisk"));
  format.onclick = () => askFormat(disk, format);
  actions.append(format);
  info.append(actions);
  return card;
}

async function runDiskAction(button, url, fields) {
  document.querySelectorAll(".disk-item button").forEach((b) => (b.disabled = true));
  button.textContent = t("wait");
  try {
    await post(url, fields);
    if (await loadStatus()) render();
  } catch (err) {
    showAlert(err.message);
    loadDisks();
  }
}

function askFormat(disk, button) {
  const dialog = $("format-dialog");
  const name = el("span", "", `${disk.model} (${formatSize(disk.size)})`).innerHTML;
  $("format-text").innerHTML = t("formatText", { name });
  $("format-word").innerHTML = t("formatConfirm", { word: t("formatWord") });
  $("format-confirm").value = "";
  dialog.onclose = () => {
    // The user types the word in their own language; the server always wants "FORMAT".
    const typed = $("format-confirm").value.trim().toUpperCase();
    if (dialog.returnValue === "ok") {
      runDiskAction(button, "api/disks/format", { path: disk.path, confirm: typed === t("formatWord") ? "FORMAT" : typed });
    }
  };
  dialog.showModal();
}

// The same list the setup screen shows (the classic one only works with protection mode off).
$("disk-refresh").onclick = loadNasCandidates;

document.querySelectorAll("#layout-switch button").forEach((button) => {
  button.onclick = () => {
    state.layout = button.dataset.layout;
    try { localStorage.setItem("nas-layout", state.layout); } catch { /* private window: not remembered */ }
    render();
  };
});

// --- Start --------------------------------------------------------------------

translatePage();
document.querySelectorAll(".nav-item").forEach((btn) => {
  btn.onclick = () => go(btn.dataset.space, btn.dataset.view);
});
paintIcons();
useHomeAssistantIcon();

api("api/me")
  .then((u) => {
    state.user = u;
    document.querySelectorAll(".nav-admin").forEach((node) => { node.hidden = !u.is_admin; });
    paintPhoneNav();
    paintTabEdges();
    const avatar = avatarEl("avatar", u.display_name);
    $("user").append(avatar, el("span", "", u.display_name));
  })
  .catch(() => {})
  .finally(async () => {
    if (await loadStatus()) go("personal", "home");
  });
api("api/immich").then((info) => { state.immich = state.immich || info; paintPhoneNav(); }).catch(() => {});
