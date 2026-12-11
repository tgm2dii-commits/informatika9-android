import pdfplumber, re, json, html, base64, io, pypdfium2
DOC=pypdfium2.PdfDocument('/mnt/user-data/uploads/DIM_Informatika_175_sehife.pdf')
PDF='/mnt/user-data/uploads/DIM_Informatika_175_sehife.pdf'
PARTS=['Mövzunun sadə dildə izahı','Əsas anlayışlar','Vacib düsturlar','Nə üçün lazımdır','Həll olunmuş nümunələr',
 'DİM-də sual tipləri','Ən çox edilən səhvlər','Qısa xülasə','Asan testlər','Orta testlər','Çətin testlər','Cavablar və ətraflı izahlar']
TESTP={'Asan testlər':'easy','Orta səviyyəli testlər':'medium','Çətin testlər':'hard'}
PARTRE=re.compile(r'(Mövzunun sadə|Əsas anlayışlar$|Düsturların nə|Vacib düstur|Addım-addım həll|Həll olunmuş|DİM-də rast|Ən çox edilən səhvlər$|Yadda saxlamaq üçün qısa|Qısa xülasə|Asan testlər|Orta səviyyəli testlər|Çətin testlər|Cavablar və ətraflı izahlar$|Nə üçün lazım)')
NOTE=re.compile(r'^(Yadda saxla|Diqqət|Məsləhət|Qeyd|Maraqlı|İpucu|Xatırla)\s*:')

def esc(s): return html.escape(s, quote=False)

def line_html(chars):
    """Build text with <sup>/<sub> from char sizes and vertical offsets."""
    if not chars: return ''
    main=max(round(c['size'],1) for c in chars)
    base=max(c['bottom'] for c in chars if round(c['size'],1)==main)
    out=[];mode=None;prev=None
    for c in chars:
        m=None
        if c['size']<main*0.85 and c['text'].strip():
            m='sup' if c['bottom']<base-1.5 else 'sub'
        if prev is not None and c['x0']-prev['x1']>c['size']*0.2 and (not out or not out[-1].endswith(' ')): gap=' '
        else: gap=''
        if m!=mode:
            if mode: out.append(f'</{mode}>')
            out.append(gap); gap=''
            if m: out.append(f'<{m}>')
            mode=m
        out.append(gap+esc(c['text'])); prev=c
    if mode: out.append(f'</{mode}>')
    return re.sub(r'\s+',' ',''.join(out)).strip()

def group_lines(chars):
    big=[c for c in chars if c['size']>=9 and c['text']!=' ']
    small=[c for c in chars if c['size']<9 and c['text']!=' ']
    lines=[]
    for c in sorted(big,key=lambda c:(round(c['bottom']),c['x0'])):
        for L in lines:
            if abs(L['bottom']-c['bottom'])<1.6 : L['ch'].append(c);break
        else: lines.append(dict(bottom=c['bottom'],top=c['top'],ch=[c]))
    for c in small:
        best=None
        for L in lines:
            mx=max(x['size'] for x in L['ch'])
            if c['size']<mx*0.86 and L['top']-5<=c['top'] and c['bottom']<=L['bottom']+6.5:
                d=abs((c['top']+c['bottom'])/2-(L['top']+L['bottom'])/2)
                if best is None or d<best[0]: best=(d,L)
        if best: best[1]['ch'].append(c)
        else:
            for L in lines:
                if abs(L['bottom']-c['bottom'])<1.6 and all(x['size']<9 for x in L['ch']): L['ch'].append(c);break
            else: lines.append(dict(bottom=c['bottom'],top=c['top'],ch=[c]))
    for L in lines: L['ch'].sort(key=lambda c:c['x0']); L['top']=min(c['top'] for c in L['ch'] if c['size']>=min(9,max(x['size'] for x in L['ch'])))
    return sorted(lines,key=lambda L:L['top'])

def cell_html(chars):
    return '<br>'.join(line_html(L['ch']) for L in group_lines(chars))

