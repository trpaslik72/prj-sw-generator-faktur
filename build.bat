@echo off
setlocal
python -m pip install -r requirements.txt
python -m PyInstaller --noconsole --onefile --name CykloFaktury ^
  --add-data "assets;assets" ^
  main.py
if errorlevel 1 (
  echo Vytvoreni EXE se nezdařilo.
  exit /b 1
)
echo EXE je v slozce dist\CykloFaktury.exe
