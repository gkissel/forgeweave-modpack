@echo off
rem @NAME@ @VERSION@: downloads the mods and NeoForge on the first run, then starts the server.
setlocal
cd /d "%~dp0"
if not defined JAVA set "JAVA=java"

set "MAJOR=0"
"%JAVA%" -version 2>java-version.tmp
for /f "tokens=3" %%v in ('findstr /i "version" java-version.tmp') do for /f "tokens=1 delims=." %%m in ("%%~v") do set "MAJOR=%%m"
del /q java-version.tmp
if %MAJOR% LSS 21 (
  echo Java 21 is needed. Precisa do Java 21.
  exit /b 1
)

call :get "@PACKWIZ_URL@" packwiz-installer.jar @PACKWIZ_SHA256@ || exit /b 1
"%JAVA%" -cp packwiz-installer.jar link.infra.packwiz.installer.Main -g -s server packwiz/pack.toml || exit /b 1

rem Written once, so an update never replaces the owner's own settings.
if not exist user_jvm_args.txt echo -Xmx6G> user_jvm_args.txt
if not exist server.properties echo motd=@NAME@> server.properties

set "ARGS=libraries/net/neoforged/neoforge/@NEOFORGE@/win_args.txt"
if exist "%ARGS%" goto installed
call :get "@NEOFORGE_URL@" neoforge-installer.jar @NEOFORGE_SHA256@ || exit /b 1
"%JAVA%" -jar neoforge-installer.jar --installServer || exit /b 1
del /q neoforge-installer.jar neoforge-installer.jar.log run.sh run.bat 2>nul
:installed

findstr /b /c:"eula=true" eula.txt >nul 2>&1
if errorlevel 1 (
  echo Read https://aka.ms/MinecraftEULA and, if you agree, write eula=true in eula.txt. Then start again.
  echo Leia https://aka.ms/MinecraftEULA e, se concordar, escreva eula=true em eula.txt. Depois inicie de novo.
  if not exist eula.txt echo eula=false> eula.txt
  exit /b 1
)

"%JAVA%" @user_jvm_args.txt @%ARGS% nogui %*
exit /b %errorlevel%

rem get url file sha256
:get
if exist %2 call :check %2 %3 && exit /b 0
echo Downloading %2
curl -fsSL --retry 3 -o %2.part "%~1" || exit /b 1
call :check %2.part %3 && move /y %2.part %2 >nul && exit /b 0
del /q %2.part
echo %2: the download is damaged or was changed. Try again.
exit /b 1

:check
certutil -hashfile %1 SHA256 | findstr /i /x "%2" >nul
exit /b %errorlevel%
