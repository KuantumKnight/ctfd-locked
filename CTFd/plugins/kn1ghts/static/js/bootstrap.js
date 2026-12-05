import { realAdapter } from "./api.js";
import { showCountdown } from "./countdown.js";

export function eventLabel(event) {
  if (event.state === "upcoming") return "EVENT OPENS IN";
  if (event.state === "open") return "EVENT OPEN";
  if (event.close_status === "pending")
    return "EVENT CLOSED · Standings are provisional";
  if (event.close_status === "finalized")
    return "EVENT CLOSED · Final standings are official";
  return "EVENT CLOSED";
}

export function mountBootstrap(container, adapter, { onState } = {}) {
  const status = container.querySelector("[data-status]");
  const retry = container.querySelector("[data-retry]");
  const parts = container.querySelectorAll("[data-countdown], [data-opening]");
  let stopCountdown = () => {};
  let timer;
  let busy = false;
  let confirmed;

  async function load({ returnFocus = false, refreshAtZero = true } = {}) {
    if (busy) return;
    busy = true;
    clearTimeout(timer);
    stopCountdown();
    for (const part of parts) part.hidden = true;
    if (!confirmed) status.textContent = "Loading event status…";
    status.tabIndex = -1;
    container.setAttribute("aria-busy", "true");
    if (returnFocus) status.focus();
    retry.hidden = true;
    retry.textContent = "Retry";
    try {
      const { event } = await adapter.bootstrap({
        signal: AbortSignal.timeout(8000),
      });
      if (!event) {
        status.textContent = "No event timing is available.";
        onState?.(confirmed, true);
      } else {
        confirmed = event;
        status.textContent = eventLabel(event);
        onState?.(event, false);
        const afterTimer = () => {
          if (refreshAtZero) {
            // Keep the confirmed state until the server reports the transition.
            queueMicrotask(() => load({ refreshAtZero: false }));
          } else {
            retry.textContent = "Refresh event status";
            retry.hidden = false;
            timer = setTimeout(load, 5000);
          }
        };
        if (event.state === "upcoming" && parts.length) {
          stopCountdown = showCountdown(container, event, afterTimer);
        } else if (event.state !== "ended") {
          const boundary =
            event.state === "upcoming" ? event.start_at : event.end_at;
          const remaining = Date.parse(boundary) - Date.parse(event.server_now);
          if (boundary && remaining <= 0) afterTimer();
          else
            timer = setTimeout(
              load,
              boundary ? Math.min(60000, remaining) : 60000,
            );
        } else if (event.close_status === "pending") {
          timer = setTimeout(load, 3000);
        }
      }
    } catch (error) {
      status.textContent = [401, 403].includes(error.status)
        ? "Your session could not be verified. Sign in and try again."
        : confirmed
          ? eventLabel(confirmed) + " · Update unavailable."
          : "Event status could not be loaded.";
      onState?.(confirmed, true);
      retry.hidden = false;
    } finally {
      busy = false;
      container.setAttribute("aria-busy", "false");
    }
  }

  retry.addEventListener("click", () => void load({ returnFocus: true }));
  window.addEventListener("online", () => void load());
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) void load();
  });
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) void load();
  });
  document.addEventListener("kn1ghts:event-refresh", () => void load());
  return load();
}

function publishState(event, stale) {
  const room = document.querySelector("[data-room-event]");
  if (room) {
    room.dataset.eventState = event?.state || "";
    room.hidden = !event && !stale;
    room.querySelector("[data-room-event-label]").textContent =
      (event ? eventLabel(event) : "Event status unavailable") +
      (event && stale ? " · Update unavailable" : "");
    room.querySelector("[data-event-restrictions]").hidden =
      event?.state !== "ended";
    room.querySelector("button").hidden = !stale;
  }
  document.dispatchEvent(
    new CustomEvent("kn1ghts:event-state", { detail: event }),
  );
}

export function mountNativeEvent(main, urlRoot, challenges) {
  const panel = document.createElement("section");
  panel.className = "container my-3";
  panel.dataset.nativeEvent = "";
  const status = document.createElement("p");
  status.setAttribute("role", "status");
  status.dataset.status = "";
  const retry = document.createElement("button");
  retry.className = "btn btn-outline-secondary";
  retry.type = "button";
  retry.dataset.retry = "";
  const restriction = document.createElement("p");
  restriction.textContent =
    "Submissions and private challenge resources are closed.";
  restriction.hidden = true;
  const clock = document.createElement("output");
  clock.dataset.countdown = "";
  clock.setAttribute("role", "timer");
  clock.setAttribute("aria-live", "off");
  const opening = document.createElement("time");
  opening.className = "ms-2";
  opening.dataset.opening = "";
  clock.hidden = opening.hidden = retry.hidden = true;
  panel.append(status, clock, opening, restriction, retry);
  const heading = main.querySelector(":scope > .jumbotron");
  if (heading) heading.after(panel);
  else main.prepend(panel);
  let closed = false;
  const challengeWindow = main.querySelector("#challenge-window");
  function disableSubmission() {
    if (!closed) return;
    for (const control of challengeWindow.querySelectorAll(
      "#challenge-input, #challenge-submit",
    ))
      control.disabled = true;
  }
  if (challengeWindow) {
    new MutationObserver(disableSubmission).observe(challengeWindow, {
      childList: true,
      subtree: true,
    });
  }
  return mountBootstrap(
    panel,
    {
      bootstrap: (options) => realAdapter.bootstrap({ ...options, urlRoot }),
    },
    {
      onState(event) {
        closed = Boolean(challengeWindow) && event?.state === "ended";
        restriction.hidden = !closed || !challenges;
        disableSubmission();
      },
    },
  );
}

for (const container of document.querySelectorAll("[data-bootstrap]")) {
  mountBootstrap(container, realAdapter, { onState: publishState });
  window.addEventListener("hashchange", () =>
    document.dispatchEvent(new Event("kn1ghts:event-refresh")),
  );
}

document
  .querySelector("[data-room-event] button")
  ?.addEventListener("click", () =>
    document.dispatchEvent(new Event("kn1ghts:event-refresh")),
  );
