import csv
import io
import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
import yfinance as yf

OUT_FILE = Path("public/azioni.json")
MAX_TOTAL_STOCKS = 6500
FUNDAMENTALS_PER_RUN = 220

SEC_HEADERS = {"User-Agent": "SnowflakeLabApp/1.0 (contact@snowflakelab.app)"}

CORE_TICKERS = [
    # Semiconductors (USA & Europa)
    ("CRDO", "Credo Technology Group", "Semiconductors", "USA", 78.0, [4, 6, 4, 5, 0]),
    ("NVDA", "NVIDIA Corp", "Semiconductors", "USA", 155.0, [4, 6, 6, 6, 1]),
    ("AMD", "Advanced Micro Devices", "Semiconductors", "USA", 172.0, [4, 6, 4, 5, 0]),
    ("AVGO", "Broadcom Inc", "Semiconductors", "USA", 210.0, [4, 6, 5, 5, 2]),
    ("CAMT", "Camtek Ltd", "Semiconductors", "USA", 98.0, [4, 5, 5, 5, 0]),
    ("MRVL", "Marvell Technology Inc", "Semiconductors", "USA", 108.0, [4, 6, 4, 5, 1]),
    ("ARM", "Arm Holdings plc", "Semiconductors", "USA", 158.0, [3, 6, 5, 5, 0]),
    ("TSM", "Taiwan Semiconductor Mfg", "Semiconductors", "USA", 220.0, [4, 6, 6, 6, 2]),
    ("INTC", "Intel Corp", "Semiconductors", "USA", 27.0, [5, 3, 3, 4, 0]),
    ("QCOM", "Qualcomm Inc", "Semiconductors", "USA", 192.0, [5, 4, 5, 5, 3]),
    ("TXN", "Texas Instruments Inc", "Semiconductors", "USA", 212.0, [4, 4, 5, 5, 4]),
    ("MU", "Micron Technology Inc", "Semiconductors", "USA", 118.0, [5, 5, 3, 4, 1]),
    ("KLAC", "KLA Corp", "Semiconductors", "USA", 790.0, [4, 5, 6, 5, 2]),
    ("LRCX", "Lam Research Corp", "Semiconductors", "USA", 92.0, [4, 5, 6, 5, 2]),
    ("AMAT", "Applied Materials Inc", "Semiconductors", "USA", 205.0, [4, 5, 6, 5, 2]),
    ("ASML.AS", "ASML Holding NV", "Semiconductors", "Europa", 860.0, [4, 5, 6, 5, 2]),
    ("STMPA.PA", "STMicroelectronics NV", "Semiconductors", "Europa", 30.0, [5, 4, 4, 5, 2]),
    ("IFX.DE", "Infineon Technologies AG", "Semiconductors", "Europa", 36.5, [5, 4, 4, 5, 2]),
    ("BESI.AS", "BE Semiconductor Industries", "Semiconductors", "Europa", 138.0, [4, 5, 5, 5, 2]),
    ("ASMI.AS", "ASM International NV", "Semiconductors", "Europa", 620.0, [4, 5, 6, 5, 2]),

    # USA (Wall Street)
    ("VRTX", "Vertex Pharmaceuticals", "Healthcare", "USA", 510.0, [4, 5, 6, 6, 0]),
    ("LEGN", "Legend Biotech Corp", "Healthcare", "USA", 68.0, [4, 6, 3, 5, 0]),
    ("PLTR", "Palantir Technologies", "Technology", "USA", 72.0, [3, 6, 4, 6, 0]),
    ("GOOGL", "Alphabet Inc", "Communication Services", "USA", 210.0, [5, 5, 5, 6, 1]),
    ("MSFT", "Microsoft Corp", "Technology", "USA", 465.0, [4, 5, 6, 6, 2]),
    ("META", "Meta Platforms Inc", "Communication Services", "USA", 640.0, [4, 5, 6, 6, 1]),
    ("NOW", "ServiceNow Inc", "Technology", "USA", 1080.0, [3, 6, 5, 5, 0]),
    ("DECK", "Deckers Outdoor Corp", "Consumer Cyclical", "USA", 198.0, [4, 5, 6, 6, 0]),
    ("AAPL", "Apple Inc", "Technology", "USA", 255.0, [3, 4, 6, 5, 2]),
    ("AMZN", "Amazon.com Inc", "Consumer Cyclical", "USA", 245.0, [4, 5, 5, 5, 0]),
    ("JPM", "JPMorgan Chase & Co", "Financial Services", "USA", 262.0, [4, 4, 5, 5, 3]),
    ("V", "Visa Inc", "Financial Services", "USA", 345.0, [4, 5, 6, 6, 2]),
    ("MA", "Mastercard Inc", "Financial Services", "USA", 565.0, [4, 5, 6, 5, 2]),
    ("COST", "Costco Wholesale Corp", "Consumer Defensive", "USA", 980.0, [3, 5, 6, 5, 2]),

    # Europa
    ("SAP.DE", "SAP SE", "Technology", "Europa", 265.0, [4, 5, 5, 5, 2]),
    ("MC.PA", "LVMH Moet Hennessy", "Consumer Cyclical", "Europa", 720.0, [4, 4, 6, 5, 3]),
    ("SIE.DE", "Siemens AG", "Industrials", "Europa", 215.0, [4, 4, 5, 5, 3]),
    ("ALV.DE", "Allianz SE", "Financial Services", "Europa", 325.0, [5, 4, 5, 5, 4]),
    ("TTE.PA", "TotalEnergies SE", "Energy", "Europa", 66.0, [5, 3, 5, 5, 5]),
    ("ENEL.MI", "Enel SpA", "Utilities", "Europa", 7.8, [5, 3, 4, 3, 5]),
    ("ISP.MI", "Intesa Sanpaolo SpA", "Financial Services", "Europa", 4.3, [5, 3, 5, 4, 5]),
    ("UCG.MI", "UniCredit SpA", "Financial Services", "Europa", 45.0, [5, 4, 5, 4, 4]),
    ("RACE.MI", "Ferrari NV", "Consumer Cyclical", "Europa", 465.0, [3, 5, 6, 5, 2]),
    ("LDO.MI", "Leonardo SpA", "Industrials", "Europa", 30.0, [4, 5, 5, 4, 3]),
    ("PRY.MI", "Prysmian SpA", "Industrials", "Europa", 72.0, [4, 5, 5, 4, 2]),
    ("STLAM.MI", "Stellantis NV", "Consumer Cyclical", "Europa", 14.5, [5, 3, 4, 4, 4]),
    ("RMS.PA", "Hermes International", "Consumer Cyclical", "Europa", 2350.0, [3, 5, 6, 6, 2]),
    ("OR.PA", "L'Oreal SA", "Consumer Defensive", "Europa", 390.0, [3, 4, 6, 5, 3]),
    ("IBE.MC", "Iberdrola SA", "Utilities", "Europa", 14.8, [4, 4, 4, 4, 4]),
    ("TRN.MI", "Terna SpA", "Utilities", "Europa", 8.4, [4, 3, 4, 3, 4]),
    ("SRG.MI", "Snam SpA", "Utilities", "Europa", 4.9, [5, 3, 4, 3, 5]),
]

