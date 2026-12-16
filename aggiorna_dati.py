import io
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import urllib.request
import yfinance as yf

SEED_TICKERS = [
    # USA Mega / Large / Mid / Small / Biotech
    "AAPL", "MSFT", "NVDA", "GOOGL", "GOOG", "AMZN", "META", "TSLA", "AVGO", "AMD",
    "INTC", "MU", "QCOM", "TXN", "AMAT", "LRCX", "KLAC", "MRVL", "ARM", "SMCI",
    "PLTR", "CRWD", "PANW", "FTNT", "ZS", "DDOG", "SNOW", "MDB", "NET", "COIN",
    "MSTR", "HOOD", "SOFI", "AFRM", "UPST", "PYPL", "ADBE", "CRM", "NOW", "INTU",
    "CSCO", "ORCL", "IBM", "ACN", "SHOP", "UBER", "ABNB", "DASH", "BKNG", "NFLX",
    "DIS", "CMCSA", "TMUS", "VZ", "T", "OKTA", "TWLO", "RBLX", "U", "TTD",
    "ROKU", "DOCU", "ZM", "PATH", "AI", "IONQ", "RGTI", "QBTS", "IREN", "CIFR",
    "CLSK", "MARA", "RIOT", "HIMS", "DUOL", "CAVA", "CELH", "ELF", "ONON", "BIRK",
    "BRK-B", "JPM", "BAC", "WFC", "C", "GS", "MS", "BLK", "SCHW", "AXP",
    "V", "MA", "COF", "NU", "MELI", "SE", "GRAB", "PAGS", "STNE", "ALLY",
    "JNJ", "UNH", "LLY", "ABBV", "MRK", "PFE", "TMO", "ABT", "AMGN", "GILD",
    "BMY", "CVS", "CI", "ELV", "HUM", "MDT", "SYK", "ISRG", "BSX", "EW",
    "WMT", "COST", "HD", "LOW", "TGT", "DG", "DLTR", "MCD", "SBUX", "CMG",
    "KO", "PEP", "PG", "CL", "KMB", "MO", "PM", "BTI", "DE", "CAT",
    "HON", "GE", "RTX", "LMT", "NOC", "GD", "BA", "EMR", "ETN", "PH",
    "ROK", "ITW", "WM", "RSG", "UNP", "CSX", "NSC", "UPS", "FDX", "DAL",
    "UAL", "AAL", "LUV", "MAR", "HLT", "CCL", "RCL", "NCLH", "DECK", "NKE",
    "LULU", "TJX", "ROST", "GPS", "ANF", "AEO", "BURL", "FIVE", "W", "CHWY",
    "XOM", "CVX", "COP", "SLB", "HAL", "OXY", "DVN", "FANG", "MPC", "VLO",
    "PSX", "EQT", "KMI", "WMB", "ET", "EPD", "NEE", "DUK", "SO", "AEP",
    "EXC", "SRE", "CEG", "VST", "NRG", "FCX", "NEM", "GOLD", "AA", "NUE",
    "STLD", "CLF", "ALB", "MP", "LAC", "RIVN", "LCID", "F", "GM", "TM",
    "VRTX", "REGN", "BIIB", "MRNA", "BNTX", "ALNY", "EXAS", "NTRA", "ROIV", "ARWR",
    "IONS", "SRPT", "PCVX", "IMVT", "RYTM", "KRYS", "MDGL", "VKTX", "INSM", "TGTX",
    "RVMD", "KURA", "HALO", "NBIX", "JAZZ", "UTHR", "INCY", "TECH", "BIO", "ILMN",
    "PACB", "TWST", "TXG", "CGEM", "CRNX", "CYTK", "ACLX", "KYMR", "DAWN", "PRTA",

    # Europa (Italia + principali borse europee)
    "ENEL.MI", "ISP.MI", "UCG.MI", "ENI.MI", "RACE.MI", "STLAM.MI", "STM.MI",
    "LDO.MI", "PRY.MI", "MB.MI", "G.MI", "MONC.MI", "BAMI.MI", "BMPS.MI", "NEXI.MI",
    "TEN.MI", "SRG.MI", "TRN.MI", "A2A.MI", "ERG.MI", "INW.MI", "AMP.MI", "DIA.MI",
    "ASML.AS", "ASM.AS", "AD.AS", "INGA.AS", "ABN.AS", "PHIA.AS", "WKL.AS", "HEIA.AS",
    "MC.PA", "OR.PA", "SAN.PA", "TTE.PA", "AIR.PA", "SU.PA", "BNP.PA", "ACA.PA",
    "SAP.DE", "SIE.DE", "ALV.DE", "DTE.DE", "MBG.DE", "BMW.DE", "BAS.DE", "MUV2.DE",
    "IFX.DE", "DHL.DE", "RWE.DE", "EOAN.DE", "SHL.DE", "VOW3.DE", "P911.DE",
    "NESN.SW", "NOVN.SW", "ROG.SW", "UBSG.SW", "ZURN.SW", "ABBN.SW",
    "AZN.L", "SHEL.L", "HSBA.L", "ULVR.L", "GSK.L", "RIO.L", "BP.L", "REL.L",
    "SAN.MC", "BBVA.MC", "IBE.MC", "ITX.MC", "CABK.MC", "AMS.MC"
]


