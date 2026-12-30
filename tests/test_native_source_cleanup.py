import hashlib
import io
import json
from unittest.mock import patch
from scripts import build_opencv_source as opencv_build
from pathlib import Path
import tempfile
import unittest

from scripts import collect_native_sources as native
from scripts.build_opencv_source import verify_config, patch_setup, OPTIONAL_OUTPUTS


class NativeSourceTests(unittest.TestCase):
    def test_pypi_metadata_is_pinned(self):
        _, filename, expected = native.PYPI["opencv-python-headless"]
        item = {"filename": filename, "packagetype": "sdist", "url":
                "https://files.pythonhosted.org/packages/example.tar.gz",
                "digests": {"sha256": expected}, "size": 1024}
        self.assertEqual(native.pypi_entry("opencv-python-headless", {"urls": [item]}), item)
        for override in ({"digests": {"sha256": "0"*64}},
                         {"url": "https://example.org/file.tar.gz"},
                         {"yanked": True}, {"size": native.MAX_BYTES + 1}):
            with self.subTest(override=override), self.assertRaises(ValueError):
                native.pypi_entry("opencv-python-headless",
                                  {"urls": [dict(item, **override)]})

    def test_download_verifies_digest_and_rejects_bad_cache(self):
        payload = b"reviewed archive"
        expected = hashlib.sha256(payload).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = native.download(root, "good.tar.gz", "https://example.org",
                                   expected, size=len(payload),
                                   opener=lambda *a, **k: io.BytesIO(payload))
            self.assertEqual(path.read_bytes(), payload)
            path.write_bytes(b"corrupted")
            with self.assertRaises(ValueError):
                native.download(root, path.name, "https://example.org", expected)
            with self.assertRaises(ValueError):
                native.download(root, "wrong.tar.gz", "https://example.org",
                                expected, opener=lambda *a, **k: io.BytesIO(b"wrong"))
            self.assertFalse((root / "wrong.tar.gz").exists())

    def test_cached_opencv_requires_source_wheel_and_patch_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            version, source_name, _ = native.PYPI[opencv_build.PROJECT]
            source = root / source_name
            source.write_bytes(b"fixture source")
            wheel = root / f"opencv_python_headless-{version}-fixture.whl"
            wheel.write_bytes(b"fixture wheel")
            patch_file = root / "opencv-packaging.patch"
            patch_file.write_text("fixture patch")
            (root / "opencv-build-constraints.txt").write_text(opencv_build.BUILD_CONSTRAINTS)
            source_hash = native.digest(source)
            modules = ["core", "imgproc", "photo", "python3"]
            record = {"version": version, "source_filename": source_name,
                      "source_sha256": source_hash, "wheel_filename": wheel.name,
                      "wheel_sha256": native.digest(wheel),
                      "cmake_options": list(opencv_build.OPTIONS),
                      "build_constraints": opencv_build.BUILD_CONSTRAINTS.splitlines(),
                      "packaging_patch_sha256": native.digest(patch_file), "modules": modules}
            (root / "OPENCV_SOURCE_BUILD.json").write_text(json.dumps(record))
            with patch.dict(native.PYPI, {opencv_build.PROJECT: (version, source_name, source_hash)}), patch.object(opencv_build, "install_and_test", return_value=modules) as install:
                opencv_build.restore(root)
                install.assert_called_once_with(wheel)
                patch_file.write_text("altered")
                with self.assertRaises(ValueError):
                    opencv_build.restore(root)
                install.assert_called_once_with(wheel)

    def test_patch_only_allows_reviewed_missing_outputs(self):
        original = ('def missing(found, relpath_re):\n'
                    '    if not found and "gapi" not in relpath_re:\n'
                    '        raise ValueError(relpath_re)\n')
        scope = {}
        exec(compile(patch_setup(original), "<fixture>", "exec"), scope)
        for path in OPTIONAL_OUTPUTS:
            scope["missing"](False, path)
        with self.assertRaises(ValueError):
            scope["missing"](False, "python/cv2/python-3/cv2.pyd")
        with self.assertRaises(ValueError):
            patch_setup("unreviewed")
        with self.assertRaises(ValueError):
            patch_setup(original + original)

    def test_minimal_opencv_config(self):
        info = "    To be built: core imgproc photo python3\n    Intel IPP: NO\n    OpenCL: NO\n"
        self.assertEqual(verify_config(info), ["core", "imgproc", "photo", "python3"])
        for bad in (info.replace("photo ", ""), info.replace("python3", "python3 videoio"),
                    info.replace("Intel IPP: NO", "Intel IPP: 2026"), info + "    FFMPEG: YES\n"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                verify_config(bad)


if __name__ == "__main__":
    unittest.main()
