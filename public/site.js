/* febro.id v3 — motion engine. Progressive enhancement only: without it
   every page reads and works. app.js swaps page content without a reload
   and fires `febro:navigated`; each page's effects are set up in init()
   and torn down by the cleanup it returns. */
(() => {
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const fine = matchMedia('(hover: hover) and (pointer: fine)').matches;
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const frame = (fn) => { let q = 0; return (...a) => { if (!q) q = requestAnimationFrame(() => { q = 0; fn(...a); }); }; };
  const esc = (t) => t.replace(/[&<>"]/g, (c) => `&#${c.charCodeAt(0)};`);

  /* ---------- once per visit: chrome ---------- */
  const header = $('.site-header');
  const bar = Object.assign(document.createElement('div'), { className: 'fx-progress' });
  bar.setAttribute('aria-hidden', 'true');
  document.body.prepend(bar);
  const onScroll = frame(() => {
    const max = document.documentElement.scrollHeight - innerHeight;
    header?.classList.toggle('fx-stuck', scrollY > 8);
    bar.style.setProperty('--p', max > 0 ? Math.min(1, scrollY / max).toFixed(4) : 0);
  });
  addEventListener('scroll', onScroll, { passive: true });

  const nav = $('#main-nav');
  const pill = Object.assign(document.createElement('span'), { className: 'fx-nav-pill' });
  pill.setAttribute('aria-hidden', 'true');
  nav?.prepend(pill);
  const moveTo = (el) => {
    if (!el || innerWidth <= 760) { pill.style.opacity = 0; return; }
    pill.style.opacity = 1; pill.style.width = `${el.offsetWidth}px`; pill.style.transform = `translateX(${el.offsetLeft}px)`;
  };
  const activeLink = () => $('.nav-link.active', nav || document);
  if (nav) {
    $$('.nav-link', nav).forEach((a) => a.addEventListener('pointerenter', () => moveTo(a)));
    nav.addEventListener('pointerleave', () => moveTo(activeLink()));
    addEventListener('resize', frame(() => moveTo(activeLink())));
  }

  if (!reduce && fine) {
    const glow = Object.assign(document.createElement('div'), { className: 'fx-cursor' });
    glow.setAttribute('aria-hidden', 'true');
    document.body.append(glow);
    addEventListener('pointermove', frame((e) => { glow.style.setProperty('--cx', `${e.clientX}px`); glow.style.setProperty('--cy', `${e.clientY}px`); }), { passive: true });
  }

  /* ---------- per page ---------- */
  function init(firstLoad) {
    const off = [];
    const on = (t, ev, fn, opt) => { t.addEventListener(ev, fn, opt); off.push(() => t.removeEventListener(ev, fn, opt)); };
    const io = (cb, opt) => { const o = new IntersectionObserver(cb, opt); off.push(() => o.disconnect()); return o; };
    const timers = [];
    const later = (fn, ms) => timers.push(setTimeout(fn, ms));
    off.push(() => timers.forEach(clearTimeout));
    requestAnimationFrame(() => moveTo(activeLink()));
    onScroll();
    const main = $('.site-wrapper main');
    if (!main) return () => off.forEach((f) => f());
    if (!firstLoad && !reduce) { main.classList.remove('fx-page'); void main.offsetWidth; main.classList.add('fx-page'); }
    if (reduce) return () => off.forEach((f) => f());

    /* split headings into words that rise into place */
    $$('[data-split]', main).forEach((el, k) => {
      if (el.dataset.splitDone) return;
      el.dataset.splitDone = '1';
      const words = el.textContent.trim().split(/\s+/);
      el.innerHTML = words.map((w, i) => `<span class="fx-word"><span style="--i:${i}">${esc(w)}</span></span>`).join(' ');
      el.style.setProperty('--d', `${k * 120 + 150}ms`);
    });
    const splitIO = io((es) => es.forEach((e) => { if (e.isIntersecting) { e.target.classList.add('fx-split-in'); splitIO.unobserve(e.target); } }), { threshold: .2 });
    $$('[data-split]', main).forEach((el) => splitIO.observe(el));

    /* hero entrance order */
    $$('[data-enter]', main).forEach((el, i) => { el.classList.add('fx-enter'); el.style.setProperty('--d', `${450 + i * 120}ms`); });
    requestAnimationFrame(() => requestAnimationFrame(() => $$('.fx-enter', main).forEach((el) => el.classList.add('fx-in'))));

    /* typed role rotation */
    $$('[data-typer]', main).forEach((el) => {
      let words = [];
      try { words = JSON.parse(el.dataset.typer); } catch {}
      if (words.length < 2) return;
      let w = 0, c = words[0].length, back = true;
      const tick = () => {
        c += back ? -1 : 1;
        el.textContent = words[w].slice(0, c);
        let wait = back ? 26 : 52;
        if (!back && c === words[w].length) { back = true; wait = 2000; }
        else if (back && c === 0) { back = false; w = (w + 1) % words.length; wait = 380; }
        later(tick, wait);
      };
      later(tick, 2600);
    });

    /* scroll reveal: marked elements plus the usual blocks on legacy pages */
    const auto = ['.page-heading', '.post-item', '.project-card', '.tool-card', '.timeline-item', '.portfolio-section-head', '.about-heading', '.about-grid > *',
      '.cv-section-label', '.contact-layout > *', '.filter-tools', '.filter-chips', '.portfolio-jump', '.article-body > *', '.related-items', '.automation-intro',
      '.availability-box', '.detail-subtitle', '.document-card', '.certificate'];
    const targets = [...new Set([...$$('[data-reveal]', main), ...$$(auto.join(','), main)])].filter((el) => !el.closest('[data-enter]'));
    const groups = new Map();
    targets.forEach((el) => {
      const n = groups.get(el.parentElement) || 0;
      groups.set(el.parentElement, n + 1);
      el.style.setProperty('--d', `${Math.min(n, 8) * 80}ms`);
      el.classList.add('fx-reveal');
    });
    const revealIO = io((es) => es.forEach((e) => { if (e.isIntersecting) { e.target.classList.add('fx-in'); revealIO.unobserve(e.target); } }), { rootMargin: '0px 0px -8% 0px', threshold: .06 });
    targets.forEach((el) => revealIO.observe(el));
    // filtered lists re-show items; never leave something on screen invisible
    const mo = new MutationObserver(frame(() => $$('.fx-reveal:not(.fx-in)', main).forEach((el) => { if (el.offsetParent && el.getBoundingClientRect().top < innerHeight) el.classList.add('fx-in'); })));
    mo.observe(main, { subtree: true, attributes: true, attributeFilter: ['hidden', 'style', 'class'] });
    off.push(() => mo.disconnect());

    /* count up */
    const countIO = io((es) => es.forEach((e) => {
      if (!e.isIntersecting) return;
      countIO.unobserve(e.target);
      const el = e.target, m = String(el.dataset.count || el.textContent).match(/^(\d+)(.*)$/);
      if (!m) return;
      const end = +m[1], suffix = m[2], t0 = performance.now(), dur = 1600;
      const step = (t) => { const p = Math.min(1, (t - t0) / dur); el.textContent = Math.round(end * (1 - Math.pow(1 - p, 4))) + suffix; if (p < 1) requestAnimationFrame(step); };
      el.textContent = `0${suffix}`;
      requestAnimationFrame(step);
    }), { threshold: .5 });
    $$('[data-count]', main).forEach((el) => countIO.observe(el));

    /* statement: words light up as it passes through the viewport */
    const lit = $$('[data-lit]', main).map((el) => {
      if (!el.dataset.litDone) {
        el.dataset.litDone = '1';
        el.setAttribute('aria-label', el.textContent.trim());
        el.innerHTML = el.textContent.trim().split(/\s+/).map((w) => `<span class="w" aria-hidden="true">${esc(w)}</span>`).join(' ');
      }
      return { el, words: $$('.w', el) };
    });
    /* timeline line draws with scroll */
    const lines = $$('[data-timeline]', main);
    /* light parallax */
    const para = $$('[data-parallax]', main);
    const onPageScroll = frame(() => {
      const vh = innerHeight;
      lit.forEach(({ el, words }) => {
        const r = el.getBoundingClientRect();
        const p = Math.min(1, Math.max(0, (vh * .85 - r.top) / (r.height + vh * .35)));
        const n = Math.round(p * words.length);
        words.forEach((w, i) => w.classList.toggle('on', i < n));
      });
      lines.forEach((el) => { const r = el.getBoundingClientRect(); el.style.setProperty('--tl', Math.min(1, Math.max(0, (vh * .6 - r.top) / r.height)).toFixed(3)); });
      para.forEach((el) => { const r = el.getBoundingClientRect(); el.style.setProperty('--py', `${((r.top + r.height / 2) - vh / 2) * -(+el.dataset.parallax || .05)}px`); });
    });
    on(window, 'scroll', onPageScroll, { passive: true });
    onPageScroll();

    if (fine) {
      /* spotlight + tilt */
      const cards = '[data-tilt], .project-card, .tool-card, .v3-post, .post-item';
      on(main, 'pointermove', frame((e) => {
        const card = e.target.closest?.(cards);
        if (!card) return;
        const b = card.getBoundingClientRect(), x = (e.clientX - b.left) / b.width, y = (e.clientY - b.top) / b.height;
        card.style.setProperty('--mx', `${x * 100}%`); card.style.setProperty('--my', `${y * 100}%`);
        if (card.matches('[data-tilt], .project-card, .tool-card')) { card.style.setProperty('--rx', `${(.5 - y) * 6}deg`); card.style.setProperty('--ry', `${(x - .5) * 7}deg`); }
      }));
      on(main, 'pointerout', (e) => {
        const card = e.target.closest?.(cards);
        if (card && !card.contains(e.relatedTarget)) { card.style.setProperty('--rx', '0deg'); card.style.setProperty('--ry', '0deg'); }
      });
      /* magnetic buttons */
      $$('[data-magnetic], .button.primary', main).forEach((btn) => {
        on(btn, 'pointermove', (e) => { const b = btn.getBoundingClientRect(); btn.style.transform = `translate(${(e.clientX - b.left - b.width / 2) * .2}px, ${(e.clientY - b.top - b.height / 2) * .3}px)`; });
        on(btn, 'pointerleave', () => { btn.style.transform = ''; });
      });
      /* console card leans toward the pointer */
      const hero = $('[data-hero]', main), card = $('.v3-console', main);
      if (hero && card) {
        on(hero, 'pointermove', frame((e) => { const b = hero.getBoundingClientRect(); card.style.setProperty('--rot', `${((e.clientX - b.left) / b.width - .5) * 2.4}deg`); }));
        on(hero, 'pointerleave', () => card.style.setProperty('--rot', '0deg'));
      }
    }
    return () => off.forEach((f) => f());
  }

  let cleanup = init(true);
  document.addEventListener('febro:navigated', () => { cleanup?.(); cleanup = init(false); });
})();
