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
# Quanti ticker aggiornare in profondità (trimestrali, P/E, EBITDA, Utile Netto) a ogni esecuzione
DEEP_ENRICH_PER_RUN = 350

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

    # USA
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


def latest_sec_quarterly(us_gaap: dict, tags: list[str], unit: str = "USD"):
    for tag in tags:
        node = us_gaap.get(tag, {})
        entries = node.get("units", {}).get(unit, [])
        q_entries = [e for e in entries if e.get("form") == "10-Q" and e.get("val") is not None]
        if q_entries:
            q_entries.sort(key=lambda x: x.get("end", ""))
            last = q_entries[-1]
            return float(last["val"]), str(last.get("end") or "")[:10]
    return None, None


def fetch_sec_quarterly(cik: str):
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

        q_ni, q_date_ni = latest_sec_quarterly(gaap, ["NetIncomeLoss", "ProfitLoss"])
        q_rev, q_date_rev = latest_sec_quarterly(
            gaap, ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet"]
        )
        q_op, _ = latest_sec_quarterly(gaap, ["OperatingIncomeLoss"])
        q_da, _ = latest_sec_quarterly(gaap, ["DepreciationDepletionAndAmortization"])
        q_ocf, _ = latest_sec_quarterly(gaap, ["NetCashProvidedByUsedInOperatingActivities"])
        q_capex, _ = latest_sec_quarterly(gaap, ["PaymentsToAcquirePropertyPlantAndEquipment"])
        q_eq, _ = latest_sec_quarterly(
            gaap, ["StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"]
        )
        q_sh, _ = latest_sec_quarterly(
            gaap, ["CommonStockSharesOutstanding", "WeightedAverageNumberOfDilutedSharesOutstanding"], unit="shares"
        )

        q_ebitda = None
        if q_op is not None:
            q_ebitda = q_op + (abs(q_da) if q_da is not None else 0.0)

        q_fcf = (q_ocf - abs(q_capex)) if (q_ocf is not None and q_capex is not None) else q_ocf
        q_margin = (q_ni / q_rev) if (q_ni is not None and q_rev and q_rev != 0) else None
        q_roe = (q_ni / q_eq) if (q_ni is not None and q_eq and q_eq > 0) else None

        return {
            "quarter": q_date_ni or q_date_rev,
            "netIncome": q_ni,
            "ebitda": q_ebitda,
            "totalRevenue": q_rev,
            "freeCashflow": q_fcf,
            "profitMargin": q_margin,
            "roe": q_roe,
            "_shares": q_sh,
        }
    except Exception:
        return {}


def _latest_q_series(df, row_names):
    """Restituisce (valore_piu_recente, data_trimestre, lista_ultimi_4_trimestri)."""
    if df is None or getattr(df, "empty", True):
        return None, None, []
    cols = list(df.columns)
    for r_name in row_names:
        if r_name in df.index:
            series = df.loc[r_name]
            vals = []
            for col in cols:
                v = series.get(col)
                if v is not None and v == v:
                    try:
                        vals.append((str(col)[:10], float(v)))
                    except Exception:
                        pass
            if vals:
                return vals[0][1], vals[0][0], vals[:4]
    return None, None, []


