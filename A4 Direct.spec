# PyInstaller runs this file from the independent desktop project.
a = Analysis(
    ["app.py"],
    datas=[("windows.ps1", ".")],
    excludes=["tkinter", "pytest", "PIL.AvifImagePlugin", "PIL._avif"],
)

# The preview is a raster QWidget. No OpenGL context or software GL driver is used.
a.binaries = [item for item in a.binaries if not item[0].lower().endswith("opengl32sw.dll")]
a.datas = [item for item in a.datas if not item[0].endswith(".qm") or item[0].endswith("_fr.qm")]
exe = EXE(
    PYZ(a.pure), a.scripts, a.binaries, a.datas, [],
    name="A4 Direct", console=False, upx=False, icon="build/icon.png",
)
