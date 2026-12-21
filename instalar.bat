@echo off
cd /d "%~dp0"
py -3.14 -m pip install -r requirements.txt
if errorlevel 1 (
  echo Nao foi possivel instalar as bibliotecas. Confira o Python 3.14 e a conexao.
  pause
  exit /b 1
)
echo Bibliotecas instaladas. Para emissao assistida, tenha o Microsoft Edge instalado.
pause
