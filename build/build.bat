@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0.."

echo [1/3] 核心逻辑测试
python -m unittest discover -s tests
if errorlevel 1 goto err

echo.
echo [2/3] 打包单文件 EXE
python -m pip install --upgrade pyinstaller pillow >nul
if errorlevel 1 goto err

echo 生成图标
python tools\make_icon.py
if errorlevel 1 goto err

python -m PyInstaller --noconfirm --clean --onefile --windowed --name ClickFlow ^
  --icon assets\clickflow.ico --add-data "assets;assets" run.py
if errorlevel 1 goto err

echo.
echo [3/3] 打包安装包
set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%ISCC%" (
  "%ISCC%" build\installer.iss
) else (
  echo 未找到 Inno Setup 6，跳过安装包。dist\ClickFlow.exe 可直接分发。
)

echo.
echo 完成：dist\ClickFlow.exe ^(单文件^)，dist\ClickFlow-Setup-*.exe ^(安装包^)
pause
exit /b 0

:err
echo.
echo 构建失败，请看上面的报错。
pause
exit /b 1
