import json
import os
import requests
import pandas as pd
import yfinance as yf
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

def get_tickers():
    tickers = set()
    try:
        r = requests.get("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies", headers=HEADERS, timeout=15)
        df = pd.read_html(r.text)[0]
        tickers.update(df['Symbol'].str.replace('.', '-', regex=False).tolist())
    except Exception:
        pass

    try:
        r = requests.get("https://en.wikipedia.org/wiki/Nasdaq-100", headers=HEADERS, timeout=15)
        tables = pd.read_html(r.text)
        for t in tables:
            if 'Ticker' in t.columns:
                tickers.update(t['Ticker'].str.replace('.', '-', regex=False).tolist())
                break
    except Exception:
        pass

    extra = [
        "ENI.MI", "ENEL.MI", "ISP.MI", "UCG.MI", "STLAM.MI", "RACE.MI", "PRY.MI", "G.MI",
        "LDO.MI", "AMP.MI", "MONC.MI", "BAMI.MI", "BPE.MI", "INW.MI", "REC.MI", "PST.MI",
        "ASML.AS", "ADYEN.AS", "MC.PA", "OR.PA", "SAN.PA", "AIR.PA", "SU.PA", "RMS.PA",
        "SAP.DE", "SIE.DE", "ALV.DE", "DTE.DE", "MUV2.DE", "IFX.DE", "RHM.DE", "NVO",
        "DECK", "AXSM", "CAMT", "PLAB", "IESC", "DLO", "NU", "FICO", "NOW", "IREN",
        "UPST", "CRWD", "PANW", "FTNT", "ZS", "NET", "DDOG", "MDB", "SNOW", "PLTR",
        "MELI", "SE", "GRAB", "CPNG", "SOFI", "AFRM", "HOOD", "COIN", "SQ", "PYPL",
        "CELH", "ELF", "ONON", "CROX", "LULU", "ULTA", "NKE", "ANF", "TPR", "RL",
        "SMCI", "ARM", "AVGO", "MRVL", "MU", "QCOM", "AMD", "NVDA", "TSM", "AMAT",
        "LRCX", "KLAC", "ON", "MPWR", "ENTG", "ACLS", "UCTT", "COHR", "LITE", "VRT",
        "PWR", "EME", "FIX", "STRL", "URI", "CAT", "DE", "GE", "ETN", "TT",
        "VRTX", "REGN", "AMGN", "GILD", "BIIB", "EXEL", "HALO", "NBIX", "INCY", "ALNY"
    ]
    tickers.update(extra)
    return sorted([t.strip() for t in tickers if isinstance(t, str) and len(t.strip()) > 0])

def safe_num(val, default=0.0):
    try:
        if val is None or pd.isna(val):
            return default
        return float(val)
    except Exception:
        return default

