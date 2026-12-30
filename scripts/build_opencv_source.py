"""Build a minimal source-based OpenCV wheel for the private Windows experiment."""
from __future__ import annotations

import argparse
import difflib
import tarfile
import tempfile
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import zipfile

from scripts.collect_native_sources import pypi_download, digest, PYPI

PROJECT = "opencv-python-headless"
# OpenCV setup.py calls CMaker, removed in scikit-build 1.0.
BUILD_CONSTRAINTS = "scikit-build==0.19.1\n"
OPTIONS = (
    "-DBUILD_LIST=core,imgproc,photo,python3", "-DBUILD_SHARED_LIBS=OFF",
    "-DWITH_IPP=OFF", "-DWITH_ITT=OFF", "-DWITH_FFMPEG=OFF",
    "-DWITH_GSTREAMER=OFF", "-DWITH_MSMF=OFF", "-DWITH_DSHOW=OFF",
    "-DWITH_OPENCL=OFF", "-DWITH_OPENGL=OFF", "-DWITH_TBB=OFF",
    "-DWITH_JPEG=OFF", "-DWITH_PNG=OFF", "-DWITH_TIFF=OFF",
    "-DWITH_WEBP=OFF", "-DWITH_AVIF=OFF", "-DWITH_OPENJPEG=OFF",
    "-DWITH_OPENEXR=OFF", "-DWITH_PROTOBUF=OFF", "-DWITH_LAPACK=OFF",
    "-DOPENCV_ENABLE_NONFREE=OFF", "-DBUILD_TESTS=OFF", "-DBUILD_PERF_TESTS=OFF",
    "-DBUILD_EXAMPLES=OFF", "-DBUILD_opencv_apps=OFF",
)


def verify_config(info):
    modules = re.search(r"^\s*To be built:\s*(.+)$", info, re.M)
    if not modules:
        raise ValueError("Missing OpenCV module build list")
    built = set(modules.group(1).split())
    if not {"core", "imgproc", "photo", "python3"} <= built:
        raise ValueError(f"Required OpenCV modules missing: {built}")
    if built - {"core", "imgproc", "photo", "python3", "python_bindings_generator"}:
        raise ValueError(f"Unexpected OpenCV modules: {built}")
    for key in ("Intel IPP", "Intel IPP IW", "FFMPEG", "GStreamer", "OpenCL"):
        m = re.search(r"^\s*" + re.escape(key) + r":\s*(.*)$", info, re.M)
        if m and m.group(1).strip().upper() not in {"NO", "OFF", "NONE", ""}:
            raise ValueError(f"Unexpected OpenCV dependency {key}: {m.group(1)}")
    return sorted(built)


# Tag 94 expects these outputs even when their corresponding modules are disabled.
# Keep the hard failure for every other missing file (including the extension).
OPTIONAL_OUTPUTS = (
    r"bin/opencv_videoio_ffmpeg\d{4}_64\.dll",
    r"etc/haarcascades/.*\.xml",
    r"python/cv2/py.typed",
    r"python/cv2/typing/.*\.py",
)
PACKAGING_GUARD = 'if not found and "gapi" not in relpath_re:'


def patch_setup(original):
    if original.count(PACKAGING_GUARD) != 1:
        raise ValueError("Unreviewed OpenCV packaging guard")
    replacement = ('if not found and "gapi" not in relpath_re and '
                   f'relpath_re not in {OPTIONAL_OUTPUTS!r}:')
    return original.replace(PACKAGING_GUARD, replacement, 1)


def install_and_test(wheel):
    with zipfile.ZipFile(wheel) as archive:
        if any("ffmpeg" in n.lower() and n.lower().endswith(".dll") for n in archive.namelist()):
            raise ValueError("FFmpeg DLL present in minimal OpenCV wheel")
    subprocess.run([sys.executable, "-m", "pip", "install", "--no-deps", "--force-reinstall", str(wheel)], check=True)
    import cv2
    import numpy as np
    modules = verify_config(cv2.getBuildInformation())
    image = np.full((16, 16, 3), 100, dtype=np.uint8)
    mask = np.zeros((16, 16), dtype=np.uint8)
    mask[6:10, 6:10] = 255
    image[6:10, 6:10] = 0
    repaired = cv2.inpaint(image, mask, 3, cv2.INPAINT_TELEA)
    if repaired.shape != image.shape or np.mean(repaired[6:10, 6:10]) < 80:
        raise ValueError("OpenCV inpainting failed")
    return modules


