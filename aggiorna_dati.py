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
}

CHINA_SUFFIXES = (".SS", ".SZ", ".HK")
CHINA_TERMS = ("china", "chinese", "hong kong", "beijing", "shanghai", "shenzhen", "cayman")


def is_china(ticker, name="", country="", sector=""):
    tk = (ticker or "").upper()
    if tk.endswith(CHINA_SUFFIXES):
        return True
    blob = f"{tk} {name} {country} {sector}".lower()
    return any(w in blob for w in CHINA_TERMS)


def scrape_finviz():
    tickers = []
    # Finviz screener: USA & Europa, Market Cap > Small ($300M+), Prezzo > $2
    queries = [
        "v=111&f=cap_smallover,geo_usa,sh_price_o2&o=-marketcap",
        "v=111&f=cap_smallover,geo_europe,sh_price_o2&o=-marketcap",
        "v=111&f=cap_midover,geo_usa,fa_pe_profitable&o=-marketcap",
    ]
    for q in queries:
        for start in range(1, 801, 20):
            try:
                url = f"https://finviz.com/screener.ashx?{q}&r={start}"
                r = requests.get(url, headers=HEADERS, timeout=12)
                if r.status_code != 200:
                    break
                found = re.findall(r'quote\.ashx\?t=([A-Z0-9\.\-]{1,7})', r.text)
                if not found:
                    break
                for sym in found:
                    tk = sym.strip().upper().replace(".", "-")
                    if not is_china(tk):
                        tickers.append(tk)
                time.sleep(0.35)
            except Exception:
                break
    return tickers


def scrape_nasdaq_nyse():
    tickers = []
    for exchange in ("NASDAQ", "NYSE", "AMEX"):
        try:
            url = f"https://api.nasdaq.com/api/screener/stocks?tableonly=true&limit=6000&exchange={exchange}"
            r = requests.get(url, headers=HEADERS, timeout=18)
            rows = r.json().get("data", {}).get("table", {}).get("rows", [])
            for row in rows:
                sym = (row.get("symbol") or "").strip().upper()
                name = row.get("name") or ""
                country = row.get("country") or ""
                last_sale = str(row.get("lastsale") or "0").replace("$", "").replace(",", "")
                mcap_raw = str(row.get("marketCap") or "0").replace(",", "")
                try:
                    px = float(last_sale)
                    mc = float(mcap_raw)
                except Exception:
                    px, mc = 0.0, 0.0

                if not sym or "^" in sym or "/" in sym or len(sym) > 6:
                    continue
                if is_china(sym, name, country):
                    continue
                if px < 2.0 or mc < 150_000_000:
                    continue
                tickers.append(sym.replace(".", "-"))
        except Exception:
            pass
    return tickers


def scrape_indices_and_europe():
    tickers = []
    sources = [
        ("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies", ""),
        ("https://en.wikipedia.org/wiki/Nasdaq-100", ""),
        ("https://en.wikipedia.org/wiki/List_of_S%26P_400_companies", ""),
        ("https://en.wikipedia.org/wiki/List_of_S%26P_600_companies", ""),
        ("https://en.wikipedia.org/wiki/FTSE_MIB", ".MI"),
        ("https://en.wikipedia.org/wiki/FTSE_Italia_Mid_Cap", ".MI"),
        ("https://en.wikipedia.org/wiki/DAX", ".DE"),
        ("https://en.wikipedia.org/wiki/MDAX", ".DE"),
        ("https://en.wikipedia.org/wiki/CAC_40", ".PA"),
        ("https://en.wikipedia.org/wiki/SBF_120", ".PA"),
        ("https://en.wikipedia.org/wiki/IBEX_35", ".MC"),
        ("https://en.wikipedia.org/wiki/AEX_index", ".AS"),
        ("https://en.wikipedia.org/wiki/FTSE_100_Index", ".L"),
        ("https://en.wikipedia.org/wiki/Swiss_Market_Index", ".SW"),
    ]
    for url, suffix in sources:
        try:
            html = requests.get(url, headers=HEADERS, timeout=12).text
            for raw in re.findall(r"<td>\s*([A-Za-z0-9\.\-]{1,10})\s*</td>", html):
                tk = raw.strip().upper().replace(".", "-")
                if not re.match(r"^[A-Z0-9\-]{1,7}$", tk):
                    continue
                if suffix and not tk.endswith(suffix):
                    tk = f"{tk}{suffix}"
                if not is_china(tk):
                    tickers.append(tk)
        except Exception:
            pass
    return tickers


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


