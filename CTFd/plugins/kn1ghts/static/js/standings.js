import { caseRequest } from "./case-api.js";
import { node, publicList } from "./public-list.js";

const states = {
  live: "Live standings",
  frozen: "Frozen standings",
  released: "Standings released",
  closing: "Provisional standings",
  final: "Final standings",
};
const transitions = {
  unfreeze: "Release standings",
  finalize: "Finalize standings",
};
const ist = new Intl.DateTimeFormat("en-IN", {
  timeZone: "Asia/Kolkata",
  dateStyle: "medium",
  timeStyle: "medium",
});

export function mountStandings(
  root,
  { staff = false, native = false, urlRoot = "", onData, onError } = {},
) {
  if (native) root.classList.add("card", "card-body", "my-3");
  else root.classList.add("kn-standings");
  let closingTimer;
  const list = publicList(root, staff ? "staff/standings" : "standings", {
    urlRoot,
    empty: "No teams are ranked yet.",
    matches: (first, page) =>
      first.state === page.state &&
      first.version === page.version &&
      first.frozen === page.frozen,
    onError(error) {
      clearTimeout(closingTimer);
      onError?.(error);
    },
    render(container, rows, snapshot) {
      const metadata = node("div");
      metadata.className = native
        ? "d-flex flex-wrap align-items-center gap-2 mb-2"
        : "kn-snapshot";
      const badge = node("strong", states[snapshot.state] || "Standings");
      badge.className = native ? "badge text-bg-secondary" : "kn-state";
      metadata.append(badge);
      if (!staff) {
        clearTimeout(closingTimer);
        if (snapshot.state === "closing") {
          metadata.append(node("span", "Final scores are being verified."));
          closingTimer = setTimeout(() => list.load(), 3000);
        }
      }
      if (staff) metadata.append(node("span", "Staff live scores"));
      if (snapshot.frozen && snapshot.state === "final")
        metadata.append(node("span", "Final snapshot is fixed"));
      if (
        snapshot.snapshot_at &&
        Number.isFinite(Date.parse(snapshot.snapshot_at))
      ) {
        const time = node(
          "time",
          ist.format(new Date(snapshot.snapshot_at)) + " IST",
        );
        time.dateTime = snapshot.snapshot_at;
        metadata.append(node("span", "Snapshot "), time);
      }
      const table = node("table");
      if (native) table.className = "table table-striped align-middle";
      const caption = node(
        "caption",
        staff ? "Live staff rankings" : "Public team rankings",
      );
      const heading = table.createTHead().insertRow();
      for (const label of ["Rank", "Team", "Score"]) {
        const header = node("th", label);
        header.scope = "col";
        if (native && label !== "Team") header.className = "text-nowrap";
        heading.append(header);
      }
      const body = table.createTBody();
      for (const item of rows) {
        const row = body.insertRow();
        const rank = row.insertCell();
        rank.textContent = item.rank;
        const team = node("th", item.name);
        team.scope = "row";
        row.append(team);
        const score = row.insertCell();
        score.textContent = item.score;
        if (native) {
          rank.className = score.className = "text-nowrap";
          team.className = "text-break";
        }
      }
      table.prepend(caption);
      container.replaceChildren(metadata);
      if (rows.length) container.append(table);
      onData?.(snapshot);
    },
  });
  if (native) {
    const controls = root.querySelector(".kn-list-actions");
    controls.classList.add("d-flex", "flex-wrap", "gap-2", "mb-2");
    for (const button of controls.querySelectorAll("button"))
      button.className = "btn btn-outline-secondary py-2 lh-lg";
  }
  if (!staff) {
    window.addEventListener("online", () => void list.load());
    document.addEventListener("kn1ghts:event-state", (event) => {
      if (event.detail?.state === "ended" && root.getClientRects().length)
        void list.load();
    });
  }
  return list;
}

export function mountNativeStandings(scoreboard) {
  const root = node("section");
  root.dataset.nativeStandings = "";
  root.setAttribute("aria-label", "Public standings");
  scoreboard.before(root);
  const existing = node("details");
  const summary = node("summary", "CTFd scoreboard views and team profiles");
  summary.className = "py-3";
  existing.append(summary);
  let mounted = false;
  const list = mountStandings(root, {
    native: true,
    urlRoot: window.init?.urlRoot || "",
    onData() {
      if (mounted) return;
      scoreboard.before(existing);
      existing.append(scoreboard);
      mounted = true;
    },
    onError(error) {
      if ([401, 403].includes(error.status)) existing.open = false;
    },
  });
  list.load();
}

function mountStaff(root) {
  const opening = root.querySelector("[data-load-staff-standings]");
  const table = root.querySelector("[data-staff-standings-table]");
  const form = root.querySelector("[data-standings-command]");
  const report = root.querySelector("[data-standings-command-status]");
  const action = form.elements.action;
  const reason = form.elements.reason;
  const submit = form.querySelector("button");
  const nonce = root.closest("[data-wave-console]").dataset.nonce;
  let snapshot;
  let posting = false;

  const list = mountStandings(table, {
    staff: true,
    onData(data) {
      snapshot = data;
      const options =
        data.version == null || data.state === "final"
          ? []
          : data.state === "frozen"
            ? ["unfreeze", "finalize"]
            : ["finalize"];
      const selected = action.value;
      action.replaceChildren(
        ...options.map((key) => new Option(transitions[key], key)),
      );
      if (options.includes(selected)) action.value = selected;
      form.hidden = !options.length;
    },
    onError() {
      snapshot = undefined;
      form.hidden = true;
    },
  });

  opening.addEventListener("click", () => {
    table.hidden = false;
    opening.hidden = true;
    table.querySelector("button").focus();
    list.load();
  });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!snapshot || posting || !transitions[action.value]) return;
    const body = {
      action: action.value,
      expected_version: snapshot.version,
      reason: reason.value.trim(),
    };
    if (!body.reason) {
      report.textContent = "Enter a publication reason.";
      reason.focus();
      return;
    }
    if (
      !window.confirm(transitions[body.action] + " for the public leaderboard?")
    )
      return;
    posting = true;
    submit.disabled = true;
    report.textContent = "Sending transition…";
    try {
      const result = await caseRequest("staff/standings/command", {
        body,
        nonce,
      });
      report.textContent = states[result.state] + " confirmed.";
      reason.value = "";
    } catch (error) {
      report.textContent =
        error.status === 409
          ? "The publication state changed. Review the refreshed version before trying again."
          : error.detail ||
            "The transition could not be confirmed. Check the refreshed state.";
    } finally {
      const refreshed = await list.load();
      if (!refreshed) {
        snapshot = undefined;
        form.hidden = true;
      }
      posting = false;
      submit.disabled = false;
    }
  });
}

for (const root of document.querySelectorAll("[data-staff-standings]"))
  mountStaff(root);
