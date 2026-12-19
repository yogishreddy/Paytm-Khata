@echo off
setlocal
cd /d "%~dp0api"
where node >nul 2>&1 || (echo Install Node.js 22 or newer first. & pause & exit /b 1)
if not exist node_modules\@electric-sql\pglite (
  call npm ci --include=dev || (pause & exit /b 1)
)
echo Open http://127.0.0.1:4180 in Chrome when the API is listening.
echo This rehearsal uses fictional records and resets when closed.
call npm run rehearse
pause
