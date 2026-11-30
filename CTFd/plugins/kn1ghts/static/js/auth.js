export async function playBadgeEntry(stage, viewer) {
  if (viewer?.authenticated !== true || viewer.intro_state !== "not_started") {
    return;
  }

  const scan = stage.querySelector("[data-badge-scan]");
  const doors = stage.querySelectorAll("[data-agency-door]");
  const status = stage.querySelector("[data-badge-status]");
  const motion = matchMedia("(prefers-reduced-motion: reduce)");
  let activeAnimations = [];
  let skipMotion = motion.matches;

  function finishEntry(event) {
    if (event.key !== "Enter" || event.repeat) return;
    event.preventDefault();
    skipMotion = true;
    for (const animation of activeAnimations) animation.finish();
  }

  function play(elements, frames) {
    if (skipMotion || motion.matches) return Promise.resolve();
    activeAnimations = Array.from(elements, (element, index) =>
      element.animate(frames(index), {
        duration: 180,
        easing: "ease-out",
        fill: "forwards",
      }),
    );
    return Promise.all(activeAnimations.map((animation) => animation.finished));
  }

  stage.hidden = false;
  stage.focus();
  stage.addEventListener("keydown", finishEntry);

  try {
    status.textContent = "Verifying agency badge";
    await play([scan], () => [
      { transform: "translateY(-45px)" },
      { transform: "translateY(45px)" },
    ]);
    status.textContent = "Agency door unlocked";
    await play(doors, (index) => [
      { transform: "translateX(0)" },
      { transform: index === 0 ? "translateX(-100%)" : "translateX(100%)" },
    ]);
  } finally {
    stage.removeEventListener("keydown", finishEntry);
    stage.hidden = true;
    for (const animation of stage.getAnimations({ subtree: true })) {
      animation.cancel();
    }
  }
}
