@echo off
pandoc %1 -o %~n1.md --extract-media=media
echo Converted %1 to %~n1.md
