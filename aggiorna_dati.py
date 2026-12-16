import json
import time
import os
import requests
import pandas as pd
import yfinance as yf
from concurrent.futures import ThreadPoolExecutor

def get_tickers():
    tickers = set()
    headers = {'User-Agent': 'Mozilla/5.0'}

    try:
        r = requests.get('https://en.wikipedia.org/wiki/List_of_S%26P_500_companies', headers=headers)
        df = pd.read_html(r.text)[0]
        tickers.update(df['Symbol'].str.replace('.', '-', regex=False).tolist())
    except Exception as e:
        print("Errore S&P 500:", e)

    try:
        r = requests.get('https://en.wikipedia.org/wiki/Nasdaq-100', headers=headers)
        for table in pd.read_html(r.text):
            if 'Ticker' in table.columns:
                tickers.update(table['Ticker'].str.replace('.', '-', regex=False).tolist())
            elif 'Symbol' in table.columns:
                tickers.update(table['Symbol'].str.replace('.', '-', regex=False).tolist())
    except Exception as e:
        print("Errore Nasdaq 100:", e)

    extra_usa_eu = [
        "AXSM", "CRNX", "CYTK", "INSM", "MDGL", "PCVX", "RVMD", "VKTX", "EXEL", "HALO",
        "IONS", "NBIX", "UTHR", "LEGN", "PLTR", "SMCI", "CELH", "DUOL", "TOST", "ELF",
        "FOUR", "DLO", "NU", "SOFI", "AFRM", "UPST", "GLBE", "CAVA", "SHAK", "WING",
        "CROX", "DECK", "ONON", "BOOT", "IESC", "STRL", "PLAB", "CAMT", "ACLS", "ONTO",
        "RMBS", "LSCC", "AEHR", "IREN", "CLSK", "MARA", "HIMS", "TMDX", "SWAV", "GKOS",
        "ASML.AS", "ADYEN.AS", "ARGX.BR", "UCB.BR", "GLPG.AS", "GEN.CO", "NOVO-B.CO",
        "ZEAL.CO", "BAVA.CO", "SAP.DE", "SIE.DE", "MUV2.DE", "ALV.DE", "DHL.DE",
        "IFX.DE", "SRT3.DE", "QIA.DE", "EVK.DE", "MC.PA", "OR.PA", "RMS.PA", "AIR.PA",
        "SU.PA", "SAN.PA", "IPN.PA", "VIRP.PA", "DBV.PA", "GNFT.PA", "UCG.MI", "ISP.MI",
        "RACE.MI", "PRY.MI", "AMP.MI", "REC.MI", "DIA.MI", "LDO.MI", "NOVN.SW", "ROG.SW",
        "LONN.SW", "TEMN.SW", "AZN.L", "GSK.L"
    ]
    tickers.update(extra_usa_eu)
    return sorted(list(tickers))

