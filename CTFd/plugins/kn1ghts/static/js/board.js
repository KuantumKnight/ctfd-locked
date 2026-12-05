import { lockedRequest } from "./locked-records.js";
import { node, publicList } from "./public-list.js";

const decisions = {
  published: "Reviewed decision",
  upheld: "Decision upheld",
  overturned: "Decision overturned",
};
const appeals = {
  none: "No appeal recorded",
  under_appeal: "Appeal pending review",
  upheld: "Decision upheld after appeal",
  overturned: "Appeal resolved · decision overturned",
};

function poster(item) {
  const card = node("article");
  card.className = "kn-poster";
  const pending = item.appeal_status === "under_appeal";
  const restored = item.status === "overturned";
  const disqualified =
    item.status === "upheld" && item.disqualified === true && !pending;
  card.dataset.posterState = restored
    ? "overturned"
    : pending
      ? "pending"
      : disqualified
        ? "disqualified"
        : item.status;
  const header = node("div");
  header.className = "kn-poster-header";
  const icon = node("img");
  icon.src = new URL("../assets/fair-play-file.svg", import.meta.url).href;
  icon.alt = "";
  icon.width = 42;
  icon.height = 42;
  const stamp = node(
    "strong",
    restored
      ? "Correction"
      : pending
        ? "Pending review"
        : disqualified
          ? "Disqualification upheld"
          : decisions[item.status],
  );
  stamp.className = "kn-poster-stamp";
  header.append(icon, stamp);
  const details = node("dl");
  details.append(
    node("dt", "Decision"),
    node("dd", decisions[item.status] || "Reviewed decision"),
    node("dt", "Appeal"),
    node("dd", appeals[item.appeal_status] || "Status unavailable"),
  );
  const summary = node("p", item.summary);
  summary.className = "kn-public-summary";
  card.append(header, node("h2", item.team), summary, details);
  if (restored)
    card.append(
      node(
        "p",
        "The prior decision no longer applies. Any sanction under that decision has been reversed.",
      ),
    );
  return card;
}

function mountAppeals(root, refreshBoard) {
  const status = root.querySelector("[data-appeals-status]");
  const refresh = root.querySelector("[data-appeals-refresh]");
  const list = root.querySelector("[data-appeals-records]");
  const form = root.querySelector("[data-appeals-form]");
  const picker = form.elements.record;
  const statement = form.elements.statement;
  const submit = form.querySelector("button");
  let eligible = new Set();
  let busy = false;
  const request = (path, body) =>
    lockedRequest(path, { nonce: root.dataset.nonce, body });

  async function load() {
    const records = await request("records/mine");
    const selected = picker.value;
    eligible = new Set(
      records
        .filter(
          (record) =>
            record.appeal_status === "none" && record.appeal_eligible !== false,
        )
        .map((record) => String(record.id)),
    );
    picker.replaceChildren(
      ...[...eligible].map((id) => new Option("Decision " + id, id)),
    );
    if (eligible.has(selected)) picker.value = selected;
    else if (selected) statement.value = "";
    list.replaceChildren(
      ...records.map((record) => {
        const item = node("li");
        item.append(
          node("strong", "Decision " + record.id),
          node("p", record.summary),
          node("p", appeals[record.appeal_status] || "Status unavailable"),
        );
        return item;
      }),
    );
    list.hidden = !records.length;
    form.hidden = !eligible.size;
    refresh.textContent = "Refresh your team’s records";
    return records;
  }

  function clear() {
    eligible.clear();
    picker.replaceChildren();
    list.replaceChildren();
    list.hidden = form.hidden = true;
  }

  async function run(operation) {
    if (busy) return;
    busy = true;
    refresh.disabled = submit.disabled = true;
    statement.readOnly = true;
    picker.disabled = true;
    root.setAttribute("aria-busy", "true");
    try {
      await operation();
    } catch (error) {
      clear();
      status.textContent = [401, 403, 404].includes(error.status)
        ? "Eligible team appeal records are unavailable for this session."
        : "Your team’s records could not load. Retry to check eligibility.";
      refresh.textContent = "Retry your team’s records";
    } finally {
      busy = false;
      refresh.disabled = submit.disabled = false;
      statement.readOnly = false;
      picker.disabled = false;
      root.setAttribute("aria-busy", "false");
    }
  }

  refresh.addEventListener("click", () =>
    run(async () => {
      status.textContent = "Loading your team’s records…";
      const rows = await load();
      status.textContent = rows.length
        ? ""
        : "Your team has no available Fair Play decisions.";
    }),
  );
  picker.addEventListener("change", () => {
    statement.value = "";
  });
  refresh.disabled = false;
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const id = picker.value;
    const text = statement.value.trim();
    if (!eligible.has(id)) return;
    if (!text || text.length > 5000) {
      status.textContent =
        "Enter an appeal statement of up to 5000 characters.";
      statement.focus();
      return;
    }
    run(async () => {
      status.textContent = "Submitting appeal…";
      let feedback;
      try {
        const response = await request("records/" + id + "/appeal", {
          statement: text,
        });
        if (response.status !== "under_appeal")
          throw new Error("Unexpected appeal result");
        statement.value = "";
        feedback = "Appeal submitted. It is pending review.";
      } catch (error) {
        feedback =
          error.status === 400
            ? error.detail || "Review the appeal statement."
            : "The appeal could not be confirmed. Check your team’s current record before retrying.";
      }
      try {
        const records = await load();
        if (
          records.some(
            (record) =>
              String(record.id) === id &&
              record.appeal_status === "under_appeal",
          )
        ) {
          feedback = "The appeal is pending review.";
          statement.value = "";
        }
      } catch {
        clear();
        refresh.textContent = "Retry your team’s records";
      }
      status.textContent = feedback;
      status.focus();
      refreshBoard();
    });
  });
}

export function mountBoard(root) {
  const list = publicList(
    root.querySelector("[data-wanted-posters]"),
    "wanted",
    {
      empty: "No reviewed public decisions are available.",
      render(container, rows) {
        container.className = "kn-poster-grid";
        container.replaceChildren(...rows.map(poster));
      },
    },
  );
  const team = root.querySelector("[data-team-appeals]");
  if (team) mountAppeals(team, () => list.load());
  list.load();
}
