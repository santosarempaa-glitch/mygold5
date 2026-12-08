#!/usr/bin/env python3
"""myGold5: ambil harga emas dari Pegadaian dan Google Finance, tulis data.js.

Pakai: python3 ambil-harga.py [folder-keluaran]
Keluar dengan kode 1 (tanpa menulis berkas) bila data Pegadaian gagal diambil.
Bila hanya Google yang gagal, berkas tetap ditulis dengan google.ok = false.
"""
import json, os, re, sys, time, urllib.parse, urllib.request

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
PEG = "https://pegadaian.co.id/"
GF = "https://www.google.com/finance/"
TROY = 31.1034768  # gram per troy ounce


def get(url, data=None, tries=3):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, data=data, headers={
                "User-Agent": UA, "Accept-Language": "id-ID,id;q=0.9,en;q=0.8",
                **({"Content-Type": "application/x-www-form-urlencoded;charset=UTF-8"} if data else {})})
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 + 3 * i)
    raise RuntimeError(f"gagal mengambil {url}: {last}")


def peg_json(path):
    d = json.loads(get(PEG + path + "?isRequest=true"))
    if "data" not in d:
        raise RuntimeError(f"jawaban Pegadaian tanpa data: {path}")
    return d["data"]


def pegadaian():
    now = peg_json("gold/prices")
    unit = float(now.get("unit") or 0.01)
    per_gram = lambda v: round(float(v) / unit)
    out = {
        "jual": per_gram(now["hargaJual"]), "beli": per_gram(now["hargaBeli"]),
        "tgl": now.get("tglBerlaku"), "pctJual": now.get("percentageChangeHargaJual"),
        "pctBeli": now.get("percentageChangeHargaBeli"), "ts": int(now.get("timestamp") or 0),
    }
    # riwayat harian: ambil rentang terpanjang yang tersedia
    graf = peg_json("gold/prices/chart")["allGrafik"]
    series = {}
    for tipe in ("jual", "beli"):
        cands = [g for g in graf if g.get("tipe") == tipe]
        g = max(cands, key=lambda g: len(g["jsonFluktuasi"]["priceList"]))
        for p in g["jsonFluktuasi"]["priceList"]:
            u = float(p.get("unit") or 0.01)
            series.setdefault(p["lastUpdate"][:10], {})[tipe] = round(float(p["harga"]) / u)
    days = sorted(d for d, v in series.items() if "jual" in v and "beli" in v)
    if len(days) < 30:
        raise RuntimeError("riwayat Pegadaian terlalu pendek")
    out["hist"] = {"d": days, "jual": [series[d]["jual"] for d in days], "beli": [series[d]["beli"] for d in days]}
    # emas batangan per merek
    order = {}
    try:
        for v in peg_json("gold/prices/vendors")["list"]:
            order[v["vendor_code"]] = v.get("orders", 99)
    except Exception:  # noqa: BLE001
        pass
    bars = []
    for v in peg_json("gold/prices/table"):
        rows = sorted(([x["berat"], x.get("hargaJual") or 0] for x in v.get("hargaMuliaDetails") or []
                       if (x.get("hargaJual") or 0) > 0), key=lambda r: r[0])
        if rows:
            bars.append({"merek": str(v.get("namaVendor", "")).title().replace("Ubs", "UBS"),
                         "tgl": v.get("tglBerlaku"), "urut": order.get(v.get("idVendor"), 50 + len(bars)),
                         "rows": rows})
    bars.sort(key=lambda b: (b["urut"], b["merek"]))
    for b in bars:
        del b["urut"]
    out["bars"] = bars
    return out


