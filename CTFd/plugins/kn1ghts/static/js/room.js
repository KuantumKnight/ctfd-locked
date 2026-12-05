const views = new Map(
  Array.from(document.querySelectorAll("[data-room-view]"), (view) => [
    view.dataset.roomView,
    view,
  ]),
);
const nav = document.querySelectorAll("[data-room-nav] [data-nav]");
const masthead = document.querySelector("[data-room-nav]");
const shell = document.querySelector("[data-room-shell]");
const art = document.querySelector("[data-scene-art]");
const sourceLinks = new Map();
let dossierModule;
let phoneModule;
let standingsModule;
let boardModule;
let current;

function preparePhone() {
  const phone = views.get("phone");
  if (!phone?.hasAttribute("data-phone") || phoneModule) return;
  phoneModule = import("./notifications.js").catch(() => {
    const status = phone.querySelector("[data-phone-status]");
    status.textContent = "The spy phone could not load. Refresh to try again.";
  });
}

function prepareDossier(view) {
  const status = view.querySelector("[data-case-status]");
  if (!status || dossierModule) return;
  status.textContent = "Loading case files…";
  dossierModule = import("./missions.js").catch(() => {
    status.textContent =
      "Case files could not be loaded. Refresh to try again.";
    view
      .querySelector("[data-refresh-cases]")
      .addEventListener("click", () => location.reload(), { once: true });
  });
}

function showRoute({ focus = false } = {}) {
  const hash = location.hash.slice(1);
  if (hash === "main") return;
  const route = hash.startsWith("missions/")
    ? "missions"
    : hash === "phone/inbox"
      ? "phone"
      : hash;
  const next = views.has(route) ? route : "landing";
  const inRoom = next !== "landing";
  masthead.hidden = !inRoom;
  shell.hidden = !inRoom;
  const restore =
    next === "room" && current !== "landing" ? sourceLinks.get(current) : null;
  for (const [key, view] of views) view.hidden = next !== key;
  if (inRoom) preparePhone();
  if (next === "missions") prepareDossier(views.get(next));
  if (next === "board" && !boardModule) {
    const board = views.get(next);
    boardModule = import("./board.js")
      .then(({ mountBoard }) => mountBoard(board))
      .catch(() => {
        board.querySelector("[data-wanted-posters]").textContent =
          "The board could not load. Refresh the page to try again.";
      });
  }
  if (next === "standings" && !standingsModule) {
    const result = views.get(next).querySelector("[data-standings-table]");
    standingsModule = import("./standings.js")
      .then(({ mountStandings }) => mountStandings(result).load())
      .catch(() => {
        result.textContent =
          "Standings could not load. Refresh the page to try again.";
      });
  }
  for (const link of nav) {
    if (link.dataset.nav === next) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  if (next !== current && (focus || inRoom)) {
    const target = restore?.getClientRects().length
      ? restore
      : views.get(next).querySelector("h1");
    target.focus();
  }
  current = next;
}

document.addEventListener("click", (event) => {
  const link = event.target.closest("a");
  if (!link || !link.matches(".hotspot, [data-nav]")) return;
  const destination = link.hash.slice(1);
  if (destination !== "room") sourceLinks.set(destination, link);
});

document.addEventListener("keydown", (event) => {
  if (
    event.key === "Escape" &&
    !event.defaultPrevented &&
    !document.querySelector("dialog[open]") &&
    current &&
    !["landing", "room"].includes(current)
  ) {
    const phone = views.get("phone");
    if (current === "phone" && phone.hasAttribute("data-native")) {
      location.assign(phone.dataset.nativeUrl);
    } else location.hash = "room";
  }
});

window.addEventListener("hashchange", () => showRoute({ focus: true }));
function handleArtFailure() {
  art.closest("[data-scene]").setAttribute("data-art-failed", "");
}
art.addEventListener("error", handleArtFailure);
if (art.complete && !art.naturalWidth) handleArtFailure();
showRoute();
