import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from robodrop import core


class CleanPathTests(unittest.TestCase):
    def test_strips_quotes_and_space(self):
        self.assertEqual(
            core.clean_pasted_path('  "C:\\Users\\samue\\Music"  '),
            "C:\\Users\\samue\\Music")

    def test_bare_drive_becomes_root(self):
        self.assertEqual(core.normalize_path("D:"), "D:\\")

    def test_trailing_slash_removed(self):
        self.assertEqual(core.normalize_path("D:\\copy\\"), "D:\\copy")


class FinalDestinationTests(unittest.TestCase):
    def test_make_new_folder_appends_source_name(self):
        self.assertEqual(
            core.final_destination(
                r"C:\Users\samue\Music\Music", r"D:\copy", True),
            r"D:\copy\Music")

    def test_unchecked_uses_destination_as_typed(self):
        self.assertEqual(
            core.final_destination(
                r"C:\Users\samue\Music\Music", r"D:\copy\music", False),
            r"D:\copy\music")

    def test_his_example(self):
        source = (r"C:\Users\samue\documents\Soulseek Downloads\complete"
                  r"\Barbie (1977) {imdb-tt2048704}")
        destination = (r"D:\Stuff From Laptop\Documents\Soulseek Downloads"
                       r"\complete")
        self.assertEqual(
            core.final_destination(source, destination, True),
            destination + r"\Barbie (1977) {imdb-tt2048704}")


class ValidateTests(unittest.TestCase):
    def test_empty_source(self):
        _final, error = core.validate("", r"D:\copy", True)
        self.assertIn("source", error)

    def test_drive_root_source_with_make_new_folder(self):
        _final, error = core.validate("D:\\", r"E:\copy", True)
        self.assertIn("drive or network share root", error)

    def test_destination_inside_source_blocked(self):
        _final, error = core.validate(r"C:\Music", r"C:\Music\sub", False)
        self.assertIn("inside", error)

    def test_same_folder_blocked_case_insensitive(self):
        _final, error = core.validate(r"C:\Music", r"c:\music", False)
        self.assertIsNotNone(error)

    def test_make_new_folder_into_itself_blocked(self):
        # Source C:\Music, destination C:\ with make-new-folder gives
        # C:\Music, which is the source itself.
        _final, error = core.validate(r"C:\Music", "C:\\", True)
        self.assertIsNotNone(error)

    def test_unc_share_root_into_itself_blocked(self):
        # A bare share root has no root component in ntpath, so
        # commonpath() used to raise and the check passed.
        self.assertTrue(core.is_same_or_inside(
            r"\\server\share\backup", r"\\server\share"))
        self.assertTrue(core.is_same_or_inside(
            "\\\\server\\share\\", r"\\server\share"))
        _final, error = core.validate(
            r"\\server\share", r"\\server\share\backup", False)
        self.assertIsNotNone(error)

    def test_long_path_prefix_into_itself_blocked(self):
        self.assertTrue(core.is_same_or_inside(
            r"\\?\C:\Music\sub", r"C:\Music"))
        self.assertTrue(core.is_same_or_inside(
            r"\\?\UNC\server\share\Music\sub",
            r"\\server\share\Music"))
        # The UNC prefix is case-insensitive in Windows.
        self.assertTrue(core.is_same_or_inside(
            r"\\?\unc\server\share\Music\sub",
            r"\\server\share\Music"))

    def test_bare_long_path_drive_keeps_separator(self):
        self.assertEqual(
            core.final_destination(r"C:\Music", r"\\?\C:", True),
            r"\\?\C:\Music")
        self.assertEqual(
            core.final_destination(r"C:\Music", "//?/C:", True),
            r"\\?\C:\Music")
        self.assertTrue(core.is_same_or_inside(
            r"\\.\C:\Music\sub", r"C:\Music"))

    def test_literal_percent_folder_name_kept(self):
        # Only a leading variable expands; a mid-path %TEMP%
        # is a literal folder name.
        self.assertEqual(core.normalize_path(r"C:\Backups\%TEMP%"),
                         r"C:\Backups\%TEMP%")
        # Also when the path itself starts with a variable:
        # only the leading token expands.
        import os
        from unittest import mock
        with mock.patch.dict(os.environ,
                             {"USERPROFILE": r"C:\Users\samue",
                              "TEMP": r"C:\Temp"}):
            self.assertEqual(
                core.normalize_path(r"%USERPROFILE%\Backups\%TEMP%"),
                r"C:\Users\samue\Backups\%TEMP%")

    def test_normal_case_passes(self):
        final, error = core.validate(
            r"C:\Users\samue\Music\Music", r"D:\copy", True)
        self.assertIsNone(error)
        self.assertEqual(final, r"D:\copy\Music")


class PromptTests(unittest.TestCase):
    def test_prompt_only_when_make_new_and_exists(self):
        self.assertTrue(core.should_prompt(True, True))
        self.assertFalse(core.should_prompt(True, False))
        self.assertFalse(core.should_prompt(False, True))
        self.assertFalse(core.should_prompt(False, False))


class CommandTests(unittest.TestCase):
    def test_copy_command(self):
        self.assertEqual(
            core.build_command(r"C:\a b", r"D:\copy\a b", False),
            ["robocopy.exe", r"C:\a b", r"D:\copy\a b",
             "/E", "/R:2", "/W:2"])

    def test_move_command(self):
        command = core.build_command(r"C:\a", r"D:\a", True)
        self.assertEqual(command[-1], "/MOVE")
        self.assertIn("/E", command)


class ExitStatusTests(unittest.TestCase):
    def test_codes_0_to_7_succeed(self):
        for code in range(8):
            success, _msg = core.exit_status(code, False)
            self.assertTrue(success, code)

    def test_nothing_needed_wording_matches_move(self):
        self.assertIn("copying", core.exit_status(0, False)[1])
        self.assertIn("moving", core.exit_status(0, True)[1])

    def test_code_8_and_up_fail(self):
        for code in (8, 16):
            success, _msg = core.exit_status(code, True)
            self.assertFalse(success, code)


class LogLineTests(unittest.TestCase):
    def test_percent_lines_dropped(self):
        self.assertIsNone(core.clean_log_line("  42.3%"))
        self.assertIsNone(core.clean_log_line("100%"))

    def test_blank_and_separator_dropped(self):
        self.assertIsNone(core.clean_log_line(""))
        self.assertIsNone(core.clean_log_line("-" * 78))

    def test_file_line_kept(self):
        line = "\t    New File  \t\t  12345\tC:\\Music\\song.flac"
        self.assertEqual(core.clean_log_line(line), line)


if __name__ == "__main__":
    unittest.main()
