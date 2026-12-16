"""Build disposable worker tooling offline from the coordinator's trusted installation."""
import shutil
import venv
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path

PACKAGES = ("pytest", "pluggy", "iniconfig", "packaging", "pygments", "PyYAML")


def check_tooling() -> None:
    try:
        for name in (*PACKAGES, "markdown-it-py", "mdurl"):
            if not distribution(name).files:
                raise ValueError(f"Missing installation records for {name}")
    except PackageNotFoundError as exc:
        raise ValueError("Install task-coordinator[work] before execution") from exc


def prepare_python(scratch: Path) -> Path:
    """Copy only approved worker packages, never host site-packages."""
    root = scratch / "tests"
    venv.EnvBuilder(symlinks=True, with_pip=False).create(root)
    site, = (root / "lib").glob("python*/site-packages")
    for name in PACKAGES:
        package = distribution(name)
        for item in package.files or ():
            if item.is_absolute() or ".." in item.parts or "__pycache__" in item.parts:
                continue
            dest = site / item
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(package.locate_file(item), dest)
    return root / "bin/python"
