"""Build the French, per-user MSI. Only the build machine needs Python 3.12."""

import sys
import uuid
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

if sys.platform != "win32" or sys.version_info[:2] != (3, 12) or sys.maxsize < 2**32:
    raise SystemExit("Utilisez Python 3.12 x64 sous Windows pour produire le MSI.")

import msilib as msi
from msilib import schema, sequence

from PIL import Image

ROOT = Path(__file__).resolve().parent
VERSION = "0.1.0"
UPGRADE_CODE = "{48A7E5D7-5759-4857-BA0D-9612DF1238BC}"
COMPONENT = "{46C8D6ED-E754-4363-9F39-F6F1B06D221C}"
DEST = ROOT / "dist/A4-Direct-Windows-x64.msi"
PORTABLE = ROOT / "dist/A4-Direct-Windows-x64.zip"


def prepare_files():
    out = ROOT / "build"
    out.mkdir(exist_ok=True)
    with Image.open(out / "icon.png") as icon:
        icon.save(out / "A4.ico", sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])
    with ZipFile(PORTABLE) as portable, ZipFile(out / "Licences.zip", "w", ZIP_DEFLATED) as notices:
        for name in portable.namelist():
            if name.startswith("Licences/"):
                notices.writestr(name.removeprefix("Licences/"), portable.read(name))
        if "Composants.txt" not in notices.namelist():
            raise ValueError("Liste de composants absente.")
    return [
        ("AppExe", "A4DIRECT.EXE|A4 Direct.exe", ROOT / "dist/A4 Direct.exe"),
        ("StartGuide", "DEMARR~1.TXT|Demarrage.txt", ROOT / "Demarrage.txt"),
        ("Notices", "Licences.zip", out / "Licences.zip"),
    ]


def add_dialogs(db):
    msi.add_data(db, "TextStyle", [
        ("Normal", "Segoe UI", 9, None, 0), ("Title", "Segoe UI", 14, 0xA04421, 1),
    ])
    msi.add_data(db, "Binary", [("Brand", msi.Binary(str(ROOT / "build/A4.ico")))])
    for name, title, description, label in [
        ("Welcome", "Installer A4 Direct", "Imprimez en Bluetooth avec la Fichero 6181. Le programme sera installé "
         "pour votre compte Windows avec un raccourci dans le menu Démarrer. La file d'impression Windows "
         "est facultative et s'ajoute depuis l'application.", "Installer"),
        ("Complete", "A4 Direct est installé", "Dans le menu Démarrer, ouvrez A4 Direct. Allumez la Fichero puis "
         "cliquez sur « Rechercher en Bluetooth » pour vérifier la connexion.", "Terminer"),
    ]:
        first = name == "Welcome"
        cancel = "Cancel" if first else "OK"
        dlg = msi.Dialog(db, name, 50, 50, 345, 169, 3, "[ProductName]   [ProductVersion]", "OK", "OK", cancel)
        dlg.control("Icon", "Icon", 17, 15, 33, 33, 1, None, "Brand", None, None)
        dlg.text("Title", 59, 20, 267, 25, 3, "{\\Title}" + title)
        dlg.text("Details", 20, 58, 305, 62, 3, description)
        dlg.line("Separator", 0, 124, 345, 1)
        if first:
            dlg.pushbutton("Cancel", 177, 135, 70, 21, 3, "Annuler", "OK").event("EndDialog", "Exit")
        dlg.pushbutton("OK", 254, 135, 72, 21, 3, label, cancel).event("EndDialog", "Return")
    msi.add_data(db, "InstallUISequence", [
        ("FindRelatedProducts", None, 200), ("LaunchConditions", None, 300),
        ("CostInitialize", None, 800), ("FileCost", None, 900), ("CostFinalize", None, 1000),
        ("Welcome", "NOT Installed AND NOT REMOVE", 1200), ("ExecuteAction", None, 1300),
        ("Complete", "NOT Installed AND NOT REMOVE", -1),
    ])


