@echo off
for %%f in (*.md) do (
    pandoc "%%f" -o "%%~nf.docx" --reference-doc=reference.docx
    echo Converted %%f to %%~nf.docx
)
echo Done converting all markdown files.