def analyze_stock(ticker):
    try:
        tk = yf.Ticker(ticker)
        info = tk.info
        price = info.get("currentPrice") or info.get("regularMarketPrice")
        if not price or price <= 0:
            return None

        mcap = info.get("marketCap", 0)
        if mcap < 300_000_000:
            return None

        if mcap >= 10_000_000_000:
            cap_tier = "Large Cap"
        elif mcap >= 2_000_000_000:
            cap_tier = "Mid Cap"
        else:
            cap_tier = "Small Cap"

        is_eu = any(ticker.endswith(ext) for ext in [".AS", ".BR", ".CO", ".DE", ".PA", ".MI", ".SW", ".L"])
        region = "Europa" if is_eu else "USA"

        low52 = info.get("fiftyTwoWeekLow") or price
        high52 = info.get("fiftyTwoWeekHigh") or price
        dist_from_low = round(((price - low52) / low52) * 100, 1) if low52 > 0 else 0
        dist_from_high = round(((price - high52) / high52) * 100, 1) if high52 > 0 else 0
        pos_52w = round(((price - low52) / (high52 - low52)) * 100, 1) if high52 > low52 else 50

        pe = info.get("trailingPE") or info.get("forwardPE") or 0
        fpe = info.get("forwardPE") or pe
        peg = info.get("pegRatio") or 0
        rev_growth = (info.get("revenueGrowth") or 0) * 100
        earn_growth = (info.get("earningsGrowth") or info.get("earningsQuarterlyGrowth") or 0) * 100
        roe = (info.get("returnOnEquity") or 0) * 100
        roa = (info.get("returnOnAssets") or 0) * 100
        debt_to_eq = info.get("debtToEquity") or 0
        current_ratio = info.get("currentRatio") or 0
        fcf = info.get("freeCashflow") or 0
        div_yield = (info.get("dividendYield") or 0) * 100
        payout = (info.get("payoutRatio") or 0) * 100

        shares = info.get("sharesOutstanding") or 1
        growth_est = min(max(earn_growth / 100, 0.04), 0.22)
        discount_rate = 0.095
        intrinsic_value = price
        if fcf > 0 and shares > 0:
            fcf_per_share = fcf / shares
            pv = sum((fcf_per_share * ((1 + growth_est) ** t)) / ((1 + discount_rate) ** t) for t in range(1, 11))
            terminal = (fcf_per_share * ((1 + growth_est) ** 10) * 12) / ((1 + discount_rate) ** 10)
            intrinsic_value = round(pv + terminal, 2)
        elif info.get("trailingEps") and info.get("trailingEps") > 0:
            eps = info.get("trailingEps")
            intrinsic_value = round(eps * (8.5 + 2 * (growth_est * 100)), 2)

        upside_dcf = round(((intrinsic_value - price) / price) * 100, 1) if price > 0 else 0

        val_score = 0
        if upside_dcf > 20: val_score += 2
        elif upside_dcf > 0: val_score += 1
        if 0 < pe < 18: val_score += 2
        elif 18 <= pe < 28: val_score += 1
        if 0 < fpe < 16: val_score += 1
        if 0 < peg < 1.3: val_score += 1

        fut_score = 0
        if earn_growth > 20: fut_score += 3
        elif earn_growth > 10: fut_score += 2
        elif earn_growth > 3: fut_score += 1
        if rev_growth > 15: fut_score += 2
        elif rev_growth > 6: fut_score += 1
        if roe > 15: fut_score += 1

        past_score = 0
        if roe > 20: past_score += 2
        elif roe > 12: past_score += 1
        if roa > 8: past_score += 1
        if fcf > 0: past_score += 2
        if earn_growth > 0 and rev_growth > 0: past_score += 1

        health_score = 0
        if debt_to_eq < 40: health_score += 2
        elif debt_to_eq < 100: health_score += 1
        if current_ratio > 1.5: health_score += 2
        elif current_ratio > 1.0: health_score += 1
        if fcf > 0: health_score += 2

        div_score = 0
        if div_yield > 3.5: div_score += 3
        elif div_yield > 1.5: div_score += 2
        elif div_yield > 0.2: div_score += 1
        if 0 < payout < 65: div_score += 2
        if fcf > 0 and div_yield > 0: div_score += 1

        tv_symbol = ticker.replace(".MI", "").replace(".DE", "").replace(".PA", "").replace(".AS", "")

        return {
            "t": ticker,
            "tv": tv_symbol,
            "n": info.get("shortName") or ticker,
            "s": info.get("sector") or "Altro",
            "r": region,
            "c": cap_tier,
            "p": round(price, 2),
            "cur": info.get("currency") or "USD",
            "iv": intrinsic_value,
            "up": upside_dcf,
            "l52": round(low52, 2),
            "h52": round(high52, 2),
            "dLow": dist_from_low,
            "dHigh": dist_from_high,
            "pos52": pos_52w,
            "pe": round(pe, 1),
            "eg": round(earn_growth, 1),
            "rg": round(rev_growth, 1),
            "roe": round(roe, 1),
            "de": round(debt_to_eq, 1),
            "dy": round(div_yield, 2),
            "sf": [
                min(val_score, 6),
                min(fut_score, 6),
                min(past_score, 6),
                min(health_score, 6),
                min(div_score, 6)
            ]
        }
    except Exception:
        return None

if __name__ == "__main__":
    all_tickers = get_tickers()
    results = []
    with ThreadPoolExecutor(max_workers=6) as executor:
        for res in executor.map(analyze_stock, all_tickers):
            if res:
                results.append(res)

    os.makedirs("public", exist_ok=True)
    payload = {
        "updated_at": time.strftime("%d/%m/%Y %H:%M"),
        "count": len(results),
        "stocks": sorted(results, key=lambda x: sum(x["sf"]), reverse=True)
    }

    with open("public/azioni.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)