def restore(output):
    record = json.loads((output / "OPENCV_SOURCE_BUILD.json").read_text(encoding="utf-8"))
    version, source_name, source_hash = PYPI[PROJECT]
    wheels = list(output.glob(f"opencv_python_headless-{version}-*.whl"))
    if (len(wheels) != 1 or record["version"] != version
            or record["source_filename"] != source_name
            or record["source_sha256"] != source_hash
            or digest(output / source_name) != source_hash
            or record["wheel_filename"] != wheels[0].name
            or record["wheel_sha256"] != digest(wheels[0])
            or record["cmake_options"] != list(OPTIONS)
            or record["build_constraints"] != BUILD_CONSTRAINTS.splitlines()
            or (output / "opencv-build-constraints.txt").read_text(encoding="utf-8") != BUILD_CONSTRAINTS
            or record["packaging_patch_sha256"] != digest(output / "opencv-packaging.patch")):
        raise ValueError("Cached OpenCV candidate integrity/configuration mismatch")
    if install_and_test(wheels[0]) != record["modules"]:
        raise ValueError("Cached OpenCV module mismatch")
    print("Verified and reused cached OpenCV wheel.")


def build(output):
    if sys.platform != "win32" or sys.maxsize < 2**32:
        raise RuntimeError("This experiment expects 64-bit Windows")
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    source, url = pypi_download(output, PROJECT)
    env = dict(os.environ, ENABLE_HEADLESS="1", ENABLE_CONTRIB="0",
               CMAKE_ARGS=" ".join(OPTIONS))
    constraints = output / "opencv-build-constraints.txt"
    constraints.write_text(BUILD_CONSTRAINTS, encoding="utf-8")
    # Keep upstream archive untouched; package from a temporary patched source tree.
    with tempfile.TemporaryDirectory() as tmp:
        with tarfile.open(source, "r:gz") as archive:
            archive.extractall(tmp, filter="data")
        tree = Path(tmp) / source.name.removesuffix(".tar.gz")
        setup = tree / "setup.py"
        original = setup.read_text(encoding="utf-8")
        patched = patch_setup(original)
        patch = "".join(difflib.unified_diff(original.splitlines(True), patched.splitlines(True),
                                             fromfile="a/setup.py", tofile="b/setup.py"))
        (output / "opencv-packaging.patch").write_text(patch, encoding="utf-8")
        setup.write_text(patched, encoding="utf-8")
        subprocess.run([sys.executable, "-m", "pip", "wheel", "--no-deps", "--no-cache-dir",
                        "--build-constraint", str(constraints), "--verbose",
                        "--wheel-dir", str(output), str(tree)], check=True, env=env)
    wheels = list(output.glob("opencv_python_headless-*.whl"))
    if len(wheels) != 1 or not wheels[0].name.startswith(f"opencv_python_headless-{PYPI[PROJECT][0]}-"):
        raise ValueError("Expected exactly one wheel of the reviewed OpenCV version")
    wheel = wheels[0]
    modules = install_and_test(wheel)
    record = {"version": PYPI[PROJECT][0], "source_url": url,
              "source_filename": source.name, "source_sha256": digest(source),
              "wheel_filename": wheel.name, "wheel_sha256": digest(wheel),
              "cmake_options": list(OPTIONS), "modules": modules,
              "build_constraints": BUILD_CONSTRAINTS.splitlines(),
              "packaging_patch_sha256": digest(output / "opencv-packaging.patch"),
              "status": "private candidate; not redistribution approval"}
    (output / "OPENCV_SOURCE_BUILD.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")


def verify_bundle(bundle, output):
    record = json.loads((output / "OPENCV_SOURCE_BUILD.json").read_text(encoding="utf-8"))
    wheel = output / record["wheel_filename"]
    if digest(wheel) != record["wheel_sha256"]:
        raise ValueError("OpenCV wheel integrity mismatch")
    with zipfile.ZipFile(wheel) as archive:
        modules = [n for n in archive.namelist() if n.startswith("cv2/") and n.endswith(".pyd")]
        if len(modules) != 1:
            raise ValueError("Expected one OpenCV extension")
        import hashlib
        frozen = bundle / "_internal" / modules[0]
        if not frozen.is_file() or digest(frozen) != hashlib.sha256(archive.read(modules[0])).hexdigest():
            raise ValueError("Frozen OpenCV extension does not match local wheel")
    if any("ffmpeg" in path.name.lower() and path.suffix.lower() == ".dll" for path in bundle.rglob("*")):
        raise ValueError("Unexpected FFmpeg backend in bundle")
    shutil.copyfile(output / "OPENCV_SOURCE_BUILD.json", bundle / "OPENCV_SOURCE_BUILD.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--verify-bundle", type=Path)
    parser.add_argument("--reuse", action="store_true")
    args = parser.parse_args()
    if args.reuse:
        if args.verify_bundle is not None:
            parser.error("--reuse and --verify-bundle are mutually exclusive")
        restore(args.output)
    elif args.verify_bundle is None:
        build(args.output)
    else:
        verify_bundle(args.verify_bundle, args.output)


if __name__ == "__main__":
    main()
