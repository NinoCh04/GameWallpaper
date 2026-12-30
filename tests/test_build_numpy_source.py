import tempfile
import unittest
from pathlib import Path
import zipfile
import json
import sys
from unittest.mock import patch
from scripts import build_numpy_source as numpy_build

from scripts.build_numpy_source import VERSION, SOURCE_SHA256, source_entry, check_wheel, PRIVATE_RUNTIME


class SourceNumPyTests(unittest.TestCase):
    def entry(self):
        return {"packagetype": "sdist", "filename": f"numpy-{VERSION}.tar.gz",
                "url": f"https://files.pythonhosted.org/packages/numpy-{VERSION}.tar.gz",
                "digests": {"sha256": SOURCE_SHA256}, "size": 20, "yanked": False}

    def test_source_metadata_rejects_bad_urls_and_digest(self):
        self.assertEqual(source_entry({"urls": [self.entry()]}), self.entry())
        for fields in ({"url": "https://example.com/numpy.tar.gz"},
                       {"digests": {"sha256": "invalid"}}, {"digests": {"sha256": "a" * 64}}, {"yanked": True}):
            with self.subTest(fields=fields), self.assertRaises(RuntimeError):
                source_entry({"urls": [{**self.entry(), **fields}]})

    def test_wheel_rejects_app_local_runtime_and_openblas(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "numpy.whl"
            for forbidden in ("", "numpy.libs/msvcp140-abcdef.dll", "numpy.libs/scipy_openblas.dll"):
                with self.subTest(forbidden=forbidden):
                    with zipfile.ZipFile(path, "w") as archive:
                        archive.writestr("numpy/_core/_multiarray_umath.cp314-win_amd64.pyd", b"fixture")
                        if forbidden:
                            archive.writestr(forbidden, b"fixture")
                    if forbidden:
                        with self.assertRaises(RuntimeError):
                            check_wheel(path)
                    else:
                        check_wheel(path)

    def test_cached_numpy_revalidates_inputs_and_rejects_modified_wheel(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / f"numpy-{VERSION}.tar.gz"
            wheel = root / f"numpy-{VERSION}-fixture.whl"
            source.write_bytes(b"fixture source")
            with zipfile.ZipFile(wheel, "w") as archive:
                archive.writestr("numpy/_core/_multiarray_umath.cp314-win_amd64.pyd", b"fixture")
            expected = numpy_build.digest(source)
            record = {"version": VERSION, "source_filename": source.name,
                      "source_sha256": expected, "wheel_filename": wheel.name,
                      "wheel_sha256": numpy_build.digest(wheel),
                      "meson_options": list(numpy_build.OPTIONS),
                      "compiler_environment": {"CC": "cl", "CXX": "cl"}, "python": sys.version}
            (root / "NUMPY_SOURCE_BUILD.json").write_text(json.dumps(record))
            with patch.object(numpy_build, "SOURCE_SHA256", expected), patch.object(numpy_build, "install_and_test") as install:
                numpy_build.restore(root)
                install.assert_called_once_with(wheel)
                wheel.write_bytes(b"altered")
                with self.assertRaises(RuntimeError):
                    numpy_build.restore(root)
                install.assert_called_once_with(wheel)

    def test_private_runtime_import_detection(self):
        self.assertIsNotNone(PRIVATE_RUNTIME.match("MSVCP140-a4c2229.dll"))
        self.assertIsNone(PRIVATE_RUNTIME.match("msvcp140.dll"))


if __name__ == "__main__":
    unittest.main()
