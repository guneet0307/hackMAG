# Investment Group Forensics — Frontend

A privacy-conscious, multi-input investigation platform for analysing suspicious WhatsApp and
Telegram investment-group conversations. This repository contains the complete React frontend
(hackathon deliverable), prepared for integration with a separately developed Python FastAPI backend.

> All data shown in this build is **synthetic demonstration data**. Findings are behavioural
> indicators, not verified fraud detection, and never label individuals as scammers or groups as
> fraudulent.

## Tech stack

- React 18 + Vite (TypeScript)
- Tailwind CSS (custom cybersecurity design system)
- React Router DOM (8 routes)
- Recharts (activity, risk and timeline charts)
- React Flow (X-ray network map)
- jsPDF (report export)
- Axios (prepared API layer)
- Lucide React (icons)

## Getting started

```bash
npm install
npm run dev
```

The app runs at the address Vite prints (typically http://localhost:5173).

### Connecting the backend

1. Copy `.env.example` to `.env`.
2. Set `VITE_API_BASE_URL` to your FastAPI server, e.g. `http://localhost:8000`.
3. Restart the dev server.

With no base URL set, every analysis action runs in **demonstration mode**: the service layer
simulates a short analysis pass and loads clearly labelled synthetic data.

### Endpoints the frontend expects

| Method | Path                              | Function                       |
|--------|-----------------------------------|--------------------------------|
| POST   | `/api/analyze/chat`               | Chat export analysis           |
| POST   | `/api/analyze/screenshot`         | Screenshot analysis            |
| POST   | `/api/analyze/url`                | URL investigation              |
| POST   | `/api/analyze/text`               | Text investigation             |
| GET    | `/api/investigation/{id}`         | Investigation dataset          |
| GET    | `/api/report/{id}`                | Report dataset                 |

Integration surface: `src/services/api.ts` (Axios instance, error normalisation) and
`src/services/investigationService.ts` (one typed function per endpoint).

## Pages

| Route             | Page                                                        |
|-------------------|-------------------------------------------------------------|
| `/`               | Landing (hero, features, how it works, privacy, footer)     |
| `/investigation`  | Four-input workspace: chat, screenshot, URL, text           |
| `/dashboard`      | Metric cards, risk indicator, risk distribution, charts     |
| `/crowd-signals`  | Similar messages, testimonials, claims, bursts, URLs        |
| `/xray-map`       | Interactive React Flow network graph with node details      |
| `/pivot-timeline` | Per-minute / 5-minute charts, filters, event cards          |
| `/ghost-town`      | Conversation replay with hide-cluster filtering            |
| `/report`         | Full forensic report with PDF download and print            |
| `/dashboard/settings` | Backend integration status                              |

## Project structure

```
src/
  components/   navigation, dashboard, upload, charts, common (reusable UI)
  context/      shared investigation state + toasts
  data/         mockData.ts (all synthetic data, kept separate from UI)
  layouts/      public layout (navbar) and app layout (sidebar)
  pages/        one file per route
  services/     api.ts, investigationService.ts (FastAPI integration layer)
  utils/        formatting helpers
```

## Notes for the team

- Mock data is illustrative only and lives in `src/data/mockData.ts`; swapping the service layer
  to real responses requires no UI changes.
- The X-ray map connections indicate observed similarities — never common identity or coordinated
  intent, and this caveat is shown in the UI.
- Ghost Town filtering is view-only; original messages are never deleted or modified.
