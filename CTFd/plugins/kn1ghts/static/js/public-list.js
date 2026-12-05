import { caseRequest } from "./case-api.js";

export function node(tag, content = "") {
  const element = document.createElement(tag);
  element.textContent = content;
  return element;
}

export function action(text) {
  const button = node("button", text);
  button.type = "button";
  button.className = "action";
  return button;
}

export function publicList(
  root,
  endpoint,
  { render, empty, urlRoot = "", matches = () => true, onError = () => {} },
) {
  const controls = node("div");
  controls.className = "kn-list-actions";
  const refresh = action("Refresh");
  const more = action("Load more");
  const status = node("p");
  status.setAttribute("role", "status");
  status.tabIndex = -1;
  const results = node("div");
  controls.append(refresh, more);
  root.append(controls, status, results);
  more.hidden = true;
  let next = null;
  let first;
  let rows = [];
  let busy = false;
  let retryMore = false;

  async function request(cursor) {
    const query = new URLSearchParams({ limit: "25" });
    if (cursor !== null) query.set("cursor", cursor);
    return caseRequest(endpoint + "?" + query, { urlRoot });
  }

  async function load(append = false) {
    if (busy) return false;
    busy = true;
    const focused = document.activeElement;
    refresh.disabled = more.disabled = true;
    results.setAttribute("aria-busy", "true");
    status.textContent = "Loading…";
    let restarted = false;
    try {
      let data;
      if (append && next !== null) {
        try {
          data = await request(next);
          restarted = !matches(first, data);
        } catch (error) {
          if (error.code !== "stale_cursor") throw error;
          restarted = true;
        }
      }
      if (restarted || !data) data = await request(null);
      if (!append || restarted) {
        first = data;
        rows = [];
      }
      rows = rows.concat(data.items);
      next = data.next_cursor;
      more.hidden = next === null;
      refresh.textContent = "Refresh";
      retryMore = false;
      render(results, rows, first);
      status.textContent = restarted
        ? "The list changed. Showing the refreshed first page."
        : rows.length
          ? rows.length + " shown."
          : empty;
      return true;
    } catch (error) {
      if (restarted || [401, 403].includes(error.status)) {
        results.replaceChildren();
        first = undefined;
        rows = [];
        next = null;
        more.hidden = true;
      }
      retryMore = append && next !== null;
      refresh.textContent = "Retry";
      status.textContent = [401, 403].includes(error.status)
        ? "This list is unavailable for your account."
        : "Could not load the list. Try again.";
      onError(error);
      return false;
    } finally {
      busy = false;
      refresh.disabled = more.disabled = false;
      results.setAttribute("aria-busy", "false");
      if (
        [more, refresh].includes(focused) &&
        document.activeElement === document.body
      ) {
        (focused.hidden ? status : focused).focus();
      }
    }
  }

  refresh.addEventListener("click", () => load(retryMore));
  more.addEventListener("click", () => load(true));
  return { load };
}
