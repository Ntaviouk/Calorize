# Calorize frontend

React 19 + TypeScript + Vite + Tailwind CSS v4, installable as a PWA. See the [root README](../README.md) for the
project overview and [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md) for the API contract and design tokens.

```bash
npm install
npm run dev       # http://localhost:5173, /api is proxied to http://localhost:8000 (override with VITE_API_TARGET)
npm run lint      # oxlint
npm run build     # type-check with tsc, then build into dist/ (served by the backend in production)
npm run preview   # serve the production build locally
```

`scripts/make-icons.mjs` regenerates the PNG app icons from the SVG logo.

The service worker (`src/sw.ts`) only runs in production builds. Use `npm run build` + `npm run preview`, or the
backend serving `dist/`, to test push notifications.
