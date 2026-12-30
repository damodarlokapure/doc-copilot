# Frontend setup

This project uses a Vite + React SPA because the frontend is an internal tool that mainly needs fast iteration, authenticated app flows, and a clean connection to the FastAPI backend. We do not need the extra server-rendering, SEO, or full-stack routing features that Next.js is optimized for.

## Init (from empty `frontend/`)

```bash
cd frontend
pnpm create vite . --template react-ts
pnpm install
pnpm add react-router-dom @supabase/supabase-js
pnpm add -D tailwindcss @tailwindcss/vite
```

Before initializing shadcn/ui, configure Tailwind CSS v4 and the `@/*` import
alias:

- Add `@import "tailwindcss";` at the top of `src/index.css`.
- Register `@tailwindcss/vite` in the Vite `plugins` array.
- Map `@` to `src` in `vite.config.ts` and map `@/*` to `./src/*` in both
	`tsconfig.json` and `tsconfig.app.json`.

Then initialize the selected Vite + Radix + Nova setup:

```bash
pnpm dlx shadcn@latest init --template vite --base radix --preset nova
```

## Run

```bash
cd frontend
pnpm install
pnpm dev
```

## Check

```bash
pnpm tsc --noEmit
pnpm lint
```
