"""Read-only exact DSDM parent source custody PRE-DRAFT. No native authority."""
import hashlib,json,os,stat
from pathlib import Path,PurePosixPath
SOURCE_CAP=64*1024*1024
STATIC_MEMBER_CAP=16*1024*1024
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def pin(b):return {"bytes":len(b),"sha256":sha(b)}
def safe_path(path):
    need(type(path) is str and path and path.isascii() and all(32<=ord(x)<127 for x in path) and "\\" not in path,"canonical ASCII path")
    q=PurePosixPath(path)
    need(not q.is_absolute() and path not in (".","..") and len(q.parts)>0 and q.as_posix()==path and all(x not in ("",".","..") for x in q.parts),"relative ordinary path")
    return q.parts
def exact_git_mode(git_mode,observed_mode):
    modes={"100644":0o644,"100755":0o755}
    need(type(git_mode) is str and git_mode in modes and type(observed_mode) is int and stat.S_ISREG(observed_mode) and stat.S_IMODE(observed_mode)==modes[git_mode],"exact immutable Git leaf permission mode")
    return True
def directory_identity(st):
    need(stat.S_ISDIR(st.st_mode),"ordinary held source directory")
    return (st.st_dev,st.st_ino,st.st_mode,st.st_size,st.st_mtime_ns,st.st_ctime_ns)
def same_directory_identity(expected,*observations):
    need(all(directory_identity(st)==expected for st in observations),"stable held source root/directory identity")
    return True
def bounded_regular(root,path,cap,git_mode,allow_empty=False,expected_directory_ids=None):
    # Read-only source/file helper. Every component directory remains held and
    # its original inode/path identity is checked again after the leaf read.
    need(type(cap) is int and 0<cap<=SOURCE_CAP,"bounded read cap")
    root=Path(root);need(root.absolute()==root.resolve(strict=True),"canonical source root without symlink ancestors")
    parts=safe_path(path)
    root_before=os.stat(root,follow_symlinks=False);root_identity=directory_identity(root_before)
    if expected_directory_ids is not None:need(type(expected_directory_ids) is dict and expected_directory_ids.get("")==root_identity,"same frozen inventory root identity")
    rootfd=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
    held=[rootfd];chain=[]
    try:
        same_directory_identity(root_identity,os.fstat(rootfd))
        prefix=[]
        for part in parts[:-1]:
            prefix.append(part);parent=held[-1]
            before=os.stat(part,dir_fd=parent,follow_symlinks=False);expected=directory_identity(before)
            if expected_directory_ids is not None:need(expected_directory_ids.get("/".join(prefix))==expected,"same frozen inventory component directory identity")
            child=os.open(part,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=parent)
            held.append(child);chain.append((parent,part,child,expected))
            same_directory_identity(expected,os.fstat(child))
        dfd=held[-1]
        before=os.stat(parts[-1],dir_fd=dfd,follow_symlinks=False)
        need((0 if allow_empty else 1)<=before.st_size<=cap,"bounded ordinary read");exact_git_mode(git_mode,before.st_mode)
        fd=os.open(parts[-1],os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,dir_fd=dfd)
        try:
            opened=os.fstat(fd)
            def identity(x):return (x.st_dev,x.st_ino,x.st_size,x.st_mode,x.st_mtime_ns,x.st_ctime_ns)
            need(identity(before)==identity(opened),"same stable regular source inode");exact_git_mode(git_mode,opened.st_mode)
            with os.fdopen(fd,"rb",closefd=False) as h:b=h.read(opened.st_size+1)
            after=os.fstat(fd);end=os.stat(parts[-1],dir_fd=dfd,follow_symlinks=False)
            need(len(b)==opened.st_size and identity(opened)==identity(after)==identity(end),"complete unchanged bounded read")
            exact_git_mode(git_mode,after.st_mode);exact_git_mode(git_mode,end.st_mode)
        finally:os.close(fd)
        for parent,part,child,expected in reversed(chain):
            same_directory_identity(expected,os.fstat(child),os.stat(part,dir_fd=parent,follow_symlinks=False))
        need(root.absolute()==root.resolve(strict=True),"unchanged canonical source root")
        same_directory_identity(root_identity,os.fstat(rootfd),os.stat(root,follow_symlinks=False))
        return b
    finally:
        for fd in reversed(held):os.close(fd)
