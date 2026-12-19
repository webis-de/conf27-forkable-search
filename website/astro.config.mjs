import { defineConfig } from 'astro/config';

// For GitHub Pages set SITE_BASE=/<repo>/ at build time.
export default defineConfig({
  base: process.env.SITE_BASE || '/',
});
