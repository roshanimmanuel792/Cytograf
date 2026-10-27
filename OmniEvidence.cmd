@echo off
rem OmniEvidence launcher: start the project-local PostgreSQL cluster, migrate to head, open the live query console.
cd /d "%~dp0"
set "BASH=%ProgramFiles%\Git\bin\bash.exe"
if not exist "%BASH%" ( echo Git Bash not found at "%BASH%". & pause & exit /b 1 )
if not exist ".pgdata" ( echo No cluster yet: run  db/cluster.sh init  once from Git Bash. & pause & exit /b 1 )
"%BASH%" db/cluster.sh status >nul 2>&1 || "%BASH%" db/cluster.sh start || ( echo Could not start PostgreSQL. & pause & exit /b 1 )
uv run alembic upgrade head || ( echo Migration failed. & pause & exit /b 1 )
uv run python -m omnievidence.console
pause
