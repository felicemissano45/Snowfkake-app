export default async function handler(req, res) {
  res.setHeader("Access-Control-Allow-Origin", "*");
  res.setHeader("Access-Control-Allow-Methods", "GET, OPTIONS");
  res.setHeader("Cache-Control", "s-maxage=30, stale-while-revalidate=120");

  if (req.method === "OPTIONS") {
    return res.status(200).end();
  }

  const q = String(req.query.q || "").trim();
  if (!q) {
    return res.status(200).json({ results: [] });
  }

  const headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept": "application/json,text/plain,*/*",
    "Accept-Language": "en-US,en;q=0.9,it;q=0.8"
  };

  const candidates = [];
  const seen = new Set();

  function addCandidate(symbol, name = "", sector = "", exchange = "") {
    const sym = String(symbol || "").trim().toUpperCase();
    if (!sym || seen.has(sym)) return;
    if (sym.endsWith(".SS") || sym.endsWith(".SZ") || sym.endsWith(".HK")) return;
    seen.add(sym);
    candidates.push({ symbol: sym, name, sector, exchange });
  }

  if (/^[A-Za-z0-9.\-]{1,12}$/.test(q)) {
    const base = q.toUpperCase().replace(/\s+/g, "");
    if (base.includes(".")) {
      addCandidate(base);
    } else {
      addCandidate(base);
      addCandidate(`${base}.MI`);
      addCandidate(`${base}.DE`);
      addCandidate(`${base}.PA`);
      addCandidate(`${base}.AS`);
      addCandidate(`${base}.MC`);
      addCandidate(`${base}.L`);
    }
  }

  try {
    const searchUrl = `https://query1.finance.yahoo.com/v1/finance/search?q=${encodeURIComponent(q)}&quotesCount=14&newsCount=0&listsCount=0`;
    const r = await fetch(searchUrl, { headers });
    if (r.ok) {
      const data = await r.json();
      const quotes = Array.isArray(data?.quotes) ? data.quotes : [];
      for (const item of quotes) {
        if (item?.quoteType && item.quoteType !== "EQUITY" && item.quoteType !== "ETF") continue;
        addCandidate(
          item?.symbol,
          item?.shortname || item?.longname || item?.symbol,
          item?.sector || item?.industry || (item?.quoteType === "ETF" ? "ETF" : "Mercato"),
          item?.exchDisp || item?.exchange || ""
        );
      }
    }
  } catch (_) {}

  if (candidates.length < 3) {
    try {
      const nasUrl = `https://api.nasdaq.com/api/autocomplete/djia?search=${encodeURIComponent(q)}`;
      const nr = await fetch(nasUrl, { headers });
      if (nr.ok) {
        const ndata = await nr.json();
        const rows = Array.isArray(ndata?.data) ? ndata.data : [];
        for (const row of rows.slice(0, 8)) {
          addCandidate(row?.symbol, row?.name || row?.symbol, "Mercato", "NASDAQ");
        }
      }
    } catch (_) {}
  }

  const toFetch = candidates.slice(0, 8);
  const fetched = await Promise.all(
    toFetch.map(async (c) => {
      try {
        const chartUrl = `https://query1.finance.yahoo.com/v8/finance/chart/${encodeURIComponent(c.symbol)}?range=1d&interval=5m`;
        const cr = await fetch(chartUrl, { headers });
        if (!cr.ok) return null;
        const cjson = await cr.json();
        const meta = cjson?.chart?.result?.[0]?.meta;
        const px = Number(meta?.regularMarketPrice || meta?.chartPreviousClose || 0);
        if (!(px > 0)) return null;

        const isEu = /\.(MI|AS|PA|DE|MC|SW|L)$/i.test(c.symbol);
        const l52 = Number(meta?.fiftyTwoWeekLow || px);
        const h52 = Number(meta?.fiftyTwoWeekHigh || px);
        const lowSafe = Math.min(l52 > 0 ? l52 : px, px);
        const highSafe = Math.max(h52 > 0 ? h52 : px, px);
        const dmin = lowSafe > 0 ? Number((((px - lowSafe) / lowSafe) * 100).toFixed(1)) : 0;
        const smax = highSafe > 0 ? Number((((highSafe - px) / highSafe) * 100).toFixed(1)) : 0;

        return {
          t: c.symbol,
          n: c.name || meta?.shortName || meta?.longName || c.symbol,
          sec: c.sector || "Mercato",
          m: isEu ? "Europa" : "USA",
          p: Number(px.toFixed(2)),
          cur: meta?.currency || (isEu ? "EUR" : "USD"),
          dcf: 0,
          up: 0,
          dmin,
          smax,
          s: [3, 4, 3, 4, 0],
          chk: {}
        };
      } catch (_) {
        return null;
      }
    })
  );

  return res.status(200).json({ results: fetched.filter(Boolean) });
}
