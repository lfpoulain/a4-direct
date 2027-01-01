"""Post-build checks. These tests read the packages and never execute an MSI."""

import hashlib
from pathlib import Path
from zipfile import ZipFile

import pytest

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
pytestmark = pytest.mark.skipif(not DIST.exists(), reason="Run build.py first to check release assets")


def test_checksums_match_both_release_assets():
    checks = (DIST / "SHA256SUMS.txt").read_text(encoding="ascii").splitlines()
    assert len(checks) == 2
    for line, suffix in zip(checks, ("msi", "zip"), strict=True):
        digest, name = line.split("  ")
        assert name == f"A4-Direct-Windows-x64.{suffix}"
        with (DIST / name).open("rb") as stream:
            assert digest == hashlib.file_digest(stream, "sha256").hexdigest()


def test_portable_has_no_personal_files():
    with ZipFile(DIST / "A4-Direct-Windows-x64.zip") as archive:
        files = archive.namelist()
        assert len(files) == len(set(files))
        assert archive.testzip() is None
        assert {k for k in files if not k.startswith("Licences/")} == {"A4 Direct.exe", "Demarrage.txt"}
        assert "Licences/Qt/LGPL-3.0-only.txt" in files
        assert archive.read("A4 Direct.exe") == (DIST / "A4 Direct.exe").read_bytes()
        assert not any(k.lower().endswith((".log", ".ini", ".pdf", ".sqlite", ".key", ".pem")) for k in files)


def test_msi_uses_project_metadata_and_per_user_files():
    import installer

    msi = installer.msi
    db = msi.OpenDatabase(str(installer.DEST), msi.MSIDBOPEN_READONLY)

    def rows(table, *indexes):
        query = db.OpenView("SELECT * FROM " + table)
        query.Execute(None)
        try:
            while record := query.Fetch():
                yield tuple(record.GetString(i) for i in indexes)
        finally:
            query.Close()

    props = dict(rows("Property", 1, 2))
    assert props["Manufacturer"] == props["ProductName"] == "A4 Direct"
    assert props["ProductLanguage"] == "1036" and props["ProductVersion"] == installer.VERSION
    assert "ALLUSERS" not in props and "USERNAME" not in props
    assert db.GetSummaryInformation(0).GetProperty(msi.PID_AUTHOR) == b"A4 Direct"
    assert set(rows("File", 1)) == {("AppExe",), ("StartGuide",), ("Notices",)}
    assert list(rows("Shortcut", 2, 5)) == [("ProgramMenuFolder", "[#AppExe]")]
    assert not list(rows("CustomAction", 1))
