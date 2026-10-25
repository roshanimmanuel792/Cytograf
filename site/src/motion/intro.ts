// Intro + hero choreography. The intro runs only on the first home visit of a session, never under reduced motion
// (decided before paint by an inline script that adds html.has-intro), and lasts ~1.2 s: it reveals, it doesn't load.
import { gsap } from 'gsap';
import { dur, ease, reduced } from './config';

export function hero() {
  const root = document.querySelector<HTMLElement>('[data-hero]');
  if (!root || reduced()) return;
  const q = (s: string) => root.querySelectorAll<HTMLElement>(`[data-h="${s}"]`);
  const tl = gsap.timeline({ defaults: { ease: ease.out } });
  const intro = document.documentElement.classList.contains('has-intro') ? document.querySelector<HTMLElement>('.intro') : null;
  if (intro) {
    sessionStorage.setItem('oe-intro', '1');
    tl.from('.intro__mark', { opacity: 0, scale: 0.96, duration: 0.6 })
      .to('.intro__mark', { opacity: 0, y: -12, duration: 0.4, ease: ease.soft }, '+=0.15')
      .to(intro, { clipPath: 'inset(0 0 100% 0)', duration: 0.7, ease: ease.inOut }, '-=0.2')
      .add(() => { document.documentElement.classList.remove('has-intro'); intro.style.clipPath = ''; });
  }
  tl.fromTo(q('visual'), { clipPath: 'inset(12% 0 12% 0)', scale: 1.06 }, { clipPath: 'inset(0% 0 0% 0)', scale: 1, duration: dur.hero * 1.3, ease: ease.inOut }, intro ? '-=0.55' : 0)
    .fromTo(q('label'), { opacity: 0, y: 12 }, { opacity: 1, y: 0, duration: dur.slow }, '<0.15')
    .fromTo(root.querySelectorAll('[data-h="title"] .ln > span'), { yPercent: 105, y: 0 }, { yPercent: 0, y: 0, duration: dur.hero, stagger: 0.09 }, '<0.1')
    .fromTo(q('lede'), { opacity: 0, y: 18 }, { opacity: 1, y: 0, duration: dur.slow }, '<0.35')
    .fromTo(q('cta'), { opacity: 0, y: 14 }, { opacity: 1, y: 0, duration: dur.slow, stagger: 0.08 }, '<0.12')
    .fromTo(q('meta'), { opacity: 0 }, { opacity: 1, duration: dur.slow }, '<0.2');
}
