// Loaded through the native CTFd plugin script registry.
(() => {
  const main = document.querySelector('main[role="main"]');
  if (!main) return;
  const base = new URL(".", document.currentScript.src);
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