def page_items(p):
    tables=[t for t in p.find_tables() if len(t.rows)>1]
    tb=[t.bbox for t in tables];figs=[]
    cv=[x for x in p.curves if 45<x['top']<795]
    if len(cv)>2:
        y0=min(x['top'] for x in cv)-6;y1=max(x['bottom'] for x in cv)+6
        for o in p.lines+p.rects:
            if y0-30<o['top'] and o['bottom']<y1+30 and o['width']<500: y0=min(y0,o['top']-6);y1=max(y1,o['bottom']+6)
        for c in p.chars:
            if y0<=c['top']<=y1: y0=min(y0,c['top']-4);y1=max(y1,c['bottom']+4)
        bb=(40,max(45,y0),p.width-40,min(795,y1));tb=[b for b in tb if not (b[1]>=bb[1] and b[3]<=bb[3])];tables=[t for t in tables if t.bbox in tb];tb.append(bb)
        im=DOC[p.page_number-1].render(scale=2,crop=(bb[0],p.height-bb[3],p.width-bb[2],bb[1])).to_pil().convert('RGB')
        buf=io.BytesIO();im.save(buf,'JPEG',quality=72);figs.append(dict(top=bb[1],img='data:image/jpeg;base64,'+base64.b64encode(buf.getvalue()).decode()))
    within=lambda o,b: b[0]-1<=o['x0'] and o['x1']<=b[2]+1 and b[1]-1<=o['top'] and o['bottom']<=b[3]+1
    pch=[c for c in p.chars if 45<=c['top']<=795]
    items=[]
    for L in group_lines([c for c in pch if not any(within(c,b) for b in tb)]):
        ch=L['ch'];hh=line_html(ch);txt=html.unescape(re.sub(r'<[^>]+>','',hh))
        if not txt.strip(): continue
        f=ch[0]['fontname'].split('+')[-1]; s=round(max(c['size'] for c in ch[:3]),1)
        cx=[c for c in ch if c['text'] not in '0123456789│ ']
        items.append(dict(top=L['top'],x=(cx[0]['x0'] if cx else ch[0]['x0']),font=f,size=s,text=txt,html=hh,white=tuple(ch[0]['non_stroking_color'] or ())==(1,1,1)))
    for t in tables:
        rows=[]
        for r in t.rows:
            rows.append([cell_html([c for c in pch if within(c,cb)]) if cb else '' for cb in r.cells])
        items.append(dict(top=t.bbox[1],table=rows))
    items+=figs
    return sorted(items,key=lambda i:i['top'])

def classify(it):
    if 'table' in it: return 'table'
    if 'img' in it: return 'img'
    f,s,t=it['font'],it['size'],it['text']
    if t.startswith('BÖLMƏ ') and '·' in t: return 'banner'
    if s>=30: return 'skip'
    if s>=16.5 and it['white']: return 'stitle'
    if 'Bold' in f and 10.9<=s<=11.6 and len(t)<70 and PARTRE.match(re.sub(r'^\d{1,2} ','',t)): return 'part'
    if it['white'] and re.fullmatch(r'\d{1,2}',t): return 'skip'
    if re.search(r'Sınaq (imtahanı )?№ ?\d',t) and 'Bold' in f and len(t)<45: return 'h'
    if re.match(r'^([A-E]\)|\d+\.)\s',t): return 'p'
    if 'Bold' in f and s>=14: return 'h'
    if 'Bold' in f and 12<=s<14: return 'h'
    if 'Mono' in f and (re.match(r'^\d+│',t) or (s<10.5 and 'Bold' not in f)): return 'code'
    if t.startswith('Ekran nəticəsi'): return 'out'
    if NOTE.match(t): return 'note'
    if s==10.5: return 'notecont'
    if t in ('S',): return 'skip'
    return 'p'

book=[];sec=None;part=None
def add(b):
    if part is None: sec['intro'].append(b)
    else: part['blocks'].append(b)

with pdfplumber.open(PDF) as pdf:
    for pi,p in enumerate(pdf.pages[2:],start=3):
        for it in page_items(p):
            k=classify(it)
            if k=='banner':
                n=int(re.search(r'BÖLMƏ (\d+)',it['text']).group(1))
                sec=dict(id=n,title='',page=pi,pages=[pi,pi],intro=[],parts=[]);book.append(sec);part=None;continue
            if sec is None or k=='skip': continue
            sec['pages'][1]=pi
            if k=='stitle': sec['title']=(sec['title']+' '+it['text']).strip(); continue
            if k=='part':
                name=re.sub(r'\s*\(\d+ tapşırıq\)','',re.sub(r'^\d+\s*','',it['text'])).strip()
                part=dict(name=name,page=pi,blocks=[]);sec['parts'].append(part);continue
            prev=(part['blocks'] if part else sec['intro'])
            last=prev[-1] if prev else None
            if k!='code' and last and last.get('_open'): last['_open']=0
            if k=='table': add(dict(t='table',rows=it['table'],page=pi))
            elif k=='img': add(dict(t='img',src=it['img'],page=pi))
            elif k=='h': add(dict(t='h',text=it['html'],page=pi))
            elif k=='code':
                ln=(re.sub(r'^\d+│ ?','',it['text']).strip(),it['x'],it['size'])
                if last and last['t']=='code' and last.get('_open'): last['_raw'].append(ln)
                else: add(dict(t='code',_raw=[ln],_open=1,page=pi))
            elif k=='out': add(dict(t='out',text=re.sub(r'^Ekran nəticəsi:\s*','',it['text']).replace(' ⏎ ','\n'),page=pi))
            elif k=='note': add(dict(t='note',text=it['html'],page=pi))
            elif k=='notecont' and last and last['t']=='note': last['text']+=' '+it['html']
            else:
                h=it['html']
                if last and last['t']=='p' and not h.startswith('•') and not re.match(r'^(\d+\.|[A-E]\))\s',h) and last.get('page')==pi:
                    last['text']+=' '+h
                else: add(dict(t='p',text=h,page=pi))

def fin(bl):
    for b in bl:
        if b['t']=='code':
            r=b.pop('_raw');b.pop('_open',None);mx=min(x for _,x,_ in r)
            b['code']=[' '*int(round((x-mx)/(sz*0.602)/4)*4)+t for t,x,sz in r]
