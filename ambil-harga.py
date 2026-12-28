#!/usr/bin/env python3
"""myGold5: ambil harga emas dari Pegadaian dan harga emas dunia, tulis data.js.

Pakai: python3 ambil-harga.py [folder-keluaran]
Keluar dengan kode 1 (tanpa menulis berkas) bila data Pegadaian gagal diambil.
Bila hanya emas dunia yang gagal, berkas tetap ditulis dengan google.ok = false.

Emas dunia dan kurs memakai paket data terbuka @fawazahmed0/currency-api (terbit sekali sehari).
Google Finance tidak dipakai lagi: sejak 17 Desember 2026 ia meminta verifikasi bagi akses otomatis.
Nama kunci "google" di data.js dipertahankan agar halaman yang sudah terbuka tetap cocok.
"""
import datetime, io, json, os, sys, tarfile, time, urllib.request

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
PEG = "https://pegadaian.co.id/"
CDN = "https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@{v}/v1/currencies/{c}.min.json"
NPM = "https://registry.npmjs.org/@fawazahmed0/currency-api/-/currency-api-{v}.tgz"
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


def ambil_cdn(v):
    out = {}
    for c in ("xau", "usd"):
        with urllib.request.urlopen(urllib.request.Request(CDN.format(v=v, c=c), headers={"User-Agent": UA}), timeout=20) as r:
            out[c] = json.load(r)
    return out


def ambil_npm(v):
    with urllib.request.urlopen(NPM.format(v=v), timeout=60) as r:
        t = tarfile.open(fileobj=io.BytesIO(r.read()))
    return {c: json.load(t.extractfile(f"package/v1/currencies/{c}.min.json")) for c in ("xau", "usd")}


def kurs_hari(d):
    """(US$ per troy ounce, rupiah per US$) untuk satu tanggal, atau None bila tidak tersedia."""
    v = f"{d.year}.{d.month}.{d.day}"
    for ambil in (ambil_cdn, ambil_npm):
        try:
            x = ambil(v)
            usd, idr = float(x["xau"]["xau"]["usd"]), float(x["usd"]["usd"]["idr"])
            if x["xau"]["date"] == d.isoformat() and usd > 0 and idr > 0:
                return usd, idr
        except Exception:  # noqa: BLE001  (hari yang tidak terbit memang ada)
            continue
    return None


def riwayat_awal(folder):
    """Riwayat tersimpan: data.js terakhir bila lengkap, kalau tidak berkas benih dari Google Finance."""
    try:
        with open(os.path.join(folder, "data.js"), encoding="utf-8") as f:
            t = f.read()
        g = json.loads(t[t.index("{"):t.rindex("}") + 1])["google"]
        if g.get("ok") and g.get("sumber") == "currency-api":
            return g, True
    except (OSError, ValueError, KeyError):
        pass
    with open(os.path.join(folder, "riwayat-dunia.json"), encoding="utf-8") as f:
        return json.load(f), False


def emas_dunia(folder, hari_ini=None):
    hari_ini = hari_ini or datetime.datetime.now(datetime.timezone.utc).date()
    satu = datetime.timedelta(days=1)
    lama, dari_paket = riwayat_awal(folder)
    y1 = {d: (u, i) for d, u, i in zip(lama["y1"]["d"], lama["y1"]["usd"], lama["y1"]["idr"])}
    y5 = {d: (u, i) for d, u, i in zip(lama["y5"]["d"], lama["y5"]["usd"], lama["y5"]["idr"])}
    jumat = lambda d: datetime.date.fromisoformat(d).weekday() == 4
    akhir = max(y1)
    if not jumat(max(y5)):
        del y5[max(y5)]                     # titik terakhir 5 tahun bersifat sementara
    # titik terakhir dari paket diambil ulang, karena bisa saja tersimpan sebelum hari itu selesai
    d = datetime.date.fromisoformat(akhir) + (satu * 0 if dari_paket else satu)
    d = max(d, hari_ini - satu * 45)
    mentah = {}
    while d <= hari_ini:
        k = kurs_hari(d)
        if k:
            mentah[d.isoformat()] = k
        d += satu
    if not mentah:
        raise RuntimeError("harga emas dunia tidak tersedia")
    terbaru = max(mentah)
    if (hari_ini - datetime.date.fromisoformat(terbaru)).days > 4:
        raise RuntimeError(f"harga emas dunia terakhir sudah lama: {terbaru}")
    for t, (usd, kurs) in sorted(mentah.items()):
        acuan = y1[max(y1)][0]
        if abs(usd / acuan - 1) > 0.15:
            raise RuntimeError(f"harga emas dunia {t} tidak wajar: {usd:.2f} terhadap {acuan:.2f}")
        if datetime.date.fromisoformat(t).weekday() < 5:      # pasar tutup Sabtu dan Minggu
            y1[t] = (round(usd, 2), round(usd * kurs / TROY))
            if jumat(t):
                y5[t] = y1[t]
    usd, kurs = mentah[terbaru]
    seb = max(x for x in y1 if x < terbaru)
    seb_usd, seb_idr = y1[seb]
    seb_kurs = seb_idr * TROY / seb_usd
    y5[max(y1)] = y1[max(y1)]

    def susun(y, hari):
        batas = (hari_ini - satu * hari).isoformat()
        ds = sorted(x for x in y if x >= batas)
        return {"d": ds, "idr": [y[x][1] for x in ds], "usd": [y[x][0] for x in ds]}

    ubah = lambda a, b: {"harga": round(a, 2), "ubah": round(a - b, 2), "pct": round(100 * (a - b) / b, 3), "prev": round(b, 2),
                         "ts": int(datetime.datetime.fromisoformat(terbaru + "T00:00:00+00:00").timestamp())}
    return {"ok": True, "sumber": "currency-api", "tgl": terbaru, "tglPrev": seb,
            "usd": ubah(usd, seb_usd), "fx": ubah(kurs, seb_kurs),
            "idrGram": round(usd * kurs / TROY), "idrGramPrev": seb_idr,
            "y1": susun(y1, 366), "y5": susun(y5, 1830)}


def main():
    outdir = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.abspath(__file__))
    data = {"v": 1, "dibuat": int(time.time() * 1000)}
    try:
        data["peg"] = pegadaian()
    except Exception as e:  # noqa: BLE001
        print("GAGAL Pegadaian:", e)
        sys.exit(1)
    try:
        data["google"] = emas_dunia(os.path.dirname(os.path.abspath(__file__)))
    except Exception as e:  # noqa: BLE001
        print("PERINGATAN emas dunia gagal:", e)
        data["google"] = {"ok": False, "pesan": str(e)[:200]}
    path = os.path.join(outdir, "data.js")
    with open(path, "w", encoding="utf-8") as f:
        f.write("window.MYGOLD5_DATA=" + json.dumps(data, separators=(",", ":")) + ";\n")
    p, g = data["peg"], data["google"]
    print(f"OK {path} ({os.path.getsize(path)} byte)")
    print(f"Pegadaian {p['tgl']}: beli Rp{p['jual']:,}/g, jual kembali Rp{p['beli']:,}/g, riwayat {len(p['hist']['d'])} hari, {len(p['bars'])} merek batangan")
    if g.get("ok"):
        print(f"Emas dunia {g['tgl']}: emas US${g['usd']['harga']}/oz, USD/IDR {g['fx']['harga']}, Rp{g['idrGram']:,}/g, 1T {len(g['y1']['d'])} titik, 5T {len(g['y5']['d'])} titik")


if __name__ == "__main__":
    main()
