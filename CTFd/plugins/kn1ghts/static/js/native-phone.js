// Loaded through the native CTFd plugin script registry.
(() => {
  const base = new URL(".", document.currentScript.src);
  const navigation = document.querySelector("#base-navbars");
  const navbar = navigation?.closest(".navbar-expand-md");
  if (navbar) {
    const stylesheet = document.createElement("link");
    stylesheet.rel = "stylesheet";
    stylesheet.href = new URL("../css/native-navigation.css", base).href;
    document.head.append(stylesheet);
    navbar.classList.replace("navbar-expand-md", "navbar-expand-xxl");
    navbar.classList.add("kn-native-navbar");

    const brand = navbar.querySelector(".navbar-brand");
    if (brand.textContent.trim()) brand.title = brand.textContent.trim();
    for (const control of navbar.querySelectorAll(
      ".theme-switch, .dropdown-toggle",
    )) {
      const label = control.textContent.trim();
      if (label) control.setAttribute("aria-label", label);
    }
    for (const tooltip of navbar.querySelectorAll(
      'a.nav-link [data-bs-toggle="tooltip"]',
    )) {
      const label =
        tooltip.getAttribute("title") || tooltip.dataset.bsOriginalTitle;
      if (label) tooltip.closest("a").setAttribute("aria-label", label);
    }
    const toggle = navbar.querySelector(".navbar-toggler");
    navbar.addEventListener("keydown", (event) => {
      if (
        event.key !== "Escape" ||
        event.defaultPrevented ||
        event.target.closest(".dropdown-menu.show") ||
        navbar.querySelector(".dropdown-menu.show") ||
        toggle.getAttribute("aria-expanded") !== "true" ||
        !toggle.getClientRects().length
      )
        return;
      event.preventDefault();
      toggle.click();
      toggle.focus();
    });
  }
  const main = document.querySelector('main[role="main"]');
  if (!main) return;
  const urlRoot = window.init?.urlRoot || "";
  if (navbar && location.pathname === urlRoot + "/teams") {
    main.dataset.knNativeTeamDirectory = "";
    const search = main.querySelector('form[method="GET"]');
    const label = search?.querySelector('input[name="q"]')?.placeholder;
    const submit = search?.querySelector('button[type="submit"]');
    if (label && submit) submit.setAttribute("aria-label", label);
  }
  const isStaff =
    navbar &&
    [...navbar.querySelectorAll("a")].some(
      (link) => link.pathname === urlRoot + "/admin",
    );
  if (navbar && !isStaff) {
    const graphs = main.querySelector(
      '[x-data="TeamGraphs"], [x-data="UserGraphs"]',
    );
    if (graphs) {
      // The event deliberately blocks the native aggregate history endpoints.
      const fallback = document.createElement("p");
      fallback.className = "text-secondary my-3";
      fallback.textContent = "Solve history charts are unavailable.";
      const scoreboardLink = [...navbar.querySelectorAll("a")].find(
        (link) => link.pathname === urlRoot + "/scoreboard",
      );
      if (scoreboardLink) {
        const link = document.createElement("a");
        link.href = scoreboardLink.href;
        link.textContent = scoreboardLink.textContent.trim();
        fallback.append(" ", link);
      }
      graphs.replaceWith(fallback);
    }
  }
  const scoreboard = main.querySelector("#scoreboard");
  const challenges = main.querySelector("#challenge-window");
  if (scoreboard || challenges) {
    import(new URL("bootstrap.js", base))
      .then(({ mountNativeEvent }) =>
        mountNativeEvent(main, window.init?.urlRoot || "", Boolean(challenges)),
      )
      .catch(() => {});
  }
  if (scoreboard) {
    import(new URL("standings.js", base))
      .then(({ mountNativeStandings }) => mountNativeStandings(scoreboard))
      .catch(() => {});
  }
  if (!window.init?.userId || !window.init.teamId) return;
  if (scoreboard || challenges) {
    import(new URL("outro.js", base))
      .then(({ mountNativeCompletion }) =>
        mountNativeCompletion(main, window.init.urlRoot || ""),
      )
      .catch(() => {});
  }
  Promise.all([
    import(new URL("case-api.js", base)),
    import(new URL("notifications.js", base)),
  ])
    .then(([{ caseRequest }, { renderUnread, watchAnnouncements }]) => {
      const item = document.createElement("div");
      item.className = "container pt-2 text-end";
      item.hidden = true;
      item.dataset.nativePhone = "";
      const link = document.createElement("a");
      link.className = "btn btn-outline-secondary py-2 lh-lg";
      link.href = (window.init.urlRoot || "") + "/kn1ghts/#phone/inbox";
      link.append("Spy phone ");
      const badge = document.createElement("span");
      badge.className = "badge rounded-pill bg-warning text-dark";
      badge.hidden = true;
      link.append(badge);
      item.append(link);
      const heading = main.querySelector(":scope > .jumbotron");
      if (heading) heading.after(item);
      else main.append(item);

      watchAnnouncements(async () => {
        try {
          const inbox = await caseRequest("announcements?limit=1");
          renderUnread([badge], inbox.unread_count);
          item.hidden = false;
          return true;
        } catch (error) {
          if (error.status === 401 || error.status === 403) {
            renderUnread([badge], 0);
            item.hidden = true;
          }
          return false;
        }
      })();
    })
    .catch(() => {
      // The native navigation remains usable if the optional extension cannot load.
    });
})();
