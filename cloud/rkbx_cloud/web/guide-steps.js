// Animaciones de las guías: se ponen en marcha al llegar a ellas, marcan el paso que se ve y, al tocar un
// paso, saltan a él. Sin este archivo quedan los controles del navegador.
(() => {
  const en = document.documentElement.lang === "en";
  const T = en ? { play: "Play", pause: "Pause" } : { play: "Reproducir", pause: "Pausar" };
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  for (const fig of document.querySelectorAll("figure.anim")) {
    const video = fig.querySelector("video"), steps = [...fig.querySelectorAll("[data-t]")];
    const box = document.createElement("div"), button = document.createElement("button");
    let wanted = !calm, seen = false, only = null;          // only: paso elegido, se repite hasta elegir otro
    box.className = "vbox"; video.replaceWith(box); box.append(video, button);
    button.type = "button"; video.controls = false; video.muted = true;
    const start = (i) => Number(steps[i].dataset.t);
    const end = (i) => (i + 1 < steps.length ? start(i + 1) : video.duration || Infinity);
    const label = () => { button.textContent = video.paused ? T.play : T.pause; };
    const update = () => { if (wanted && seen) video.play().catch(label); else video.pause(); };
    const mark = () => {
      const t = video.currentTime + 0.02;
      let now = 0;
      steps.forEach((s, i) => { if (t >= start(i)) now = i; });
      steps.forEach((s, i) => s.classList.toggle("on", i === now && (t > 0.03 || !video.paused)));
    };
    const toggle = () => { wanted = video.paused; seen = true; if (wanted) only = null; update(); };
    button.onclick = toggle; video.onclick = toggle;
    video.onplay = video.onpause = label;
    const tick = () => {
      if (only !== null && video.currentTime >= end(only) - 0.05) video.currentTime = start(only);
      mark();
      if (!video.paused) requestAnimationFrame(tick);
    };
    video.addEventListener("playing", tick);
    video.addEventListener("seeked", mark);
    steps.forEach((s, i) => {
      const b = document.createElement("button");
      b.type = "button"; b.append(...s.childNodes); s.append(b);
      b.onclick = () => {
        only = only === i && !video.paused ? null : i;      // otra vez sobre el mismo: sigue hasta el final
        wanted = seen = true;
        const go = () => { video.currentTime = start(i) + 0.01; update(); };
        if (video.readyState) go(); else { video.addEventListener("loadedmetadata", go, { once: true }); video.load(); }
      };
    });
    label();
    new IntersectionObserver(([e]) => { seen = e.isIntersecting; update(); }, { threshold: 0.35 }).observe(box);
  }
})();
