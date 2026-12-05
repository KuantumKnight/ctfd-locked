import { lockedRequest } from "./locked-records.js";
import { node } from "./public-list.js";

const names = {
  publish: "Publish reviewed decision",
  propose: "Start independent review",
  uphold: "Uphold decision",
  propose_overturn: "Propose reversal",
  overturn: "Overturn decision",
};
const withResolution = new Set(["uphold", "propose_overturn", "overturn"]);

function permitted(row, actor) {
  if (row.overturned) return [];
  const sanction = row.sanction;
  const pending = row.appeal_status === "under_appeal";
  if (!sanction) return pending ? ["uphold", "overturn"] : ["propose"];
  if (sanction.reviewer_id == null)
    return sanction.proposer_id === actor ? [] : ["publish"];
  if (!pending) return [];
  const actions = sanction.proposer_id === actor ? [] : ["uphold"];
  if (!sanction.active)
    return sanction.proposer_id === actor ? actions : [...actions, "overturn"];
  if (sanction.reversal_by == null) return [...actions, "propose_overturn"];
  return sanction.reversal_by === actor ? actions : [...actions, "overturn"];
}

function mount(root) {
  const loadButton = root.querySelector("[data-fair-play-load]");
  const status = root.querySelector("[data-fair-play-status]");
  const controls = root.querySelector("[data-fair-play-controls]");
  const proposal = root.querySelector("[data-fair-play-propose]");
  const list = root.querySelector("[data-fair-play-decisions]");
  const pointsField = root.querySelector("[data-fair-play-points]");
  const picker = node("select");
  const pickerLabel = node("label", "Decision review");
  pickerLabel.htmlFor = "fair-play-decision-picker";
  picker.id = pickerLabel.htmlFor;
  const box = node("div");
  list.append(pickerLabel, picker, box);
  const actor = Number(root.dataset.actor);
  const nonce = root.closest("[data-wave-console]").dataset.nonce;
  let rows = [];
  let busy = false;
  const request = (path, body, method) =>
    lockedRequest("admin/" + path, { nonce, body, method });

  function syncPoints() {
    const points = proposal.elements.kind.value === "points";
    pointsField.hidden = proposal.elements.points.disabled = !points;
    proposal.elements.points.required = points;
  }
  proposal.elements.kind.addEventListener("change", syncPoints);

  function display() {
    box.replaceChildren();
    const row = rows.find((item) => String(item.id) === picker.value);
    if (!row) return;
    const card = node("article");
    card.className = "kn-review-card";
    const sanction = row.sanction;
    const outcome = row.overturned
      ? "Overturned"
      : row.published
        ? "Published"
        : "Private";
    card.append(
      node("h3", "Decision " + row.id + " · " + outcome),
      node("p", "Team " + row.team_id + " · Incident " + row.incident_id),
    );
    card.append(node("p", row.summary));
    if (sanction) {
      const type = {
        none: "Disclosure only",
        points: "Points deduction",
        disqualify: "Disqualification",
      }[sanction.kind];
      card.append(
        node(
          "p",
          type +
            (sanction.kind === "points"
              ? " · " + sanction.points + " points"
              : ""),
        ),
      );
      if (sanction.reviewer_id == null)
        card.append(node("p", "Publication requires an independent reviewer."));
      if (sanction.reversal_by != null && sanction.active)
        card.append(
          node("p", "Reversal requires approval by a different reviewer."),
        );
    }
    if (row.appeal_status === "under_appeal" && row.appeal) {
      const details = node("details");
      details.append(
        node("summary", "Private appeal statement"),
        node("p", row.appeal),
      );
      card.append(details);
    }
    const available = permitted(row, actor);
    if (!available.length) {
      card.append(
        node("p", "No decision actions are available for your account."),
      );
      box.append(card);
      return;
    }
    const form = node("form");
    const label = node("label", "Decision action");
    const action = node("select");
    action.id = "fair-play-action";
    label.htmlFor = action.id;
    action.replaceChildren(
      ...available.map((key) => new Option(names[key], key)),
    );
    const resolutionLabel = node("label", "Private review resolution");
    const resolution = node("textarea");
    resolution.id = "fair-play-resolution";
    resolutionLabel.htmlFor = resolution.id;
    resolution.maxLength = 2000;
    const submit = node("button", "Confirm decision action");
    submit.className = "action primary";
    function needsResolution() {
      return (
        withResolution.has(action.value) &&
        !(action.value === "overturn" && sanction?.active)
      );
    }
    const syncResolution = () => {
      const required = needsResolution();
      resolution.hidden = resolutionLabel.hidden = !required;
      resolution.disabled = !required;
      resolution.required = required;
    };
    action.addEventListener("change", syncResolution);
    syncResolution();
    form.append(label, action, resolutionLabel, resolution, submit);
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      const selected = action.value;
      const body = { action: selected };
      if (needsResolution()) {
        body.resolution = resolution.value.trim();
        if (!body.resolution) {
          status.textContent = "Enter a private review resolution.";
          resolution.focus();
          return;
        }
      }
      if (!window.confirm(names[selected] + " for decision " + row.id + "?"))
        return;
      run(async () => {
        await request("decisions/" + row.id, body, "PATCH");
        status.textContent = names[selected] + " confirmed.";
        await refresh(row.id);
      });
    });
    card.append(form);
    box.append(card);
  }

  async function refresh(id = picker.value) {
    rows = await request("decisions");
    picker.replaceChildren(
      ...rows.map(
        (row) =>
          new Option("Decision " + row.id + " · Team " + row.team_id, row.id),
      ),
    );
    if (rows.some((row) => String(row.id) === String(id)))
      picker.value = String(id);
    picker.hidden = pickerLabel.hidden = !rows.length;
    controls.hidden = false;
    loadButton.textContent = "Refresh decision reviews";
    display();
  }

  async function run(operation) {
    if (busy) return;
    busy = true;
    picker.disabled = true;
    root.setAttribute("aria-busy", "true");
    for (const button of root.querySelectorAll("button"))
      button.disabled = true;
    status.textContent = "Working…";
    try {
      await operation();
    } catch (error) {
      if ([401, 403].includes(error.status)) {
        rows = [];
        picker.replaceChildren();
        display();
        controls.hidden = true;
      }
      if (error.status === 409) {
        try {
          await refresh();
        } catch {
          controls.hidden = true;
        }
      }
      status.textContent =
        error.detail ||
        "The request could not be confirmed. Refresh decisions before retrying.";
    } finally {
      root.setAttribute("aria-busy", "false");
      for (const button of root.querySelectorAll("button"))
        button.disabled = false;
      picker.disabled = false;
      busy = false;
    }
  }
  picker.addEventListener("change", display);
  loadButton.addEventListener("click", () =>
    run(async () => {
      await refresh();
      status.textContent = rows.length ? "" : "No decision proposals yet.";
    }),
  );
  proposal.addEventListener("submit", (event) => {
    event.preventDefault();
    const fields = proposal.elements;
    const sanction = { kind: fields.kind.value };
    if (sanction.kind === "points")
      sanction.points = fields.points.valueAsNumber;
    const body = {
      rule: fields.rule.value.trim(),
      summary: fields.summary.value.trim(),
      penalty: fields.penalty.value.trim(),
      sanction,
    };
    if (!body.rule || !body.summary || !body.penalty) {
      status.textContent =
        "Enter the rule, reviewed summary, and decision description.";
      return;
    }
    const incident = fields.incident.valueAsNumber;
    run(async () => {
      const created = await request(
        "incidents/" + incident + "/decision",
        body,
      );
      proposal.reset();
      syncPoints();
      status.textContent =
        "Private proposal recorded. A different reviewer must publish it.";
      await refresh(created.id);
    });
  });
}

for (const root of document.querySelectorAll("[data-fair-play-review]"))
  mount(root);
