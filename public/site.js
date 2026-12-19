/* febro.id v4 — motion engine. Progressive enhancement only: without it
   every page reads and works. app.js swaps page content without a reload
   and fires `febro:navigated`; each page's effects are set up in init()
   and torn down by the cleanup it returns. Everything is skipped under
   prefers-reduced-motion. */
(() => {
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const fine = matchMedia('(hover: hover) and (pointer: fine)').matches;
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
  const frame = (fn) => { let q = 0; return (...a) => { if (!q) q = requestAnimationFrame(() => { q = 0; fn(...a); }); }; };
  if (!reduce) document.documentElement.classList.add('h4-js');

  /* ---------- once per visit: chrome ---------- */
  const header = $('.site-header');
  const bar = Object.assign(document.createElement('div'), { className: 'fx-progress' });
  bar.setAttribute('aria-hidden', 'true');
  document.body.prepend(bar);
  const chrome = frame(() => {
    const max = document.documentElement.scrollHeight - innerHeight;
    header?.classList.toggle('fx-stuck', scrollY > 8);
    bar.style.setProperty('--p', max > 0 ? clamp(scrollY / max).toFixed(4) : 0);
  });
  addEventListener('scroll', chrome, { passive: true });

  /* ---------- per page ---------- */
  function init(firstLoad) {
    const off = [];
    const on = (t, ev, fn, opt) => { t.addEventListener(ev, fn, opt); off.push(() => t.removeEventListener(ev, fn, opt)); };
    const io = (cb, opt) => { const o = new IntersectionObserver(cb, opt); off.push(() => o.disconnect()); return o; };
    const cleanup = () => off.forEach((f) => f());
    chrome();
    const main = $('.site-wrapper main');
    if (!main) return cleanup;
    if (!firstLoad && !reduce) { main.classList.remove('fx-page'); void main.offsetWidth; main.classList.add('fx-page'); }
    if (reduce) return cleanup;

    /* reveal once on enter */
    const rv = io((es) => es.forEach((e) => { if (e.isIntersecting) { e.target.classList.add('is-in'); rv.unobserve(e.target); } }), { rootMargin: '0px 0px -12% 0px' });
    $$('[data-rv], [data-sheet]', main).forEach((el) => rv.observe(el));

    /* count-up for figures like "8+" or "25" */
    const counter = io((es) => es.forEach((e) => {
      if (!e.isIntersecting) return;
      counter.unobserve(e.target);
      const raw = e.target.dataset.count, m = raw.match(/^(\d+)(.*)$/);
      if (!m) return;
      const to = +m[1], tail = m[2], t0 = performance.now(), dur = 1100;
      const step = (t) => { const k = clamp((t - t0) / dur), v = Math.round(to * (1 - Math.pow(1 - k, 3))); e.target.textContent = v + tail; if (k < 1) requestAnimationFrame(step); };
      requestAnimationFrame(step);
    }), { threshold: .6 });
    $$('[data-count]', main).forEach((el) => counter.observe(el));

    const hero = $('[data-hero]', main);
    if (!hero) return cleanup;

    /* ---------- home ---------- */
    requestAnimationFrame(() => requestAnimationFrame(() => hero.classList.add('is-in')));
    const card = $('[data-card]', hero), me = $('.h4-me', hero), floats = $$('.h4-float', hero);
    const lines = $$('[data-line]', main);
    const stack = $$('.h4-work', main), cards = stack.map((li) => $('.h4-work-card', li));
    const timeline = $('[data-timeline]', main), rail = timeline && $('.h4-rail i', timeline);
    const ctaCard = $('[data-cta]', main);

    let px = 0, py = 0;            // pointer, -1..1
    const scrollFx = () => {
      const vh = innerHeight;

      // hero: card leans back and the stickers drift apart as you leave
      const hp = clamp(scrollY / (hero.offsetHeight * .9));
      card.style.setProperty('--rz', `${-4 - hp * 10}deg`);
      card.style.setProperty('--ty', `${hp * 80}px`);
      card.style.setProperty('--sc', (1 - hp * .12).toFixed(3));
      card.style.setProperty('--rx', `${py * -6}deg`);
      card.style.setProperty('--ry', `${px * 8}deg`);
      me.style.setProperty('--mx', `${px * 10}px`);
      me.style.setProperty('--my', `${py * 6 + hp * -30}px`);
      floats.forEach((f) => {
        const d = +f.dataset.depth || 1, sx = f.offsetLeft < f.parentNode.offsetWidth / 2 ? -1 : 1;
        f.style.setProperty('--fx', `${px * 14 * d + sx * hp * 120 * d}px`);
        f.style.setProperty('--fy', `${py * 10 * d - hp * 60 * d}px`);
      });

      // about: each line fills with ink as it crosses the middle of the screen
      lines.forEach((l) => { const r = l.getBoundingClientRect(); l.style.setProperty('--fill', clamp((vh * .78 - r.top) / (vh * .3)).toFixed(3)); });

      // work: a card shrinks and dims as the next one slides over it
      stack.forEach((li, i) => {
        const next = stack[i + 1];
        if (!next) return;
        const r = next.getBoundingClientRect(), top = parseFloat(getComputedStyle(next).top) || 0;
        const k = clamp(1 - (r.top - top) / (vh * .7));
        cards[i].style.setProperty('--s', (1 - k * .06).toFixed(4));
        cards[i].style.setProperty('--b', (1 - k * .12).toFixed(4));
      });

      // career: the rail draws as you read down
      if (timeline) {
        const r = timeline.getBoundingClientRect();
        rail.parentNode.style.setProperty('--t', clamp((vh * .6 - r.top) / r.height).toFixed(4));
      }

      // CTA: the chibi rises out of the card
      if (ctaCard) {
        const r = ctaCard.getBoundingClientRect();
        ctaCard.style.setProperty('--k', clamp((vh - r.top) / (r.height * .9)).toFixed(4));
      }
    };
    const tick = frame(scrollFx);
    on(window, 'scroll', tick, { passive: true });
    on(window, 'resize', tick);
    if (fine) {
      on(hero, 'pointermove', (e) => { const r = hero.getBoundingClientRect(); px = (e.clientX - r.left) / r.width * 2 - 1; py = (e.clientY - r.top) / r.height * 2 - 1; tick(); });
      on(hero, 'pointerleave', () => { px = 0; py = 0; tick(); });
    }
    scrollFx();
    return cleanup;
  }

  let teardown = init(true);
  addEventListener('febro:navigated', () => { teardown?.(); teardown = init(false); });
})();