def analizza_titolo(ticker):
    try:
        t = yf.Ticker(ticker)
        info = t.info
        if not info or not isinstance(info, dict):
            return None

        prezzo = safe_num(info.get("currentPrice") or info.get("regularMarketPrice"))
        if prezzo <= 0:
            return None

        nome = info.get("shortName") or info.get("longName") or ticker
        valuta = info.get("currency", "USD")
        mcap = safe_num(info.get("marketCap"))
        if mcap <= 0:
            return None

        if mcap >= 10e9:
            cap_cat = "Large"
        elif mcap >= 2e9:
            cap_cat = "Mid"
        else:
            cap_cat = "Small"

        mercato = "Europa" if any(ticker.endswith(ext) for ext in [".MI", ".PA", ".DE", ".AS", ".MC", ".L"]) else "USA"

        min52 = safe_num(info.get("fiftyTwoWeekLow"), prezzo)
        max52 = safe_num(info.get("fiftyTwoWeekHigh"), prezzo)
        dist_min = round(((prezzo - min52) / min52 * 100), 1) if min52 > 0 else 0.0
        sconto_max = round(((max52 - prezzo) / max52 * 100), 1) if max52 > 0 else 0.0

        pe = safe_num(info.get("trailingPE") or info.get("forwardPE"))
        fpe = safe_num(info.get("forwardPE"), pe)
        pb = safe_num(info.get("priceToBook"))
        peg = safe_num(info.get("pegRatio"))
        roe = safe_num(info.get("returnOnEquity")) * 100
        roa = safe_num(info.get("returnOnAssets")) * 100
        margine = safe_num(info.get("profitMargins")) * 100
        rev_growth = safe_num(info.get("revenueGrowth")) * 100
        earn_growth = safe_num(info.get("earningsGrowth")) * 100
        debt_eq = safe_num(info.get("debtToEquity"))
        curr_ratio = safe_num(info.get("currentRatio"))
        fcf = safe_num(info.get("freeCashflow"))
        shares = safe_num(info.get("sharesOutstanding"))
        div_yield = safe_num(info.get("dividendYield")) * 100
        payout = safe_num(info.get("payoutRatio")) * 100

        dcf_val = 0.0
        if fcf > 0 and shares > 0:
            fcf_ps = fcf / shares
            g = min(max(rev_growth / 100.0, 0.03), 0.16)
            r = 0.095
            pv = sum((fcf_ps * ((1 + g) ** yr)) / ((1 + r) ** yr) for yr in range(1, 11))
            tv = (fcf_ps * ((1 + g) ** 10) * 1.025) / (r - 0.025)
            pv_tv = tv / ((1 + r) ** 10)
            dcf_val = round(pv + pv_tv, 2)
        elif fpe > 0 and prezzo > 0:
            dcf_val = round(prezzo * (18.0 / max(fpe, 8.0)), 2)

        upside_dcf = round(((dcf_val - prezzo) / prezzo * 100), 1) if dcf_val > 0 else -99.0

        c_val = [
            ("Sotto il Fair Value (>20%)", "Margine di sicurezza DCF significativo", upside_dcf >= 20),
            ("Sotto il Fair Value (Modesto)", "Prezzo inferiore al valore intrinseco DCF", dcf_val > prezzo),
            ("P/E inferiore al mercato (<22x)", "Multiplo prezzi/utili conveniente", 0 < pe < 22),
            ("Forward P/E attrattivo (<18x)", "Multiplo sugli utili futuri contenuto", 0 < fpe < 18),
            ("P/B contenuto (<4x)", "Prezzo equilibrato rispetto al patrimonio", 0 < pb < 4),
            ("PEG Ratio attrattivo (<1.5x)", "Prezzo equilibrato rispetto alla crescita", 0 < peg < 1.5),
        ]
        s_val = sum(1 for _, _, ok in c_val if ok)

        c_fut = [
            ("Crescita ricavi > 10%", "Espansione top-line superiore alla media", rev_growth > 10),
            ("Crescita ricavi > 20%", "Forte accelerazione del fatturato", rev_growth > 20),
            ("Crescita utili positiva", "Utili in espansione anno su anno", earn_growth > 0),
            ("Crescita utili > 15%", "Forte leva operativa sugli utili", earn_growth > 15),
            ("Forward P/E in miglioramento", "Utili attesi in aumento rispetto agli attuali", 0 < fpe < pe if pe > 0 else fpe > 0),
            ("Free Cash Flow positivo", "Generazione di cassa reale per finanziare la crescita", fcf > 0),
        ]
        s_fut = sum(1 for _, _, ok in c_fut if ok)

        c_pas = [
            ("ROE superiore al 12%", "Buona redditività del capitale proprio", roe > 12),
            ("ROE eccellente (>20%)", "Alta efficienza nel generare profitti", roe > 20),
            ("ROA superiore al 6%", "Ottimo rendimento sugli asset aziendali", roa > 6),
            ("Margine netto > 10%", "Buona capacità di trattenere profitti", margine > 10),
            ("Margine netto > 18%", "Vantaggio competitivo e pricing power", margine > 18),
            ("Utili e flussi positivi", "Azienda già profittevole e generatrice di cassa", margine > 0 and fcf > 0),
        ]
        s_pas = sum(1 for _, _, ok in c_pas if ok)

        c_sal = [
            ("Liquidità corrente > 1.2x", "Attività a breve superiori ai debiti a breve", curr_ratio > 1.2),
            ("Liquidità solida (>1.8x)", "Ampio cuscinetto di liquidità", curr_ratio > 1.8),
            ("Debito/Patrimonio < 100%", "Leva finanziaria sotto controllo", 0 <= debt_eq < 100),
            ("Debito basso (<40% Equity)", "Bilancio molto conservativo", 0 <= debt_eq < 40),
            ("Free Cash Flow positivo", "Capacità di autofinanziamento senza nuovo debito", fcf > 0),
            ("Solidità complessiva", "Assenza di tensioni finanziarie a breve", curr_ratio >= 1.0 and fcf > 0),
        ]
        s_sal = sum(1 for _, _, ok in c_sal if ok)

        c_div = [
            ("Paga un dividendo", "Distribuzione attiva agli azionisti", div_yield > 0),
            ("Rendimento > 1.5%", "Cedola superiore alla media growth", div_yield > 1.5),
            ("Rendimento > 3.0%", "Buon flusso cedolare annuo", div_yield > 3.0),
            ("Payout sostenibile (<65%)", "Dividendo ben coperto dagli utili", 0 < payout < 65),
            ("Payout prudente (<45%)", "Ampio margine per aumentare la cedola", 0 < payout < 45),
            ("Coperto dal Free Cash Flow", "Flussi di cassa positivi a supporto", div_yield > 0 and fcf > 0),
        ]
        s_div = sum(1 for _, _, ok in c_div if ok)

        return {
            "t": ticker,
            "n": nome[:32],
            "m": mercato,
            "c": cap_cat,
            "p": round(prezzo, 2),
            "cur": valuta,
            "dcf": dcf_val,
            "up": upside_dcf,
            "dmin": dist_min,
            "smax": sconto_max,
            "pe": round(pe, 1) if pe > 0 else None,
            "roe": round(roe, 1),
            "de": round(debt_eq, 1),
            "s": [s_val, s_fut, s_pas, s_sal, s_div],
            "tot": s_val + s_fut + s_pas + s_sal + s_div,
            "chk": {
                "Valore": [[a, b, 1 if ok else 0] for a, b, ok in c_val],
                "Futuro": [[a, b, 1 if ok else 0] for a, b, ok in c_fut],
                "Passato": [[a, b, 1 if ok else 0] for a, b, ok in c_pas],
                "Salute": [[a, b, 1 if ok else 0] for a, b, ok in c_sal],
                "Dividendo": [[a, b, 1 if ok else 0] for a, b, ok in c_div],
            }
        }
    except Exception:
        return None

def main():
    tickers = get_tickers()
    print(f"Analisi avviata su {len(tickers)} titoli...")
    risultati = []
    with ThreadPoolExecutor(max_workers=12) as ex:
        futures = {ex.submit(analizza_titolo, tk): tk for tk in tickers}
        for fut in as_completed(futures):
            res = fut.result()
            if res:
                risultati.append(res)

    risultati.sort(key=lambda x: (-x["tot"], -x["up"]))
    os.makedirs("public", exist_ok=True)
    output = {
        "aggiornato": datetime.now().strftime("%d/%m/%Y %H:%M"),
        "totale": len(risultati),
        "azioni": risultati
    }
    with open("public/azioni.json", "w", encoding="utf-8") as f:
        json.dump(output, f, separators=(",", ":"), ensure_ascii=False)
    print(f"Completato: salvati {len(risultati)} titoli.")

if __name__ == "__main__":
    main()
        
