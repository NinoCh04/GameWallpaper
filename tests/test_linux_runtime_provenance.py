import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from scripts import linux_runtime as runtime
from scripts import linux_python_provenance as python

def sha(data):
    return hashlib.sha256(data).hexdigest()

class RuntimeProvenanceTests(unittest.TestCase):
    def test_header_detects_mutation_and_ignores_packing_digest(self):
        raw = bytearray(870800)
        raw[:4] = b"\x7fELF"
        expected = sha(raw)
        raw[0xd1900:0xd1910] = b"x"*16
        with tempfile.TemporaryDirectory() as tmp, patch.object(runtime, "LOCAL_RUNTIME", expected):
            path = Path(tmp)/"candidate"
            path.write_bytes(raw + b"hsqs")
            runtime.verify_local_header(path, expected)
            raw[20] = 1
            path.write_bytes(raw + b"hsqs")
            with self.assertRaises(ValueError):
                runtime.verify_local_header(path, expected)

    def test_python_notice_changes_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            docs = root/"docs"
            source = root/"sources"/"python-standalone"/"python"
            source.mkdir(parents=True)
            (source/"LICENSE").write_bytes(b"notice")
            internal = root/"usr/bin/gamewallpaper/_internal"
            internal.mkdir(parents=True)
            (internal/"libpython.so").write_bytes(b"native")
            with patch.object(python, "PYTHON_NOTICES", {"LICENSE":sha(b"notice")}), patch.object(python, "PYTHON_BINARY_HASHES", {"libpython.so":sha(b"native")}):
                python.stage_python(root/"sources", docs, root)
                python.verify_python(docs, root)
                (docs/"python-standalone"/"LICENSE").write_bytes(b"modified")
                with self.assertRaises(ValueError):
                    python.verify_python(docs, root)