for s in book:
    fin(s['intro'])
    for p in s['parts']: fin(p['blocks'])
# ---------- tests ----------
QRE=re.compile(r'^(\d+)\.\s+(.*)');ORE=re.compile(r'^([A-E])\)\s*(.*)')
def parse_tests(blocks):
    qs=[];q=None
    for b in blocks:
        if b['t']=='code' and q: q.setdefault('code',[]).extend(b['code']);continue
        if b['t']=='code': continue
        if b['t']=='table' and q: q.setdefault('table',b['rows']);continue
        for ln in (b.get('text') or '').split('\n'):
            m=QRE.match(ln);o=ORE.match(ln)
            if m and (q is None or int(m.group(1))==q['n']+1 or not q.get('opts') and q['type']=='mc' and False):
                q=dict(n=int(m.group(1)),q=m.group(2),opts={},type='mc',page=b['page']);qs.append(q)
            elif o and q: q['opts'][o.group(1)]=o.group(2)
            elif q and 'Kodlaşdırılan tapşırıq' in ln: q['type']='num'
            elif q and 'Yazılı cavablı' in ln: q['type']='written'
            elif q:
                if q['opts']: q['opts'][list(q['opts'])[-1]]+=' '+ln
                else: q['q']+=' '+ln
    return qs

def strip_tags(s): return re.sub(r'<[^>]+>','',s)
def parse_key(blocks):
    txt='\n'.join(strip_tags(b.get('text','')) for b in blocks if b['t'] in('p','note'))
    key={};m=re.search(r'Cavab açarı:(.*?)(?=\n\d+\.\s|\Z)',txt,re.S)
    if m:
        for n,a in re.findall(r'(\d+)\s*[–-]\s*([^,]+)',m.group(1)): key[int(n)]=a.strip()
    expl={}
    for b in blocks:
        if b['t']!='p': continue
        mm=re.match(r'^(\d+)\.\s+(.*)',b['text'])
        if mm and '—' in b['text']: expl[int(mm.group(1))]=mm.group(2)
    return key,expl

def attach(qs,key,expl):
    for q in qs:
        a=key.get(q['n'],'')
        q['answer']=a; q['explain']=expl.get(q['n'],'')
        if q['type']=='mc' and not q['opts']: q['type']='num' if a and a!='yazılı' else 'written'
        q['q']=q['q'].replace('Kodlaşdırılan tapşırıq – cavabı rəqəmlə yazın: ______','').strip()

for s in book:
    names=[p['name'] for p in s['parts']]
    tests=[];keyp=next((p for p in s['parts'] if p['name'].startswith('Cavablar')),None)
    for p in s['parts']:
        lvl=next((v for k,v in TESTP.items() if p['name'].startswith(k)),None)
        if lvl:
            qs=parse_tests(p['blocks'])
            for q in qs: q['level']=lvl
            tests+=qs; p['blocks']=[]; p['tests']=True
    if keyp and tests:
        k,e=parse_key(keyp['blocks']); attach(tests,k,e); keyp['blocks']=[]
    s['tests']=tests
    s['parts']=[p for p in s['parts'] if p['blocks'] or p.get('tests')==None and p['blocks']]

# mock exams (sec 17) + answers (sec 18)
s17=next(s for s in book if s['id']==17); s18=next(s for s in book if s['id']==18)
allb=s17['intro']+[b for p in s17['parts'] for b in p['blocks']]
exams=[];cur=None
for b in allb:
    if b['t']=='h' and 'Sınaq' in b['text']: cur=dict(title=re.sub(r'^S ','',strip_tags(b['text'])),blocks=[]);exams.append(cur);continue
    if cur: cur['blocks'].append(b)
allk=s18['intro']+[b for p in s18['parts'] for b in p['blocks']]
grp=[];g=None
for b in allk:
    if b['t']=='h' and 'Sınaq' in b['text']: g=[];grp.append(g);continue
    if g is not None: g.append(b)
for i,e in enumerate(exams):
    qs=parse_tests([b for b in e['blocks'] if not (b['t']=='h')])
    if i<len(grp): k,x=parse_key(grp[i]); attach(qs,k,x)
    e['tests']=qs; e['blocks']=[b for b in e['blocks'] if b['t']=='note'][:1]
s17['exams']=exams; s17['intro']=s17['intro'][:1]; s17['parts']=[]
book=[s for s in book if s['id']!=18]
json.dump(dict(title='DİM İnformatika – I qrup Rİ altqrupu',pages=175,sections=book),open('/home/claude/data.json','w'),ensure_ascii=False,separators=(',',':'))
for s in book:
    print(s['id'],s['pages'],s['title'][:40],'| parts',len(s['parts']),'| tests',len(s['tests']),'ans',sum(1 for q in s['tests'] if q['answer']),'| code',sum(1 for p in s['parts'] for b in p['blocks'] if b['t']=='code'),'| ex',[len(e['tests']) for e in s.get('exams',[])])
