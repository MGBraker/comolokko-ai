@echo off
title Comolokko AI Pro Baslatici
if "%~1"=="--server-only" (
    powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0baslat_motor.ps1" -ServerOnly
) else (
    powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0baslat_motor.ps1"
)
