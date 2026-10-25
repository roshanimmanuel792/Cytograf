// Scroll storytelling.
//  [data-steps]: the step crossing the viewport's centre line becomes active (container gets data-active=i);
//                the sticky visual reacts in CSS, so the logic stays tiny and works with reduced motion.
//  [data-parallax]: an image counter-moves inside its frame (scrubbed, transform only).
//  [data-chapter]: feeds the "02 / 05" chapter indicator on the home page.
import { gsap } from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { reduced } from './config';

const observers: IntersectionObserver[] = [];

export function scroll(root: ParentNode = document) {
  observers.splice(0).forEach((o) => o.disconnect());
  for (const box of root.querySelectorAll<HTMLElement>('[data-steps]')) {
    const steps = [...box.querySelectorAll<HTMLElement>('[data-step]')];
    const marks = [...box.querySelectorAll<HTMLElement>('[data-at]')];
    const set = (i: number) => {
      box.dataset.active = String(i);
      for (const m of marks) {  // elements tied to step N light up once the story reaches N
        const at = Number(m.dataset.at);
        m.classList.toggle('lit', at <= i);
        m.classList.toggle('now', at === i);
      }
    };
    const o = new IntersectionObserver((entries) => {
      for (const e of entries) if (e.isIntersecting) set(steps.indexOf(e.target as HTMLElement));
    }, { rootMargin: '-48% 0px -48% 0px' });
    steps.forEach((s) => o.observe(s));
    set(0);
    observers.push(o);
  }
  if (!reduced()) {
    for (const img of root.querySelectorAll<HTMLElement>('[data-parallax]')) {
      gsap.fromTo(img, { yPercent: -6 }, { yPercent: 6, ease: 'none',
        scrollTrigger: { trigger: img.parentElement, start: 'top bottom', end: 'bottom top', scrub: true } });
    }
  }
  const ind = document.querySelector<HTMLElement>('.chapters');
  const chapters = [...root.querySelectorAll<HTMLElement>('[data-chapter]')];
  if (ind && chapters.length) {
    const num = ind.querySelector('.chapters__n')!, name = ind.querySelector('.chapters__name')!;
    const bar = ind.querySelector<HTMLElement>('.chapters__bar')!;
    chapters.forEach((c, i) => ScrollTrigger.create({
      trigger: c, start: 'top 55%', end: 'bottom 55%',
      onToggle: (self) => { if (self.isActive) { num.textContent = String(i + 1).padStart(2, '0'); name.textContent = c.dataset.chapter!; } },
    }));
    ScrollTrigger.create({ start: 0, end: 'max', onUpdate: (s) => { bar.style.transform = `scaleX(${s.progress})`; } });
    // visible from the second chapter until the last one ends, so it never sits on top of the hero's own counter
    ScrollTrigger.create({ trigger: chapters[1] ?? chapters[0], start: 'top 70%', endTrigger: chapters[chapters.length - 1],
                           end: 'bottom 40%', onToggle: (s) => ind.classList.toggle('is-on', s.isActive) });
  }
}
