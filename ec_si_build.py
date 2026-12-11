import json,os,re
HERE=os.path.dirname(os.path.abspath(__file__))
def tc(s):
    return re.sub(r"(^|[\s\-])(\S)",lambda m:m.group(1)+m.group(2).upper(),s.lower())
def cat(t):
    t=t.replace("Individual Male","Posamezno moški").replace("Individual Female","Posamezno ženske").replace("Team Male","Ekipno moški").replace("Team Female","Ekipno ženske")
    for a,b in [("Special Technique","posebna tehnika"),("Pattern","tuli"),("Sparring","borba"),("years","let"),("over ","")]:
        t=t.replace(a,b)
    t=re.sub(r"(\d+)-(\d+) let",r"\1–\2 let",t)
    t=re.sub(r"(\d+) to (\d+) kg",r"\1–\2 kg",t); t=re.sub(r"up to (\d+) kg",r"–\1 kg",t)
    if " to " not in t: t=re.sub(r"(?<![\d–])(\d+) kg$",r"+\1 kg",t)
    t=re.sub(r"(\d)\.-(\d)",r"\1.–\2",t).replace("4. Gup - Dan","4. Gup–Dan")
    return re.sub(r"\s+"," ",t).strip()
def names():
    rows=json.load(open(os.path.join(HERE,"ec_si_raw.json")))
    return rows
def build_si(blocks,live,prog,ords):
    B={b[4]:b for b in blocks};ent=[]
    for code,n in names():
        b=B[code];team=code[0] in "67"
        k="te" if team else ("sp" if "Sparring" in b[5] else "tm" if "Special" in b[5] else "pt")
        e=dict(name="Slovenija – ekipa" if team else tc(n),club="Slovenian Taekwon-Do Association",code=code,date=b[0],ring=b[1],start=b[2],end=b[3],n=b[6],cat=cat(b[5]),k=k,team=team)
        ent.append(e)
    ent.sort(key=lambda e:(e["date"],e["start"],e["ring"],e["name"]))
    data="const ENT=%s;\nconst LIVE=%s;\nconst ORD=%s;\n"%(json.dumps(ent,ensure_ascii=False,separators=(",",":")),json.dumps(live,ensure_ascii=False,separators=(",",":")),json.dumps(ords,ensure_ascii=False,separators=(",",":")))
    html=open(os.path.join(HERE,"ec_si_tpl.html")).read().replace("/*DATA*/",data)
    html=html.replace("/*AUTORELOAD*/","setTimeout(function(){try{var u=new URL(location.href);u.searchParams.set('v',Date.now());location.replace(u.toString())}catch(e){}},5*60*1000);")
    open(os.path.join(HERE,"ec26si.html"),"w").write(html)
