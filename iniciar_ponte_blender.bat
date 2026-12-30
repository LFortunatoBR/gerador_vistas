@echo off
title Ponte Render Blender Headless (Gerador Vistas BIM)
echo Iniciando Ponte Headless do Blender em http://127.0.0.1:8765 ...
echo (O Blender rodara em segundo plano / off-screen e retornara somente a imagem renderizada)
echo.
python "%~dp0ponte_render_blender.py" --host 127.0.0.1 --porta 8765
pause
