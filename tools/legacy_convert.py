"""Convierte una edición antigua (HTML) del Pharma Debrief al formato JSON nuevo (docs/esquema.md)."""
import json, re, sys
from bs4 import BeautifulSoup
MESES={"ene":1,"feb":2,"mar":3,"abr":4,"may":5,"jun":6,"jul":7,"ago":8,"sep":9,"oct":10,"nov":11,"dic":12,
       "enero":1,"febrero":2,"marzo":3,"abril":4,"mayo":5,"junio":6,"julio":7,"agosto":8,"septiembre":9,"octubre":10,"noviembre":11,"diciembre":12}
def convert(src):
    return _convert(src)

def _convert(src):
    docs=[m.start() for m in re.finditer(r"<!doctype html",src,re.I)]
    if len(docs)>1: src=src[docs[-1]:]
    S=BeautifulSoup(src,"lxml")
    T=lambda el: re.sub(r"\s+"," ",el.get_text(" ",strip=True)) if el else ""
    ed=S.select_one("div.ed")
    label=T(ed.b); kind=T(ed).replace(label,"").strip(" —-")
    d=re.search(r"(\d{1,2}) de (\w+) de (\d{4})",label); Y=int(d.group(3))
    fecha=f"{Y}-{MESES[d.group(2).lower()]:02d}-{int(d.group(1)):02d}"
    def pdate(s):
        m=re.search(r"(\d{1,2})\s+(?:de\s+)?(ene|feb|mar|abr|may|jun|jul|ago|sep|oct|nov|dic)\w*",s or "",re.I)
        return f"{Y}-{MESES[m.group(2).lower()]:02d}-{int(m.group(1)):02d}" if m else None
    out={"fecha":fecha,"etiqueta":label,"tipo":kind,"resumen":[],"cifras":[],"actualidad":[],"calendario":[],"aprobaciones":[],"mercados":{},"ensayos":{"resultados":[],"nuevos":[]},"global":[]}
    for f in S.select(".fg"):
        v=f.select_one(".v"); sm=v.small.extract() if v and v.small else None
        out["cifras"].append({"v":T(v),"u":T(sm),"t":T(f.p)})
    def links(el):
        a=[{"t":T(x),"url":x["href"]} for x in el.select(".lk a, p a") if x.get("href","").startswith("http")]
        return a
    def card(el,ambito):
        meta=el.select_one(".meta"); h=el.select_one("h3"); a=h.select_one("a") if h else None
        mt=T(meta); medio=mt.split("·")[0].replace("Cierre","").strip()
        ps=[p for p in el.find_all("p",recursive=False)] or el.select("p")
        txt=" ".join(T(p) for p in ps if "why" not in (p.get("class") or []))
        why=el.select_one(".why")
        n={"ambito":ambito,"tipo":"noticia","titulo":T(h),"medio":medio or "—","fecha":pdate(mt) or fecha,"url":a["href"] if a and a.get("href","").startswith("http") else "",
           "texto":txt[:900]}
        if why: n["porque"]=T(why).replace("Por qué importa.","").strip()
        if "Cierre" in mt: n["cierre"]=True
        ex=[x for x in links(el) if x["url"]!=n["url"]]
        if ex: n["enlaces"]=ex[:3]
        return n
    amb={"ue":"europeo","nacional":"estatal","industria":"estatal","internacional":"internacional","radar":"estatal"}
    # Lo esencial -> resumen + actualidad
    for i,it in enumerate(S.select("#esencial .it")):
        h=it.select_one("h3"); chip=T(it.select_one(".chip")); dt=T(it.select_one(".dt"))
        first=[x for x in it.select(".lk a") if x.get("href","").startswith("http")]
        a=first[0]["href"] if first else ""
        ambito="europeo" if re.search(r"UE|europ|HTA",chip,re.I) else "internacional" if re.search(r"intern|FDA|EE",chip,re.I) else "estatal"
        out["resumen"].append({"t":T(h),"url":a,"alerta":i==0})
        paras=[T(p) for p in it.select("p") if "why" not in (p.get("class") or [])]
        n={"id":f"e{i+1}","ambito":ambito,"tipo":"noticia","titulo":T(h),"medio":(dt.split("·")[0].strip() or "—"),"fecha":pdate(dt) or fecha,"url":a,"texto":" ".join(paras)[:1200],"alerta":i==0}
        w=it.select_one(".why")
        if w: n["porque"]=T(w).replace("Por qué importa.","").strip()
        if len(first)>1: n["enlaces"]=[{"t":T(x),"url":x["href"]} for x in first[1:4]]
        out["actualidad"].append(n)
    for sid,ab in amb.items():
        for el in S.select(f"#{sid} .n"):
            n=card(el,ab)
            if sid=="radar": n["medio"]=n["medio"]+" (tono sensacionalista)"
            if n["url"]: out["actualidad"].append(n)
    for el in S.select("#ensayos .n"):
        n=card(el,None); chip=el.select_one(".chip")
        ar=T(chip) if chip else ""
        r={"area":ar,"titulo":n["titulo"],"medio":n["medio"].replace(ar,"",1).strip() or "—","fecha":n["fecha"],"url":n["url"],"texto":n["texto"]}
        mm=re.search(r"\s*(NCT\d{8})?\s*Qué significa:?\s*(.*)$",r["texto"])
        if mm: r["significa"]=mm.group(2).strip(); r["texto"]=r["texto"][:mm.start()].strip()
        m=re.search(r"NCT\d{8}",str(el)); 
        if m: r["nct"]=m.group(0)
        if r["url"]: out["ensayos"]["resultados"].append(r)
    for el in S.select("#novel .n"):
        n=card(el,None); chip=el.select_one(".chip")
        mo=T(chip) if chip else ""
        r={"modalidad":mo,"titulo":n["titulo"],"medio":n["medio"].replace(mo,"",1).strip() or "—","fecha":n["fecha"],"url":n["url"],"texto":n["texto"]}
        m=re.search(r"NCT\d{8}",str(el))
        if m: r["nct"]=m.group(0)
        if r["url"]: out["ensayos"]["nuevos"].append(r)
    for el in S.select("#agenda .evc"):
        if not el.get("id"): continue
        d=el.get("id")[1:]; 
        a=[x for x in el.select("a") if x.get("href","").startswith("http")]
        out["calendario"].append({"fecha":f"{fecha[:7]}-{int(d):02d}","t":T(el.select_one("strong")),"url":a[0]["href"] if a else ""})
    out["calendario"]=[c for c in out["calendario"] if c["fecha"]>=fecha]
    for c in out["calendario"]:
        if not c["url"]: c.pop("url")
    # píldora
    P=S.select_one("#pildora")
    if P:
        q=T(P.select_one(".q")); src_a=P.select_one(".src a")
        bl=[{"t":T(d.h4),"x":T(d.p)} for d in P.select(".pg > div")]
        num=re.search(r"Nº\s*(\d+)\s*·\s*([^<]+)",T(P.select_one(".hd p")))
        pub=T(S.select_one(".foot p"))
        out["pildora"]={"numero":int(num.group(1)) if num else None,"tema":num.group(2).strip() if num else "","ambito":"estatal","pregunta":q,"bloques":bl,
                       "regla":T(P.select_one(".rule")).replace("Regla para recordar:","").strip(),"fuente":T(src_a),"url":src_a["href"] if src_a else "",
                       "publicadas":[x.strip() for x in re.split(r"\s(?=\d+\.\s)",pub.replace("Píldoras publicadas:","").strip()) if x.strip()]}
    foot=[T(p) for p in S.select(".foot p") if "Fuentes" in T(p)]
    out["fuentes"]=foot[0] if foot else ""
    return out


if __name__ == "__main__":
    d = convert(open(sys.argv[1], encoding="utf-8").read())
    json.dump(d, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(d["fecha"], len(d["actualidad"]), "noticias")
