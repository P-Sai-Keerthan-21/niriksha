# Run from backend/: .venv\Scripts\python.exe -m PyInstaller packaging/tn-sidecar.spec
#     --distpath ../desktop/build --workpath build/pyinstaller --noconfirm
# Writes desktop/build/backend/tn-sidecar.exe with its files.
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

backend = Path(SPECPATH).parent
a = Analysis(
    [str(backend / "packaging" / "tn_sidecar.py")],
    pathex=[str(backend)],
    datas=[
        (str(backend / "migrations"), "migrations"),
        (str(backend / "app" / "documents" / "fonts"), "app/documents/fonts"),
        (str(backend / "app" / "assistant" / "models.json"), "app/assistant"),
        *copy_metadata("fastapi"),
        *collect_data_files("rapidocr_onnxruntime"),  # the three text recognition models
    ],
    hiddenimports=[*collect_submodules("app"), *collect_submodules("uvicorn"),
                   *collect_submodules("rapidocr_onnxruntime")],
    excludes=["tkinter", "tests", "scripts", "pip", "setuptools", "pandas", "matplotlib",
              "psycopg_binary"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, exclude_binaries=True, name="tn-sidecar", console=True, upx=False)
COLLECT(exe, a.binaries, a.datas, name="backend", upx=False)
