@echo off
pandoc %1 -o %~n1.pdf
echo Converted %1 to %~n1.pdf
