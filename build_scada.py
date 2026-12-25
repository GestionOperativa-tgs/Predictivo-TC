"""Genera scada_<período>.js con la condición operativa de cada planta.
Uso: python3 build_scada.py <periodo> <desde> <hasta> --tty <fuentes...> --sql <fuentes...>
Fuentes por planta: CSV de HistoryView, Excel de HistoryView (hoja Datos) o un scada_<período>.js
anterior (agregados diarios ya generados), que se une a los datos nuevos.
Agrega por día solo los registros en operación (Ngp > 5 %)."""
import sys, json, math
import pandas as pd, numpy as np

A = sys.argv[1:]
periodo, desde, hasta = A[:3]
iT, iS = A.index("--tty"), A.index("--sql")
FT, FS = A[iT + 1:iS], A[iS + 1:]
TCS = [f"AN_T5_TC{i}" for i in range(1, 18)]
SKIP = {"AA_HPC_Pri_Vent_HH", "AA_HPC_Buffer_Air_LL"}

def r(v, sig=4):
    if v is None or (isinstance(v, float) and math.isnan(v)): return None
    if v == 0: return 0
    d = max(0, sig - 1 - int(math.floor(math.log10(abs(v)))))
    return round(float(v), min(d, 4))

def leer(f):
    if not f.lower().endswith(".csv"):
        d = pd.read_excel(f, sheet_name="Datos").rename(columns={"Fecha y Hora": "t"})
        d["t"] = pd.to_datetime(d["t"]).dt.round("h")
        return d.groupby("t").mean(numeric_only=True)
    # CSV de HistoryView: pares de columnas "Unit 1.<tag> Time" / "Unit 1.<tag> Value"
    c = pd.read_csv(f, skiprows=3, dtype=str, low_memory=False)
    cols = {}
    for k in range(0, len(c.columns) - 1, 2):
        tag = c.columns[k][:-len(" Time")].split(".", 1)[1]
        x = pd.DataFrame({"t": pd.to_datetime(c.iloc[:, k], errors="coerce").dt.round("h"), "v": pd.to_numeric(c.iloc[:, k + 1], errors="coerce")}).dropna(subset=["t"])
        cols[tag] = x.groupby("t").v.mean()
    return pd.DataFrame(cols)

def load(fs):
    d = pd.concat([leer(f) for f in fs]).groupby(level=0).mean().rename_axis("t").reset_index()
    return d[(d.t >= desde) & (d.t < hasta)].sort_values("t").reset_index(drop=True)

def paradas(d):
    # horas sin operar (Ngp<=5) o huecos de registro; tramos > 12 h
    full = pd.DataFrame({"t": pd.date_range(d.t.min(), d.t.max(), freq="h")}).merge(d[["t", "AN_Ngp"]], how="left")
    off = ~(full.AN_Ngp > 5)
    out, start = [], None
    for t, o in zip(full.t, off):
        if o and start is None: start = t
        if not o and start is not None:
            if (t - start).total_seconds() / 3600 > 12: out.append([start.strftime("%Y-%m-%d %H:%M"), t.strftime("%Y-%m-%d %H:%M"), round((t - start).total_seconds() / 86400, 1)])
            start = None
    if start is not None and (full.t.iloc[-1] - start).total_seconds() / 3600 > 12:
        out.append([start.strftime("%Y-%m-%d %H:%M"), full.t.iloc[-1].strftime("%Y-%m-%d %H:%M"), round((full.t.iloc[-1] - start).total_seconds() / 86400, 1)])
    return out

def planta(f):
    d = load(f)
    op = d[d.AN_Ngp > 5].copy()
    op["div"] = op[TCS].max(axis=1) - op[TCS].min(axis=1)
    med = op[TCS].median(axis=1)
    dias = pd.date_range(d.t.min().normalize(), d.t.max().normalize(), freq="D")
    op["dia"] = op.t.dt.normalize(); d["dia"] = d.t.dt.normalize()
    g = op.groupby("dia")
    vars_ = [c for c in d.columns if c.startswith("AN_") and c not in SKIP] + ["div"]
    agg = {}
    for c in vars_:
        a = g[c].agg(["mean", "min", "max"]).reindex(dias)
        agg[c] = {"a": [r(x) for x in a["mean"]], "n": [r(x) for x in a["min"]], "x": [r(x) for x in a["max"]]}
    st = {c: [r(op[c].mean()), r(op[c].min()), r(op[c].max())] for c in vars_}
    # desvío diario de cada termocupla respecto de la mediana del resto
    dev = {}
    for c in TCS:
        others = op[[x for x in TCS if x != c]].median(axis=1)
        dev[c] = [r(x, 3) for x in (op[c] - others).groupby(op.dia).mean().reindex(dias)]
    # anomalía de termocupla: valor < 50 % de la mediana del resto
    anom = {}
    for c in TCS:
        others = op[[x for x in TCS if x != c]].median(axis=1)
        m = op[c] < 0.5 * others
        if m.sum() > 0:
            anom[c] = {"n": int(m.sum()), "prom": r(op.loc[m, c].mean()), "med": r(others[m].mean()), "desde": op.loc[m, "t"].min().strftime("%Y-%m-%d"), "hasta": op.loc[m, "t"].max().strftime("%Y-%m-%d")}
    hop = op.groupby("dia").size().reindex(dias, fill_value=0).tolist()
    hreg = d.groupby("dia").size().reindex(dias, fill_value=0).tolist()
    return {"desde": d.t.min().strftime("%Y-%m-%d %H:%M"), "hasta": d.t.max().strftime("%Y-%m-%d %H:%M"), "registros": int(len(d)), "op": int(len(op)),
            "operacion": round(len(op) / len(d) * 100, 1), "paradas": paradas(d), "dias": [x.strftime("%Y-%m-%d") for x in dias],
            "hop": hop, "hreg": hreg, "v": agg, "st": st, "t5dev": dev, "t5anom": anom}

