"""Optional Windows queue. File output stays in the user's local profile, with no network service."""

import os
import subprocess
from datetime import datetime
from pathlib import Path

QUEUE = "A4 Direct (Bluetooth)"
PORT_FILE = "reception.pdf"
DRIVER = "Microsoft Print To PDF"
PREFIX = "Windows - "
ROOT = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "A4 Direct"
ERRORS = {
    10: "Utilisez le même compte Windows pour l’application et l’installation.",
    11: "Ce nom d’imprimante ou ce port est déjà utilisé par une autre file.",
    12: "La file A4 Direct est absente.",
    13: "Des impressions sont en cours dans Windows. Attendez la fin de la file.",
    14: "Activez Microsoft Print to PDF dans les fonctionnalités de Windows.",
    15: "Le dossier de réception doit être un dossier local ordinaire.",
    16: "Un document est déjà en attente dans le dossier de réception.",
    20: "Windows n’a pas pu configurer la file. Vérifiez le spouleur et les droits administrateur.",
}


def installed():
    if os.name != "nt":
        return False
    import winreg

    try:
        key = r"SYSTEM\CurrentControlSet\Control\Print\Printers" + "\\" + QUEUE
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as handle:
            port = winreg.QueryValueEx(handle, "Port")[0]
            driver = winreg.QueryValueEx(handle, "Printer Driver")[0]
            return Path(port) == ROOT / PORT_FILE and driver.casefold() == DRIVER.casefold()
    except OSError:
        return False


def command(action):
    if action not in ("Install", "Remove", "Check"):
        raise ValueError("Opération inconnue.")
    code = Path(__file__).with_name("windows.ps1").read_text(encoding="ascii")
    profile = str(ROOT.parent).replace("'", "''")
    return f"& {{\n{code}\n}} -Action {action} -ExpectedProfile '{profile}'"


def configure(action):
    """Only the fixed queue-management command runs elevated. The UI and PDFs never do."""
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    args = ["-NoLogo", "-NoProfile", "-NonInteractive", "-Command"]
    options = {"creationflags": subprocess.CREATE_NO_WINDOW, "capture_output": True, "check": False}
    if action == "Install":
        check = subprocess.run([shell, *args, command("Check")], **options)
        if check.returncode:
            raise ValueError(ERRORS.get(check.returncode, "Impossible de vérifier le service d’impression Windows."))
    launch = (
        "$ErrorActionPreference = 'Stop'\n"
        "$p = Start-Process -FilePath (Join-Path $PSHOME 'powershell.exe') "
        "-Verb RunAs -WindowStyle Hidden -PassThru -Wait -ArgumentList $env:A4_QUEUE_ARGS\n"
        "exit $p.ExitCode"
    )
    params = subprocess.list2cmdline([*args, command(action)])
    result = subprocess.run([shell, *args, launch], env={**os.environ, "A4_QUEUE_ARGS": params}, **options)
    if result.returncode:
        raise ValueError(ERRORS.get(result.returncode, "Autorisation annulée ou refusée par Windows."))
    if installed() != (action == "Install"):
        raise ValueError("État de la file non confirmé. Vérifiez les imprimantes Windows.")


class Inbox:
    def __init__(self, directory=ROOT):
        self.directory = directory

    def capture(self):
        """Windows normally denies rename until the spooler has closed the file."""
        source = self.directory / PORT_FILE
        try:
            if source.is_symlink() or not source.is_file():
                return None
            with source.open("rb") as stream:
                if not stream.read(5).startswith(b"%PDF-"):
                    return None
                size = stream.seek(0, 2)
                stream.seek(max(0, size - 1024))
                if not stream.read().rstrip().endswith(b"%%EOF"):
                    return None
            stamp = datetime.now().strftime("%Y-%m-%d %Hh%Mm%S-%f")
            return source.rename(self.directory / f"{PREFIX}{stamp}.pdf")
        except (FileNotFoundError, PermissionError):
            return None  # The spooler is still writing or a different instance took the file.

    def pending(self):
        return sorted(
            path for path in self.directory.glob(f"{PREFIX}*.pdf") if path.is_file() and not path.is_symlink()
        )
