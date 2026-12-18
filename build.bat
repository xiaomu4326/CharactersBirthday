@echo off
REM 打包 CharactersBirthday 为免安装多文件目录（使用与安装包相同的 spec 与图标）
REM 用户数据不放在程序目录，而是写入 %APPDATA%\CharactersBirthday
cd /d "%~dp0"

python -m PyInstaller --noconfirm --clean CharactersBirthday.spec
if errorlevel 1 exit /b 1

REM data 只放只读资源（语言、图标、许可），不放角色数据与设置
if not exist "dist\CharactersBirthday\data\lang" mkdir "dist\CharactersBirthday\data\lang"
xcopy /E /I /Y "data\lang" "dist\CharactersBirthday\data\lang" >nul
copy /Y "data\icon.png" "dist\CharactersBirthday\data\icon.png" >nul
copy /Y "data\LICENSE" "dist\CharactersBirthday\data\LICENSE" >nul

echo.
echo 打包完成：dist\CharactersBirthday\
echo 用户数据保存在 %APPDATA%\CharactersBirthday。
echo 如需标准安装包或便携 zip，请运行 build_windows_installer.ps1。
pause
