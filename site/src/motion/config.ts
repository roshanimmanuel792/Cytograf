// Motion tokens shared by every animation (mirrors --d-* / --ease-* in tokens.css).
export const ease = { out: 'expo.out', soft: 'power2.out', inOut: 'power4.inOut' } as const;
export const dur = { fast: 0.18, base: 0.42, slow: 0.8, hero: 1.1 } as const;
export const reduced = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;
export const finePointer = () => window.matchMedia('(hover: hover) and (pointer: fine)').matches;
