"""Create a reproducible installation ZIP from a closed list of runtime files."""

import json
from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path("custom_components/heatshift")
RUNTIME = [
    "__init__.py",
    "brand/icon.png",
    "brand/icon@2x.png",
    "config_flow.py",
    "entity.py",
    "button.py",
    "house.py",
    "dashboard.py",
    "household.py",
    "external.py",
    "inputs.py",
    "planner.py",
    "presence.py",
    "tariff.py",
    "savings.py",
    "cooling.py",
    "coast.py",
    "comparison.py",
    "accounting.py",
    "evidence.py",
    "recovery.py",
    "pause.py",
    "calibration.py",
    "energy.py",
    "learning.py",
    "control.py",
    "observer.py",
    "observations.py",
    "relay.py",
    "panel.py",
    "static/heating-panel.js",
    "runtime.py",
    "sensor.py",
    "select.py",
    "switch.py",
    "const.py",
    "diagnostics.py",
    "storage.py",
    "thermal.py",
    "manifest.json",
    "strings.json",
    "translations/en.json",
    "static/guide.html",
    "static/heatshift-card.js",
]


def build():
    version = json.loads((ROOT / "manifest.json").read_text())["version"]
    zip_path = Path("dist") / f"heatshift-{version}.zip"
    zip_path.parent.mkdir(exist_ok=True)
    with ZipFile(zip_path, "w") as archive:
        for name in sorted(RUNTIME):
            f = ROOT / name
            assert not f.is_symlink() and f.resolve().is_relative_to(ROOT.resolve())
            data = f.read_bytes()
            if f.suffix == ".json":
                json.loads(data)
            if f.suffix == ".py":
                compile(data, str(f), "exec")
            assert all(
                s not in data
                for s in (
                    b".private/",
                    b"/Users/",
                    b"Authorization: Bearer",
                    b"192.168.",
                    b"homeassistant.local:8123/api",
                )
            )
            z = ZipInfo(f.as_posix(), (2026, 1, 1, 0, 0, 0))
            z.external_attr = 0o100644 << 16
            archive.writestr(z, data, compress_type=ZIP_DEFLATED)
    with ZipFile(zip_path) as archive:
        assert archive.testzip() is None
        assert set(archive.namelist()) == {str(ROOT / f) for f in RUNTIME}
        for f in archive.namelist():
            assert archive.read(f) == Path(f).read_bytes()
    print(zip_path, len(RUNTIME), "files", sha256(zip_path.read_bytes()).hexdigest())


if __name__ == "__main__":
    build()
