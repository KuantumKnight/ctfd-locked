const openingFormat = new Intl.DateTimeFormat("en-IN", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "Asia/Kolkata",
});

export function showCountdown(container, event, onOpeningTime) {
  const openAt = Date.parse(event.start_at);
  const serverAt = Date.parse(event.server_now);
  const reference = performance.now();
  const status = container.querySelector("[data-status]");
  const clock = container.querySelector("[data-countdown]");
  const opening = container.querySelector("[data-opening]");
  opening.dateTime = event.start_at;
  opening.textContent = `${openingFormat.format(openAt)} IST`;
  opening.hidden = false;

  function paint() {
    const elapsed = performance.now() - reference;
    let seconds = Math.max(0, Math.ceil((openAt - serverAt - elapsed) / 1000));
    if (event.state !== "upcoming" || seconds === 0) {
      clock.hidden = true;
      status.textContent =
        event.state === "upcoming"
          ? "Opening time reached. Waiting for event status."
          : event.state === "open"
            ? "EVENT OPEN"
            : event.state === "ended" || event.state === "closed"
              ? "EVENT CLOSED"
              : "Check back for event status.";
      if (event.state === "upcoming") onOpeningTime();
      return false;
    }
    const days = Math.floor(seconds / 86400);
    seconds %= 86400;
    const digits = [
      Math.floor(seconds / 3600),
      Math.floor((seconds % 3600) / 60),
      seconds % 60,
    ];
    if (status.textContent !== "EVENT OPENS IN")
      status.textContent = "EVENT OPENS IN";
    clock.textContent = `${days}d ${digits.map((value) => String(value).padStart(2, "0")).join(":")}`;
    clock.hidden = false;
    return true;
  }

  if (!paint()) return () => {};
  const interval = setInterval(() => {
    if (!paint()) clearInterval(interval);
  }, 250);
  return () => clearInterval(interval);
}
