param([string]$Python="python")
$ErrorActionPreference='Stop'
Push-Location $PSScriptRoot
try {
 & $Python -m PyInstaller --noconfirm --clean --windowed --onefile --name OtoSearch-2.3.2 --icon oto.ico --add-data "model;model" --collect-binaries onnxruntime --exclude-module sympy --exclude-module torch --exclude-module huggingface_hub --add-data "index.html;." --add-data "album.json;." --add-data "sakura.json;." --add-data "logo.png;." --add-data "oto.ico;." --exclude-module tkinter --exclude-module PIL --distpath ..\outputs --workpath ..\work\oto\build main.py
 if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed." }
} finally { Pop-Location }
