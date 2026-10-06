(() => {
  async function update() {
    const link = [...document.querySelectorAll("a")].find((a) =>
      a.pathname.endsWith("/admin/locked"),
    );
    if (!link) return;
    try {
      const response = await fetch(
        window.init.urlRoot + "/api/v1/locked/admin/summary",
      );
      if (!response.ok) return;
      const count = (await response.json()).data.open;
      let badge = link.querySelector("[data-locked-badge]");
      if (!badge) {
        badge = document.createElement("span");
        badge.dataset.lockedBadge = "";
        badge.className = "badge badge-danger ml-1";
        link.append(badge);
      }
      badge.textContent = count;
      badge.hidden = !count;
      badge.setAttribute("aria-label", `${count} incidents awaiting review`);
    } catch (_) {
      /* The dashboard exposes health failures. */
    }
  }
  document.addEventListener("DOMContentLoaded", update);
  setInterval(update, 15000);
})();
