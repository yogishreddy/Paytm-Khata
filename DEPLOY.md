# Public judging demo

Deploy the root render.yaml as one free Node web service. Use the repository root, build with `npm ci --prefix api --include=dev` and start with `node api/public.js`. Check /api/ready. No database account or API keys are needed. To test locally run the same commands and open http://localhost:3000.

The free instance uses in-memory SQLite with Node 24. Local rehearsal continues to use PGlite. Each click on Try the demo shop creates an isolated shop. Phone login is disabled. Guest sessions expire after two hours. Older shops are pruned on later guest visits after three hours. All records disappear when the process restarts. Use fictional data only. Browser speech can use external processing.

Open the site before the pitch to allow time for startup. For a fresh run log out from Summary or use a private window. Keep Rehearse.cmd available for a local backup.
