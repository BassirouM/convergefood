@echo off
setlocal
cd /d "%~dp0"
title Plans d'engagement ConvergeFood
echo.
echo  ConvergeFood : demarrage
echo  -------------------------------------------
if not exist ".venv\Scripts\python.exe" (
  echo  Creation de l'environnement Python ^(.venv^)...
  py -3 -m venv .venv >nul 2>&1
  if not exist ".venv\Scripts\python.exe" python -m venv .venv >nul 2>&1
)
if not exist ".venv\Scripts\python.exe" (
  echo.
  echo  Python est introuvable. Installez Python 3.12 ou plus recent depuis
  echo  https://www.python.org/downloads/ en cochant "Add python.exe to PATH",
  echo  puis relancez DEMARRER.bat.
  echo.
  pause
  exit /b 1
)
set "PY=.venv\Scripts\python.exe"
"%PY%" -c "import django, openpyxl, requests, whitenoise, waitress, dotenv, PIL, qrcode, docx" >nul 2>&1
if errorlevel 1 (
  echo  Installation des bibliotheques ^(premiere fois : quelques minutes^)...
  "%PY%" -m pip install --disable-pip-version-check -q -r requirements.txt
  if errorlevel 1 goto erreur_installation
)
if not exist ".env" copy ".env.exemple" ".env" >nul
echo  Preparation de la base de donnees...
"%PY%" manage.py migrate --noinput >nul
if errorlevel 1 goto erreur
"%PY%" manage.py collectstatic --noinput >nul
if errorlevel 1 goto erreur
echo  Chargement de la demonstration ^(premier demarrage seulement^)...
"%PY%" manage.py demo_setup --si-vide
if errorlevel 1 goto erreur
echo.
echo  L'application est prete : http://127.0.0.1:8000/
echo  Gardez cette fenetre ouverte pendant la demonstration.
echo  Pour arreter : fermez cette fenetre ou appuyez sur Ctrl+C.
echo.
start "" "http://127.0.0.1:8000/"
"%PY%" -m waitress --listen=127.0.0.1:8000 convergefood.wsgi:application
goto fin

:erreur_installation
echo.
echo  L'installation des bibliotheques a echoue. Verifiez la connexion Internet
echo  ^(necessaire seulement la premiere fois^), puis relancez DEMARRER.bat.
echo.
pause
exit /b 1

:erreur
echo.
echo  Une etape a echoue. Lisez le message ci-dessus, puis relancez DEMARRER.bat.
echo  Le journal de l'application est dans instance\logs\app.log.
echo.
pause
exit /b 1

:fin
endlocal
