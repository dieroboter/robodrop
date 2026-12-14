"""Set the version everywhere it lives (semantic-release)."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: set_version.py <version>")
        return 1
    version = sys.argv[1]
    init = ROOT / "src" / "robodrop" / "__init__.py"
    text = init.read_text(encoding="utf-8")
    text, count = re.subn(r'__version__\s*=\s*"[^"]+"',
                          f'__version__ = "{version}"', text)
    if count != 1:
        print("could not update", init)
        return 1
    init.write_text(text, encoding="utf-8")

    iss = ROOT / "robodrop.iss"
    text = iss.read_text(encoding="utf-8")
    text, count = re.subn(r'(#define MyAppVersion )"[^"]+"',
                          rf'\g<1>"{version}"', text)
    if count != 1:
        print("could not update", iss)
        return 1
    iss.write_text(text, encoding="utf-8")

    package = ROOT / "package.json"
    text = package.read_text(encoding="utf-8")
    text, count = re.subn(r'("version"\s*:\s*")[^"]+(")',
                          rf'\g<1>{version}\g<2>', text, count=1)
    if count != 1:
        print("could not update", package)
        return 1
    package.write_text(text, encoding="utf-8")
    print("version set to", version)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
