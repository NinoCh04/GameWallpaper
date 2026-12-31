import urllib.request,hashlib,tarfile,pathlib,re,concurrent.futures,subprocess,shutil,os
root=pathlib.Path('root')
def get(u,dest):
 if dest.exists():return dest.read_bytes()
 with urllib.request.urlopen(u,timeout=90) as r:b=r.read()
 dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(b);return b
def run(*a,check=True):
 return subprocess.run(a,check=check)
base='https://dl-cdn.alpinelinux.org/alpine/v3.21/'
n='alpine-minirootfs-3.21.0-x86_64.tar.gz'
data=get(base+'releases/x86_64/'+n,pathlib.Path(n));assert hashlib.sha256(data).hexdigest()=='55ea3e5a7c2c35e6268c5dcbb8e45a9cd5b0e372e7b4e798499a526834f7ed90'
root.mkdir(exist_ok=True)
run('tar','--no-same-owner','-xf',n,'-C',str(root))
(root/'work').mkdir(exist_ok=True)
for x in ('type2-runtime-fedfad5.tar.gz','fuse-3.15.0.tar.xz','squashfuse-0.5.2.tar.gz'):shutil.copyfile('../beta-sources/upstream/'+x,root/'work'/x)
index={}
for repo in ('main','community'):
 p=root/'mirror'/repo/'x86_64'/'APKINDEX.tar.gz'
 get(base+repo+'/x86_64/APKINDEX.tar.gz',p)
 with tarfile.open(p) as t:text=t.extractfile('APKINDEX').read().decode()
 for entry in text.split('\n\n'):
  d={l[0]:l[2:] for l in entry.splitlines() if len(l)>2 and l[1]==':'}
  if 'P' in d and 'V' in d:index[d['P'],d['V']]=repo
(root/'etc/apk/repositories').write_text('/mirror/main\n/mirror/community\n')
prefix=['unshare','-Ur','chroot',str(root)]
args='bash build-base util-linux file autoconf automake libtool xz eudev-dev gettext-dev linux-headers meson zstd-dev zstd-static zlib-dev zlib-static clang musl-dev mimalloc-dev'.split()
run(*prefix,'apk','update')
plan=subprocess.check_output([*prefix,'apk','add','--simulate',*args],text=True)
tasks=[]
for line in plan.splitlines():
 m=re.match(r'\(\d+/\d+\) (?:Installing|Upgrading) (\S+) \(([^)]+)\)',line)
 if m:
  p,v=m.groups();v=v.split(' -> ')[-1];tasks.append((index[p,v],p,v))
def fetch(t):
 r,p,v=t;n=f'{p}-{v}.apk';d=get(base+r+'/x86_64/'+n,root/'mirror'/r/'x86_64'/n)
 return r,n,len(d),hashlib.sha256(d).hexdigest()
with concurrent.futures.ThreadPoolExecutor(max_workers=12) as e:
 records=list(e.map(fetch,tasks))
expected=pathlib.Path('apk-sha256.tsv').read_text()
actual='\n'.join('\t'.join(map(str,x)) for x in records)+'\n'
if actual != expected: raise RuntimeError('Alpine package plan or hashes changed; use the retained original package set')
run(*prefix,'apk','add',*args,check=False)
(root/'dev/null').touch()
shutil.copyfile('build-runtime.sh',root/'work/build-runtime.sh')
run(*prefix,'/bin/bash','/work/build-runtime.sh')
