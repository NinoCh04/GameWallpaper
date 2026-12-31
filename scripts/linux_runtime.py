"""Pin the exact locally-built AppImage runtime and retained notices."""
import hashlib
import shutil
from scripts.audit_linux_appimage import digest

LOCAL_RUNTIME = "a2d12001c997c26ab537dce9e57cfdc51b440a56f1aa0149caf740085db0839b"
LEGACY_RUNTIME = "617aa77314d57c8b8e4fae9c3f0b35af7b30d5529cb69e98f64f92510ed98a46"
RUNTIME_LICENSE = "aa154fc9070614bbe7921f89db11efd1dba7a1f3a41685958110e2230f9c0ca1"
LOCAL_NOTICES = {
    "musl-COPYRIGHT.txt": "f9bc4423732350eb0b3f7ed7e91d530298476f8fec0c6c427a1c04ade22655af",
    "GCC-COPYING3.txt": "8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903",
    "GCC-COPYING.RUNTIME.txt": "9d6b43ce4d8de0c878bf16b54d8e7a10d9bd42b75178153e3af6a815bdc90f74",
    "GCC-COPYING3.LIB.txt": "a853c2ffec17057872340eee242ae4d96cbf2b520ae27d903e1b2fef1a5f9d1c",
    "GCC-COPYING.LIB.txt": "a9bdde5616ecdd1e980b44f360600ee8783b1f99b8cc83a2beb163a0a390e861",
    "GCC-COPYING.txt": "231f7edcc7352d7734a96eef0b8030f77982678c516876fcb81e25b32d68564c",
    "zstd-LICENSE.txt": "7055266497633c9025b777c78eb7235af13922117480ed5c674677adc381c9d8",
    "zlib-LICENSE.txt": "e32ff4e00d9d94930537635291da39e7e612703334bf6fde8c7f1686fe8a45a2",
    "mimalloc-LICENSE.txt": "19c99805e7a44a34b297a75d1edea9985e300066dfc024d5c99d4236d4573b5d",
}

def stage_runtime(sources, docs, runtime):
    value = digest(runtime)
    license_file = sources / "runtime-fedfad5.txt"
    if value not in (LOCAL_RUNTIME, LEGACY_RUNTIME) or digest(license_file) != RUNTIME_LICENSE:
        raise ValueError("Unreviewed AppImage runtime or license")
    shutil.copyfile(license_file, docs / "AppImage-runtime-LICENSE.txt")
    if value == LOCAL_RUNTIME:
        target = docs / "runtime-notices"
        target.mkdir()
        for name, sha in LOCAL_NOTICES.items():
            src = sources / "runtime-notices" / name
            if digest(src) != sha:
                raise ValueError(f"Unreviewed runtime notice: {name}")
            shutil.copyfile(src, target / name)
    return value

def verify_runtime_notices(docs, value):
    if digest(docs / "AppImage-runtime-LICENSE.txt") != RUNTIME_LICENSE:
        raise ValueError("Invalid runtime license")
    if value == LOCAL_RUNTIME:
        target = docs / "runtime-notices"
        if {p.name: digest(p) for p in target.iterdir()} != LOCAL_NOTICES:
            raise ValueError("Runtime notices differ")
    elif value != LEGACY_RUNTIME:
        raise ValueError("Unknown runtime")

def verify_local_header(image, value):
    if value != LOCAL_RUNTIME:
        return
    with image.open("rb") as stream:
        header = bytearray(stream.read(870800))
        magic = stream.read(4)
    if len(header) != 870800 or magic != b"hsqs":
        raise ValueError("Unexpected AppImage runtime boundary")
    # appimagetool populates the reserved MD5 digest field when packing.
    header[0xd1900:0xd1910] = bytes(16)
    if hashlib.sha256(header).hexdigest() != value:
        raise ValueError("AppImage runtime header mismatch")