def fetch_latest_quarterly_data(ticker: str, px: float, cik_map: dict):
    """Recupera ultime trimestrali + P/E + EBITDA + Utile Netto, aggiornando anche titoli nuovi."""
    q_date = None
    q_ni = None
    q_rev = None
    q_ebitda = None
    q_fcf = None
    q_margin = None
    q_roe = None
    pe_val = None
    ev_ebitda_val = None
    q_history = []

    try:
        t = yf.Ticker(ticker)
        info = t.info or {}
        if info:
            pe_val = info.get("trailingPE") or info.get("forwardPE")
            ev_ebitda_val = info.get("enterpriseToEbitda")
            q_roe = info.get("returnOnEquity")

        q_inc = getattr(t, "quarterly_income_stmt", None)
        q_cf = getattr(t, "quarterly_cashflow", None)
        q_bs = getattr(t, "quarterly_balance_sheet", None)

        q_ni, d_ni, ni_list = _latest_q_series(
            q_inc, ["Net Income", "Net Income Common Stockholders", "Diluted NI Availto Com Stockholders"]
        )
        q_rev, d_rev, _ = _latest_q_series(q_inc, ["Total Revenue", "Operating Revenue"])
        q_ebitda, d_eb, _ = _latest_q_series(q_inc, ["EBITDA", "Normalized EBITDA"])

        if q_ebitda is None:
            q_op, d_op, _ = _latest_q_series(q_inc, ["Operating Income", "EBIT"])
            q_da, _, _ = _latest_q_series(q_inc, ["Reconciled Depreciation", "Depreciation And Amortization"])
            if q_op is not None:
                q_ebitda = q_op + (abs(q_da) if q_da is not None else 0.0)
                d_eb = d_eb or d_op

        q_ocf, _, _ = _latest_q_series(
            q_cf, ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"]
        )
        q_capex, _, _ = _latest_q_series(q_cf, ["Capital Expenditure", "Cap Ex"])
        if q_ocf is not None:
            q_fcf = (q_ocf - abs(q_capex)) if q_capex is not None else q_ocf

        q_eq, _, _ = _latest_q_series(
            q_bs, ["Stockholders Equity", "Total Equity Gross Minority Interest", "Common Stock Equity"]
        )
        if q_ni is not None and q_eq and q_eq > 0:
            q_roe = round(q_ni / q_eq, 4)

        if q_ni is not None and q_rev and q_rev != 0:
            q_margin = round(q_ni / q_rev, 4)

        q_date = d_ni or d_rev or d_eb
        q_history = [{"quarter": dt, "netIncome": val} for dt, val in ni_list]

        # Se manca P/E ma abbiamo utili trimestrali e azioni in circolazione, stima P/E annualizzato (4 trimestri)
        if pe_val is None and ni_list and px and px > 0:
            shares = info.get("sharesOutstanding") or info.get("impliedSharesOutstanding")
            ttm_ni = sum(x[1] for x in ni_list[:4])
            if shares and shares > 0 and ttm_ni > 0:
                pe_val = round((px * float(shares)) / float(ttm_ni), 2)
    except Exception:
        pass

    # Fallback / completamento con SEC EDGAR (10-Q trimestrali ufficiali USA)
    if "." not in ticker and ticker in cik_map:
        sec = fetch_sec_quarterly(cik_map[ticker])
        if sec:
            if not q_date:
                q_date = sec.get("quarter")
            if q_ni is None:
                q_ni = sec.get("netIncome")
            if q_ebitda is None:
                q_ebitda = sec.get("ebitda")
            if q_rev is None:
                q_rev = sec.get("totalRevenue")
            if q_fcf is None:
                q_fcf = sec.get("freeCashflow")
            if q_margin is None:
                q_margin = sec.get("profitMargin")
            if q_roe is None:
                q_roe = sec.get("roe")
            if pe_val is None and q_ni and q_ni > 0 and sec.get("_shares") and px and px > 0:
                pe_val = round((px * float(sec["_shares"])) / (float(q_ni) * 4.0), 2)

    out = {
        "quarter": q_date,
        "pe": pe_val,
        "trailingPE": pe_val,
        "ebitda": q_ebitda,
        "evEbitda": ev_ebitda_val,
        "netIncome": q_ni,
        "totalRevenue": q_rev,
        "freeCashflow": q_fcf,
        "profitMargin": q_margin,
        "roe": q_roe,
        "quarterlyHistory": q_history,
    }
    return out if any(v is not None and v != [] for v in out.values()) else None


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

    # Aggiorna prezzi e range 52w per tutti i titoli (inclusi i nuovi)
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

    # Priorità assoluta: 1) Titoli nuovi mai visti o senza trimestrale/EBITDA/PE, 2) CORE_TICKERS, 3) rotazione sugli altri
    new_or_incomplete = [
        s for s in symbols
        if s not in prev_map
        or not prev_map[s].get("fund")
        or prev_map[s]["fund"].get("netIncome") is None
        or prev_map[s]["fund"].get("ebitda") is None
        or prev_map[s]["fund"].get("pe") is None
    ]
    core_syms = [x[0] for x in CORE_TICKERS]

    # Rotazione deterministica in base all'ora/giorno così anche i titoli già popolati si aggiornano sulle nuove trimestrali
    day_seed = int(datetime.now(timezone.utc).timestamp() // 3600)
    offset = (day_seed * DEEP_ENRICH_PER_RUN) % max(1, len(symbols))
    rotated = symbols[offset:] + symbols[:offset]

    to_enrich = []
    seen_enrich = set()
    for s in new_or_incomplete + core_syms + rotated:
        if s not in seen_enrich and len(to_enrich) < DEEP_ENRICH_PER_RUN:
            seen_enrich.add(s)
            to_enrich.append(s)

    enriched_fund = {}
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = {}
        for sym in to_enrich:
            px_val = quotes_map.get(sym, {}).get("p") or float(prev_map.get(sym, {}).get("p") or 0.0)
            futs[ex.submit(fetch_latest_quarterly_data, sym, px_val, cik_map)] = sym
        for fut in as_completed(futs):
            sym = futs[fut]
            fd = fut.result()
            if fd:
                prev_fd = prev_map.get(sym, {}).get("fund") or {}
                merged_fd = dict(prev_fd)
                for k, v in fd.items():
                    if v is not None and v != []:
                        merged_fd[k] = v
                enriched_fund[sym] = merged_fd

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
            "n": name or prev.get("n") or tk,
            "sec": sec if sec not in (None, "", "Mercato") else (prev.get("sec") or "Mercato"),
            "m": market,
            "p": px,
            "cur": cur,
            "dcf": dcf_val,
            "up": up,
            "dmin": dmin,
            "smax": smax,
            "s": scores or prev.get("s") or [3, 4, 3, 4, 0],
            "chk": prev.get("chk") or {},
            "fund": fund_val,
        })

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "azioni": results,
    }
    OUT_FILE.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Salvati {len(results)} titoli in {OUT_FILE} (trimestrali/P/EBITDA/Utile aggiornati su {len(enriched_fund)} titoli)")


if __name__ == "__main__":
    main()
