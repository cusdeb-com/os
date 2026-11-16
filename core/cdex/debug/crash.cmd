@echo off
rem AeDebug handler installed by "cdex-debug crash enable": crash.cmd <pid> <event>
rem Writes a minidump and a text report (exception, registers, backtrace).
set d=%LOCALAPPDATA%\CDEX\crashes
if not exist "%d%" mkdir "%d%"
set b=%d%\crash-%1-%RANDOM%
winedbg --minidump "%b%.mdmp" %1 %2 > "%b%.txt" 2>&1
