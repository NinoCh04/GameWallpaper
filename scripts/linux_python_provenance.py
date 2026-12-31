"""Pin Python Build Standalone native payload and original license bundle."""
import shutil
from scripts.audit_linux_appimage import digest

PYTHON_BINARY_HASHES = {'libncursesw.so.6': '2d05ec4b24fc23787a9bcb87767515b218e7c41238eb034843664d843dee2447',
 'libpython3.12.so.1.0': 'ab03de22a22342f1cc7ca5b5ac557d34b4fb30915c2971befb62e7c3563c1243',
 'python3.12/lib-dynload/_asyncio.cpython-312-x86_64-linux-gnu.so': '1a319443e50194081f332c1cf66302608627d4e05cd8720e04814ffa3d23cd5b',
 'python3.12/lib-dynload/_bisect.cpython-312-x86_64-linux-gnu.so': '3eb0dd97e0c8f28de7f090c8bc9a9054c9c2a792c1302abc2bf8c00b9a427aa6',
 'python3.12/lib-dynload/_blake2.cpython-312-x86_64-linux-gnu.so': '3c8712a0b3b7e4b16108a7ec3df61a00b7a4542028ab29c7b53fe3a897a8023c',
 'python3.12/lib-dynload/_bz2.cpython-312-x86_64-linux-gnu.so': '464264ab27704f3e84093621b5f61135c42d5cd95b1cea5e777711a7838d60c9',
 'python3.12/lib-dynload/_codecs_cn.cpython-312-x86_64-linux-gnu.so': 'aabe62113552dcff88afc07d9400237dc14ae57d235faafd77b2c62f34eb20d1',
 'python3.12/lib-dynload/_codecs_hk.cpython-312-x86_64-linux-gnu.so': 'ac36a8c616ed34efc6e7ac5754842666559f747769b6b6f6e84885d4ced9a709',
 'python3.12/lib-dynload/_codecs_iso2022.cpython-312-x86_64-linux-gnu.so': '01ce9cdcfca3933b8180fee74b032920c42f59b5bed10e66be75f09491fc4749',
 'python3.12/lib-dynload/_codecs_jp.cpython-312-x86_64-linux-gnu.so': 'ce2e57171aed1b02982a0967335718c300692a37bc6e7645b4b1026efe8114e6',
 'python3.12/lib-dynload/_codecs_kr.cpython-312-x86_64-linux-gnu.so': '29731be21ac6682243cca9bdce2a8554417d05b65b3d4968447357c33b30c58f',
 'python3.12/lib-dynload/_codecs_tw.cpython-312-x86_64-linux-gnu.so': 'f9638aaf6eae7aba5643be10c2672aa9e646c4e70d081f562f52214676337711',
 'python3.12/lib-dynload/_contextvars.cpython-312-x86_64-linux-gnu.so': '2e8cb2f041cf7d02fd90cddb4cb66cc3d00bbdbffe2fbe4ae5fc21a7c9f632f8',
 'python3.12/lib-dynload/_csv.cpython-312-x86_64-linux-gnu.so': '70f5022b923cda294788e877fd7851ee6049cb680220e31e5236a92331d7f34d',
 'python3.12/lib-dynload/_ctypes.cpython-312-x86_64-linux-gnu.so': 'e1ca207dbf28f0639ede5c07d9599b9767a3c2a0a9e541e14d1f9b103532e527',
 'python3.12/lib-dynload/_datetime.cpython-312-x86_64-linux-gnu.so': 'c8dc9896be16e4355b15469af5e410113b7a98fe469b316473045a881ccc9866',
 'python3.12/lib-dynload/_decimal.cpython-312-x86_64-linux-gnu.so': '0276e68869185d62866907257ceb0096bad0a1862b0a8b8588799de89cce3d1e',
 'python3.12/lib-dynload/_elementtree.cpython-312-x86_64-linux-gnu.so': '774619aba543905f8248ada84d8d25208d0e8989aa33f4135e50c77ff39587de',
 'python3.12/lib-dynload/_hashlib.cpython-312-x86_64-linux-gnu.so': '09d00efaa9bfb9d13729a696d04e23d4e219a9e7ea2e71aa86762b39c7949bd5',
 'python3.12/lib-dynload/_heapq.cpython-312-x86_64-linux-gnu.so': 'bc26381f5cd4b05813980b3dd350cc5980840a09e8542a5b27298fb71a86cd30',
 'python3.12/lib-dynload/_json.cpython-312-x86_64-linux-gnu.so': '3ddee9d7edcca27fabd855b8c272fbef1a060f1b4e39788969c5e33264ddb1ac',
 'python3.12/lib-dynload/_lzma.cpython-312-x86_64-linux-gnu.so': '1828cf4a9ecf21f76706925bddea27f706c5429eee26ded4a72b618543072d21',
 'python3.12/lib-dynload/_md5.cpython-312-x86_64-linux-gnu.so': 'ee9d3608e2c8e97ab033be151c8ab545bb730a21314ad5e7a5ab262894360cb5',
 'python3.12/lib-dynload/_multibytecodec.cpython-312-x86_64-linux-gnu.so': '9c7f5ab12d0f472b98a5500f7b9a6c669b672d915766e970ce4ca47f0f3c44d3',
 'python3.12/lib-dynload/_multiprocessing.cpython-312-x86_64-linux-gnu.so': '48f6dcc3f22cc83b762a234052d9043100a90feaa32141d4e4856c0efb58be59',
 'python3.12/lib-dynload/_opcode.cpython-312-x86_64-linux-gnu.so': '68f6a17d02a038fdb1504ffa5af0a681ca18e8cddc4f122b0f09c6f059a2d98b',
 'python3.12/lib-dynload/_pickle.cpython-312-x86_64-linux-gnu.so': '11f2a45176030886277486a204b6a866099d8f1e0f149d801eaedd5d9ea8cabb',
 'python3.12/lib-dynload/_posixshmem.cpython-312-x86_64-linux-gnu.so': 'ae4a1ef6c069657ccb1818ee146fef14329d9326e57b92cff43a603d0d424290',
 'python3.12/lib-dynload/_posixsubprocess.cpython-312-x86_64-linux-gnu.so': 'cf8aeb5f3507b1dd0e4e5df6cf07486d7a66a722ec9fdf28c725720004c2731b',
 'python3.12/lib-dynload/_queue.cpython-312-x86_64-linux-gnu.so': 'efdac29b9781771a4fa748d629cc3744b32c4b096a67febfbc4cd6d12bcb5d37',
 'python3.12/lib-dynload/_random.cpython-312-x86_64-linux-gnu.so': '6f18761a939b230fcd062c0214ec38b6cb019c66a9a6799c2029600b8fa45c77',
 'python3.12/lib-dynload/_sha1.cpython-312-x86_64-linux-gnu.so': '597f02752b1db1165ab876c0e2fbbea85458c7d09e93abd116c60ad8660fc1e9',
 'python3.12/lib-dynload/_sha2.cpython-312-x86_64-linux-gnu.so': 'f42638f9a206a14adc56ac918586ada04368bd44725f1bcadc882990b523ea83',
 'python3.12/lib-dynload/_sha3.cpython-312-x86_64-linux-gnu.so': 'f01bfff34c4a8f7ee075827e9728ac957f07f340e4e34e862b27fac66815b316',
 'python3.12/lib-dynload/_socket.cpython-312-x86_64-linux-gnu.so': '2905f5a1731fc56d74009d841fcb12256f085994f40dc58e1a7e945669869852',
 'python3.12/lib-dynload/_sqlite3.cpython-312-x86_64-linux-gnu.so': '8a0e109e318487e1c38f1ab292a8fc7845fad4a78e032221494071b283beb40a',
 'python3.12/lib-dynload/_ssl.cpython-312-x86_64-linux-gnu.so': '5a39a714bce71efb446b3e63c935838e6dd37c71597895e04a8769e6faf870b5',
 'python3.12/lib-dynload/_statistics.cpython-312-x86_64-linux-gnu.so': '73f6a8468bf18af0a8e306d2c12d4fa5ff0c095da910933b05e368afa33d585e',
 'python3.12/lib-dynload/_struct.cpython-312-x86_64-linux-gnu.so': '39c483065ae183f3faa414455eb05744302d43fd2cd1d01ac7e52e113343f0bf',
 'python3.12/lib-dynload/_uuid.cpython-312-x86_64-linux-gnu.so': '104640b8cbb7ab153eef847061d4f88a27adfdf659529916e5319f5fcb6ee144',
 'python3.12/lib-dynload/array.cpython-312-x86_64-linux-gnu.so': '69d41b9f2c03bcba3e50f27aa8348cc0478bc52fd54c8613f54cc6836c96a10c',
 'python3.12/lib-dynload/binascii.cpython-312-x86_64-linux-gnu.so': '7d455f1a874accef2c5f08d033ca194b6b32cdce84534737b12134f7937ccc21',
 'python3.12/lib-dynload/fcntl.cpython-312-x86_64-linux-gnu.so': '2cd3c1d47c0435adff01889690a45905cf526b0f05a50700fc6002a7c7dd2f0f',
 'python3.12/lib-dynload/grp.cpython-312-x86_64-linux-gnu.so': '8cb7525f891e95a73b833356cb821e52f38e208d3821c2e1d0380fdad5535389',
 'python3.12/lib-dynload/math.cpython-312-x86_64-linux-gnu.so': '6ba6a17ee7be0b8d22c92e492d57c1c5843c2e0b0180930286a5d8437ddcdbb3',
 'python3.12/lib-dynload/mmap.cpython-312-x86_64-linux-gnu.so': 'f05a96350145b1a381b8c459f4a5a9db4fafbe55d18877d043608a6610c8945e',
 'python3.12/lib-dynload/pyexpat.cpython-312-x86_64-linux-gnu.so': '7bd8aa49e4be028e90668128a1ba21eb9b773e66ecb17e3eb6c83df7068bba6d',
 'python3.12/lib-dynload/readline.cpython-312-x86_64-linux-gnu.so': 'bd4bd642eba9df7915e47adb08987140f263ef446acc369af50fa7be75238e3e',
 'python3.12/lib-dynload/resource.cpython-312-x86_64-linux-gnu.so': '1067111cdd70f6bcfb3654e024805cb55c6706be44d1f1d4f7e0c7ec0c990466',
 'python3.12/lib-dynload/select.cpython-312-x86_64-linux-gnu.so': 'ab0267e44317aadf2eb8e2150f9342f31b3401fde276d90867c5b5d2ba610603',
 'python3.12/lib-dynload/syslog.cpython-312-x86_64-linux-gnu.so': '7baea1ef1f6243ee6ffb980587656a4b7b85a7a91b2009ea0766249bec98073a',
 'python3.12/lib-dynload/termios.cpython-312-x86_64-linux-gnu.so': '3426e2d454b27997d8f278dc71dc13f701414ce989822f04fc4cc1486cc51681',
 'python3.12/lib-dynload/unicodedata.cpython-312-x86_64-linux-gnu.so': '8a46f39f436aef1a5e713fcb1cd3a4b099d77ee3d6a3a5ee667ba4b80d2f1990',
 'python3.12/lib-dynload/xxsubtype.cpython-312-x86_64-linux-gnu.so': '64b6ce04d38562e3aa302bea0f1731221830d6c863f46380b13c6080f6f58aff',
 'python3.12/lib-dynload/zlib.cpython-312-x86_64-linux-gnu.so': 'fa0c6f2a3d71060a0517ede1b0ffab3f1283d81dc1baae793008644468fc9422'}
