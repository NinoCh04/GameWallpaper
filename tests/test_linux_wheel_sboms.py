from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest

from scripts.linux_wheel_sboms import collect, is_sbom, verify


class WheelSBOMTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.docs = self.root / "docs"
        self.inventory = {"wheel_notices": {}}
        for name in ("pillow", "cryptography", "pyside6-essentials", "shiboken6"):
            rel = f"{name}-1.dist-info/sboms/bom.json"
            source = self.root / rel
            source.parent.mkdir(parents=True)
            source.write_text('{"spdxVersion":"SPDX-2.3","SPDXID":"SPDXRef-DOCUMENT"}'
                              if name == "shiboken6" else '{"bomFormat":"CycloneDX","components":[]}')
            dist = SimpleNamespace(files=[rel], locate_file=lambda f: self.root / f)
            self.inventory["wheel_notices"][name] = {
                "sboms": collect(dist, name, self.docs)}

    def test_collection_and_verification(self):
        self.assertEqual(verify(self.docs, self.inventory), 4)

    def test_tampering_is_rejected(self):
        path = self.inventory["wheel_notices"]["pillow"]["sboms"][0]["path"]
        (self.docs / path).write_text('{"bomFormat":"CycloneDX","components":[{}]}')
        with self.assertRaisesRegex(ValueError, "inventory mismatch"):
            verify(self.docs, self.inventory)

    def test_missing_required_evidence(self):
        self.inventory["wheel_notices"]["pillow"]["sboms"] = []
        with self.assertRaisesRegex(ValueError, "Missing wheel SBOM evidence"):
            verify(self.docs, self.inventory)

    def test_unlisted_file_is_rejected(self):
        p = self.docs / "wheel-sboms/extra.json"
        p.write_text('{"bomFormat":"CycloneDX"}')
        with self.assertRaisesRegex(ValueError, "inventory mismatch"):
            verify(self.docs, self.inventory)

    def test_traversal_and_non_sbom_files_are_excluded(self):
        for path in ("../abc.dist-info/sboms/bom.json", "/abc.dist-info/sboms/bom.json",
                     "abc.dist-info/sboms/extra/bom.json", "abc.dist-info/RECORD",
                     "abc.dist-info/sboms/bom.py"):
            self.assertFalse(is_sbom(path))