def source_inventory_shape(root,expected,expected_dirs):
    # Final actual wrapper must authenticate expected mode/hash from exact Git tree
    # and dual review, then repeat the full inventory before and after actual group.
    need(type(expected) is dict and type(expected_dirs) is list and len(expected_dirs)==len(set(expected_dirs)),"closed externally frozen source inventory shape")
    root=Path(root);need(root.absolute()==root.resolve(strict=True) and root.is_dir() and not root.is_symlink(),"ordinary canonical source root")
    for n,p in expected.items():
        safe_path(n);need(type(p) is dict and set(p)=={"bytes","sha256","git_blob","mode"} and type(p["mode"]) is str and p["mode"] in ("100644","100755"),"externally frozen exact Git leaf mode and blob")
    for d in expected_dirs:safe_path(d)
    def scan():
        files=set();dirs={"":directory_identity(root.lstat())}
        def fail(e):raise e
        for d,children,names in os.walk(root,followlinks=False,onerror=fail):
            for n in children:
                p=Path(d)/n;r=p.relative_to(root).as_posix();safe_path(r)
                dirs[r]=directory_identity(p.lstat())
            for n in names:
                p=Path(d)/n;r=p.relative_to(root).as_posix();safe_path(r)
                need(r in expected,"extra leaf");exact_git_mode(expected[r]["mode"],p.lstat().st_mode)
                files.add(r)
        need(files==set(expected) and set(dirs)-{""}==set(expected_dirs),"complete exact source tree leaf/directory closure")
        return files,dirs
    files,dirs=scan();total=0
    for n in sorted(files):
        p=expected[n];need(type(p) is dict and set(p)=={"bytes","sha256","git_blob","mode"},"externally frozen exact Git leaf mode and blob")
        b=bounded_regular(root,n,STATIC_MEMBER_CAP,p["mode"],True,dirs)
        need(type(p["bytes"]) is int and {k:p[k] for k in ("bytes","sha256")}==pin(b) and p["git_blob"]==hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest(),"exact frozen source blob "+n)
        total+=len(b);need(total<=SOURCE_CAP,"original total source cap")
    after_files,after_dirs=scan()
    need(files==after_files and dirs==after_dirs,"same exact root/directory identity and source inventory after reads")
    return {"source_shape_only":True,"leaves":len(files),"dirs":len(dirs)-1,"bytes":total,"native_authority":False}
PARENT_RECEIVER_SHA="163c41a632a102d807ab1b7ddceeb56e44bf2b119651c397fa1d22f642b5e817"
PARENT_EXPECTED_SHA="b372b387d8c3f49079c7c22bdd260031fcf90859bb88402705e43859ad66c043"
def exact_parent_inputs(folder):
    # Final exact observation loader must delegate here; no unbounded path read.
    a=bounded_regular(folder,"receive_holdout.py",8786,"100644")
    b=bounded_regular(folder,"EXPECTED-HOLDOUTS.json",35143,"100644")
    need(pin(a)=={"bytes":8786,"sha256":PARENT_RECEIVER_SHA} and pin(b)=={"bytes":35143,"sha256":PARENT_EXPECTED_SHA},"exact immutable parent receiver and fixture bytes")
    ns={"__name__":"dsdm_exact_parent_receiver"};exec(compile(a,str(Path(folder)/"receive_holdout.py"),"exec"),ns)
    def pairs(v):
        out={}
        for k,x in v:need(k not in out,"duplicate holdout JSON field");out[k]=x
        return out
    def bad(_):raise ValueError("nonfinite holdout JSON")
    def finite(token):
        v=float(token);need(v==v and v not in (float("inf"),float("-inf")),"finite holdout JSON");return v
    return ns,ns["normalize"](json.loads(b.decode("utf-8","strict"),object_pairs_hook=pairs,parse_constant=bad,parse_float=finite))