EXTRA_EUROPE = [
    ("AIR.PA", "Airbus SE", "Industrials", "Europa"),
    ("SAN.PA", "Sanofi SA", "Healthcare", "Europa"),
    ("SU.PA", "Schneider Electric SE", "Industrials", "Europa"),
    ("BNP.PA", "BNP Paribas SA", "Financial Services", "Europa"),
    ("DTE.DE", "Deutsche Telekom AG", "Communication Services", "Europa"),
    ("MUV2.DE", "Munich Re", "Financial Services", "Europa"),
    ("ADS.DE", "Adidas AG", "Consumer Cyclical", "Europa"),
    ("MBG.DE", "Mercedes-Benz Group AG", "Consumer Cyclical", "Europa"),
    ("BMW.DE", "Bayerische Motoren Werke AG", "Consumer Cyclical", "Europa"),
    ("BAS.DE", "BASF SE", "Basic Materials", "Europa"),
    ("EN.PA", "Bouygues SA", "Industrials", "Europa"),
    ("CAP.PA", "Capgemini SE", "Technology", "Europa"),
    ("KER.PA", "Kering SA", "Consumer Cyclical", "Europa"),
    ("RI.PA", "Pernod Ricard SA", "Consumer Defensive", "Europa"),
    ("A2A.MI", "A2A SpA", "Utilities", "Europa"),
    ("UNI.MI", "Unipol Gruppo SpA", "Financial Services", "Europa"),
    ("G.MI", "Assicurazioni Generali SpA", "Financial Services", "Europa"),
    ("MB.MI", "Mediobanca SpA", "Financial Services", "Europa"),
    ("BMED.MI", "Banca Mediolanum SpA", "Financial Services", "Europa"),
    ("REC.MI", "Recordati SpA", "Healthcare", "Europa"),
    ("AMP.MI", "Amplifon SpA", "Healthcare", "Europa"),
    ("MONC.MI", "Moncler SpA", "Consumer Cyclical", "Europa"),
    ("BZU.MI", "Buzzi SpA", "Basic Materials", "Europa"),
    ("NEXI.MI", "Nexi SpA", "Financial Services", "Europa"),
]


