from pathlib import Path
import tempfile
import unittest

from scripts.audit_linux_appimage import digest
from scripts.linux_portable import externalize


class DesktopProfileTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.internal = self.root / "usr/bin/gamewallpaper/_internal"
        self.internal.mkdir(parents=True)
        self.records = []

    def add(self, name, matches):
        path = self.internal / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"fixture")
        self.records.append(dict(path=path.relative_to(self.root).as_posix(),
                                 sha256=digest(path), exact_origin_matches=matches))
        return path

    def test_only_top_level_verified_system_libraries_are_removed(self):
        host = self.add("libsystemd.so.0", ["host:libsystemd.so.0"])
        keep = [self.add("libunknown.so", []),
                self.add("libpython.so", ["python:3.12"]),
                self.add("libmixed.so", ["host:libmixed.so", "wheel:example"]),
                self.add("nested/libQt.so", ["host:libQt.so"])]
        self.assertEqual(externalize(self.root, {"elf": self.records}), [host.name])
        self.assertFalse(host.exists())
        self.assertTrue(all(path.exists() for path in keep))

    def test_changed_files_are_rejected(self):
        path = self.add("libexample.so", ["host:libexample.so"])
        path.write_bytes(b"different")
        with self.assertRaises(ValueError):
            externalize(self.root, {"elf": self.records})
        self.assertTrue(path.exists())

    def test_cxx_versions_only_count_consumers(self):
        from scripts.linux_portable import cxx_requirements
        output = ("Version definition section Name: GLIBCXX_3.4.34\n"
                  "Version needs section Name: CXXABI_1.3.9 Name: GLIBCXX_3.4.30")
        self.assertEqual(list(cxx_requirements(output)),
                         [("CXXABI", (1, 3, 9)), ("GLIBCXX", (3, 4, 30))])

    def test_rejects_new_cxxabi_in_nested_extension(self):
        from unittest.mock import patch
        from scripts.linux_portable import check_cxx
        path = self.add("cv2/cv2.abi3.so", [])
        path.write_bytes(b"\x7fELF")
        with patch("scripts.linux_portable.command", return_value="Version needs section Name: CXXABI_1.3.15"):
            with self.assertRaisesRegex(ValueError, "CXXABI_1.3.15"):
                check_cxx(self.root)

    def test_loader_audit_rejects_host_and_empty_logs(self):
        from scripts.verify_linux_desktop import check_loaded
        lib = self.root / "lib.so"
        self.assertEqual(check_loaded(f"  9: calling init: {lib}\n", (self.root,)), 1)
        for log in ("", "  9: calling init: /usr/lib/host.so\n"):
            with self.assertRaises(ValueError):
                check_loaded(log, (self.root,))

    def test_linux_qt_source_set_includes_wayland(self):
        from scripts.linux_portable import desktop_qt_archives
        archives = desktop_qt_archives()
        self.assertEqual(len(archives), 5)
        self.assertTrue(any(name.startswith("qtwayland-") for name, *_ in archives))

    def test_missing_native_source_is_rejected(self):
        from scripts.linux_portable import native_notices
        with self.assertRaises(FileNotFoundError):
            native_notices(self.root, self.root)
