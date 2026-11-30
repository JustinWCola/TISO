from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

backend = Path(SPECPATH).parent
analysis = Analysis(
    [str(backend / "scripts" / "desktop_server.py")],
    pathex=[str(backend)],
    datas=[
        (str(backend / "app" / "core" / "data"), "app/core/data"),
        (str(backend.parent / "frontend" / "dist"), "web"),
        *collect_data_files("tzdata"),
    ],
    hiddenimports=[
        "uvicorn.loops.auto", "uvicorn.protocols.http.h11_impl", "uvicorn.lifespan.on",
        *collect_submodules("tzdata"),
    ],
)
pyz = PYZ(analysis.pure)
exe = EXE(pyz, analysis.scripts, [], exclude_binaries=True, name="tiso-server", console=True)
coll = COLLECT(exe, analysis.binaries, analysis.datas, name="tiso-server")
