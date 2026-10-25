// AnimatedNumber: counts once when it enters the viewport, never loops. The real value is already in the HTML,
// so screen readers, no-JS visitors and reduced-motion users read it directly.
import { gsap } from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { reduced } from './config';

export function numbers(root: ParentNode = document) {
  if (reduced()) return;
  for (const el of root.querySelectorAll<HTMLElement>('[data-count]')) {
    const target = Number(el.dataset.count);
    const fmt = new Intl.NumberFormat('en-US', { maximumFractionDigits: Number(el.dataset.decimals ?? 0) });
    const state = { v: 0 };
    el.textContent = fmt.format(0);
    ScrollTrigger.create({
      trigger: el, start: 'top 88%', once: true,
      onEnter: () => gsap.to(state, { v: target, duration: 1.6, ease: 'expo.out', onUpdate: () => { el.textContent = fmt.format(state.v); } }),
    });
  }
}
