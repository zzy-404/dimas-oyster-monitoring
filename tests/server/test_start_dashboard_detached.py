import unittest

from server.start_dashboard_detached import _clean_windows_environment


class DetachedDashboardEnvironmentTests(unittest.TestCase):
    def test_duplicate_keys_are_collapsed_case_insensitively(self) -> None:
        source = {
            "PATH": "old-path",
            "Path": "current-path",
            "HOME": "home-directory",
        }

        cleaned = _clean_windows_environment(source)

        self.assertNotIn("PATH", cleaned)
        self.assertEqual("current-path", cleaned["Path"])
        self.assertEqual("home-directory", cleaned["HOME"])

    def test_source_mapping_is_not_modified(self) -> None:
        source = {"PATH": "old-path", "Path": "current-path"}

        _clean_windows_environment(source)

        self.assertEqual(
            {"PATH": "old-path", "Path": "current-path"},
            source,
        )


if __name__ == "__main__":
    unittest.main()
