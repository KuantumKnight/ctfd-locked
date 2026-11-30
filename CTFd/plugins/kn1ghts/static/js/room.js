const views = new Map(
  Array.from(document.querySelectorAll("[data-room-view]"), (view) => [
    view.dataset.roomView,
    view,
  ]),
);
const nav = document.querySelectorAll("[data-nav]");
const art = document.querySelector("[data-scene-art]");
const sourceLinks = new Map();
let current;

function showRoute({ focus = false } = {}) {
  const hash = location.hash.slice(1);
  if (hash === "room-content") return;
  const next = views.has(hash) ? hash : "room";
  const restore = next === "room" ? sourceLinks.get(current) : null;
  for (const [key, view] of views) view.hidden = next !== key;
  for (const link of nav) {
    if (link.dataset.nav === next) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  if (focus || next !== "room") {
    (restore ?? views.get(next).querySelector("h1")).focus();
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
  if (event.key === "Escape" && current !== "room") location.hash = "room";
});

window.addEventListener("hashchange", () => showRoute({ focus: true }));
function handleArtFailure() {
  art.closest("[data-scene]").setAttribute("data-art-failed", "");
}
art.addEventListener("error", handleArtFailure);
if (art.complete && !art.naturalWidth) handleArtFailure();
showRoute();
