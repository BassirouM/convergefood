@echo off
setlocal
title ConvergeFood - Essai de la liaison avec Kobo
cd /d "%~dp0"
echo.
echo  ConvergeFood : essai de la liaison avec un vrai Kobo
echo  ----------------------------------------------------
echo  Cet essai utilise la cle rangee par ENREGISTRER_CLE_KOBO.bat.
echo  Il cree les formulaires dans le compte Kobo de test, verifie
echo  que Kobo repond, puis envoie et supprime une soumission d'essai.
echo  Comptez deux a trois minutes. Internet est necessaire.
echo.
if not exist ".venv\Scripts\python.exe" (
  echo  L'application n'est pas encore installee : lancez d'abord DEMARRER.bat.
  echo.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" outils\essayer_kobo_reel.py
echo.
pause
