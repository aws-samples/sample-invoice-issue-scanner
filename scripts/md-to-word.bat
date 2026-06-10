@echo off
pandoc %1 -o %~n1.docx --reference-doc=reference.docx
echo Converted %1 to %~n1.docx
