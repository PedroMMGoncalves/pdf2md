@echo off
title PanAfGeo+ PDF to Markdown
cd /d "%~dp0"

echo.
echo  PanAfGeo+ -- PDF to Markdown Converter
echo  ----------------------------------------
echo  A abrir o browser automaticamente...
echo  Para fechar: CTRL+C nesta janela
echo.

REM Prefer bundled embedded Python if present (offline kit); else fall back to system Python
if exist "_dev\python\python.exe" (
    "_dev\python\python.exe" pdf2md.py
) else (
    python pdf2md.py
)

if errorlevel 1 (
    echo.
    echo  ERRO: Problema ao iniciar pdf2md.
    echo  Verificar se Python esta instalado:
    echo    https://www.python.org/downloads/
    echo  Activar "Add Python to PATH" durante a instalacao.
    echo.
    echo  Alternativa offline: colocar um Python embebido em _dev\python\
    pause
)
