@echo off
setlocal
cd /d "%~dp0"
title METTRE EN LIGNE - ConvergeFood
echo.
echo  ConvergeFood : mise en ligne temporaire de la demonstration
echo  -----------------------------------------------------------
echo  Donnees fictives uniquement. Le lien marche tant que cette fenetre reste ouverte.
echo.
if not exist ".venv\Scripts\python.exe" (
  echo  Creation de l'environnement Python ^(.venv^)...
  py -3 -m venv .venv >nul 2>&1
  if not exist ".venv\Scripts\python.exe" python -m venv .venv >nul 2>&1
)
if not exist ".venv\Scripts\python.exe" (
  echo  Python est introuvable. Lancez d'abord DEMARRER.bat et suivez ses indications.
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
"%PY%" outils\mettre_en_ligne.py
echo.
pause
exit /b 0

:erreur_installation
echo.
echo  L'installation des bibliotheques a echoue. Verifiez la connexion Internet,
echo  puis relancez METTRE_EN_LIGNE.bat.
echo.
pause
exit /b 1
