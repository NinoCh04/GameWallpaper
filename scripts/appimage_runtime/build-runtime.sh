#!/bin/bash
set -euxo pipefail
export LC_ALL=C SOURCE_DATE_EPOCH=1792400000
cd /work
sha256sum -c <<'HASH'
21b78d2be9c81347880f0c8cb85cda890dc3d05c148e606f174acebb68aa364c  type2-runtime-fedfad5.tar.gz
70589cfd5e1cff7ccd6ac91c86c01be340b227285c5e200baa284e401eea2ca0  fuse-3.15.0.tar.xz
db0238c5981dabbd80ee09ae15387f390091668ca060a7bc38047912491443d3  squashfuse-0.5.2.tar.gz
HASH
tar xf type2-runtime-fedfad5.tar.gz
tar xf fuse-3.15.0.tar.xz
cd fuse-3.15.0
patch -p1 < ../type2-runtime-fedfad5/patches/libfuse/mount.c.diff
CFLAGS="-ffile-prefix-map=/work=." meson setup --prefix=/usr --default-library static build
ninja -C build -j4
# Rootless build cannot create /dev/fuse; static lib and headers must exist.
ninja -C build install || test -s /usr/lib/libfuse3.a
test -s /usr/include/fuse3/fuse.h
cd /work
tar xf squashfuse-0.5.2.tar.gz
cd squashfuse-0.5.2
export CFLAGS="-ffunction-sections -fdata-sections -Os -ffile-prefix-map=/work=."
./autogen.sh
./configure LDFLAGS="-static"
make -j4
make install
mkdir -p /usr/local/include/squashfuse
install -c -m644 ./*.h /usr/local/include/squashfuse
cd /work/type2-runtime-fedfad5/src/runtime
mkdir -p /work/relink
clang -I/usr/local/include/squashfuse -I/usr/include/fuse3 -std=gnu99 -Os -D_FILE_OFFSET_BITS=64 -DGIT_COMMIT=\"fedfad51acc2860b2916a1eef32ba4a500ff31ef-gamewallpaper-local\" -ffunction-sections -fdata-sections -Wall -Werror -fPIE -c runtime.c -o /work/relink/runtime.o
cp data_sections.ld /work/relink/
cp /usr/local/lib/libsquashfuse.a /usr/local/lib/libsquashfuse_ll.a /usr/lib/libzstd.a /usr/lib/libz.a /usr/lib/libfuse3.a /usr/lib/libmimalloc.a /work/relink/
cd /work/relink
clang -static -static-pie -T data_sections.ld -Wl,--gc-sections,-Map=runtime.map runtime.o ./libsquashfuse.a ./libsquashfuse_ll.a ./libzstd.a ./libz.a ./libfuse3.a ./libmimalloc.a -o runtime-unstripped
cp runtime-unstripped runtime-x86_64
strip --strip-debug --strip-unneeded runtime-x86_64
printf 'AI\002' | dd of=runtime-x86_64 bs=1 count=3 seek=8 conv=notrunc
cp /usr/lib/{rcrt1.o,crti.o,crtn.o,libssp_nonshared.a,libc.a} .
cp /usr/lib/gcc/x86_64-alpine-linux-musl/14.2.0/{crtbeginS.o,crtendS.o,libgcc.a,libgcc_eh.a} .
cat > relink.sh <<'REL'
#!/bin/sh
set -eu
cd "$(dirname "$0")"
LD=${LD:-ld}
STRIP=${STRIP:-strip}
"$LD" -z now -z relro --hash-style=gnu --build-id --eh-frame-hdr -m elf_x86_64 -static -pie --no-dynamic-linker -z text -o runtime-relinked-unstripped rcrt1.o crti.o crtbeginS.o --as-needed --gc-sections runtime.o ./libsquashfuse.a ./libsquashfuse_ll.a ./libzstd.a ./libz.a ./libfuse3.a ./libmimalloc.a ./libssp_nonshared.a --start-group ./libgcc.a ./libgcc_eh.a ./libc.a --end-group crtendS.o crtn.o -T data_sections.ld
cp runtime-relinked-unstripped runtime-relinked
"$STRIP" --strip-debug --strip-unneeded runtime-relinked
printf 'AI\002' | dd of=runtime-relinked bs=1 count=3 seek=8 conv=notrunc
REL
chmod +x relink.sh
./relink.sh
cmp runtime-x86_64 runtime-relinked
apk info -v > apk-packages.txt
sha256sum runtime-x86_64 runtime-relinked
printf '%s  %s\n' a2d12001c997c26ab537dce9e57cfdc51b440a56f1aa0149caf740085db0839b runtime-x86_64 | sha256sum -c -
