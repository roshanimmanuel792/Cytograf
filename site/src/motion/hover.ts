// Work list: a preview image follows the pointer inside the list and swaps per row.
// Magnetic buttons drift a few pixels toward the pointer. Desktop-only enhancements; rows stay plain links.
import { gsap } from 'gsap';
import { finePointer, reduced } from './config';

export function hover(root: ParentNode = document) {
  if (!finePointer() || reduced()) return;
  for (const list of root.querySelectorAll<HTMLElement>('[data-follow]')) {
    const img = list.querySelector<HTMLElement>('.follow')!;
    const x = gsap.quickTo(img, 'x', { duration: 0.6, ease: 'power3' });
    const y = gsap.quickTo(img, 'y', { duration: 0.6, ease: 'power3' });
    list.addEventListener('pointermove', (e) => {
      const r = list.getBoundingClientRect();
      x(e.clientX - r.left); y(e.clientY - r.top);
    });
    list.addEventListener('pointerleave', () => gsap.to(img, { autoAlpha: 0, scale: 0.85, duration: 0.35, ease: 'power2.out' }));
    for (const row of list.querySelectorAll<HTMLElement>('[data-img]')) {
      row.addEventListener('pointerenter', () => {
        img.querySelectorAll<HTMLElement>('img').forEach((i) => { i.style.opacity = i.dataset.key === row.dataset.img ? '1' : '0'; });
        gsap.to(img, { autoAlpha: 1, scale: 1, duration: 0.5, ease: 'expo.out' });
      });
    }
  }
  for (const b of root.querySelectorAll<HTMLElement>('[data-magnetic]')) {
    const x = gsap.quickTo(b, 'x', { duration: 0.5, ease: 'power3' });
    const y = gsap.quickTo(b, 'y', { duration: 0.5, ease: 'power3' });
    b.addEventListener('pointermove', (e) => {
      const r = b.getBoundingClientRect();
      x((e.clientX - r.left - r.width / 2) * 0.18); y((e.clientY - r.top - r.height / 2) * 0.28);
    });
    b.addEventListener('pointerleave', () => { x(0); y(0); });
  }
}
