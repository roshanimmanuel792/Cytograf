// Scroll reveals. Three primitives, chosen per element with data-reveal:
//   (default) rise + fade · "mask" clip-path wipe with a counter-moving image · "line" split-line headline.
import { gsap } from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { dur, ease } from './config';

export function reveal(root: ParentNode = document) {
  for (const el of root.querySelectorAll<HTMLElement>('[data-reveal]:not([data-revealed])')) {
    el.dataset.revealed = '';
    const kind = el.dataset.reveal;
    const tl = gsap.timeline({ paused: true, delay: Number(el.dataset.delay ?? 0) });
    tl.add(() => el.classList.add('is-in'), 0);  // lets CSS-only details (e.g. chart bars) join the reveal
    if (kind === 'mask') {
      tl.to(el, { clipPath: 'inset(0% 0 0 0)', duration: dur.slow * 1.3, ease: ease.inOut })
        .to(el.children, { y: 0, scale: 1, duration: dur.slow * 1.6, ease: ease.out }, 0.1);  // yPercent belongs to parallax
    } else if (kind === 'line') {
      tl.to(el.querySelectorAll('.ln > span'), { y: 0, yPercent: 0, duration: dur.slow * 1.1, ease: ease.out, stagger: 0.08 });
    } else {
      tl.to(el, { opacity: 1, y: 0, duration: dur.slow, ease: ease.out });
    }
    if (el.dataset.now !== undefined) tl.play();  // above the fold: choreographed by the page, not by scroll
    else ScrollTrigger.create({ trigger: el, start: 'top 88%', once: true, onEnter: () => tl.play() });
  }
}
