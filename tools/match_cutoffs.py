# Asocia las notas de corte extraídas (extract_cutoffs.py) a los grados de data.js
# y escribe CUTOFFS en cutoffs.js + un informe de revisión (cutoff_matches.csv).
# Uso: python match_cutoffs.py ../data.js ../cutoffs.js cutoff_matches.csv G:grades_2024_25.json ... R:report_2021_22.json ...
#   G: = tablas de notas de corte (prioritarias); R: = informes de la Comunidad (para años/grados sin tabla).
import csv, difflib, json, re, sys, unicodedata
from collections import defaultdict

UNIS = ["UAH", "UAM", "UC3M", "UCM", "UPM", "URJC"]


def strip_acc(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def norm(s):
    s = strip_acc(s.lower())
    s = re.sub(r"\bpars\b|\(\*\)|\*", " ", s)
    s = re.sub(r"/as?\b|/os?\b", " ", s)                     # Ingeniero/a -> ingeniero
    s = s.replace("admon.", "administracion").replace("ing.", "ingenieria ").replace("+", " - ").replace("–", "-")
    s = re.sub(r"\bgrado en\b|\bdoble grado( en)?\b", " ", s)
    s = re.sub(r"[^a-z0-9()\- ]", " ", s)
    s = re.sub(r"\s*-\s*", " - ", s)
    return re.sub(r"\s+", " ", s).strip(" -")


def base(s):
    b = re.sub(r"\([^()]*\)", " ", norm(s))
    b = re.sub(r"\s+", " ", b).strip(" -")
    return " - ".join(sorted(p.strip() for p in b.split(" - ")))   # dobles grados: el orden no importa


def label(s):
    """Texto entre paréntesis (campus, idioma…) para distinguir variantes."""
    return "; ".join(p.strip() for p in re.findall(r"\(([^()]*)\)", s))


def build_groups(paths):
    groups = defaultdict(lambda: defaultdict(dict))   # [(uni, adscrito, base)][label][curso] = nota
    for path in paths:
        for r in json.load(open(path, encoding="utf-8")):
            groups[(r["u"], r["adscrito"], base(r["name"]))][label(r["name"])][r["curso"]] = r["g1"]
    return groups


def find_series(d, groups):
    unis = [u for u in UNIS if re.search(r"\b" + u + r"\b", d["u"])]
    centre = d["u"] not in UNIS                           # centro adscrito / conjunto / título especial
    b = base(d["n"])
    pool = [k for k in groups if k[0] in unis and (centre or not k[1])]
    keys = [k for k in pool if k[2] == b and (k[1] == centre or not centre)] or [k for k in pool if k[2] == b]
    method = "exacto" if keys else ""
    if not keys:   # sin facultad propia: probar centros adscritos
        keys = [k for k in groups if k[0] in unis and k[1] and k[2] == b]
        method = "exacto (centro adscrito)" if keys else ""
    if not keys:
        scored = sorted(((difflib.SequenceMatcher(None, b, k[2]).ratio(), k) for k in pool), reverse=True)
        if scored and scored[0][0] >= 0.86:
            keys, method = [scored[0][1]], f"aproximado ({scored[0][0]:.2f})"
    series = [{"label": lab, "years": dict(ys)} for k in keys for lab, ys in groups[k].items()]
    return series, method, keys


def tokens(lab):
    return {norm(t) for t in lab.split(";") if t.strip()}


def combine(gs, rs):
    """Tablas (gs) primero; los informes (rs) solo rellenan años que faltan en la serie equivalente.
    Las etiquetas se enlazan por fragmentos comunes (p. ej. 'español o bilingüe' ~ 'español o bilingüe; Leganés' ~ 'Leganés')."""
    out = []
    for x in gs:   # series con la misma etiqueta (p. ej. grado conjunto listado en dos universidades) se funden
        same = next((o for o in out if o["label"] == x["label"]), None)
        if same:
            for y, v in x["years"].items(): same["years"].setdefault(y, v)
        else:
            out.append({"label": x["label"], "years": dict(x["years"]), "alias": tokens(x["label"])})
    for r in sorted(rs, key=lambda r: -len(tokens(r["label"]))):   # etiquetas compuestas primero: crean los enlaces
        rt = tokens(r["label"])
        target = next((g for g in out if g["alias"] == rt), None) or next((g for g in out if g["alias"] & rt), None)
        if target is None and len(gs) == 1 and len(rs) == 1:
            target = out[0]
        if target is None and not rt:
            target = next((g for g in out if not g["alias"]), None)
        if target is None:
            out.append({"label": r["label"], "years": dict(r["years"]), "alias": set(rt)})
        else:
            target["alias"] |= rt
            for y, v in r["years"].items():
                target["years"].setdefault(y, v)
    for x in out:
        x["years"] = dict(sorted(x["years"].items()))
        x.pop("alias")
    main = [x for x in out if x["label"] == ""]
    for x in [x for x in out if x["label"] != ""]:   # misma serie con etiqueta distinta algún año
        if len(main) == 1 and len(out) == 2 and not set(x["years"]) & set(main[0]["years"]):
            main[0]["years"] = dict(sorted({**main[0]["years"], **x["years"]}.items())); out.remove(x)
    return out


def main():
    data_js, out_js, report, *files = sys.argv[1:]
    src = open(data_js, encoding="utf-8").read()
    degrees = [json.loads(l.strip().rstrip(",")) for l in src[src.index("const DEGREES"):].splitlines()[1:] if l.strip().startswith("{")]
    G = build_groups([f[2:] for f in files if f.startswith("G:")])
    R = build_groups([f[2:] for f in files if f.startswith("R:")])

    cut, rows = {}, []
    for d in degrees:
        did = d["n"] + "|" + d["u"]
        gs, gm, gk = find_series(d, G)
        rs, rm, rk = find_series(d, R)
        series = combine(gs, rs)
        if series:
            cut[did] = series
        method = "sin datos" if not series else f"tablas: {gm or '-'} / informes: {rm or '-'}"
        rows.append([d["n"], d["u"], method, " | ".join(sorted({k[2] for k in gk + rk})),
                     " | ".join(f"{s['label'] or '-'}: " + ", ".join(f"{y} {v}" for y, v in s["years"].items()) for s in series)])

    with open(out_js, "w", encoding="utf-8") as f:
        f.write("// Notas de corte (Grupo 1, convocatoria ordinaria), generado por tools/match_cutoffs.py.\n"
                "// Fuentes: tablas de notas de corte del Distrito Único de Madrid 2024-25, 2025-26 y 2026-27 (prioritarias) e informes\n"
                "// 'Notas de acceso de las titulaciones universitarias oficiales' de la Comunidad de Madrid 2021-22 a 2023-24.\n"
                "// Revisión del emparejamiento: tools/cutoff_matches.csv\n"
                "const CUTOFFS = " + json.dumps(cut, ensure_ascii=False, indent=0) + ";\n")
    with open(report, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["grado", "universidad", "emparejamiento", "nombre en tablas de corte", "series"])
        w.writerows(rows)
    from collections import Counter
    print(Counter(r[2] for r in rows).most_common())


if __name__ == "__main__":
    main()