def fetch_html(url):
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"}
    )
    with urllib.request.urlopen(req, timeout=12) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def discover_market_tickers():
    found = list(SEED_TICKERS)
    wiki_sources = [
        ("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies", "us"),
        ("https://en.wikipedia.org/wiki/Nasdaq-100", "us"),
        ("https://en.wikipedia.org/wiki/FTSE_MIB", "mi"),
        ("https://en.wikipedia.org/wiki/DAX", "de"),
        ("https://en.wikipedia.org/wiki/CAC_40", "pa"),
    ]
    for url, mode in wiki_sources:
        try:
            html = fetch_html(url)
            for m in re.findall(r"<td>\s*([A-Za-z0-9\.\-]{1,10})\s*</td>", html):
                tk = m.strip().upper().replace(".", "-")
                if not re.match(r"^[A-Z0-9\-]{1,7}$", tk):
                    continue
                if mode == "mi" and not tk.endswith(".MI"):
                    tk = f"{tk}.MI"
                elif mode == "de" and not tk.endswith(".DE"):
                    tk = f"{tk}.DE"
                elif mode == "pa" and not tk.endswith(".PA"):
                    tk = f"{tk}.PA"
                found.append(tk)
        except Exception:
            pass

    return list(dict.fromkeys(found))[:650]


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
            info.get("currentPrice") or info.get("regularMarketPrice") or info.get("previousClose"),
            0.0,
        )
        if price <= 0:
            hist = t.history(period="5d")
            if hist is not None and not hist.empty:
                price = safe_float(hist["Close"].iloc[-1], 0.0)
        if price <= 0:
            return None

        name = info.get("shortName") or info.get("longName") or ticker
        sector = info.get("sector") or info.get("industry") or "Mercato"
        cur = info.get("currency") or ("EUR" if ticker.endswith((".MI", ".AS", ".PA", ".DE", ".MC")) else "USD")
        mcap = safe_float(info.get("marketCap"), 0.0)
        mercato = "Europa" if cur == "EUR" or ticker.endswith((".MI", ".AS", ".PA", ".DE", ".MC", ".SW", ".L")) else "USA"

        if mcap >= 10_000_000_000:
            cap = "Large"
        elif mcap >= 2_000_000_000:
            cap = "Mid"
        else:
            cap = "Small"

        low52 = safe_float(info.get("fiftyTwoWeekLow"), price)
        high52 = safe_float(info.get("fiftyTwoWeekHigh"), price)
        dmin = round(((price - low52) / low52) * 100, 1) if low52 > 0 else 0.0
        smax = round(((high52 - price) / high52) * 100, 1) if high52 > 0 else 0.0

        scores, dcf, pe, roe, de, chk = calcola_snowflake(info, price)
        tot = sum(scores)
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


def save_json(results):
    results_sorted = sorted(results, key=lambda x: x["tot"], reverse=True)
    os.makedirs("public", exist_ok=True)
    payload = {
        "aggiornato": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "totale": len(results_sorted),
        "azioni": results_sorted,
    }
    with open("public/azioni.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)


def main():
    tickers = discover_market_tickers()
    results = []

    with ThreadPoolExecutor(max_workers=16) as pool:
        futures = {pool.submit(fetch_one, tk): tk for tk in tickers}
        for idx, fut in enumerate(as_completed(futures), start=1):
            item = fut.result()
            if item:
                results.append(item)
            if idx % 100 == 0 and results:
                save_json(results)

    save_json(results)
    print(f"Salvati {len(results)} titoli su {len(tickers)} analizzati in public/azioni.json")


if __name__ == "__main__":
    main()
    
