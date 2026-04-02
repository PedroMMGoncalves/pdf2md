@echo off
title PanAfGeo+ PDF to Markdown
echo.
echo  PanAfGeo+ -- PDF to Markdown Converter
echo  ----------------------------------------
echo  A abrir o browser automaticamente...
echo  Para fechar: CTRL+C nesta janela
echo.
python pdf2md.py
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo  ERRO: Python nao encontrado.
    echo  Instalar em https://www.python.org/downloads/
    echo  Activar "Add Python to PATH" durante a instalacao.
    pause
)
