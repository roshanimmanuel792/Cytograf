import { defineConfig } from 'astro/config';

export default defineConfig({
  site: 'http://localhost:4321',
  prefetch: { prefetchAll: true, defaultStrategy: 'hover' },
  devToolbar: { enabled: false },
});
