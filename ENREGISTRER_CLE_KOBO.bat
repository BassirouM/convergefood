@echo off
setlocal
title ConvergeFood - Cle du compte Kobo de test
cd /d "%~dp0"
echo.
echo  ConvergeFood : cle du compte Kobo de test
echo  -------------------------------------------
echo  1. Dans Kobo, ouvrez les parametres du compte, onglet Securite.
echo  2. Affichez la cle d'API, puis copiez-la.
echo  3. Revenez dans cette fenetre, collez la cle ^(clic droit^), puis Entree.
echo.
echo  La cle reste sur cet ordinateur, dans le dossier instance.
echo  Elle n'est ni affichee ni publiee.
echo.
if not exist ".venv\Scripts\python.exe" (
  echo  L'application n'est pas encore installee : lancez d'abord DEMARRER.bat.
  echo.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" manage.py enregistrer_cle_kobo
if errorlevel 1 (
  echo.
  echo  LA CLE N'EST PAS ENREGISTREE. Relancez ce fichier pour recommencer.
) else (
  echo.
  echo  C'EST FAIT. Vous pouvez fermer cette fenetre.
)
echo.
pause