def build_msi():
    files = prepare_files()
    # A stable product code for each version, a fresh package code for every build.
    product = "{" + str(uuid.uuid5(uuid.UUID(UPGRADE_CODE), VERSION)).upper() + "}"
    db = msi.init_database(str(DEST), schema, "A4 Direct", product, VERSION, "A4 Direct")
    summary = db.GetSummaryInformation(8)
    summary.SetProperty(msi.PID_TEMPLATE, "x64;1036")
    summary.SetProperty(msi.PID_PAGECOUNT, 500)
    summary.SetProperty(msi.PID_WORDCOUNT, 10)  # Compressed cabinet and no elevated privileges.
    summary.SetProperty(msi.PID_APPNAME, "A4 Direct")
    summary.Persist()
    change = db.OpenView("UPDATE `Property` SET `Value` = '1036' WHERE `Property` = 'ProductLanguage'")
    change.Execute(None)
    change.Close()
    data = msi.add_data
    data(db, "Property", [
        ("UpgradeCode", UPGRADE_CODE), ("DefaultUIFont", "Normal"),
        ("ARPPRODUCTICON", "AppIcon.exe"), ("ARPNOMODIFY", "1"),
        ("SecureCustomProperties", "OLDVERSIONS;NEWERVERSIONS"),
    ])
    data(db, "Upgrade", [
        (UPGRADE_CODE, None, VERSION, None, 0, None, "OLDVERSIONS"),
        (UPGRADE_CODE, VERSION, None, None, 2, None, "NEWERVERSIONS"),
    ])
    data(db, "LaunchCondition", [
        ("Installed OR NOT NEWERVERSIONS", "Une version plus récente est déjà installée."),
        ("NOT ALLUSERS", "Installez A4 Direct dans votre session Windows."),
    ])
    data(db, "Directory", [
        ("TARGETDIR", None, "SourceDir"),
        ("LocalAppDataFolder", "TARGETDIR", "."),
        ("LocalPrograms", "LocalAppDataFolder", "Programs"),
        ("INSTALLDIR", "LocalPrograms", "A4DIRECT|A4 Direct"),
        ("ProgramMenuFolder", "TARGETDIR", "."),
    ])
    data(db, "Feature", [("Application", None, "A4 Direct", None, 1, 1, "INSTALLDIR", 0)])
    data(db, "Component", [("Program", COMPONENT, "INSTALLDIR", 260, None, "UserKey")])
    data(db, "FeatureComponents", [("Application", "Program")])
    data(db, "Registry", [("UserKey", 1, r"Software\A4 Direct", "Version", VERSION, "Program")])
    data(db, "RemoveFile", [("RemoveAppFolder", "Program", None, "INSTALLDIR", 2)])
    data(db, "Icon", [("AppIcon.exe", msi.Binary(str(ROOT / "build/A4.ico")))])
    data(db, "Shortcut", [
        ("Launch", "ProgramMenuFolder", "A4DIRECT|A4 Direct", "Program", "[#AppExe]", None,
         "Impression Bluetooth sur Fichero 6181", None, "AppIcon.exe", 0, 1, "INSTALLDIR"),
    ])
    data(db, "File", [
        (ident, "Program", name, path.stat().st_size, None, None, 512, order)
        for order, (ident, name, path) in enumerate(files, 1)
    ])
    data(db, "AdminExecuteSequence", sequence.AdminExecuteSequence)
    data(db, "AdminUISequence", [row for row in sequence.AdminUISequence if row[2] > 0])
    data(db, "AdvtExecuteSequence", sequence.AdvtExecuteSequence)
    # Detect newer installs before launch conditions. Remove older versions inside the transaction.
    order = {"LaunchConditions": 300, "RemoveExistingProducts": 1520}
    data(db, "InstallExecuteSequence", [
        (action, condition, order.get(action, position))
        for action, condition, position in sequence.InstallExecuteSequence
    ])
    add_dialogs(db)
    cabinet = str(ROOT / "build/program.cab")
    msi.FCICreate(cabinet, [(str(path), ident) for ident, _, path in files])
    data(db, "Media", [(1, len(files), None, "#program.cab", None, None)])
    msi.add_stream(db, "program.cab", cabinet)
    db.Commit()
    print(DEST)


if __name__ == "__main__":
    build_msi()
