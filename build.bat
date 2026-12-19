@echo off
rem Build the RAM-resident reader. Output: out\reader.bin
setlocal
set CC=C:\Keil_v5\ARM\ARMCC\bin
cd /d "%~dp0"
if not exist out mkdir out
"%CC%\armcc.exe" --c99 --cpu=Cortex-M4 --fpu=softvfp -O2 -c reader.c -o out\reader.o || exit /b 1
"%CC%\armcc.exe" --c99 --cpu=Cortex-M4 --fpu=softvfp -O2 -c ..\LcdDemo\startup.c -o out\startup.o || exit /b 1
"%CC%\armlink.exe" --cpu=Cortex-M4 --fpu=softvfp --scatter=ram.sct --entry=__main --map --list=out\reader.map --symbols out\startup.o out\reader.o -o out\reader.axf || exit /b 1
"%CC%\fromelf.exe" --bin --output=out\reader.bin out\reader.axf || exit /b 1
echo Build OK
