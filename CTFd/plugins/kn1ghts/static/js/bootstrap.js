import { realAdapter } from "./api.js";
import { showCountdown } from "./countdown.js";

export function mountBootstrap(container, adapter) {
  const status = container.querySelector("[data-status]");
  const retry = container.querySelector("[data-retry]");
  const parts = container.querySelectorAll("[data-countdown], [data-opening]");
  let stopCountdown = () => {};

  async function load({ returnFocus = false, refreshAtZero = true } = {}) {
    stopCountdown();
    for (const part of parts) part.hidden = true;
    status.textContent = "Loading event status…";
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
      } else if (parts.length) {
        stopCountdown = showCountdown(container, event, () => {
          if (refreshAtZero) {
            // At most one automatic refresh for this countdown. The server may
            // still report upcoming, in which case a manual refresh is offered.
            queueMicrotask(() => load({ refreshAtZero: false }));
          } else {
            retry.textContent = "Refresh event status";
            retry.hidden = false;
          }
        });
      } else {
        status.textContent = "";
      }
    } catch (error) {
      status.textContent =
        error.status === 401 || error.status === 403
          ? "Your session could not be verified. Sign in and try again."
          : "Event status could not be loaded.";
      retry.hidden = false;
    } finally {
      container.setAttribute("aria-busy", "false");
    }
  }

  retry.addEventListener("click", () => load({ returnFocus: true }));
  return load();
}

for (const container of document.querySelectorAll("[data-bootstrap]")) {
  mountBootstrap(container, realAdapter);
}
