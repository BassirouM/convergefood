@echo off
setlocal
cd /d "%~dp0"
title ConvergeFood - Ordinateur garde allume
echo.
echo  ConvergeFood : l'ordinateur reste allume
echo  -------------------------------------------
echo  Tant que cette fenetre reste ouverte, l'ordinateur ne se met pas en veille.
echo  L'ecran peut s'eteindre : c'est normal.
echo  Gardez le chargeur branche et le capot ouvert : un capot ferme met en veille.
echo  Pour arreter : fermez cette fenetre. Aucun reglage de Windows n'est modifie.
echo.
if not exist ".venv\Scripts\python.exe" (
  echo  L'application n'est pas encore installee : lancez d'abord DEMARRER.bat.
  echo.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" outils\garder_allume.py
echo.
pause
