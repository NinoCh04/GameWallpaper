import tempfile
import unittest
from pathlib import Path

from scripts.verify_qt_substitution import MARKER, QT_FILES, mark_copied_libraries


class QtSubstitutionTests(unittest.TestCase):
    def test_marks_separate_libraries(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lib = root / "_internal"
            lib.mkdir()
            for name in QT_FILES:
                (lib / name).write_bytes(b"PE")
            mark_copied_libraries(root)
            for name in QT_FILES:
                self.assertEqual((lib / name).read_bytes(), b"PE" + MARKER)

    def test_missing_library_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(RuntimeError, "Qt6Core"):
                mark_copied_libraries(Path(tmp))
