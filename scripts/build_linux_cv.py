"""Build the reduced OpenCV wheel in a disposable Linux x86_64 build venv."""
from pathlib import Path
import argparse
import difflib
import json
import os
import platform
import subprocess
import sys
import tarfile

from scripts.build_opencv_source import OPTIONS, PROJECT, install_and_test, patch_setup
from scripts.collect_native_sources import PYPI, pypi_download, digest


def build(output):
    if sys.platform != "linux" or platform.machine() != "x86_64" or sys.prefix == sys.base_prefix:
        raise RuntimeError("Requires an isolated Linux x86_64 venv")
    output = output.resolve()
    output.mkdir(exist_ok=True)
    if any(output.glob("*.whl")):
        raise ValueError("Choose a build directory without existing wheels")
    source, url = pypi_download(output, PROJECT)
    work = output / "work"
    work.mkdir()
    with tarfile.open(source) as archive:
        archive.extractall(work, filter="data")
    tree = work / source.name.removesuffix(".tar.gz")
    setup = tree / "setup.py"
    original = setup.read_text()
    patched = patch_setup(original)
    (output / "opencv-linux.patch").write_text("".join(difflib.unified_diff(
        original.splitlines(True), patched.splitlines(True), fromfile="a/setup.py", tofile="b/setup.py")))
    setup.write_text(patched)
    flags = (*OPTIONS, "-DCMAKE_SKIP_RPATH=ON", "-DCPU_DISPATCH=", "-DCPU_BASELINE=SSE2", "-DENABLE_PRECOMPILED_HEADERS=OFF",
             "-DWITH_OPENMP=OFF", "-DWITH_V4L=OFF", "-DWITH_ADE=OFF", "-DWITH_EIGEN=OFF",
             "-DWITH_VTK=OFF", "-DWITH_GTK=OFF", "-DWITH_QUIRC=OFF", "-DOPENCV_DOWNLOAD_PATH=" + str(work / "downloads"))
    env = dict(os.environ, ENABLE_HEADLESS="1", ENABLE_CONTRIB="0", CMAKE_ARGS=" ".join(flags))
    env.setdefault("CMAKE_BUILD_PARALLEL_LEVEL", "5")
    subprocess.run([sys.executable, "-m", "pip", "wheel", "--no-build-isolation", "--no-deps",
                    "--verbose", "--wheel-dir", str(output), str(tree)], check=True, env=env)
    wheel, = output.glob("opencv_python_headless-*.whl")
    if not wheel.name.startswith(f"opencv_python_headless-{PYPI[PROJECT][0]}-"):
        raise ValueError("Unexpected OpenCV version")
    modules = install_and_test(wheel)
    (output / "opencv-linux.json").write_text(json.dumps(dict(source=url, source_sha256=digest(source),
        wheel=wheel.name, wheel_sha256=digest(wheel), modules=modules, flags=flags[:-1]), indent=2))

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    build(parser.parse_args().output)
