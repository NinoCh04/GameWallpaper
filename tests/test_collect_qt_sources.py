import hashlib
import io
import tarfile
import tempfile
import unittest
from urllib.error import HTTPError, URLError
from pathlib import Path
from unittest.mock import Mock, patch

from scripts.collect_qt_sources import (QT_VERSION, collect, get_archive,
                                        verify_bundle_version, copy_source_notices)


class SourceArchiveTests(unittest.TestCase):
    def test_hash_and_cache(self):
        data = b"example source"
        digest = hashlib.sha256(data).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = get_archive(root, "example.tar.xz", "https://example.test/",
                               len(data), digest, opener=lambda *a, **k: io.BytesIO(data))
            self.assertEqual(path.read_bytes(), data)
            self.assertEqual(get_archive(root, path.name, "", len(data), digest,
                                         opener=lambda *a, **k: self.fail("cache not used")), path)
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                get_archive(root, path.name, "", len(data), "0" * 64)

    def test_bad_download_not_published(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(ValueError):
                get_archive(root, "bad.tar.xz", "", 4, "0" * 64,
                            opener=lambda *a, **k: io.BytesIO(b"bad!"))
            self.assertFalse((root / "bad.tar.xz").exists())

    def test_retry_transient_timeout_then_verify(self):
        data = b"example source"
        digest = hashlib.sha256(data).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            opener = Mock(side_effect=[URLError(TimeoutError()), io.BytesIO(data[:3]), io.BytesIO(data)])
            sleep = Mock()
            path = get_archive(root, "example.tar.xz", "https://example.test/",
                               len(data), digest, opener=opener, sleep=sleep)
            self.assertEqual(path.read_bytes(), data)
            self.assertEqual(opener.call_count, 3)
            self.assertEqual([call.args[0] for call in sleep.call_args_list], [2, 4])

    def test_retries_are_bounded_and_no_partial_archive_remains(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            opener = Mock(side_effect=TimeoutError("timeout"))
            with self.assertRaises(TimeoutError):
                get_archive(root, "timeout.tar.xz", "", 4, "0" * 64, opener=opener, sleep=Mock())
            self.assertEqual(opener.call_count, 3)
            self.assertEqual(list(root.iterdir()), [])

    def test_permanent_http_and_integrity_failures_do_not_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            opener = Mock(side_effect=HTTPError("https://example.test/", 404, "Not found", {}, None))
            with self.assertRaises(HTTPError):
                get_archive(root, "missing.tar.xz", "", 4, "0" * 64, opener=opener, sleep=Mock())
            self.assertEqual(opener.call_count, 1)
            opener = Mock(return_value=io.BytesIO(b"bad!"))
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                get_archive(root, "bad.tar.xz", "", 4, "0" * 64, opener=opener, sleep=Mock())
            self.assertEqual(opener.call_count, 1)
            self.assertEqual(list(root.iterdir()), [])

    def test_alternate_transport_requires_same_hash_and_records_url(self):
        data = b"example source"
        digest = hashlib.sha256(data).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            provenance = {}
            opener = Mock(side_effect=[TimeoutError(), io.BytesIO(data)])
            path = get_archive(root, "example.tar.xz", "https://official.test/",
                               len(data), digest, opener=opener, sleep=Mock(),
                               mirrors=("https://mirror.test/",), provenance=provenance)
            self.assertEqual(path.read_bytes(), data)
            self.assertEqual([call.args[0] for call in opener.call_args_list],
                             ["https://official.test/example.tar.xz", "https://mirror.test/example.tar.xz"])
            self.assertEqual(provenance, {
                "retrieval": "download", "download_url": "https://mirror.test/example.tar.xz"})
            cached = {}
            get_archive(root, path.name, "", len(data), digest, opener=Mock(), provenance=cached)
            self.assertEqual(cached, {"retrieval": "verified_cache"})
            path.unlink()
            opener = Mock(side_effect=[TimeoutError(), io.BytesIO(b"x" * len(data))])
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                get_archive(root, path.name, "https://official.test/", len(data), digest, opener=opener,
                            sleep=Mock(), mirrors=("https://mirror.test/",))
            self.assertFalse(path.exists())
            self.assertEqual(opener.call_count, 2)

    def test_version_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "BUILD_DEPENDENCIES.txt"
            path.write_text(f"pyside6-essentials=={QT_VERSION}\nshiboken6=={QT_VERSION}\n")
            verify_bundle_version(root)
            path.write_text(f"pyside6-essentials=={QT_VERSION}\nshiboken6==0\n")
            with self.assertRaisesRegex(ValueError, "shiboken6"):
                verify_bundle_version(root)

    def test_notice_copy_excludes_links_traversal_and_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "test.tar.xz"
            with tarfile.open(archive, "w:xz") as tf:
                for name in ("qt/LICENSES/MIT.txt", "qt/src/qt_attribution.json",
                             "qt/code.cpp", "../LICENSE", "qt/..\\LICENSE"):
                    data = b"sample"
                    item = tarfile.TarInfo(name)
                    item.size = len(data)
                    tf.addfile(item, io.BytesIO(data))
                link = tarfile.TarInfo("qt/LICENSE-symlink")
                link.type = tarfile.SYMTYPE
                link.linkname = "/etc/passwd"
                tf.addfile(link)
            out = root / "notices"
            copy_source_notices(archive, out)
            self.assertEqual(sorted(p.relative_to(out).as_posix() for p in out.rglob("*")
                                    if p.is_file()),
                             ["qt/LICENSES/MIT.txt", "qt/src/qt_attribution.json"])

    def test_exact_metadata_references_and_root_safety(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "test.tar.xz"
            data = {
                "qt/src/qt_attribution.json": json.dumps([
                    {"Path": "wrong/base", "LicenseFiles": ["ijg-license.txt", "license.h"],
                     "CopyrightFile": "../COPYRIGHT.txt"},
                    {"LicenseFile": "../../outside.txt"},
                    {"LicenseFile": "missing.txt"},
                    {"LicenseFile": "link.txt"}
                ]).encode(),
                "qt/src/ijg-license.txt": b"license",
                "qt/src/license.h": b"explicit license in source header",
                "qt/COPYRIGHT.txt": b"copyright",
                "qt/src/license-example.png": b"not a notice",
                "outside.txt": b"not inside qt"
            }
            with tarfile.open(archive, "w:xz") as tf:
                for name, payload in data.items():
                    info = tarfile.TarInfo(name)
                    info.size = len(payload)
                    tf.addfile(info, io.BytesIO(payload))
                link = tarfile.TarInfo("qt/src/link.txt")
                link.type = tarfile.SYMTYPE
                link.linkname = "/etc/passwd"
                tf.addfile(link)
            out = root / "notices"
            report = copy_source_notices(archive, out)
            self.assertEqual(report["resolved_references"], 3)
            self.assertEqual(len(report["unresolved"]), 3)
            self.assertEqual((out / "qt/src/license.h").read_bytes(),
                             b"explicit license in source header")
            self.assertFalse((out / "outside.txt").exists())
            self.assertFalse((out / "qt/src/link.txt").exists())
            self.assertFalse((out / "qt/src/license-example.png").exists())
            self.assertEqual((out / "qt/src/qt_attribution.json").read_bytes(),
                             data["qt/src/qt_attribution.json"])

    def test_control_character_metadata_kept_unmodified(self):
        from scripts.collect_qt_sources import attribution_references
        from pathlib import PurePosixPath
        payload = b'{"Name":"line\x01break","LicenseFile":"LICENSE"}'
        refs, problems = attribution_references(payload, PurePosixPath("qt/src/qt_attribution.json"))
        self.assertEqual(problems, [])
        self.assertEqual(refs[0][2], PurePosixPath("qt/src/LICENSE"))

    def test_collection_fails_on_unresolved_attribution_and_keeps_report(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle, dest = root / "bundle", root / "sources"
            bundle.mkdir()
            dest.mkdir()
            (bundle / "BUILD_DEPENDENCIES.txt").write_text(
                f"pyside6-essentials=={QT_VERSION}\nshiboken6=={QT_VERSION}\n")
            archive = dest / "example.tar.xz"
            data = b'{"Name":"Example","LicenseFile":"missing-license.txt"}'
            with tarfile.open(archive, "w:xz") as tf:
                item = tarfile.TarInfo("qt/src/qt_attribution.json")
                item.size = len(data)
                tf.addfile(item, io.BytesIO(data))
            entry = (archive.name, "https://example.test/", archive.stat().st_size,
                     hashlib.sha256(archive.read_bytes()).hexdigest())
            with patch("scripts.collect_qt_sources.ARCHIVES", (entry,)):
                with self.assertRaisesRegex(ValueError, "1 unresolved upstream attribution"):
                    collect(bundle, dest)
            report = json.loads((bundle / "UPSTREAM_NOTICE_REPORT.json").read_text())
            self.assertEqual(len(report["archives"][0]["unresolved"]), 1)
            self.assertTrue((dest / "UPSTREAM_NOTICE_REPORT.json").is_file())
