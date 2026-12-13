# Extrae grados y ponderaciones de ponderaciones.pdf.
# Uso: pdftohtml -xml -i -q -enc UTF-8 ../ponderaciones.pdf pond  &&  python extract_ponderaciones.py pond.xml rows.json
# Después: separar universidad del nombre, fusionar dobles grados repetidos y volcar a data.js (ver README).
import re,sys,json,collections
s=open(sys.argv[1],encoding='utf-8').read()
COLS=[(447,'AM'),(479,'AE'),(512,'CG'),(543,'DA'),(570,'LAT'),(600,'M2'),(630,'MCS'),(661,'BIO'),(691,'CORO'),(723,'DT'),(755,'DTA'),(786,'DIS'),(816,'EMP'),(847,'FIS'),(878,'FUN'),(906,'GEOG'),(933,'GEOL'),(959,'GRI'),(987,'HIS'),(1015,'HMD'),(1041,'HA'),(1069,'LD'),(1096,'MCA'),(1124,'QUI'),(1152,'TEG'),(1181,'TEC'),(1211,'LE')]
def col(x):
    c=min(COLS,key=lambda c:abs(c[0]-x))
    assert abs(c[0]-x)<=8,x
    return c[1]
def brof(t):
    for k,v in [('SALUD','salud'),('SOCIALES','sociales'),('INGENIER','ing'),('ARTES Y HUMANIDADES','arte'),('CIENCIAS','ciencias')]:
        if k in t: return v
branch='arte'; doble=False; out=[]; warn=[]
for pi,p in enumerate(s.split('<page number=')[1:],1):
    items=[]
    for m in re.finditer(r'<text top="(\d+)" left="(\d+)" width="(\d+)" height="(\d+)" font="(\d+)">(.*?)</text>',p,re.S):
        t=re.sub('<[^>]+>','',m.group(6)).strip()
        if t: items.append((int(m.group(1)),int(m.group(2)),t))
    items.sort()
    ev=[]  # events: headers, names, values
    for top,left,t in items:
        if ('RAMA DE CONOCIMIENTO' in t or 'DOBLES GRADOS' in t):
            if top==311 and pi>1: continue   # hidden template header
            ev.append(('H',top,left,t)); continue
        if top<305 or top>810: continue
        if left>=440 and re.fullmatch(r'0[,.][12](\s*\(\d\))?',t): ev.append(('V',top,col(left),t)); continue
        if left>=440 and re.fullmatch(r'\(\d\)',t): ev.append(('F',top,col(left-12),t)); continue
        if left<440: ev.append(('N',top,left,t)); continue
        warn.append(('?',pi,top,left,t))
    bands=collections.OrderedDict()
    for e in ev:
        if e[0] in 'VF': bands.setdefault(e[1],[]).append(e)
    # merge value bands within 3px
    tops=sorted(bands); merged=[]
    for t in tops:
        if merged and t-merged[-1][0]<=6: merged[-1][1].extend(bands[t])
        else: merged.append([t,list(bands[t])])
    names=[e for e in ev if e[0]=='N']; heads=[e for e in ev if e[0]=='H']
    rows=[]; byband={i:[] for i in range(len(merged))}
    for n in names:
        if not merged: warn.append(('no values',pi,n[3])); rows.append((n[1],n[3],[])); continue
        i=min(range(len(merged)),key=lambda i:abs(merged[i][0]-n[1]))
        if abs(merged[i][0]-n[1])<=16: byband[i].append(n)
        else: warn.append(('no values',pi,n[3])); rows.append((n[1],n[3],[]))
    for i,(bt,vals) in enumerate(merged):
        ns=sorted(byband[i],key=lambda n:n[1])
        if not ns: warn.append(('band without name',pi,bt,[v[3] for v in vals])); continue
        if len(ns)>2: warn.append(('3+ lines',pi,[n[3] for n in ns]))
        rows.append((ns[0][1],' '.join(n[3] for n in ns),vals))
    for h in heads: rows.append((h[1],'##'+h[3],None))
    rows.sort(key=lambda r:r[0])
    for top,name,vals in rows:
        if name.startswith('##'):
            doble='DOBLES' in name; b=brof(name)
            if b: branch=b
            continue
        w={}; notes=[]
        for v in vals:
            if v[0]=='F': notes.append((v[2],v[3])); continue
            if v[2] in w: warn.append(('dup',pi,name,v[2]))
            w[v[2]]=float(v[3][:3].replace(',','.'))
            if '(' in v[3]: notes.append((v[2],v[3][3:].strip()))
        out.append(dict(page=pi,branch=branch,doble=doble,name=re.sub(r'\s+',' ',re.sub(r'\(\d\)','',name)).strip(),w=w,notes=notes))
json.dump(out,open(sys.argv[2],'w',encoding='utf-8'),ensure_ascii=False,indent=0)
print(len(out),'rows', collections.Counter((o['branch'],o['doble']) for o in out))
for w in warn: print(w)
print('names w/ footnote:',[ (o['name'],o['notes']) for o in out if o['notes'] or re.search(r'\(\d\)',o['name'])])
