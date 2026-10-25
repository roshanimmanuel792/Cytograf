// Motion entry point. Astro's ClientRouter swaps pages without reloads, so every page-scoped animation is created
// inside a gsap.context on `astro:page-load` and reverted on `astro:before-swap`. Persistent pieces bind once.
import { gsap } from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { cursor } from './cursor';
import { header } from './header';
import { hover } from './hover';
import { hero } from './intro';
import { numbers } from './numbers';
import { reveal } from './reveal';
import { scroll } from './scroll';

gsap.registerPlugin(ScrollTrigger);
gsap.config({ nullTargetWarn: false });  // choreography groups are optional per page (e.g. no CTAs on inner pages)
let ctx: gsap.Context | undefined;

document.addEventListener('astro:page-load', () => {
  document.documentElement.classList.add('js');
  header();
  cursor();
  ctx = gsap.context(() => {
    hero();
    reveal();
    numbers();
    scroll();
    hover();
  });
  // fonts and images can shift layout after first paint; recompute trigger positions once they settle
  document.fonts?.ready.then(() => ScrollTrigger.refresh());
});

document.addEventListener('astro:before-swap', () => {
  ctx?.revert();
  ScrollTrigger.getAll().forEach((t) => t.kill());
});