def load_sec_cik_map():
    """Scarica la mappa ufficiale Ticker -> CIK dalla SEC (USA)."""
    url = "https://www.sec.gov/files/company_tickers.json"
    out = {}
    try:
        req = urllib.request.Request(url, headers=SEC_HEADERS)
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="ignore"))
        for _, row in data.items():
            tk = str(row.get("ticker") or "").strip().upper()
            cik = str(row.get("cik_str") or "").strip()
            if tk and cik:
                out[tk] = cik.zfill(10)
    except Exception:
        pass
    return out


def latest_sec_fact(us_gaap: dict, tags: list[str], unit: str = "USD"):
    for tag in tags:
        node = us_gaap.get(tag, {})
        entries = node.get("units", {}).get(unit, [])
        annuals = [e for e in entries if e.get("form") in ("10-K", "20-F", "40-F") and e.get("val") is not None]
        if annuals:
            annuals.sort(key=lambda x: x.get("end", ""))
            return float(annuals[-1]["val"])
    return None


def fetch_sec_fundamentals(cik: str):
    """Legge i bilanci ufficiali direttamente dalle API SEC EDGAR."""
    if not cik:
        return {}
    url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
    try:
        req = urllib.request.Request(url, headers=SEC_HEADERS)
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = json.loads(resp.read().decode("utf-8", errors="ignore"))
        gaap = raw.get("facts", {}).get("us-gaap", {})
        if not gaap:
            return {}

        net_inc = latest_sec_fact(gaap, ["NetIncomeLoss", "ProfitLoss"])
        rev = latest_sec_fact(gaap, ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet"])
        op_inc = latest_sec_fact(gaap, ["OperatingIncomeLoss"])
        ocf = latest_sec_fact(gaap, ["NetCashProvidedByUsedInOperatingActivities"])
        capex = latest_sec_fact(gaap, ["PaymentsToAcquirePropertyPlantAndEquipment"])
        equity = latest_sec_fact(gaap, ["StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"])
        shares = latest_sec_fact(gaap, ["CommonStockSharesOutstanding", "WeightedAverageNumberOfDilutedSharesOutstanding"], unit="shares")

        fcf = (ocf - abs(capex)) if (ocf is not None and capex is not None) else ocf
        margin = (net_inc / rev) if (net_inc is not None and rev and rev > 0) else None
        op_margin = (op_inc / rev) if (op_inc is not None and rev and rev > 0) else None
        roe = (net_inc / equity) if (net_inc is not None and equity and equity > 0) else None

        return {
            "netIncome": net_inc,
            "totalRevenue": rev,
            "freeCashflow": fcf,
            "profitMargin": margin,
            "operatingMargin": op_margin,
            "roe": roe,
            "_shares": shares,
        }
    except Exception:
        return {}


def fetch_nasdaq_listed_universe():
    url = "https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt"
    items = []
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8", errors="ignore")
        reader = csv.DictReader(io.StringIO(raw), delimiter="|")
        for row in reader:
            sym = (row.get("Symbol") or "").strip().upper()
            name = (row.get("Security Name") or "").strip()
            if not sym or (row.get("Test Issue") or "").strip().upper() == "Y" or (row.get("ETF") or "").strip().upper() == "Y":
                continue
            if not sym.isalpha() or len(sym) > 5:
                continue
            sec = "Semiconductors" if any(k in name.upper() for k in ("SEMICONDUCTOR", "SILICON", "MICROCHIP", "CHIP")) else (
                "Technology" if any(k in name.upper() for k in ("TECH", "SOFT", "CLOUD", "CYBER", "DATA")) else "Mercato"
            )
            items.append((sym, name[:70] or sym, sec, "USA", 0.0, [3, 4, 3, 4, 0]))
    except Exception:
        pass
    return items


def fetch_other_listed_universe():
    url = "https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt"
    items = []
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8", errors="ignore")
        reader = csv.DictReader(io.StringIO(raw), delimiter="|")
        for row in reader:
            sym = (row.get("ACT Symbol") or "").strip().upper()
            name = (row.get("Security Name") or "").strip()
            if not sym or (row.get("Test Issue") or "").strip().upper() == "Y" or (row.get("ETF") or "").strip().upper() == "Y":
                continue
            if not sym.isalpha() or len(sym) > 5:
                continue
            items.append((sym, name[:70] or sym, "Mercato", "USA", 0.0, [3, 4, 3, 4, 0]))
    except Exception:
        pass
    return items


def build_universe():
    merged = {}
    for tk, name, sec, mkt, dcf, s in CORE_TICKERS:
        merged[tk] = (tk, name, sec, mkt, dcf, s)
    for tk, name, sec, mkt in EXTRA_EUROPE:
        if tk not in merged:
            merged[tk] = (tk, name, sec, mkt, 0.0, [3, 4, 3, 4, 0])
    for item in fetch_nasdaq_listed_universe() + fetch_other_listed_universe():
        tk = item[0]
        if tk not in merged:
            merged[tk] = item
        if len(merged) >= MAX_TOTAL_STOCKS:
            break
    return list(merged.values())[:MAX_TOTAL_STOCKS]


def fetch_multi_source_fundamentals(ticker: str, px: float, cik_map: dict):
    """Combina Yahoo Finance + SEC EDGAR + calcolo matematico P/E di fallback."""
    yf_data = {}
    try:
        t = yf.Ticker(ticker)
        info = t.info or {}
        if info:
            yf_data = {
                "evEbitda": info.get("enterpriseToEbitda"),
                "trailingPE": info.get("trailingPE"),
                "forwardPE": info.get("forwardPE"),
                "netIncome": info.get("netIncomeToCommon"),
                "totalRevenue": info.get("totalRevenue"),
                "profitMargin": info.get("profitMargins"),
                "operatingMargin": info.get("operatingMargins"),
                "freeCashflow": info.get("freeCashflow"),
                "roe": info.get("returnOnEquity"),
                "debtToEquity": info.get("debtToEquity"),
                "revenueGrowth": info.get("revenueGrowth"),
                "targetMean": info.get("targetMeanPrice"),
            }
    except Exception:
        yf_data = {}

    sec_data = {}
    if "." not in ticker and ticker in cik_map:
        sec_data = fetch_sec_fundamentals(cik_map[ticker])

    merged = {}
    keys = ["evEbitda", "trailingPE", "forwardPE", "netIncome", "totalRevenue", "profitMargin", "operatingMargin", "freeCashflow", "roe", "debtToEquity", "revenueGrowth", "targetMean"]
    for k in keys:
        val = yf_data.get(k)
        if val is None:
            val = sec_data.get(k)
        merged[k] = val

    # Calcolo matematico P/E se manca ma abbiamo Utile Netto e azioni SEC
    if merged.get("trailingPE") is None and merged.get("forwardPE") is None:
        ni = merged.get("netIncome")
        sh = sec_data.get("_shares")
        if ni and ni > 0 and sh and sh > 0 and px > 0:
            merged["trailingPE"] = round((px * sh) / ni, 2)

    return merged if any(v is not None for v in merged.values()) else None


def main():
    prev_map = {}
    if OUT_FILE.exists():
        try:
            old_data = json.loads(OUT_FILE.read_text(encoding="utf-8"))
            for item in old_data.get("azioni", []):
                if item.get("t"):
                    prev_map[item["t"]] = item
        except Exception:
            prev_map = {}

    cik_map = load_sec_cik_map()
    universe = build_universe()
    symbols = [x[0] for x in universe]

    quotes_map = {}
    batch_size = 250
    for i in range(0, len(symbols), batch_size):
        chunk = symbols[i : i + batch_size]
        try:
            df = yf.download(
                tickers=chunk,
                period="1y",
                interval="1d",
                group_by="ticker",
                auto_adjust=True,
                threads=True,
                progress=False,
            )
            if df is None or df.empty:
                continue
            for sym in chunk:
                try:
                    sub = df[sym] if len(chunk) > 1 and sym in df.columns.get_level_values(0) else df
                    if sub is None or sub.empty or "Close" not in sub:
                        continue
                    closes = sub["Close"].dropna()
                    if closes.empty:
                        continue
                    px = float(closes.iloc[-1])
                    if px <= 0:
                        continue
                    lows = sub["Low"].dropna() if "Low" in sub else closes
                    highs = sub["High"].dropna() if "High" in sub else closes
                    low_s = min(float(lows.min()), px) if not lows.empty else px
                    high_s = max(float(highs.max()), px) if not highs.empty else px
                    dmin = round(((px - low_s) / low_s) * 100, 1) if low_s > 0 else 0.0
                    smax = round(((high_s - px) / high_s) * 100, 1) if high_s > 0 else 0.0
                    quotes_map[sym] = {"p": round(px, 2), "dmin": dmin, "smax": smax}
                except Exception:
                    continue
        except Exception:
            continue

    core_syms = [x[0] for x in CORE_TICKERS]
    incomplete_fund = [
        s for s in symbols
        if not prev_map.get(s, {}).get("fund") or prev_map.get(s, {}).get("fund", {}).get("netIncome") is None
    ]
    to_enrich = []
    seen_enrich = set()
    for s in core_syms + incomplete_fund:
        if s not in seen_enrich and len(to_enrich) < FUNDAMENTALS_PER_RUN:
            seen_enrich.add(s)
            to_enrich.append(s)

    enriched_fund = {}
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = {}
        for sym in to_enrich:
            px_val = quotes_map.get(sym, {}).get("p") or float(prev_map.get(sym, {}).get("p") or 0.0)
            futs[ex.submit(fetch_multi_source_fundamentals, sym, px_val, cik_map)] = sym
        for fut in as_completed(futs):
            sym = futs[fut]
            fd = fut.result()
            if fd:
                enriched_fund[sym] = fd

    results = []
    for tk, name, sec, market, dcf, scores in universe:
        prev = prev_map.get(tk, {})
        default_cur = "EUR" if market == "Europa" else "USD"
        q = quotes_map.get(tk)

        if q:
            px = q["p"]
            dmin = q["dmin"]
            smax = q["smax"]
        else:
            px = float(prev.get("p") or dcf or 0.0)
            dmin = float(prev.get("dmin") or 0.0)
            smax = float(prev.get("smax") or 0.0)

        if px <= 0:
            continue

        cur = str(prev.get("cur") or default_cur)
        dcf_val = float(dcf or prev.get("dcf") or 0.0)
        up = round(((dcf_val - px) / px) * 100, 1) if (dcf_val > 0 and px > 0) else 0.0
        fund_val = enriched_fund.get(tk) or prev.get("fund") or {}

        results.append({
            "t": tk,
            "n": prev.get("n") or name,
            "sec": prev.get("sec") if prev.get("sec") not in (None, "", "Mercato") else sec,
            "m": market,
            "p": px,
            "cur": cur,
            "dcf": dcf_val,
            "up": up,
            "dmin": dmin,
            "smax": smax,
            "s": prev.get("s") or scores,
            "chk": prev.get("chk") or {},
            "fund": fund_val,
        })

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "azioni": results,
    }
    OUT_FILE.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Salvati {len(results)} titoli in {OUT_FILE} (multi-fonte SEC+Yahoo su {len(enriched_fund)} titoli)")


if __name__ == "__main__":
    main()
