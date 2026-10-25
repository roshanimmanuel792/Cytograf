// Contextual cursor label ("View →", "Explore"). Fine pointers only; it never replaces the native cursor,
// never intercepts clicks (pointer-events: none) and is off under reduced motion.
import { gsap } from 'gsap';
import { finePointer, reduced } from './config';

let bound = false;
export function cursor() {
  const el = document.querySelector<HTMLElement>('.cursor');
  if (!el || bound || !finePointer() || reduced()) return;
  bound = true;
  const label = el.querySelector('span')!;
  const x = gsap.quickTo(el, 'x', { duration: 0.45, ease: 'power3' });
  const y = gsap.quickTo(el, 'y', { duration: 0.45, ease: 'power3' });
  window.addEventListener('pointermove', (e) => { x(e.clientX); y(e.clientY); }, { passive: true });
  document.addEventListener('pointerover', (e) => {
    const t = (e.target as HTMLElement).closest<HTMLElement>('[data-cursor]');
    el.classList.toggle('is-on', !!t);
    if (t) label.textContent = t.dataset.cursor!;
  });
  document.addEventListener('astro:before-swap', () => el.classList.remove('is-on'));
}
