from pathlib import Path as P
from urllib.parse import urlsplit,unquote
from weasyprint import HTML,default_url_fetcher
from PIL import Image
import fitz,hashlib,json,zipfile,collections,re,io
r=P('.').resolve();o=r/'release';o.mkdir(exist_ok=True)
sha=lambda p:hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
forbidden=re.compile(r'@[a-z0-9.-]+\.[a-z]{2,}|dotmail|/workspace/|/tmp/|/home/|/Users/|drive\.google\.com|codex|mailto:|file:',re.I)
def fetch(url):
 p=urlsplit(url);path=P(unquote(p.path)).resolve()
 if p.scheme!='file' or not path.is_relative_to(r):raise ValueError('Nonlocal resource blocked')
 return default_url_fetcher(url)
p=o/'baylor-piano-basics-hebrew-draft.pdf';m=o/'baylor-piano-basics-hebrew-mobile.pdf';z=o/'baylor-piano-basics-hebrew-mobile-png.zip';site=o/'site-content.zip'
# Every staged static file must match the previously authorized public-only publication manifest, except release manifest itself.
assert sha(r/'PUBLICATION-MANIFEST.json')=='3a1c8639e8ca2b3c3ec091aecc14917ae8f6dd795d5120da2730dd15660d3c03'
old=json.loads((r/'PUBLICATION-MANIFEST.json').read_text());assert len(old['files'])==995
files=[r/x['path'] for x in old['files']]
for q,x in zip(files,old['files']):
 assert q.resolve().is_relative_to(r) and q.is_file() and sha(q)==x['sha256'] and q.stat().st_size==x['size']
 if q.suffix=='.html':assert not forbidden.search(q.read_text())
# Fonts and CSS are the pinned local staged files; external URLs blocked.
HTML(filename=r/'book-print.html',url_fetcher=fetch).write_pdf(p)
text=(r/'book-print.html').read_text().replace('<body>','<style>'+ (r/'tools/mobile.css').read_text()+'</style><body>',1)
HTML(string=text,base_url=r.as_uri()+'/',url_fetcher=fetch).write_pdf(m)
texts=[]
for f,n in [(p,578),(m,755)]:
 with fitz.open(f) as d:
  print('Rendering',n,'pages:',len(d),'bookmarks:',len(d.get_toc()),flush=True)
  assert len(d)==n and len(d.get_toc())==882
  assert not d.embfile_count() and not d.get_xml_metadata()
  txt=[]; links=0; dests=d.resolve_names()
  for pg in d:
   t=pg.get_text();assert t.strip() or pg.get_images();txt.append(t)
   for b in pg.get_text('blocks'):assert min(b[0],b[1])>=-1 and b[2]<=pg.rect.width+1 and b[3]<=pg.rect.height+1
   for l in pg.get_links():
    if l.get('kind')==fitz.LINK_URI:
     assert l['uri'].startswith('https://') and not forbidden.search(l['uri'])
    else:
     assert l.get('kind') in (fitz.LINK_GOTO,fitz.LINK_NAMED), 'Unexpected link type'
     dest=l.get('page',-1)
     if dest is None or dest<0:
      key=l.get('nameddest',l.get('name',''))
      dest=dests.get(key,{}).get('page',-1)
     assert 0<=dest<len(d), 'Invalid local destination'
     links+=1
  print('Verified internal links',n,links,flush=True)
  assert links==(1110 if n==578 else 1201)
  alltext=''.join(txt);assert not forbidden.search(alltext)
  assert all(not d.metadata.get(k) for k in ('author','title','subject','keywords','creator'))
  texts.append(collections.Counter(re.sub(r'[\s\d]','',alltext)))
assert texts[0]-texts[1]=={'.':11488} and sum((texts[1]-texts[0]).values())==259
items=[]
with fitz.open(m) as d,zipfile.ZipFile(z,'w',zipfile.ZIP_STORED) as a:
 for i,pg in enumerate(d):
  scale=min(1080/pg.rect.width,1920/pg.rect.height)-1e-7
  pm=pg.get_pixmap(matrix=fitz.Matrix(scale,scale),alpha=False)
  assert abs(pm.width-1080)<=1 and abs(pm.height-1920)<=1
  im=Image.frombytes('RGB',(pm.width,pm.height),pm.samples)
  canvas=Image.new('RGB',(1080,1920),'white');canvas.paste(im,(0,0));b=io.BytesIO();canvas.save(b,format='PNG');data=b.getvalue()
  with Image.open(io.BytesIO(data)) as check:assert check.size==(1080,1920);check.verify()
  name=f'mobile-page-{i+1:04}.png';a.writestr(name,data);items.append({'path':name,'size':len(data),'sha256':hashlib.sha256(data).hexdigest()})
 manifest={'format':'baylor-review-mobile-png-v1','pdf_sha256':sha(m),'pages':len(d),'width':1080,'height':1920,'files':items,'status':'Public review edition; not professionally proofread.'}
 a.writestr('MOBILE-MANIFEST.json',json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
with zipfile.ZipFile(z) as a:
 assert a.testzip() is None and len(a.namelist())==756
 for x in items:assert hashlib.sha256(a.read(x['path'])).hexdigest()==x['sha256']
manifest={'format':'baylor-public-review-v0.2.0','regular_pdf_sha256':sha(p),'mobile_pdf_sha256':sha(m),'mobile_png_zip_sha256':sha(z),'files':old['files']}
(o/'PUBLICATION-MANIFEST.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
with zipfile.ZipFile(site,'w',zipfile.ZIP_DEFLATED,compresslevel=5) as a:
 for f in files:a.write(f,str(f.relative_to(r)))
 a.write(o/'PUBLICATION-MANIFEST.json','PUBLICATION-MANIFEST.json')
with zipfile.ZipFile(site) as a:
 assert a.testzip() is None and len(a.namelist())==996
 assert a.read('PUBLICATION-MANIFEST.json')==(o/'PUBLICATION-MANIFEST.json').read_bytes()
 for x in old['files']:assert hashlib.sha256(a.read(x['path'])).hexdigest()==x['sha256']
(o/'SHA256SUMS.txt').write_text(''.join(f'{sha(f)}  {f.name}\n' for f in [p,site]))
(o/'SHA256SUMS-MOBILE.txt').write_text(''.join(f'{sha(f)}  {f.name}\n' for f in [m,z]))
print('Validated 578 A4 + 755 mobile pages and PNGs, 996 site files and SHA manifest. Draft release only.')
checks={file.name:{'size':file.stat().st_size,'sha256':sha(file)} for file in sorted(o.iterdir())}
assert len(checks)==7
P('review-checks.json').write_text(json.dumps(checks,indent=2))
