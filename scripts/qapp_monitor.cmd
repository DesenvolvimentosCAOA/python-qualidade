@echo off
rem Abre o monitor do QAPP numa janela visivel (o servico roda na sessao 0 e nao mostra janelas).
title QAPP Server Monitor
cd /d "%~dp0.."
mode con: cols=118 lines=48 >nul 2>&1
if "%QAPP_MONITOR_PORT%"=="" set "QAPP_MONITOR_PORT=8000"
".venv\Scripts\python.exe" "scripts\server_runtime_monitor.py" --port %QAPP_MONITOR_PORT% --disk D:\ %*
