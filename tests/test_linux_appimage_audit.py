import argparse
import unittest
from scripts.audit_linux_appimage import glibc_needs, version_tuple


class LinuxAppImageAuditTests(unittest.TestCase):
    def test_only_required_symbol_versions(self):
        report = """Version definition section:
          Name: GLIBC_2.99
        Version needs section:
          Name: GLIBC_2.9
          Name: GLIBC_2.35
          Name: GLIBCXX_3.4.99
          Name: GLIBC_2.35
          Name: GLIBC_PRIVATE
        """
        self.assertEqual(glibc_needs(report), ["2.9", "2.35"])

    def test_missing_needs(self):
        self.assertEqual(glibc_needs("Version definition section: GLIBC_2.99"), [])

    def test_numeric_version_order(self):
        self.assertGreater(version_tuple("2.39"), version_tuple("2.9"))
        with self.assertRaises(argparse.ArgumentTypeError):
            version_tuple("latest")


if __name__ == "__main__":
    unittest.main()
