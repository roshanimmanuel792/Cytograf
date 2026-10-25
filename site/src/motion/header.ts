// Header states: compact after scrolling, dark tone over [data-tone="dark"] sections, mobile menu.
// The header element persists across page transitions, so global listeners are bound once.
let bound = false;
let observer: IntersectionObserver | undefined;

export function header() {
  const h = document.querySelector<HTMLElement>('.site-header');
  if (!h) return;
  observer?.disconnect();
  const dark = new Set<Element>();
  observer = new IntersectionObserver((entries) => {
    for (const e of entries) e.isIntersecting ? dark.add(e.target) : dark.delete(e.target);
    h.dataset.tone = dark.size ? 'dark' : 'light';
  }, { rootMargin: '0px 0px -94% 0px' });  // only the strip under the header counts
  // scoped to main: the header carries data-tone itself and must never observe its own state
  document.querySelectorAll('main [data-tone="dark"]').forEach((s) => observer!.observe(s));
  h.dataset.tone = 'light';
  const path = location.pathname.replace(/\/$/, '') || '/';
  h.querySelectorAll<HTMLAnchorElement>('[data-nav]').forEach((a) =>
    a.getAttribute('href') === path ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'));
  setMenu(h, false);
  if (bound) return;
  bound = true;
  const onScroll = () => { h.dataset.scrolled = String(window.scrollY > 24); };
  window.addEventListener('scroll', onScroll, { passive: true });
  onScroll();
  h.querySelector('.menu-toggle')?.addEventListener('click', () => setMenu(h, h.dataset.menu !== 'open'));
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') setMenu(h, false); });
}

function setMenu(h: HTMLElement, open: boolean) {
  h.dataset.menu = open ? 'open' : 'closed';
  h.querySelector('.menu-toggle')?.setAttribute('aria-expanded', String(open));
  const word = h.querySelector('.menu-word');
  if (word) word.textContent = open ? 'Close' : 'Menu';
  document.documentElement.style.overflow = open ? 'hidden' : '';
}