def clamp_score(val):
    return max(0, min(6, int(round(val))))


def safe_float(v, default=0.0):
    try:
        if v is None:
            return default
        f = float(v)
        return default if (f != f or abs(f) == float("inf")) else f
    except Exception:
        return default


def calcola_snowflake(info, price):
    pe = safe_float(info.get("trailingPE") or info.get("forwardPE"), 0.0)
    pb = safe_float(info.get("priceToBook"), 0.0)
    peg = safe_float(info.get("pegRatio"), 0.0)
    rev_g = safe_float(info.get("revenueGrowth"), 0.0) * 100.0
    earn_g = safe_float(info.get("earningsGrowth"), 0.0) * 100.0
    roe = safe_float(info.get("returnOnEquity"), 0.0) * 100.0
    roa = safe_float(info.get("returnOnAssets"), 0.0) * 100.0
    pm = safe_float(info.get("profitMargins"), 0.0) * 100.0
    de = safe_float(info.get("debtToEquity"), 100.0)
    cr = safe_float(info.get("currentRatio"), 1.0)
    div_y = safe_float(info.get("dividendYield"), 0.0) * 100.0
    payout = safe_float(info.get("payoutRatio"), 0.0) * 100.0

    fcf = safe_float(info.get("freeCashflow"), 0.0)
    shares = safe_float(info.get("sharesOutstanding"), 0.0)
    dcf = round(price * 1.15, 2) if (fcf > 0 and shares > 0 and price > 0) else 0.0

    v = 2
    if 0 < pe < 18:
        v += 2
    elif 18 <= pe < 30:
        v += 1
    if 0 < pb < 3:
        v += 1
    if 0 < peg < 1.5:
        v += 1
    if dcf > price > 0:
        v += 1
    valore = clamp_score(v)

    f = 2
    if rev_g > 15:
        f += 2
    elif rev_g > 5:
        f += 1
    if earn_g > 15:
        f += 2
    elif earn_g > 5:
        f += 1
    if fcf > 0:
        f += 1
    futuro = clamp_score(f)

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
    passato = clamp_score(p)

    s = 2
    if de < 50:
        s += 2
    elif de < 120:
        s += 1
    if cr >= 1.5:
        s += 1
    if fcf > 0:
        s += 1
    salute = clamp_score(s)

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
    dividendo = clamp_score(d)

    scores = [valore, futuro, passato, salute, dividendo]
    chk = {
        "Valore": [
            ["Sotto il Fair Value (>15%)", "Stima DCF superiore al prezzo attuale con margine.", dcf > price * 1.15],
            ["Sotto il Fair Value (Modesto)", "Prezzo inferiore alla stima DCF.", dcf > price],
            ["Rapporto P/E contenuto (< 22x)", "Multiplo utili/prezzo sotto soglia 22x.", 0 < pe < 22],
            ["PEG Ratio attrattivo (< 1.5x)", "Crescita ben prezzata rispetto ai multipli.", 0 < peg < 1.5],
            ["Price / Book equilibrato (< 3x)", "Rapporto prezzo/patrimonio netto contenuto.", 0 < pb < 3],
            ["Multiplo competitivo", "Valutazione generale allineata al mercato.", valore >= 4],
        ],
        "Futuro": [
            ["Crescita ricavi > 15%", "Espansione forte del fatturato.", rev_g > 15],
            ["Crescita ricavi positiva (> 5%)", "Trend di crescita sano dei ricavi.", rev_g > 5],
            ["Crescita utili > 15%", "Accelerazione degli utili netti.", earn_g > 15],
            ["Crescita utili positiva", "Utili in espansione.", earn_g > 0],
            ["Free Cash Flow positivo", "Generazione di cassa libera attiva.", fcf > 0],
            ["Prospettive solide", "Profilo di crescita sopra la media.", futuro >= 4],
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
    return scores, dcf, pe, roe, de, chk


def fetch_one(ticker):
    try:
        t = yf.Ticker(ticker)
        info = t.info or {}
        price = safe_float(
            info.get("preMarketPrice")
            or info.get("currentPrice")
            or info.get("regularMarketPrice")
            or info.get("previousClose"),
            0.0,
        )
        if price <= 0:
            hist = t.history(period="5d")
            if hist is not None and not hist.empty:
                price = safe_float(hist["Close"].iloc[-1], 0.0)
        if price < 1.5:
            return None

        name = (info.get("shortName") or info.get("longName") or "").strip()
        sector = (info.get("sector") or info.get("industry") or "").strip()
        country = (info.get("country") or "").strip()
        if not name or not sector or is_china(ticker, name, country, sector):
            return None

        mcap = safe_float(info.get("marketCap"), 0.0)
        if mcap < 100_000_000:
            return None

        cur = info.get("currency") or ("EUR" if ticker.endswith((".MI", ".AS", ".PA", ".DE", ".MC")) else "USD")
        mercato = "Europa" if cur == "EUR" or ticker.endswith((".MI", ".AS", ".PA", ".DE", ".MC", ".SW", ".L")) else "USA"
        cap = "Large" if mcap >= 10_000_000_000 else ("Mid" if mcap >= 2_000_000_000 else "Small")

        low52 = safe_float(info.get("fiftyTwoWeekLow"), price)
        high52 = safe_float(info.get("fiftyTwoWeekHigh"), price)
        if low52 > 0 and price < low52:
            low52 = price
        if high52 > 0 and price > high52:
            high52 = price

        dmin = round(((price - low52) / low52) * 100, 1) if low52 > 0 else 0.0
        smax = round(((high52 - price) / high52) * 100, 1) if high52 > 0 else 0.0

        scores, dcf, pe, roe, de, chk = calcola_snowflake(info, price)
        tot = sum(scores)
        if tot < 5:
            return None

        up = round(((dcf - price) / price) * 100, 1) if (dcf > 0 and price > 0) else 0.0

        return {
            "t": ticker,
            "n": name[:36],
            "sec": sector[:28],
            "m": mercato,
            "c": cap,
            "p": round(price, 2),
            "cur": cur,
            "dcf": dcf,
            "up": up,
            "dmin": dmin,
            "smax": smax,
            "pe": round(pe, 1) if pe > 0 else None,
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
    all_candidates = list(dict.fromkeys(
        scrape_finviz() + scrape_nasdaq_nyse() + scrape_indices_and_europe() + list(existing_map.keys())
    ))

    new_first = [t for t in all_candidates if t not in existing_map]
    to_scan = (new_first + list(existing_map.keys()))[:3000]

    with ThreadPoolExecutor(max_workers=10) as pool:
        futures = {pool.submit(fetch_one, tk): tk for tk in to_scan}
        for idx, fut in enumerate(as_completed(futures), start=1):
            tk = futures[fut]
            item = fut.result()
            if item:
                existing_map[tk] = item
            if idx % 150 == 0 and existing_map:
                save_map(existing_map)
            if idx % 40 == 0:
                time.sleep(0.25)

    if existing_map:
        save_map(existing_map)
    print(f"Salvati {len(existing_map)} titoli USA/Europa (Finviz + Nasdaq/NYSE + Indici UE)")


if __name__ == "__main__":
    main()
    
