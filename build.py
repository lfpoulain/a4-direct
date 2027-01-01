"""Build the standalone executable, portable archive and per-user Windows installer."""

import hashlib
import os
import subprocess
import sys
from importlib.metadata import distributions
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from PySide6.QtCore import QCoreApplication, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

from installer import DEST, PORTABLE, build_msi
from widgets import LOGO

ROOT = Path(__file__).resolve().parent


def portable():
    """Only explicit project files and runtime notices go in the portable distribution."""
    bundle = PORTABLE
    with ZipFile(bundle, "w", compression=ZIP_DEFLATED) as archive:
        archive.write(ROOT / "dist/A4 Direct.exe", "A4 Direct.exe")
        archive.write(ROOT / "Demarrage.txt", "Demarrage.txt")
        for path in ("LGPL-3.0-only.txt", "GPL-3.0-only.txt"):
            archive.write(ROOT / "third_party/qt" / path, "Licences/Qt/" + path)
        archive.write(Path(sys.base_prefix) / "LICENSE.txt", "Licences/Python.txt")
        packages = {"bleak", "pillow", "pypdfium2", "pyside6-essentials", "shiboken6", "typing-extensions",
                    "winrt-runtime", "winrt-windows-devices-bluetooth", "winrt-windows-devices-radios",
                    "winrt-windows-devices-bluetooth-advertisement", "winrt-windows-devices-enumeration",
                    "winrt-windows-devices-bluetooth-genericattributeprofile", "winrt-windows-foundation",
                    "winrt-windows-foundation-collections", "winrt-windows-storage-streams"}
        notices = ["Qt for Python · LGPL-3.0", "https://www.gnu.org/licenses/lgpl-3.0.html",
                   "https://code.qt.io/cgit/pyside/pyside-setup.git/", "https://code.qt.io/cgit/qt/qtbase.git/"]
        for dist in distributions():
            name = dist.name.lower().replace("_", "-")
            if name in packages:
                notices.append(f"https://pypi.org/project/{name}/{dist.version}/")
                for item in dist.files or []:
                    if "licenses" in item.parts and not item.name.startswith("LicenseRef-Qt-Commercial"):
                        suffix = "/".join(item.parts[item.parts.index("licenses") + 1:])
                        archive.write(dist.locate_file(item), f"Licences/{name}/{suffix}")
        archive.writestr("Licences/Composants.txt", "\n".join(notices) + "\n")
    with ZipFile(bundle) as archive:
        if archive.testzip():
            raise OSError("Archive corrompue.")
    print(bundle)


def package():
    portable()
    build_msi()
    checksums = []
    for path in (DEST, PORTABLE):
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        checksums.append(f"{digest}  {path.name}\n")
    (ROOT / "dist/SHA256SUMS.txt").write_text("".join(checksums), encoding="ascii", newline="\n")


def build():
    if sys.platform != "win32":
        raise SystemExit("Compilez A4 Direct sous Windows x64.")
    os.chdir(ROOT)
    out = ROOT / "build"
    out.mkdir(exist_ok=True)
    qt = QCoreApplication([])
    image = QImage(256, 256, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    QSvgRenderer(LOGO.encode()).render(painter)
    painter.end()
    icon = out / "icon.png"
    if not image.save(str(icon)):
        raise OSError("Impossible de créer l’icône Windows.")
    qt.quit()
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "A4 Direct.spec"], check=True)
    exe = ROOT / "dist/A4 Direct.exe"
    subprocess.run([exe, "--check"], check=True, timeout=60, env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
    print(exe, f"({exe.stat().st_size / 1024**2:.1f} Mio)")
    package()


if __name__ == "__main__":
    build()
