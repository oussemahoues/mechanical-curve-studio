"""Platform-independent tests of the new build/runtime support."""
import hashlib
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
from studio import runtime
from build_windows import verify_pe, write_manifest


class PackagingTests(unittest.TestCase):
    def test_source_resource_root(self):
        with patch.object(sys,'frozen',False,create=True):
            self.assertTrue((runtime.examples_root()/'scan_1.webp').is_file())
            self.assertEqual(runtime.work_root(),Path.cwd())

    def test_frozen_resource_root_with_spaces(self):
        with tempfile.TemporaryDirectory(prefix='studio path ') as tmp:
            root=Path(tmp).resolve()
            exe=root/'MechanicalCurveStudio.exe'
            with patch.object(sys,'frozen',True,create=True),patch.object(sys,'executable',str(exe)):
                self.assertEqual(runtime.app_root(),root)
                self.assertEqual(runtime.examples_root(),root/'examples')
                self.assertEqual(runtime.work_root(),root)

    def test_pe_x64_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'test.exe'
            header=bytearray(128)
            header[:2]=b'MZ'
            struct.pack_into('<I',header,0x3c,0x50)
            header[0x50:0x54]=b'PE\0\0'
            struct.pack_into('<H',header,0x54,0x8664)
            p.write_bytes(header); verify_pe(p)
            struct.pack_into('<H',header,0x54,0x14c)
            p.write_bytes(header)
            with self.assertRaises(RuntimeError): verify_pe(p)

    def test_manifest_excludes_itself(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); p=root/'example.txt'; p.write_bytes(b'hello')
            write_manifest(root); write_manifest(root)
            self.assertEqual((root/'SHA256SUMS.txt').read_text().strip(),f'{hashlib.sha256(b"hello").hexdigest()}  example.txt')