def gf_quote(sym):
    html = get(GF + "quote/" + sym)
    found = []

    def walk(x):
        if isinstance(x, list):
            if (len(x) > 11 and sym in x and isinstance(x[5], list) and len(x[5]) >= 3
                    and isinstance(x[5][0], (int, float)) and isinstance(x[7], (int, float))
                    and isinstance(x[11], list) and x[11]):
                found.append(x)
            for y in x:
                walk(y)

    for m in re.finditer(r"AF_initDataCallback\(\{key: 'ds:\d+', hash: '[^']+', data:(.*?), sideChannel", html, re.S):
        try:
            walk(json.loads(m.group(1)))
        except ValueError:
            continue
        if found:
            break
    if not found:
        raise RuntimeError(f"kutipan {sym} tidak ditemukan di Google Finance")
    row = found[0]
    return {"harga": row[5][0], "ubah": row[5][1], "pct": row[5][2], "prev": row[7], "ts": row[11][0]}


def gf_hist(entity, window):
    inner = json.dumps([[entity], window, None, None, None, None, None, 0])
    body = "f.req=" + urllib.parse.quote(json.dumps([[["AiCwsd", inner, None, "generic"]]]))
    txt = get(GF + "_/GoogleFinanceUi/data/batchexecute?rpcids=AiCwsd&hl=id&rt=c", body.encode())
    payload = None
    for line in txt.splitlines():
        if line.startswith('[["wrb.fr"'):
            payload = json.loads(json.loads(line)[0][2])
            break
    pts = {}
    for p in payload[0][0][3][0][1]:
        y, mo, d = p[0][0], p[0][1], p[0][2]
        pts[f"{y:04d}-{mo:02d}-{d:02d}"] = p[1][0]
    return pts


def google():
    gold_e, fx_e = [None, ["GCW00", "COMEX"]], [None, None, ["USD", "IDR"]]
    g, fx = gf_quote("GCW00:COMEX"), gf_quote("USD-IDR")
    out = {"ok": True, "usd": g, "fx": fx, "idrGram": round(g["harga"] * fx["harga"] / TROY),
           "idrGramPrev": round(g["prev"] * fx["prev"] / TROY)}

    def joined(window):
        gh, fh = gf_hist(gold_e, window), gf_hist(fx_e, window)
        fdays, days, idr, usd = sorted(fh), [], [], []
        for d in sorted(gh):
            prior = [x for x in fdays if x <= d]
            if not prior:
                continue
            days.append(d); usd.append(round(gh[d], 2)); idr.append(round(gh[d] * fh[prior[-1]] / TROY))
        return {"d": days, "idr": idr, "usd": usd}

    out["y1"] = joined(6)   # 1 tahun, harian
    out["y5"] = joined(7)   # 5 tahun, mingguan
    if len(out["y1"]["d"]) < 100:
        raise RuntimeError("riwayat Google terlalu pendek")
    return out


def main():
    outdir = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.abspath(__file__))
    data = {"v": 1, "dibuat": int(time.time() * 1000)}
    try:
        data["peg"] = pegadaian()
    except Exception as e:  # noqa: BLE001
        print("GAGAL Pegadaian:", e)
        sys.exit(1)
    try:
        data["google"] = google()
    except Exception as e:  # noqa: BLE001
        print("PERINGATAN Google gagal:", e)
        data["google"] = {"ok": False, "pesan": str(e)[:200]}
    path = os.path.join(outdir, "data.js")
    with open(path, "w", encoding="utf-8") as f:
        f.write("window.MYGOLD5_DATA=" + json.dumps(data, separators=(",", ":")) + ";\n")
    p, g = data["peg"], data["google"]
    print(f"OK {path} ({os.path.getsize(path)} byte)")
    print(f"Pegadaian {p['tgl']}: beli Rp{p['jual']:,}/g, jual kembali Rp{p['beli']:,}/g, riwayat {len(p['hist']['d'])} hari, {len(p['bars'])} merek batangan")
    if g.get("ok"):
        print(f"Google: emas US${g['usd']['harga']}/oz, USD/IDR {g['fx']['harga']}, Rp{g['idrGram']:,}/g, 1T {len(g['y1']['d'])} titik, 5T {len(g['y5']['d'])} titik")


if __name__ == "__main__":
    main()
