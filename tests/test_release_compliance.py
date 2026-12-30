import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from scripts.release_compliance import (prune_qt, runtime_names, is_notice,
                                        prune_external_msvc_runtime, NUMPY_PRIVATE_MSVC,
                                        frozen_source_evidence, prune_qt_openssl,
                                        QT_OPENSSL_REMOVE, QT_NATIVE_TLS_REQUIRED)


class ReleaseComplianceTests(unittest.TestCase):
    def test_analysis_table_traces_openssl_without_absolute_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle = root / "dist"
            (bundle / "_internal").mkdir(parents=True)
            rel = "_internal/libssl-3-x64.dll"
            source = root / "vendor" / "bin" / "libssl-3-x64.dll"
            source.parent.mkdir(parents=True)
            source.write_bytes(b"binary")
            (bundle / rel).write_bytes(b"binary")
            toc = root / "Analysis-00.toc"
            toc.write_text(repr(([], [(source.name, str(source), "BINARY")])), encoding="utf-8")
            report = frozen_source_evidence(bundle, [rel], toc, [("vendor", root / "vendor")])
            match = report["files"][rel][0]
            self.assertEqual(match["input"], {"root": "vendor", "relative_path": "bin/libssl-3-x64.dll"})
            self.assertTrue(match["exact_frozen_match"])
            (bundle / rel).write_bytes(b"changed")
            self.assertFalse(frozen_source_evidence(bundle, [rel], toc, [])["files"][rel][0]["exact_frozen_match"])
            self.assertNotIn(str(root), repr(report))
            toc.unlink()
            self.assertEqual(frozen_source_evidence(bundle, [rel], toc, [])["status"], "analysis table missing")

    def test_native_qt_tls_prunes_only_reviewed_backend(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            native = sorted(QT_OPENSSL_REMOVE | QT_NATIVE_TLS_REQUIRED | {"_internal/python314.dll"})
            for rel in native:
                path = root / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"fixture")
            with self.assertRaisesRegex(RuntimeError, "Cannot prune"):
                prune_qt_openssl(root, native, lambda _: {"libssl-3-x64.dll"})
            self.assertTrue(all((root / p).is_file() for p in native))
            keep, report = prune_qt_openssl(root, native, lambda _: set())
            self.assertEqual(set(keep), QT_NATIVE_TLS_REQUIRED | {"_internal/python314.dll"})
            self.assertEqual({item["path"] for item in report["removed"]}, QT_OPENSSL_REMOVE)
            self.assertTrue(all((root / p).is_file() for p in keep))
            self.assertTrue(all(not (root / p).exists() for p in QT_OPENSSL_REMOVE))

    def test_native_qt_tls_requires_schannel_and_python_ssl(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(RuntimeError, "Schannel"):
                prune_qt_openssl(Path(tmp), [], lambda _: set())

    def make_bundle(self, base):
        qt = base / "_internal" / "PySide6"
        qt.mkdir(parents=True)
        for name in ("Qt6Core.dll", "Qt6Gui.dll", "Qt6Network.dll", "Qt6Widgets.dll",
                     "QtCore.pyd", "QtGui.pyd", "QtNetwork.pyd", "QtWidgets.pyd",
                     "Qt6VirtualKeyboard.dll"):
            (qt / name).touch()
        for name in ("platforms/qwindows.dll", "platforminputcontexts/qtvirtualkeyboardplugin.dll"):
            p = qt / "plugins" / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.touch()
        return qt

    def test_removes_only_known_unused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            qt = self.make_bundle(root)
            retained = prune_qt(root, lambda _: set())
            self.assertFalse((qt / "Qt6VirtualKeyboard.dll").exists())
            self.assertFalse((qt / "plugins/platforminputcontexts/qtvirtualkeyboardplugin.dll").exists())
            self.assertTrue((qt / "Qt6Widgets.dll").exists())
            self.assertEqual(len(retained), 9)

    def test_rejects_referenced_component_before_deleting(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            qt = self.make_bundle(root)
            with self.assertRaisesRegex(RuntimeError, "Cannot prune"):
                prune_qt(root, lambda _: {"qt6virtualkeyboard.dll"})
            self.assertTrue((qt / "Qt6VirtualKeyboard.dll").exists())

    def test_rejects_unused_pillow_imagingmath_extension(self):
        for name in ("_imagingmath.pyd", "_imagingmath.cp314-win_amd64.pyd"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                qt = self.make_bundle(root)
                extension = root / "_internal" / "PIL" / name
                extension.parent.mkdir(parents=True)
                extension.touch()
                with self.assertRaisesRegex(RuntimeError, "Pillow ImageMath extension"):
                    prune_qt(root, lambda _: set())
                self.assertTrue(extension.exists())
                self.assertTrue((qt / "Qt6VirtualKeyboard.dll").exists())

    def test_rejects_unknown_module(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            qt = self.make_bundle(root)
            (qt / "Qt6Mqtt.dll").touch()
            with self.assertRaisesRegex(RuntimeError, "Unreviewed"):
                prune_qt(root, lambda _: set())
            self.assertTrue((qt / "Qt6VirtualKeyboard.dll").exists())

    def test_runtime_closure_and_markers(self):
        self.assertEqual(runtime_names({
            "foo": SimpleNamespace(requires=["bar>=1", "extra; extra == 'test'"]),
            "bar": SimpleNamespace(requires=None)
        }, ["Foo>=1"]), {"foo", "bar"})

    def test_notice_paths(self):
        self.assertTrue(is_notice(Path("package.dist-info/licenses/third-party/a.txt")))
        self.assertTrue(is_notice(Path("cv2/LICENSE-3RD-PARTY.txt")))
        self.assertFalse(is_notice(Path("package/module.py")))
        for name in ("_spdx.py", "__pycache__/module.pyc", "extra.dll", "module.pyi"):
            self.assertFalse(is_notice(Path("package/licenses") / name))
        self.assertTrue(is_notice(Path("package.dist-info/licenses/third-party/LICENSE.md")))

    def test_video_backend_is_removed_only_from_cv2(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_bundle(root)
            cv2 = root / "_internal/cv2"
            cv2.mkdir()
            backend = cv2 / "opencv_videoio_ffmpeg4140_64.dll"
            backend.touch()
            other = root / backend.name
            other.touch()
            (cv2 / "cv2.pyd").touch()
            retained = prune_qt(root, lambda _: set())
            self.assertFalse(backend.exists())
            self.assertTrue(other.exists())
            self.assertIn("_internal/cv2/cv2.pyd", retained)

    def test_video_backend_import_prevents_pruning(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_bundle(root)
            cv2 = root / "_internal/cv2"
            cv2.mkdir()
            backend = cv2 / "opencv_videoio_ffmpeg4140_64.dll"
            backend.touch()
            with self.assertRaisesRegex(RuntimeError, "Cannot prune"):
                prune_qt(root, lambda _: {backend.name})
            self.assertTrue(backend.exists())

    def test_native_inventory_hash_and_unclassified(self):
        import base64
        import hashlib
        from scripts.release_compliance import native_inventory
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            payload = b"example binary"
            (root / "unexpected.dll").write_bytes(payload)
            digest = hashlib.sha256(payload).digest()
            key = base64.urlsafe_b64encode(digest).decode().rstrip("=")
            report = native_inventory(root, ["unexpected.dll"], {key: ["pkg==1: x.dll"]})
            entry = report["files"][0]
            self.assertEqual(entry["sha256"], digest.hex())
            self.assertEqual(entry["bytes"], len(payload))
            self.assertEqual(entry["component_hint"], "Unclassified")
            self.assertEqual(entry["exact_wheel_record_matches"], ["pkg==1: x.dll"])
            self.assertEqual(entry["license_and_source_review"], "pending")

    def test_wheel_hash_index_uses_only_native_sha256_records(self):
        from importlib.metadata import PackagePath, FileHash
        from scripts.release_compliance import wheel_hash_index
        dll = PackagePath("pkg/sample.dll")
        dll.hash = FileHash("sha256=abc")
        text = PackagePath("pkg/sample.txt")
        text.hash = FileHash("sha256=def")
        other = PackagePath("pkg/other.pyd")
        other.hash = FileHash("md5=xyz")
        dist = SimpleNamespace(version="1.0", files=[dll, text, other])
        self.assertEqual(wheel_hash_index({"pkg": dist}),
                         {"abc": ["pkg==1.0: pkg/sample.dll"]})

    def test_interpreter_matches_and_pe_version_are_separate_evidence(self):
        import base64
        import hashlib
        from scripts.release_compliance import installed_python_hash_index, native_inventory
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            python = root / "python"
            dlls = python / "DLLs"
            dlls.mkdir(parents=True)
            data = b"example extension"
            (dlls / "_ssl.pyd").write_bytes(data)
            (python / "not-native.txt").write_bytes(data)
            bundle = root / "bundle"
            bundle.mkdir()
            (bundle / "_ssl.pyd").write_bytes(data)
            index = installed_python_hash_index(python)
            key = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip("=")
            self.assertEqual(index, {key: ["DLLs/_ssl.pyd"]})
            report = native_inventory(bundle, ["_ssl.pyd"], {}, index,
                                      lambda _: "3.14.11.0")
            entry = report["files"][0]
            self.assertEqual(entry["exact_wheel_record_matches"], [])
            self.assertEqual(entry["exact_python_installation_matches"], ["DLLs/_ssl.pyd"])
            self.assertEqual(entry["pe_file_version"], "3.14.11.0")

    def test_external_runtime_keeps_private_numpy_and_reports_imports(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            standard = "_internal/PySide6/MSVCP140.dll"
            forwarder = "_internal/api-ms-win-crt-runtime-l1-1-0.dll"
            extension = "_internal/numpy/_core/example.pyd"
            native = [standard, forwarder, NUMPY_PRIVATE_MSVC, extension]
            for rel in native:
                path = root / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
            def dependencies(path):
                return {"msvcp140.dll", Path(NUMPY_PRIVATE_MSVC).name} if path.suffix == ".pyd" else set()
            keep, report = prune_external_msvc_runtime(root, native, dependencies)
            self.assertFalse((root / standard).exists())
            self.assertFalse((root / forwarder).exists())
            self.assertTrue((root / NUMPY_PRIVATE_MSVC).exists())
            self.assertTrue((root / extension).exists())
            self.assertEqual(set(keep), {NUMPY_PRIVATE_MSVC, extension})
            self.assertEqual(report["external_imports"], {"msvcp140.dll": [extension]})
            self.assertEqual(report["retained_imports"], {Path(NUMPY_PRIVATE_MSVC).name: [extension]})

    def test_external_runtime_rejects_unreviewed_paths_before_deletion(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            known = "_internal/vcruntime140.dll"
            unknown = "_internal/unreviewed/msvcp140.dll"
            for rel in (known, unknown):
                path = root / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
            with self.assertRaisesRegex(RuntimeError, "Unreviewed"):
                prune_external_msvc_runtime(root, [known, unknown], lambda _: set())
            self.assertTrue((root / known).exists())
            self.assertTrue((root / unknown).exists())

    def test_external_runtime_import_failure_does_not_delete_reviewed_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            known = "_internal/vcruntime140.dll"
            (root / "_internal").mkdir()
            (root / known).touch()
            def broken(_):
                raise ValueError("invalid PE")
            with self.assertRaisesRegex(ValueError, "invalid PE"):
                prune_external_msvc_runtime(root, [known, "app.exe"], broken)
            self.assertTrue((root / known).exists())
