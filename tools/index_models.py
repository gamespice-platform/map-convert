#!/usr/bin/env python3
"""Adds the downloaded libraries (and models/own/ + models/sketchfab/ records) to the art library's models/manifest.tsv.
Columns: id source url author licence tags w h d (metres, Y up) files (relative to models/, comma separated, main file first).
Every row already in the manifest is kept word for word (some have corrected sizes, and dm_ and hand-added rows are not built
here); only new ids are appended. New per-map generated stand-ins (own_box_, own_cyl_, own_set_) are left out, so they never
turn into picker candidates by accident. The old file is left as manifest.tsv.bak.

    index_models.py                  write the manifest
    index_models.py --update         also rewrite existing rows from the downloads (rows are still never dropped)
    index_models.py --out FILE       write the merged result to FILE and touch nothing else (dry run)

ART_MODELS, ART_KENNEY and ART_TOOLS (metadata + bbox_cache.json) override the ~/art-library and ~/assets paths.
Bounding boxes are cached by path and mtime."""
import json,os,re,shutil,sys,glob
ROOT=os.environ.get('ART_MODELS') or os.path.expanduser('~/art-library/models')
K=os.environ.get('ART_KENNEY') or os.path.expanduser('~/assets/kenny-assets/3D assets')
DATA=os.environ.get('ART_TOOLS') or os.path.expanduser('~/art-library/tools')
CP=DATA+'/bbox_cache.json'
cache={}
rows=[]
HEADER='# id\tsource\turl\tauthor\tlicence\ttags\tw\th\td (metres, Y up)\tfiles (relative to models/; main file first)\n'
def words(s): return [w for w in re.split(r'[^a-z0-9]+',re.sub(r'([a-z])([A-Z])',r'\1 \2',s).lower()) if w and not w.isdigit()]
def bbox(rel):
    p=os.path.join(ROOT,rel); key=rel; mt=os.path.getmtime(p)
    c=cache.get(key)
    if c and c[0]==mt: return c[1]
    try:
        import trimesh  # only an uncached model needs it
        sc=trimesh.load(p,force='scene',skip_materials=True); b=sc.bounds
        v=[float(x) for x in (b[1]-b[0])] if b is not None else None
    except Exception as e:
        print('bbox fail',rel,e); v=None
    cache[key]=[mt,v]; return v
rows=[]
def add(id,source,url,author,licence,tags,rel,extra=()):
    if not os.path.exists(os.path.join(ROOT,rel)): return
    b=bbox(rel)
    if not b or max(b)<=0: return
    rows.append([id,source,url,author,licence,','.join(sorted(set(tags))),*('%.4f'%v for v in b),','.join([rel,*extra])])
