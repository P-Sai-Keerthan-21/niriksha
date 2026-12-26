# NIRIKSHA desktop application

Electron and React. It starts the backend and shows it. See `docs/architecture/ARCHITECTURE_V1.md`.

| Command, in `desktop/` | What it does |
|---|---|
| `npm ci` | Installs the exact versions. Needs the internet, once |
| `npm start` | Builds and starts the program with the real backend |
| `npm run start:mock` | Starts it with invented data and no backend |
| `npm run typecheck`, `npm run lint`, `npm test` | Checks |
| `npm run e2e` | Clicks through the program with the stand-in |
| `npm run dist` | Folder and ZIP in `release/` |

The whole demonstration with the real backend, from `backend/`:

```powershell
npm --prefix ..\desktop run build:dev; $env:TN_DESKTOP = '1'; $env:TN_PG_INTEGRATION = '1'; .venv\Scripts\python.exe -m unittest tests.test_desktop_integration
```

With `$env:TN_TEST_MODEL = '1'` it also asks the installed model five questions.
