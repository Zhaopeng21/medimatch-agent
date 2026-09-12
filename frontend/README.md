# MediMatch Frontend

The active frontend is the React and TypeScript application in `web/`.

It communicates with FastAPI over HTTP and never imports Python AI modules
directly. Start the backend separately, then run:

```powershell
cd web
pnpm.cmd dev
```

Open <http://localhost:3000>.
