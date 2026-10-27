@echo off
rem OmniEvidence launcher: start the project-local PostgreSQL cluster, migrate to head, open the app: the website at http://127.0.0.1:8765 and the live console at /console.
cd /d "%~dp0"
set "BASH=%ProgramFiles%\Git\bin\bash.exe"
if not exist "%BASH%" ( echo Git Bash not found at "%BASH%". & pause & exit /b 1 )
if not exist ".pgdata" ( echo No cluster yet: run  db/cluster.sh init  once from Git Bash. & pause & exit /b 1 )
"%BASH%" db/cluster.sh status >nul 2>&1 || "%BASH%" db/cluster.sh start || ( echo Could not start PostgreSQL. & pause & exit /b 1 )
uv run alembic upgrade head || ( echo Migration failed. & pause & exit /b 1 )
if not exist "site\dist\index.html" (
  echo Building the website once, this takes a minute...
  call npm --prefix site run build || ( echo Website build failed; run npm install in site first. & pause & exit /b 1 )
)
uv run python -m omnievidence.console
pause
