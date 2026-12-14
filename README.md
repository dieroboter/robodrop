# RoboDrop

A simple robocopy GUI for Windows. Two boxes, Source and
Destination, a "Make new folder?" checkbox, a "Move?" checkbox, and
a Start button. That is the whole interface - no switch soup, no
profiles, no scheduling.

## Usage

1. Drag a folder onto the Source box, or paste its path. Pasting a
   folder copied in Explorer works too, and so does Explorer's
   "Copy as path" (the quotes are stripped for you).
2. Drag or paste the destination folder onto the Destination box.
3. Leave "Make new folder?" checked to copy into a new folder named
   after the source folder inside the destination: source
   `C:\Users\samue\Music\Music` plus destination `D:\copy` copies
   to `D:\copy\Music`. Uncheck it to copy the contents into the
   destination exactly as given. The final destination is shown
   under the boxes before you start.
4. Check "Move?" to move instead of copy.
5. Click Start. The log prints each file as it copies and scrolls
   along; scroll up to read earlier lines and auto-scroll pauses
   until you scroll back to the bottom. Cancel stops robocopy
   immediately - files already copied or moved stay where they
   landed.

If "Make new folder?" is checked and that folder already exists,
RoboDrop asks before copying into it. With the box unchecked it
never asks.

Under the hood it runs exactly this, with `/MOVE` added when Move
is selected:

```
robocopy "<source>" "<final destination>" /E /R:2 /W:2
```

Folders only. Nothing is remembered between launches.

## Run from source

Windows 10/11, Python 3.12:

```
git clone https://github.com/dieroboter/robodrop
cd robodrop
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:PYTHONPATH = "src"
python -m robodrop
```

After that, testing a new version is `git pull` and
`python -m robodrop` again (with the venv active and `PYTHONPATH`
set as above).

## Build the portable zip and installer

```
powershell -ExecutionPolicy Bypass -File .\make_release.ps1
```

This assembles `dist\RoboDrop` (CPython 3.12 embeddable plus
PySide6, downloaded once into `build-cache\`; the current `src\`
code is swapped in on every build) and emits
`RoboDrop-<version>-portable.zip` and
`RoboDrop-<version>-setup.exe` in the repo root, taking the
version from `src\robodrop\__init__.py`. The installer needs
Inno Setup 6. The build is unsigned, so Windows SmartScreen may
warn on first run: choose "More info" -> "Run anyway".

## Tests

With the venv active:

```
python -m unittest discover -s tests -v
```

The GUI tests run offscreen and use a fake robocopy, so they do
not touch real files outside a temp folder.

## Releasing

Semantic releases, like the other projects: conventional commits,
`feat:` bumps minor, `fix:` bumps patch, a breaking change bumps
major. The workflow in `.github/workflows/release.yml` is manual
only for now - no release has been cut yet. Run it from the
Actions tab when a release is wanted; it updates the version in
`src\robodrop\__init__.py` and `robodrop.iss`, tags, and creates
the GitHub release. Attach the portable zip and installer built
by `make_release.ps1` to that release.

## License

MIT (see `LICENSE`).

## Disclaimer

RoboDrop was written by AI. Use it at your own risk, and always
keep backups of irreplaceable files - especially with Move
checked, since a move deletes the source after copying.