def previo(f, p):
    """Agregados diarios de una planta en un scada_<período>.js anterior."""
    t = open(f, encoding="utf-8").read()
    m = t.index("{", t.index("] = "))
    return json.JSONDecoder().raw_decode(t[m:])[0][p]

def unir(a, b):
    """Une dos tramos consecutivos (a anterior a b); promedios ponderados por horas en operación."""
    dias = [x.strftime("%Y-%m-%d") for x in pd.date_range(a["dias"][0], b["dias"][-1], freq="D")]
    ia, ib = {d: k for k, d in enumerate(a["dias"])}, {d: k for k, d in enumerate(b["dias"])}
    ha = [a["hop"][ia[d]] if d in ia else 0 for d in dias]
    hb = [b["hop"][ib[d]] if d in ib else 0 for d in dias]
    va = lambda l, d: l[ia[d]] if d in ia else None
    vb = lambda l, d: l[ib[d]] if d in ib else None
    def pond(x, y, n, m, sig=4):
        if x is None or n == 0: return y
        if y is None or m == 0: return x
        return r((x * n + y * m) / (n + m), sig)
    def ext(x, y, f): z = [q for q in (x, y) if q is not None]; return f(z) if z else None
    v, st = {}, {}
    for c in b["v"]:
        A_, B_ = a["v"][c], b["v"][c]
        v[c] = {"a": [pond(va(A_["a"], d), vb(B_["a"], d), n, m) for d, n, m in zip(dias, ha, hb)],
                "n": [ext(va(A_["n"], d), vb(B_["n"], d), min) for d in dias], "x": [ext(va(A_["x"], d), vb(B_["x"], d), max) for d in dias]}
        sa, sb = a["st"][c], b["st"][c]
        st[c] = [pond(sa[0], sb[0], a["op"], b["op"]), min(sa[1], sb[1]), max(sa[2], sb[2])]
    dev = {c: [pond(va(a["t5dev"][c], d), vb(b["t5dev"][c], d), n, m, 3) for d, n, m in zip(dias, ha, hb)] for c in TCS}
    an = dict(a["t5anom"])
    for c, y in b["t5anom"].items():
        x = an.get(c)
        an[c] = y if not x else {"n": x["n"] + y["n"], "prom": pond(x["prom"], y["prom"], x["n"], y["n"]), "med": pond(x["med"], y["med"], x["n"], y["n"]), "desde": x["desde"], "hasta": y["hasta"]}
    hreg = [min(24, (a["hreg"][ia[d]] if d in ia else 0) + (b["hreg"][ib[d]] if d in ib else 0)) for d in dias]
    reg, op = a["registros"] + b["registros"], a["op"] + b["op"]
    return {"desde": a["desde"], "hasta": b["hasta"], "registros": reg, "op": op, "operacion": round(op / reg * 100, 1), "paradas": a["paradas"] + b["paradas"],
            "dias": dias, "hop": [x + y for x, y in zip(ha, hb)], "hreg": hreg, "v": v, "st": st, "t5dev": dev, "t5anom": an}

def armar(fs, p):
    pre, nue = [f for f in fs if f.endswith(".js")], [f for f in fs if not f.endswith(".js")]
    res = planta(nue)
    for f in reversed(pre): res = unir(previo(f, p), res)
    return res

out = {"TTY": armar(FT, "TTY"), "SQL": armar(FS, "SQL")}
js = f"/* Generado por build_scada.py desde HistoryView · período {periodo} · agregados diarios en operación (Ngp > 5 %) */\n" \
     f"window.SCADA_DATA = window.SCADA_DATA || {{}};\nSCADA_DATA[{json.dumps(periodo)}] = " + json.dumps(out, ensure_ascii=False, separators=(",", ":")) + ";\n"
open(f"scada_{periodo}.js", "w", encoding="utf-8").write(js)
for p in out: print(p, out[p]["registros"], out[p]["operacion"], out[p]["paradas"], list(out[p]["t5anom"].items())[:2])
print(len(js) // 1024, "KB")