PYTHON_NOTICES = {'PYTHON.json': '25cd3f62def4d338d9689157cb555ca2d1c7cdd3192d867b69f858c7d3e5b749',
 'licenses/LICENSE.bdb.txt': '3bdff06e69991c94664f2ef5c5f8096f60b7dbec071756ea6cc26b445e06ec5b',
 'licenses/LICENSE.bzip2.txt': '1f38bbc7caacafd65169276d759c0d88c991b753b643ce35d0e45ea1971dd441',
 'licenses/LICENSE.cpython.txt': '86e61415828a8b5b06ec8d024e6f086ce155a8b85fd0c419c0ba4dc004e74fdd',
 'licenses/LICENSE.expat.txt': '122f2c27000472a201d337b9b31f7eb2b52d091b02857061a8880371612d9534',
 'licenses/LICENSE.fontconfig.txt': '51a51aa9823704fd90bccc616cdd17ebabb5b2b3e9cbde886ca02c7002288067',
 'licenses/LICENSE.freetype.txt': '5a5ee54c5001bbad1cdc1a57cc3dd4c42199b2da09d39c7ee41fab002d02967f',
 'licenses/LICENSE.libX11.txt': '2daec087a88e7c9b8082557cdeebad5bbb8155a4137472f0b22e269cd99d0c1e',
 'licenses/LICENSE.libXau.txt': '56abe29bb1d9806a9e04fa9f80fed2c0f18027594df3f098148d814aef6bddfa',
 'licenses/LICENSE.libXft.txt': '7cda22286b1379b9b73df695f72cbad36595e65b039a5fbc5c89b69ecc44438c',
 'licenses/LICENSE.libXrender.txt': 'bbe1db89c48816c48248796adac91defd8fbde1141b145f01511781ab87f29a1',
 'licenses/LICENSE.libedit.txt': '29cea33c32bbc9785142386377915612a2fa786482c46843383384aded2e09b1',
 'licenses/LICENSE.libffi.txt': 'deaf3a42effb551a5b140fa9afefed183a27f1341c6d1bf430d106a5e6931fc0',
 'licenses/LICENSE.liblzma.txt': '9a4062de0a2c388a98cf35a35d348b62fa97c838a71c3c28ee1a2d7d0a565b02',
 'licenses/LICENSE.libuuid.txt': '122ee1f7e258f2c3c0e538a75c037684f420454bf3850ddc74ce750bbf5fe86b',
 'licenses/LICENSE.libxcb.txt': 'c5ffbfeaa501071ceeb97b7de2c0d703fdaa35de01c0fb6cbac1c28453a3e9fd',
 'licenses/LICENSE.mpdecimal.txt': '669512af7219f58be03a398766d7c9da11a3b3df9d3f05cb74c5ceca25c8da3b',
 'licenses/LICENSE.ncurses.txt': '87a4c4442337b8968ef956031c406b74f9cb7149b7ba87311bdaba534816201c',
 'licenses/LICENSE.openssl-3.txt': '7d5450cb2d142651b8afa315b5f238efc805dad827d91ba367d8516bc9d49e7a',
 'licenses/LICENSE.sqlite.txt': '38bef3d28b24f145ea293bd3b6eb4b20396982abc8303128fb493986ea5bc719',
 'licenses/LICENSE.tcl.txt': 'c0a69a2bfd757361ec7e6143973b103c90409316b49e9c88db26ad6388e79f16',
 'licenses/LICENSE.tix.txt': '3ac5cdd0bef6c43ce34c6a7ced452081d9e5a0bf94082b9f9147d23ec9e214f5',
 'licenses/LICENSE.zlib-ng.txt': '6c9f0d975b41afaa34d22f55bb8986ce69e5cb7ad327cb2b28820cd425edf5ee',
 'licenses/LICENSE.zlib.txt': 'e32ff4e00d9d94930537635291da39e7e612703334bf6fde8c7f1686fe8a45a2',
 'licenses/LICENSE.zstd.txt': '7055266497633c9025b777c78eb7235af13922117480ed5c674677adc381c9d8'}
def verify_binaries(root):
    internal = root / "usr/bin/gamewallpaper/_internal"
    for name, sha in PYTHON_BINARY_HASHES.items():
        if digest(internal / name) != sha:
            raise ValueError(f"Python native payload mismatch: {name}")

def stage_python(sources, docs, root):
    verify_binaries(root)
    src = sources / "python-standalone/python"
    dest = docs / "python-standalone"
    for name, sha in PYTHON_NOTICES.items():
        if digest(src / name) != sha:
            raise ValueError(f"Python notice mismatch: {name}")
        out = dest / name
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src / name, out)

def verify_python(docs, root):
    verify_binaries(root)
    dest = docs / "python-standalone"
    if {p.relative_to(dest).as_posix(): digest(p) for p in dest.rglob("*") if p.is_file()} != PYTHON_NOTICES:
        raise ValueError("Python notice set mismatch")
