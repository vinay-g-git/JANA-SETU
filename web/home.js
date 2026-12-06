(() => {
  const film = document.getElementById("journey");
  const stage = film.querySelector(".film-stage");
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  let previousY = window.scrollY;
  let ticking = false;
  let redirected = false;
  let userScrolled = false;
  let wheelStep = 0;
  let lastWheelAt = 0;
  const wheelStops = [0, .24, .52, .84];

  function update() {
    ticking = false;
    const distance = Math.max(1, film.offsetHeight - window.innerHeight);
    const progress = Math.max(0, Math.min(1, (window.scrollY - film.offsetTop) / distance));
    if (!reduceMotion.matches) {
      const smooth = value => { const t = Math.max(0, Math.min(1, value)); return t * t * (3 - 2 * t); };
      const left = smooth((progress - .29) / .07);
      const right = smooth((progress - .62) / .07);
      stage.style.setProperty("--front-scale", (1 + .28 * smooth(progress / .36)).toFixed(4));
      stage.style.setProperty("--left-scale", (1 + .2 * smooth((progress - .29) / .4)).toFixed(4));
      stage.style.setProperty("--right-scale", (1 + .26 * smooth((progress - .62) / .36)).toFixed(4));
      stage.style.setProperty("--left-opacity", left.toFixed(3));
      stage.style.setProperty("--right-opacity", right.toFixed(3));
      stage.style.setProperty("--copy-opacity", Math.max(0, 1 - Math.max(0, progress - .64) / .3).toFixed(3));
      stage.style.setProperty("--progress", progress.toFixed(4));
      if (!redirected && userScrolled && progress >= .98 && window.scrollY > previousY) {
        redirected = true;
        window.location.assign("submit.html#auth-box");
      }
    }
    previousY = window.scrollY;
  }
  function schedule() {
    if (!ticking) { ticking = true; requestAnimationFrame(update); }
  }
  window.addEventListener("scroll", schedule, {passive: true});
  window.addEventListener("resize", schedule);
  window.addEventListener("wheel", event => {
    if (reduceMotion.matches || event.ctrlKey || Math.abs(event.deltaY) < 2) return;
    const distance = Math.max(1, film.offsetHeight - window.innerHeight);
    if (window.scrollY < film.offsetTop || window.scrollY > film.offsetTop + distance) return;
    event.preventDefault();
    const now = Date.now();
    if (lastWheelAt && now - lastWheelAt < 750) return;
    lastWheelAt = now;
    userScrolled = true;
    if (event.deltaY > 0 && wheelStep >= 3) {
      redirected = true;
      window.location.assign("submit.html#auth-box");
      return;
    }
    wheelStep = Math.max(0, Math.min(3, wheelStep + (event.deltaY > 0 ? 1 : -1)));
    window.scrollTo({top: film.offsetTop + distance * wheelStops[wheelStep], behavior: "smooth"});
  }, {passive: false});
  window.addEventListener("touchmove", () => { userScrolled = true; }, {passive: true});
  window.addEventListener("pointerdown", () => { userScrolled = true; }, {passive: true});
  window.addEventListener("keydown", event => { if (["ArrowDown", "PageDown", "End", " "].includes(event.key)) userScrolled = true; });
  window.addEventListener("pageshow", () => {
    redirected = false; userScrolled = false; previousY = window.scrollY; lastWheelAt = 0;
    const progress = (window.scrollY - film.offsetTop) / Math.max(1, film.offsetHeight - window.innerHeight);
    wheelStep = progress >= .7 ? 3 : progress >= .4 ? 2 : progress >= .1 ? 1 : 0;
    schedule();
  });
  reduceMotion.addEventListener("change", schedule);
  schedule();
})();
