# Extrae las notas de corte (Grupo 1, convocatoria ordinaria) de los PDF oficiales.
# Uso:
#   pdftohtml -xml -i -q -enc UTF-8 <pdf> <salida>   (genera <salida>.xml)
#   python extract_cutoffs.py report <xml> <curso> > filas.json   # informe "Notas de acceso..." de la Comunidad de Madrid
#   python extract_cutoffs.py grades <xml> <curso> > filas.json   # tablas de notas de corte del DUM por universidad
import json, re, sys

NUM3 = re.compile(r"^\d{1,2}[,.]\d{3}$")       # Grupo 1 siempre con 3 decimales (coma o punto)
NUM = re.compile(r"^(\d{1,2}[,.]\d{2,3}|\d{3}[,.]\d|-+|–|\d{3}(\+\d+)?|\d)$")

# En los informes, los títulos de universidad son gráficos; la web de cada universidad sí es texto.
WEB = re.compile(r"^www\.(uah|uc3m|uam|upm|ucm|urjc)\.es$")
REPORT_PAGES = range(2, 10)   # p. 10 en adelante: universidades privadas
UNI_BY_TITLE = {"COMPLUTENSE": "UCM", "AUTÓNOMA": "UAM", "ALCALÁ": "UAH", "CARLOS III": "UC3M",
                "POLITÉCNICA": "UPM", "REY JUAN CARLOS": "URJC"}


def items(page):
    out = []
    for m in re.finditer(r'<text top="(\d+)" left="(\d+)" width="(\d+)" height="(\d+)" font="\d+">(.*?)</text>', page, re.S):
        t = re.sub(r"<[^>]+>", "", m.group(5)).replace("&amp;", "&").strip()
        if t:
            out.append((int(m.group(1)), int(m.group(2)), int(m.group(3)), t))
    return out


def rows_for(page_items, ord_x=None, reach=450, vtol=8):
    """Para cada nota de Grupo 1, junta las líneas de nombre a su izquierda (±8 px en vertical)."""
    nums = [it for it in page_items if NUM3.match(it[3])]
    if ord_x is not None:  # formato DUM: solo la columna Grupo 1 Ord.
        nums = [n for n in nums if abs(n[1] - ord_x) <= 12]
    texts = [it for it in page_items if not NUM.match(it[3]) and not re.fullmatch(r"\*|\(\d+\)|\d{4}", it[3])]
    rows = []
    for top, left, w, val in nums:
        cands = [t for t in texts if t[1] + 5 < left and left - t[1] < reach and abs(t[0] - top) <= vtol]
        if not cands:
            continue
        col = max(t[1] for t in cands)                     # columna de titulación = la más a la derecha
        lines = sorted([t for t in cands if abs(t[1] - col) <= 6], key=lambda t: t[0])
        rows.append((top, " ".join(t[3] for t in lines), float(val.replace(",", "."))))
    return rows


def adscrito_top(its):
    tops = [t[0] for t in its if "ADSCRIT" in t[3].upper()]
    return min(tops) if tops else 10**6


def main():
    mode, xml, curso = sys.argv[1:4]
    pages = open(xml, encoding="utf-8").read().split("<page number=")[1:]
    out = []
    uni, adscrito = None, False
    for pi, p in enumerate(pages, 1):
        its = items(p)
        if mode == "report":
            if pi not in REPORT_PAGES:
                continue
            # marcadores de sección: web de la universidad (nueva sección) o cabecera "Centro" (centros adscritos)
            page_start = (uni, adscrito)   # sección que continúa desde la página anterior
            marks = sorted((t[0], t[3]) for t in its if WEB.match(t[3]) or t[3] == "Centro")
            state = []   # (top, uni, adscrito) vigente desde ese top
            for top, t in marks:
                if t == "Centro":
                    adscrito = True
                else:
                    u = WEB.match(t).group(1).upper()
                    if u != uni:
                        uni, adscrito = u, False
                state.append((top, uni, adscrito))
            for top, name, v in rows_for(its):
                cur = [x for x in state if x[0] <= top]
                u, a = (cur[-1][1], cur[-1][2]) if cur else page_start
                out.append(dict(curso=curso, u=u, name=name, g1=v, page=pi, adscrito=a))
        else:
            title = " ".join(t[3] for t in its if t[0] < 100 and "UNIVERSIDAD" in t[3].upper()).upper()
            uni = next((u for k, u in UNI_BY_TITLE.items() if k in title), None) or uni   # página de continuación
            g1 = [t for t in its if t[3].startswith("Grupo 1") and t[0] < 160]
            if not uni or not g1:
                continue
            c = g1[0][1] + g1[0][2] / 2                     # centro de la cabecera "Grupo 1"
            # Grupo 1 ordinaria = la columna de 3 decimales justo a la izquierda de ese centro
            xs = [n[1] + n[2] / 2 for n in its if NUM3.match(n[3]) and c - 90 < n[1] + n[2] / 2 < c]
            if not xs:
                continue
            ord_x = min(n[1] for n in its if NUM3.match(n[3]) and c - 90 < n[1] + n[2] / 2 < c)
            at = adscrito_top(its)
            for top, name, v in rows_for(its, ord_x, reach=650, vtol=13):
                out.append(dict(curso=curso, u=uni, name=name, g1=v, page=pi, adscrito=top > at))
    json.dump(out, sys.stdout, ensure_ascii=False, indent=0)


if __name__ == "__main__":
    main()
