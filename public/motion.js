/* febro.id v2 — motion layer. No dependencies; progressive enhancement only:
   without this file every page still reads and works the same. */
(() => {
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const fine = matchMedia('(hover: hover) and (pointer: fine)').matches;
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const raf = (fn) => { let q = 0; return (...a) => { if (q) return; q = requestAnimationFrame(() => { q = 0; fn(...a); }); }; };

  /* sticky header + reading progress */
  const header = $('.site-header');
  const bar = document.createElement('div');
  bar.className = 'fx-progress';
  bar.setAttribute('aria-hidden', 'true');
  document.body.prepend(bar);
  const onScroll = raf(() => {
    const y = scrollY, max = document.documentElement.scrollHeight - innerHeight;
    header && header.classList.toggle('fx-stuck', y > 8);
    bar.style.setProperty('--p', max > 0 ? Math.min(1, y / max).toFixed(4) : 0);
  });
  addEventListener('scroll', onScroll, { passive: true });
  onScroll();

  /* nav pill that slides to the active / hovered link */
  const nav = $('.main-nav');
  if (nav && innerWidth > 760) {
    const pill = document.createElement('span');
    pill.className = 'fx-nav-pill';
    pill.setAttribute('aria-hidden', 'true');
    nav.prepend(pill);
    const moveTo = (el) => {
      if (!el) { pill.style.opacity = 0; return; }
      pill.style.opacity = 1;
      pill.style.width = el.offsetWidth + 'px';
      pill.style.transform = `translateX(${el.offsetLeft}px)`;
    };
    const active = () => $('.nav-link.active', nav);
    if (reduce) pill.style.transition = 'none';
    requestAnimationFrame(() => moveTo(active()));
    $$('.nav-link', nav).forEach((a) => a.addEventListener('pointerenter', () => moveTo(a)));
    nav.addEventListener('pointerleave', () => moveTo(active()));
    addEventListener('resize', raf(() => moveTo(active())));
  }

  if (reduce) return;

  /* hero entrance */
  const hero = $('.hero');
  if (hero) {
    const aurora = document.createElement('div');
    aurora.className = 'fx-aurora';
    aurora.setAttribute('aria-hidden', 'true');
    aurora.innerHTML = '<i></i><i></i><i></i>';
    document.body.prepend(aurora);

    const h1 = $('h1', hero);
    if (h1) {
      const name = h1.textContent.trim();
      h1.setAttribute('aria-label', name);
      let i = 0;
      h1.innerHTML = [...name].map((ch) => ch === ' ' ? '<span class="fx-space" aria-hidden="true"> </span>'
        : `<span class="fx-letter" aria-hidden="true" style="--i:${i++}">${ch.replace(/[&<>"]/g, (c) => `&#${c.charCodeAt(0)};`)}</span>`).join('');
      // once the letters land, swap to one span so the gradient sheen can sweep the whole name
      setTimeout(() => { const s = document.createElement('span'); s.className = 'fx-grad'; s.textContent = name; s.setAttribute('aria-hidden', 'true'); h1.replaceChildren(s); }, i * 38 + 1200);
    }

    const steps = [$('.terminal-intro', hero), $('h2', hero), $('.hero-description', hero), $('.hero-actions', hero), $('.hero-right', hero)];
    steps.forEach((el, n) => { if (el) { el.classList.add('fx-enter'); el.style.setProperty('--d', `${380 + n * 110}ms`); } });

    /* roles: type, hold, delete, next */
    const h2 = $('h2', hero);
    const roles = h2 ? h2.textContent.split('|').map((s) => s.trim()).filter(Boolean) : [];
    if (h2 && roles.length > 1) {
      h2.setAttribute('aria-label', roles.join(', '));
      h2.classList.add('fx-typing');
      const text = document.createElement('span');
      text.setAttribute('aria-hidden', 'true');
      const caret = document.createElement('span');
      caret.className = 'fx-caret';
      caret.setAttribute('aria-hidden', 'true');
      h2.replaceChildren(text, caret);
      let r = 0, c = 0, deleting = false;
      const tick = () => {
        const word = roles[r];
        c += deleting ? -1 : 1;
        text.textContent = word.slice(0, c);
        let wait = deleting ? 28 : 55;
        if (!deleting && c === word.length) { deleting = true; wait = 1800; }
        else if (deleting && c === 0) { deleting = false; r = (r + 1) % roles.length; wait = 350; }
        setTimeout(tick, wait);
      };
      setTimeout(tick, 900);
    }

    /* avatar follows the pointer a little */
    const orbit = $('.avatar-orbit', hero);
    if (orbit && fine) {
      hero.addEventListener('pointermove', raf((e) => {
        const b = hero.getBoundingClientRect();
        orbit.style.setProperty('--px', `${((e.clientX - b.left) / b.width - .5) * 18}px`);
        orbit.style.setProperty('--py', `${((e.clientY - b.top) / b.height - .5) * 14}px`);
      }));
      hero.addEventListener('pointerleave', () => { orbit.style.setProperty('--px', '0px'); orbit.style.setProperty('--py', '0px'); });
    }
  }

  /* count-up numbers when they come into view */
  const counters = $$('.hero-stats strong');
  const countIO = new IntersectionObserver((entries) => entries.forEach((en) => {
    if (!en.isIntersecting) return;
    countIO.unobserve(en.target);
    const el = en.target, m = el.textContent.match(/^(\d+)(.*)$/);
    if (!m) return;
    const end = +m[1], suffix = m[2], t0 = performance.now(), dur = 1300;
    const step = (t) => {
      const p = Math.min(1, (t - t0) / dur), eased = 1 - Math.pow(1 - p, 4);
      el.textContent = Math.round(end * eased) + suffix;
      if (p < 1) requestAnimationFrame(step);
    };
    el.textContent = '0' + suffix;
    requestAnimationFrame(step);
  }), { threshold: .6 });
  counters.forEach((el) => countIO.observe(el));

  /* scroll reveal, staggered within each group */
  const selectors = ['.section-head', '.post-item', '.project-card', '.tool-card', '.timeline-item', '.portfolio-section-head', '.page-heading',
    '.about-heading', '.about-grid > *', '.cv-section-label', '.contact-layout > *', '.footer-top > div', '.fx-marquee', '.filter-tools', '.filter-chips',
    '.portfolio-jump', '.article-body > *', '.related-items', '.automation-intro', '.availability-box', '.detail-subtitle'];
  const targets = $$(selectors.join(',')).filter((el) => !el.closest('.hero') && !el.closest('.search-overlay'));
  const groupIndex = new Map();
  targets.forEach((el) => {
    const parent = el.parentElement;
    const n = groupIndex.get(parent) || 0;
    groupIndex.set(parent, n + 1);
    el.style.setProperty('--d', `${Math.min(n, 8) * 70}ms`);
    el.classList.add('fx-reveal');
  });
  const revealIO = new IntersectionObserver((entries) => entries.forEach((en) => {
    if (en.isIntersecting) { en.target.classList.add('fx-in'); revealIO.unobserve(en.target); }
  }), { rootMargin: '0px 0px -8% 0px', threshold: .08 });
  targets.forEach((el) => revealIO.observe(el));
  // anything already on screen at load, and anything filtered back into view later
  requestAnimationFrame(() => targets.forEach((el) => { if (el.getBoundingClientRect().top < innerHeight) el.classList.add('fx-in'); }));
  new MutationObserver(() => $$('.fx-reveal:not(.fx-in)').forEach((el) => { if (el.offsetParent && el.getBoundingClientRect().top < innerHeight) el.classList.add('fx-in'); }))
    .observe(document.body, { subtree: true, attributes: true, attributeFilter: ['hidden', 'style', 'class'] });

  if (!fine) return;

  /* spotlight + gentle tilt on cards */
  const cards = '.project-card, .tool-card, .post-item';
  document.addEventListener('pointermove', raf((e) => {
    const card = e.target.closest && e.target.closest(cards);
    if (!card) return;
    const b = card.getBoundingClientRect(), x = (e.clientX - b.left) / b.width, y = (e.clientY - b.top) / b.height;
    card.style.setProperty('--mx', `${x * 100}%`);
    card.style.setProperty('--my', `${y * 100}%`);
    if (!card.classList.contains('post-item')) {
      card.style.setProperty('--rx', `${(.5 - y) * 5}deg`);
      card.style.setProperty('--ry', `${(x - .5) * 6}deg`);
    }
  }));
  document.addEventListener('pointerout', (e) => {
    const card = e.target.closest && e.target.closest(cards);
    if (card && !card.contains(e.relatedTarget)) { card.style.setProperty('--rx', '0deg'); card.style.setProperty('--ry', '0deg'); }
  });

  /* primary buttons lean towards the pointer */
  $$('.hero-actions .button, .button.primary').forEach((btn) => {
    btn.addEventListener('pointermove', (e) => {
      const b = btn.getBoundingClientRect();
      btn.style.transform = `translate(${(e.clientX - b.left - b.width / 2) * .18}px, ${(e.clientY - b.top - b.height / 2) * .28}px)`;
    });
    btn.addEventListener('pointerleave', () => { btn.style.transform = ''; });
  });
})();