def build(copy):
    # Kenney: copy glbs (GLB format, else GLTF format) into models/kenney/<pack>/
    for pack in sorted(os.listdir(K)) if os.path.isdir(K) else []:
        src=None
        for f in('GLB format','GLTF format'):
            d=os.path.join(K,pack,'Models',f)
            if os.path.isdir(d) and glob.glob(d+'/*.glb'): src=d; break
        if not src: continue
        slug=re.sub(r'[^a-z0-9]+','-',pack.lower()).strip('-'); dst=f'{ROOT}/kenney/{slug}'; os.makedirs(dst,exist_ok=True) if copy else None
        for t in glob.glob(src+'/*.png')+glob.glob(src+'/*.jpg')+glob.glob(os.path.dirname(src)+'/Textures')+glob.glob(src+'/Textures') if copy else []:
            if os.path.isfile(t) and not os.path.exists(dst+'/'+os.path.basename(t)): shutil.copy(t,dst)
            elif os.path.isdir(t): shutil.copytree(t,dst+'/Textures',dirs_exist_ok=True)
        for g in sorted(glob.glob(src+'/*.glb')):
            n=os.path.basename(g)[:-4]; t=f'{dst}/{n}.glb'
            if copy and not os.path.exists(t): shutil.copy(g,t)
            add(f'kenney_{slug}_{n}','Kenney '+pack,f'https://kenney.nl/assets/{slug}','Kenney','CC0-1.0',words(pack)+words(n),f'kenney/{slug}/{n}.glb')
    # Poly Haven
    ph=json.load(open(DATA+'/ph_models_meta.json')) if os.path.exists(DATA+'/ph_models_meta.json') else {}
    for i,m in sorted(ph.items()):
        f=f'polyhaven/{i}/{i}.gltf'
        if not os.path.exists(f'{ROOT}/{f}') or not os.path.exists(f'{ROOT}/polyhaven/{i}/.done'): continue
        extra=sorted(os.path.relpath(p,ROOT) for p in glob.glob(f'{ROOT}/polyhaven/{i}/**/*',recursive=True) if os.path.isfile(p) and not p.endswith(('.gltf','.done')))
        add('ph_'+i,'Poly Haven','https://polyhaven.com/a/'+i,', '.join(m['authors']),'CC0-1.0',words(i)+m.get('tags',[])+m.get('categories',[])+words(m.get('name','')),f,extra)
    # Quaternius
    for pj in sorted(glob.glob(ROOT+'/quaternius/*/pack.json')):
        pk=json.load(open(pj)); d=os.path.dirname(pj)
        seen=set()
        for ext in('.gltf','.glb','.obj'):
            for p in sorted(glob.glob(d+'/**/*'+ext,recursive=True)):
                n=os.path.splitext(os.path.basename(p))[0]
                if n in seen: continue
                seen.add(n)
                rel=os.path.relpath(p,ROOT); extra=[]
                if ext=='.gltf': extra=sorted(os.path.relpath(q,ROOT) for q in glob.glob(os.path.dirname(p)+'/'+n+'*') if q!=p)+sorted(os.path.relpath(q,ROOT) for q in glob.glob(os.path.dirname(p)+'/*.bin')+glob.glob(os.path.dirname(p)+'/*.png') if n in q or True)
                add(f"q_{pk['pack']}_{re.sub(r'[^A-Za-z0-9_]+','_',n)}",'Quaternius '+pk['pack'],pk['page'],'Quaternius','CC0-1.0',words(pk['pack'])+words(n),rel,sorted(set(extra)))
    # Hand-recorded: models/own/*/model.json and models/sketchfab/*/model.json
    for mj in sorted(glob.glob(ROOT+'/own/*/model.json')+glob.glob(ROOT+'/sketchfab/*/model.json')):
        m=json.load(open(mj)); d=os.path.dirname(mj)
        if os.path.basename(d) != 'own' and '/sketchfab/' in mj and not os.path.exists(d+'/.done'): continue
        rel=m['files'][0] if m.get('files') else os.path.relpath(d+'/'+m['file'],ROOT)
        main=os.path.join(ROOT,rel)
        extra=[os.path.relpath(os.path.join(dp,fn),ROOT) for dp,_,fs in os.walk(d) for fn in fs if fn not in('model.json','.done') and os.path.join(dp,fn)!=main] if rel.endswith('.gltf') else []
        tags=m['tags'] if isinstance(m['tags'],list) else words(m.get('name','')+' '+m['tags'].replace(',',' '))
        mid=m['id']
        if mid.startswith('sf_') and m.get('name'): mid='sf_'+re.sub(r'[^a-z0-9]+','_',m['name'].lower()).strip('_')[:40]+'_'+m['uid'][:6]
        add(mid,m.get('source') or 'Sketchfab',m['url'],m['author'],m['licence'],tags,rel,extra)
GENERATED=re.compile(r'own_(box|cyl|set)_')
def merge(old, new, update=False):
    """Old manifest text plus the built rows: nothing is dropped, and an existing line changes only with `update`."""
    fresh={r[0]:'\t'.join(r) for r in new}
    out=[]
    for line in old.splitlines():
        if not line.startswith('#'):
            built=fresh.pop(line.split('\t',1)[0],line)
            if update: line=built
        out.append(line)
    if not old: out.append(HEADER.rstrip('\n'))
    return '\n'.join(out+[l for i,l in fresh.items() if not GENERATED.match(i)])+'\n'
def main(argv):
    update='--update' in argv
    argv=[a for a in argv if a!='--update']
    dest=argv[1] if argv[:1]==['--out'] and len(argv)==2 else None
    if argv and not dest: sys.exit('usage: index_models.py [--update] [--out FILE]')
    if os.path.exists(CP): cache.update(json.load(open(CP)))
    build(copy=not dest)
    path=ROOT+'/manifest.tsv'
    old=open(path).read() if os.path.exists(path) else ''
    text=merge(old,rows,update)
    if dest:
        open(dest,'w').write(text)
    else:
        json.dump(cache,open(CP,'w'))
        if old: shutil.copyfile(path,path+'.bak')
        with open(path+'.tmp','w') as f: f.write(text)
        os.chmod(path+'.tmp',0o664)
        os.replace(path+'.tmp',path)
    print(len(rows),'rebuilt,',sum(not l.startswith('#') for l in text.splitlines()),'rows')
if __name__=='__main__':
    main(sys.argv[1:])
