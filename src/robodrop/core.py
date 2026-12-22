"""Pure logic for RoboDrop: paths, the robocopy command, exit codes.

Kept free of Qt so it can be unit-tested without a display. Windows
paths (drive letters, UNC shares) are handled with ntpath even when
the tests run on another OS; the app itself only runs on Windows.
"""
import ntpath
import os
import re

_WINDOWS_PATH = re.compile(r"^(?:[A-Za-z]:(?:[\\/]|$)|\\\\|//)")
_LEADING_VAR = re.compile(
    r"^(?:~[^\\/]*|%[^%]+%|\$(?:\{[^}]+\}|[A-Za-z_][A-Za-z0-9_]*))")


def _path_module(*paths):
    if any(p and _WINDOWS_PATH.match(p) for p in paths):
        return ntpath
    return os.path


def clean_pasted_path(text):
    """Clean a pasted path: trim whitespace and one pair of quotes.

    Explorer's "Copy as path" wraps the path in double quotes.
    """
    lines = [line.strip() for line in (text or "").splitlines()
             if line.strip()]
    cleaned = lines[0] if lines else ""
    if len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in "\"'":
        cleaned = cleaned[1:-1].strip()
    return cleaned


def normalize_path(path):
    """Expand variables and normalize separators, keeping roots intact."""
    cleaned = clean_pasted_path(path)
    if not cleaned:
        return ""
    # Expand only a variable at the start of the path
    # ("%USERPROFILE%\Music", "~/Music"). A "%TEMP%" segment
    # later in the path is a literal folder name, which is
    # legal on NTFS and must survive a drop or paste intact,
    # so only the leading token is expanded and the rest of
    # the path is kept verbatim.
    m = _LEADING_VAR.match(cleaned)
    if m:
        head, tail = m.group(0), cleaned[m.end():]
        if head.startswith("~"):
            head = os.path.expanduser(head)
        elif head.startswith("%"):
            head = ntpath.expandvars(head)
        else:
            head = os.path.expandvars(head)
        cleaned = head + tail
    mod = _path_module(cleaned)
    # A bare drive ("D:") means its root here, not the current
    # directory on that drive.
    cleaned = cleaned.strip()
    if not cleaned:
        # An environment variable that expands to nothing.
        return ""
    normalized = mod.normpath(cleaned)
    # Check after normalizing so forward-slash forms
    # ("//?/C:") get their root separator too.
    if re.fullmatch(r"(?:\\\\[?.]\\)?[A-Za-z]:", normalized):
        return normalized + "\\"
    return normalized


def folder_name(path):
    """The last component of a folder path, "" for a drive/share root."""
    mod = _path_module(path)
    normalized = normalize_path(path)
    return mod.basename(normalized.rstrip("\\/"))


def final_destination(source, destination, make_new_folder):
    """Where robocopy will actually copy to.

    With make_new_folder, the source folder's name is appended to the
    destination (D:\\copy + Music -> D:\\copy\\Music). Without it, the
    destination is used exactly as given.
    """
    mod = _path_module(source, destination)
    dest = normalize_path(destination)
    if not make_new_folder:
        return dest
    name = folder_name(source)
    if not name:
        return dest
    return mod.join(dest, name)


def _comparison_key(path):
    mod = _path_module(path)
    normalized = normalize_path(path)
    if mod is ntpath:
        # The Win32 namespace prefix names the same folder as
        # the plain path; without stripping it, commonpath()
        # sees different drives and the check passes.
        if normalized[:8].upper() == "\\\\?\\UNC\\":
            normalized = "\\\\" + normalized[8:]
        elif (normalized[:4] in ("\\\\?\\", "\\\\.\\")
              and len(normalized) >= 6 and normalized[5] == ":"):
            normalized = normalize_path(normalized[4:])
        drive, root, _tail = ntpath.splitroot(normalized)
        if drive.startswith("\\\\") and not root:
            # A bare UNC share root ("\\server\share") has no
            # root component, so commonpath() against paths under
            # it raises ValueError and the inside-source check
            # silently passes. Give it the trailing separator
            # its children have.
            normalized += "\\"
        return ntpath.normcase(normalized)
    return os.path.normcase(normalized)


def is_same_or_inside(path, parent):
    """True if path is parent itself or a folder inside parent."""
    mod = _path_module(path, parent)
    child_key = _comparison_key(path)
    parent_key = _comparison_key(parent)
    if child_key == parent_key:
        return True
    try:
        common = mod.commonpath([child_key, parent_key])
    except ValueError:
        return False
    return common == parent_key


def validate(source, destination, make_new_folder):
    """Return (final_destination, error_message_or_None).

    Only checks that do not touch the filesystem; existence checks
    live in the GUI so this stays unit-testable.
    """
    source = normalize_path(source)
    destination = normalize_path(destination)
    if not source:
        return "", "Choose a source folder first."
    if not destination:
        return "", "Choose a destination folder first."
    if make_new_folder and not folder_name(source):
        return "", ("The source is a drive or network share root, so "
                    "there is no folder "
                    "name to make. Uncheck \"Make new folder?\" first.")
    final = final_destination(source, destination, make_new_folder)
    if is_same_or_inside(final, source):
        return final, ("The destination is the source folder or inside "
                       "it. Choose a different destination.")
    return final, None


def should_prompt(make_new_folder, final_exists):
    """The "are you sure" prompt: only for a new folder that exists."""
    return bool(make_new_folder and final_exists)


def build_command(source, final, move):
    """The robocopy command, as an argument list (no shell quoting)."""
    command = ["robocopy.exe", normalize_path(source),
               normalize_path(final), "/E", "/R:2", "/W:2"]
    if move:
        command.append("/MOVE")
    return command


def exit_status(code, move):
    """Map a robocopy exit code to (success, status message).

    Robocopy codes 0-7 are success variants; 8 and up mean at least
    one file failed. See Microsoft's robocopy return-code reference.
    """
    verb = "Move" if move else "Copy"
    if code == 0:
        return True, (f"Done. Nothing needed "
                      f"{'moving' if move else 'copying'}.")
    if 1 <= code <= 7:
        return True, f"Done. {verb} finished (robocopy exit code {code})."
    return False, f"Failed. Robocopy exit code {code} - see the log."


_PERCENT_LINE = re.compile(r"^\s*\d+(?:\.\d+)?%\s*$")


def clean_log_line(line):
    """Return the log line to show, or None to skip it.

    Robocopy prints a per-file percentage line while a large file
    copies; those would flood the log, so they are dropped. Blank
    lines and the dashed separator lines are dropped too.
    """
    stripped = line.strip()
    if not stripped:
        return None
    if _PERCENT_LINE.match(stripped):
        return None
    if set(stripped) == {"-"}:
        return None
    return line.rstrip()
