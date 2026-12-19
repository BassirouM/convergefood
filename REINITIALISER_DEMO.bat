@echo off
setlocal
cd /d "%~dp0"
title Reinitialiser la demonstration ConvergeFood
echo.
echo  Reinitialiser la demonstration ConvergeFood
echo  -------------------------------------------
echo  Toutes les donnees de demonstration reviennent au lundi 19 avril 2027 :
echo  plans, visites, fiches, documents, stocks, prix, seances, courriels
echo  et comptes de test. Ce qui a ete saisi pendant la presentation est efface.
echo.
if not exist ".venv\Scripts\python.exe" (
  echo  L'application n'est pas encore installee : lancez d'abord DEMARRER.bat.
  echo.
  pause
  exit /b 1
)
set "REPONSE="
set /p "REPONSE= Tapez O puis Entree pour confirmer (autre touche : annuler) : "
if /i not "%REPONSE%"=="O" (
  echo.
  echo  Rien n'a ete modifie.
  echo.
  pause
  exit /b 0
)
echo.
echo  Reinitialisation en cours ^(une vingtaine de secondes^)...
".venv\Scripts\python.exe" manage.py demo_setup --reset
if errorlevel 1 (
  echo.
  echo  La reinitialisation a echoue. Lisez le message ci-dessus.
  echo  Le journal de l'application est dans instance\logs\app.log.
  echo.
  pause
  exit /b 1
)
echo.
echo  Demonstration reinitialisee. Si l'application est ouverte dans le
echo  navigateur, reconnectez-vous.
echo.
pause
endlocal
