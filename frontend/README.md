# video-to-text frontend

React 18 + Vite + TypeScript SPA. All user-facing strings are inlined Traditional Chinese (zh-TW). See `CONVENTIONS.md` for the coding conventions enforced by ESLint + review.

## Run

```bash
npm install
npm run dev   # http://localhost:5173, proxies /api/* to http://localhost:8000
```

## Test

```bash
npm test
npm run lint
```

## No i18n library

We do not use `react-i18next` or message catalogues. Strings are inlined in the components. When (if) we add a second language, swap this paragraph for an `i18n/` directory and the migration is mechanical.
