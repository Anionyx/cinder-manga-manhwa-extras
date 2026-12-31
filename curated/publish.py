#!/usr/bin/env python3
"""Publish three unchanged Keiyoushi extensions to this repository's own Releases."""
import gzip, hashlib, json, pathlib, subprocess, tempfile, urllib.request
REPO = "Anionyx/cinder-manga-manhwa-extras"
TAG = "curated-v1"
ROOT = pathlib.Path(__file__).resolve().parent.parent
ASSETS = {
    "tachiyomi-all.mangaplus-v1.6.70.apk": ("19bb42f-0","8dbe9521dcf1ec30672f1830f733dfefbf0abe5bd028a7077808c7829142c578"),
    "tachiyomi-all.mangaplus-v1.6.70.jar": ("19bb42f-0","11febae9b7c1f529a39b5b7617956920c9abbc87786942e2bf21c7479a22801b"),
    "tachiyomi-en.comix-v1.6.72.apk": ("19bb42f-0","2e907b715cc6bff093558f43a47963727cb058e31da7686e8d4970c57b73c80d"),
    "tachiyomi-en.comix-v1.6.72.jar": ("19bb42f-0","67fa4d650168d188925adcfcdc105ff0755d981994627ad3b71dc568a49d9cd9"),
    "tachiyomi-en.tapastic-v1.6.6.apk": ("19bb42f-1","205cf8abe878fa8270fc4a5e491ffdaed4540ffd80702f560330de7826a3e89a"),
    "tachiyomi-en.tapastic-v1.6.6.jar": ("19bb42f-1","c94ad2f66617de3b0d330f8c34522a5fa2fb957f0eabd4de15d868b8b798187d"),
}
def upstream(name): return f"https://github.com/keiyoushi/extensions/releases/download/{ASSETS[name][0]}/{name}"
def local(name): return f"https://github.com/{REPO}/releases/download/{TAG}/{name}"
def run(*args, **kwargs): return subprocess.run(args, cwd=ROOT, check=True, **kwargs)
def fetch(url):
    req=urllib.request.Request(url, headers={"User-Agent":"Anionyx-curated-catalog/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read(2000000)
def check(data,name):
    if hashlib.sha256(data).hexdigest()!=ASSETS[name][1]: raise ValueError("Checksum mismatch: "+name)
def varint(n):
    out=bytearray()
    while n>127:
        out.append((n&127)|128); n>>=7
    out.append(n); return bytes(out)
def fields(data):
    pos=0
    def read():
        nonlocal pos
        n=shift=0
        while pos<len(data):
            b=data[pos]; pos+=1; n|=(b&127)<<shift
            if not b&128: return n
            shift+=7
            if shift>70: raise ValueError("Invalid varint")
        raise ValueError("Truncated varint")
    while pos<len(data):
        start=pos; key=read(); num,wire=key>>3,key&7; payload=None
        if wire==2:
            length=read(); payload=data[pos:pos+length]; pos+=length
        elif wire==0: read()
        elif wire==1: pos+=8
        elif wire==5: pos+=4
        else: raise ValueError("Invalid wire")
        if pos>len(data): raise ValueError("Truncated field")
        yield num,wire,payload,data[start:pos]
def msg(n,b): return varint(n*8+2)+varint(len(b))+b
def rewrite(raw):
    changed=set()
    def resources(data):
        out=[]
        for n,w,b,orig in fields(data):
            if w==2:
                for name in ASSETS:
                    if b in (upstream(name).encode(),local(name).encode()):
                        changed.add(name); orig=msg(n,local(name).encode()); break
            out.append(orig)
        return b"".join(out)
    def extension(data):
        return b"".join(msg(n,resources(b)) if n==3 and w==2 else orig for n,w,b,orig in fields(data))
    def entries(data):
        items=list(fields(data))
        if len(items)!=3 or any(n!=1 or w!=2 for n,w,b,orig in items): raise ValueError("Expected 3 extensions")
        return b"".join(msg(n,extension(b)) for n,w,b,orig in items)
    out=b"".join(msg(n,entries(b)) if n==101 and w==2 else orig for n,w,b,orig in fields(raw))
    if changed!=set(ASSETS): raise ValueError("Not all resource URLs matched")
    return out
def main():
    index=ROOT/"curated/index.pb"
    new_pb=gzip.compress(rewrite(gzip.decompress(index.read_bytes())),mtime=0)
    json_index=ROOT/"curated/index.json"
    j=json.loads(json_index.read_text())
    for e in j["extensionList"]["extensions"]:
        for key in ("apkUrl","jarUrl"):
            old=e["resources"][key]; name=old.rsplit("/",1)[-1]
            if name not in ASSETS or old not in (upstream(name),local(name)): raise ValueError("Unexpected asset URL")
            e["resources"][key]=local(name)
    with tempfile.TemporaryDirectory() as td:
        temp=pathlib.Path(td)
        for name in ASSETS:
            data=fetch(upstream(name)); check(data,name); (temp/name).write_bytes(data)
        license_path=ROOT/"curated/LICENSE-upstream.txt"
        notes="Unmodified upstream Keiyoushi packages. Apache 2.0; see included license. Source: https://github.com/keiyoushi/extensions-source. APKs and JARs preserved byte-for-byte; catalog URLs modified only."
        release=subprocess.run(["gh","release","view",TAG,"--repo",REPO,"--json","assets"],cwd=ROOT,capture_output=True,text=True)
        paths=[str(temp/name) for name in ASSETS]+[str(license_path)]
        if release.returncode:
            run("gh","release","create",TAG,*paths,"--repo",REPO,"--target","main","--title","Curated extensions v1","--notes",notes)
        else:
            existing={a["name"] for a in json.loads(release.stdout)["assets"]}
            missing=[p for p in paths if pathlib.Path(p).name not in existing]
            if missing: run("gh","release","upload",TAG,*missing,"--repo",REPO)
        for name in ASSETS: check(fetch(local(name)),name)
    index.write_bytes(new_pb)
    json_index.write_text(json.dumps(j,ensure_ascii=False,indent=2)+"\n")
    print("Verified all six published assets; updated existing catalogs.")
if __name__=="__main__": main()
