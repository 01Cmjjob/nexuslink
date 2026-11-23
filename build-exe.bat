@echo off
chcp 65001 >nul
set PY=D:\python314\python.exe
set ROOT=D:\我的开发\工具\远程调试\NexusLink
taskkill /F /IM NexusLink.exe 2>nul
taskkill /F /IM NexusLinkServer.exe 2>nul
echo === 打包客户端 NexusLink.exe ===
"%PY%" -m PyInstaller --noconfirm --onefile --windowed --name NexusLink ^
  --icon "%ROOT%\src\NexusLink.ico" ^
  --add-data "%ROOT%\bin\chisel.exe;." ^
  --distpath "%ROOT%\dist" --workpath "%ROOT%\build" --specpath "%ROOT%\build" ^
  "%ROOT%\src\NexusLink.pyw"
if errorlevel 1 exit /b 1

echo === 打包服务端 NexusLinkServer.exe ===
"%PY%" -m PyInstaller --noconfirm --onefile --windowed --name NexusLinkServer ^
  --icon "%ROOT%\src\NexusLink.ico" ^
  --add-data "%ROOT%\bin\chisel.exe;." ^
  --add-data "%ROOT%\bin\chisel_linux_amd64;." ^
  --distpath "%ROOT%\dist" --workpath "%ROOT%\build-srv" --specpath "%ROOT%\build-srv" ^
  "%ROOT%\src\NexusLinkServer.pyw"
if errorlevel 1 exit /b 1

echo === 完成 ===
dir "%ROOT%\dist\NexusLink.exe" "%ROOT%\dist\NexusLinkServer.exe"
