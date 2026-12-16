import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import requests
import yfinance as yf

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": "application/json, text/plain, */*",
    "Origin": "https://www.nasdaq.com",
    "Referer": "https://www.nasdaq.com/",
}

PRIORITY_TICKERS = [
    "LEGN", "NVDA", "GOOGL", "GOOG", "MSFT", "AAPL", "AMZN", "META", "TSLA",
    "AVGO", "AMD", "INTC", "MU", "QCOM", "TXN", "AMAT", "LRCX", "KLAC", "MRVL",
    "ARM", "SMCI", "PLTR", "CRWD", "PANW", "FTNT", "ZS", "DDOG", "SNOW", "MDB",
    "NET", "COIN", "MSTR", "HOOD", "SOFI", "AFRM", "UPST", "PYPL", "ADBE", "CRM",
    "NOW", "INTU", "DECK", "AXSM", "IREN", "NU", "ENEL.MI", "ISP.MI", "UCG.MI"
]

CHINA_SUFFIXES = (".SS", ".SZ", ".HK")
CHINA_TERMS = ("china", "chinese", "hong kong", "beijing", "shanghai", "shenzhen", "cayman")


def is_china(ticker, name="", country="", sector=""):
    tk = (ticker or "").upper()
    if tk.endswith(CHINA_SUFFIXES):
        return True
    blob = f"{tk} {name} {country} {sector}".lower()
    return any(w in blob for w in CHINA_TERMS)


def discover_tickers():
    found = list(PRIORITY_TICKERS)

    # 1. Elenco completo NASDAQ (e NYSE/AMEX) tramite API ufficiale Nasdaq
    for ex in ("NASDAQ", "NYSE", "AMEX"):
        try:
            url = f"https://api.nasdaq.com/api/screener/stocks?tableonly=true&limit=10000&exchange={ex}"
            r = requests.get(url, headers=HEADERS, timeout=25)
            rows = r.json().get("data", {}).get("table", {}).get("rows", [])
            for row in rows:
                sym = (row.get("symbol") or "").strip().upper()
                name = row.get("name") or ""
                country = row.get("country") or ""
                try:
                    px = float(str(row.get("lastsale") or "0").replace("$", "").replace(",", ""))
                    mc = float(str(row.get("marketCap") or "0").replace(",", ""))
                except Exception:
                    px, mc = 0.0, 0.0
                if not sym or "^" in sym or "/" in sym or len(sym) > 6:
                    continue
                if is_china(sym, name, country):
                    continue
                if px < 1.0 or mc < 50_000_000:
                    continue
                found.append(sym.replace(".", "-"))
        except Exception:
            pass

    # 2. Backup Nasdaq Trader (nasdaqlisted.txt) se l'API JSON filtra o rallenta
    try:
        txt = requests.get("https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt", headers=HEADERS, timeout=20).text
        for line in txt.splitlines()[1:]:
            if line.startswith("File Creation Time"):
                break
            cols = line.split("|")
            if len(cols) >= 7:
                sym = cols[0].strip().upper()
                etf = cols[5].strip().upper()
                test_issue = cols[3].strip().upper()
                if test_issue == "Y" or etf == "Y" or not sym or len(sym) > 5:
                    continue
                if not re.match(r"^[A-Z]+$", sym):
                    continue
                if not is_china(sym):
                    found.append(sym)
    except Exception:
        pass

    # 3. Indici USA ed Europei
    wiki_sources = [
        ("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies", ""),
        ("https://en.wikipedia.org/wiki/Nasdaq-100", ""),
        ("https://en.wikipedia.org/wiki/List_of_S%26P_400_companies", ""),
        ("https://en.wikipedia.org/wiki/List_of_S%26P_600_companies", ""),
        ("https://en.wikipedia.org/wiki/FTSE_MIB", ".MI"),
        ("https://en.wikipedia.org/wiki/DAX", ".DE"),
        ("https://en.wikipedia.org/wiki/CAC_40", ".PA"),
        ("https://en.wikipedia.org/wiki/IBEX_35", ".MC"),
        ("https://en.wikipedia.org/wiki/AEX_index", ".AS"),
        ("https://en.wikipedia.org/wiki/FTSE_100_Index", ".L"),
        ("https://en.wikipedia.org/wiki/Swiss_Market_Index", ".SW"),
    ]
    for url, suffix in wiki_sources:
        try:
            html = requests.get(url, headers=HEADERS, timeout=12).text
            for raw in re.findall(r"<td>\s*([A-Za-z0-9\.\-]{1,10})\s*</td>", html):
                tk = raw.strip().upper().replace(".", "-")
                if not re.match(r"^[A-Z0-9\-]{1,7}$", tk):
                    continue
                if suffix and not tk.endswith(suffix):
                    tk = f"{tk}{suffix}"
                if not is_china(tk):
                    found.append(tk)
        except Exception:
            pass

    return list(dict.fromkeys(found))


def load_existing_map():
    path = "public/azioni.json"
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return {
            x["t"]: x for x in data.get("azioni", [])
            if x.get("t") and not is_china(x["t"], x.get("n", ""), "", x.get("sec", ""))
        }
    except Exception:
        return {}


def clamp6(v):
    return max(0, min(6, int(round(v))))


def sf(v, default=0.0):
    try:
        if v is None:
            return default
        x = float(v)
        return default if (x != x or abs(x) == float("inf")) else x
    except Exception:
        return default


def calcola_snowflake(info, price):
    pe = sf(info.get("trailingPE") or info.get("forwardPE"), 0.0)
    fpe = sf(info.get("forwardPE"), pe)
    pb = sf(info.get("priceToBook"), 0.0)
    peg = sf(info.get("pegRatio"), 0.0)
    rev_g = sf(info.get("revenueGrowth"), 0.0) * 100.0
    earn_g = sf(info.get("earningsGrowth"), 0.0) * 100.0
    roe = sf(info.get("returnOnEquity"), 0.0) * 100.0
    roa = sf(info.get("returnOnAssets"), 0.0) * 100.0
    pm = sf(info.get("profitMargins"), 0.0) * 100.0
    de = sf(info.get("debtToEquity"), 100.0)
    cr = sf(info.get("currentRatio"), 1.0)
    div_y = sf(info.get("dividendYield"), 0.0) * 100.0
    payout = sf(info.get("payoutRatio"), 0.0) * 100.0
    fcf = sf(info.get("freeCashflow"), 0.0)
    target_mean = sf(info.get("targetMeanPrice"), 0.0)

    if target_mean > 0:
        forecast_px = round(target_mean, 2)
    elif fcf > 0 and price > 0:
        forecast_px = round(price * 1.18, 2)
    else:
        forecast_px = 0.0

    v = 2
    if 0 < pe < 18:
        v += 2
    elif 18 <= pe < 30:
        v += 1
    if 0 < pb < 3:
        v += 1
    if 0 < peg < 1.5:
        v += 1
    if forecast_px > price > 0:
        v += 1
    valore = clamp6(v)

    f = 2
    if rev_g > 15:
        f += 2
    elif rev_g > 5:
        f += 1
    if earn_g > 15:
        f += 2
    elif earn_g > 5:
        f += 1
    if fcf > 0 or (0 < fpe < pe and pe > 0):
        f += 1
    futuro = clamp6(f)

    p = 2
    if roe > 15:
        p += 2
    elif roe > 8:
        p += 1
    if pm > 12:
        p += 1
    if roa > 6:
        p += 1
    if earn_g > 0:
        p += 1
    passato = clamp6(p)

    s = 2
    if de < 50:
        s += 2
    elif de < 120:
        s += 1
    if cr >= 1.5:
        s += 1
    if fcf > 0:
        s += 1
    salute = clamp6(s)

    d = 0
    if div_y > 0.3:
        d += 2
    if div_y >= 2.5:
        d += 1
    if 0 < payout < 65:
        d += 2
    elif 65 <= payout < 90:
        d += 1
    if div_y > 0 and fcf > 0:
        d += 1
    dividendo = clamp6(d)

    scores = [valore, futuro, passato, salute, dividendo]
    chk = {
        "Valore": [
            ["Target / Fair Value > +15%", "Stima target/fair value sopra il prezzo attuale con margine.", forecast_px > price * 1.15],
            ["Sotto stima / target", "Prezzo inferiore alla stima target/fair value.", forecast_px > price],
            ["Rapporto P/E contenuto (< 22x)", "Multiplo utili/prezzo sotto soglia 22x.", 0 < pe < 22],
            ["PEG Ratio attrattivo (< 1.5x)", "Crescita ben prezzata rispetto ai multipli.", 0 < peg < 1.5],
            ["Price / Book equilibrato (< 3x)", "Rapporto prezzo/patrimonio netto contenuto.", 0 < pb < 3],
            ["Valutazione solida", "Multiplo competitivo sull'asse Valore.", valore >= 4],
        ],
        "Futuro": [
            ["Crescita ricavi > 15%", "Espansione forte del fatturato.", rev_g > 15],
            ["Crescita ricavi positiva (> 5%)", "Trend di crescita sano dei ricavi.", rev_g > 5],
            ["Crescita utili > 15%", "Accelerazione degli utili netti.", earn_g > 15],
            ["Forward P/E in miglioramento", "Multiplo prospettico in calo rispetto al passato.", 0 < fpe < pe and pe > 0],
            ["Free Cash Flow positivo", "Generazione di cassa libera attiva.", fcf > 0],
            ["Forecast positivo", "Profilo di crescita sopra la media.", futuro >= 4],
        ],
        "Passato": [
            ["ROE elevato (> 15%)", "Elevata redditività del capitale proprio.", roe > 15],
            ["ROE positivo (> 8%)", "Ritorno sul capitale solido.", roe > 8],
            ["Margini netti solidi (> 12%)", "Buona conversione dei ricavi in utile.", pm > 12],
            ["ROA solido (> 6%)", "Uso efficiente degli attivi aziendali.", roa > 6],
            ["Storico utili in crescita", "Continuità nella crescita degli utili.", earn_g > 0],
            ["Track record affidabile", "Storia operativa positiva.", passato >= 4],
        ],
        "Salute": [
            ["Debito contenuto (D/E < 50%)", "Leva finanziaria bassa e gestibile.", de < 50],
            ["Debito moderato (D/E < 120%)", "Livello di indebitamento sotto controllo.", de < 120],
            ["Liquidità corrente ≥ 1.5x", "Buona copertura delle passività a breve.", cr >= 1.5],
            ["Free Cash Flow positivo", "Cassa libera a supporto della struttura.", fcf > 0],
            ["Basso rischio solvibilità", "Bilancio patrimoniale equilibrato.", salute >= 4],
            ["Resilienza finanziaria", "Capacità di assorbire imprevisti.", salute >= 5],
        ],
        "Dividendo": [
            ["Paga dividendo", "Distribuzione attiva di cedole.", div_y > 0.3],
            ["Rendimento ≥ 2.5%", "Dividend yield interessante.", div_y >= 2.5],
            ["Payout sostenibile (< 65%)", "Margine ampio rispetto agli utili.", 0 < payout < 65],
            ["Payout sotto controllo (< 90%)", "Cedola non eccessivamente tirata.", 0 < payout < 90],
            ["Coperto da Free Cash Flow", "Flussi di cassa a sostegno del dividendo.", div_y > 0 and fcf > 0],
            ["Profilo cedolare solido", "Affidabilità complessiva sul dividendo.", dividendo >= 4],
        ],
    }
    return scores, forecast_px, pe, fpe, roe, de, chk


def fetch_one(ticker):
    try:
        t = yf.Ticker(ticker)
        info = t.info or {}
        price = sf(
            info.get("preMarketPrice")
            or info.get("currentPrice")
            or info.get("regularMarketPrice")
            or info.get("previousClose"),
            0.0,
        )
        if price < 1.0:
            return None

        name = (info.get("shortName") or info.get("longName") or "").strip()
        sector = (info.get("sector") or info.get("industry") or "").strip()
        country = (info.get("country") or "").strip()
        if not name or not sector or is_china(ticker, name, country, sector):
            return None

        mcap = sf(info.get("marketCap"), 0.0)
        if mcap < 50_000_000:
            return None

        cur = info.get("currency") or ("EUR" if ticker.endswith((".MI", ".AS", ".PA", ".DE", ".MC")) else "USD")
        mercato = "Europa" if cur == "EUR" or ticker.endswith((".MI", ".AS", ".PA", ".DE", ".MC", ".SW", ".L")) else "USA"
        cap = "Large" if mcap >= 10_000_000_000 else ("Mid" if mcap >= 2_000_000_000 else "Small")

        low52 = sf(info.get("fiftyTwoWeekLow"), price)
        high52 = sf(info.get("fiftyTwoWeekHigh"), price)
        if low52 > 0 and price < low52:
            low52 = price
        if high52 > 0 and price > high52:
            high52 = price

        dmin = round(((price - low52) / low52) * 100, 1) if low52 > 0 else 0.0
        smax = round(((high52 - price) / high52) * 100, 1) if high52 > 0 else 0.0

        scores, forecast_px, pe, fpe, roe, de, chk = calcola_snowflake(info, price)
        tot = sum(scores)
        if tot < 4:
            return None

        up = round(((forecast_px - price) / price) * 100, 1) if (forecast_px > 0 and price > 0) else 0.0

        return {
            "t": ticker,
            "n": name[:36],
            "sec": sector[:28],
            "m": mercato,
            "c": cap,
            "p": round(price, 2),
            "cur": cur,
            "dcf": forecast_px,
            "up": up,
            "dmin": dmin,
            "smax": smax,
            "pe": round(pe, 1) if pe > 0 else None,
            "fpe": round(fpe, 1) if fpe > 0 else None,
            "roe": round(roe, 1),
            "de": round(de, 1),
            "s": scores,
            "tot": tot,
            "chk": chk,
        }
    except Exception:
        return None


def save_map(items_map):
    results_sorted = sorted(items_map.values(), key=lambda x: x.get("tot", 0), reverse=True)
    os.makedirs("public", exist_ok=True)
    payload = {
        "aggiornato": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "totale": len(results_sorted),
        "azioni": results_sorted,
    }
    with open("public/azioni.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)


def main():
    existing_map = load_existing_map()
    discovered = discover_tickers()
    new_first = [t for t in discovered if t not in existing_map]
    to_scan = list(dict.fromkeys(PRIORITY_TICKERS + new_first + list(existing_map.keys())))[:4000]

    with ThreadPoolExecutor(max_workers=12) as pool:
        futures = {pool.submit(fetch_one, tk): tk for tk in to_scan}
        for idx, fut in enumerate(as_completed(futures), start=1):
            tk = futures[fut]
            item = fut.result()
            if item:
                existing_map[tk] = item
            if idx % 200 == 0 and existing_map:
                save_map(existing_map)

    if existing_map:
        save_map(existing_map)
    print(f"Aggiornati {len(existing_map)} titoli")


if __name__ == "__main__":
    main()
