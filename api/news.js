export default async function handler(req, res) {
  res.setHeader("Access-Control-Allow-Origin", "*");
  res.setHeader("Access-Control-Allow-Methods", "GET, OPTIONS");
  res.setHeader("Cache-Control", "s-maxage=60, stale-while-revalidate=300");

  if (req.method === "OPTIONS") {
    return res.status(200).end();
  }

  const q = String(req.query.q || req.query.symbol || "").trim();
  if (!q) {
    return res.status(200).json({ news: [], updatedAt: Date.now() });
  }

  const headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept": "application/json,text/plain,application/xml,text/xml,*/*"
  };

  async function fetchYahooNews(queryStr) {
    try {
      const url = `https://query1.finance.yahoo.com/v1/finance/search?q=${encodeURIComponent(queryStr)}&quotesCount=2&newsCount=8&listsCount=0`;
      const r = await fetch(url, { headers });
      if (!r.ok) return [];
      const data = await r.json();
      const rawNews = Array.isArray(data?.news) ? data.news : [];
      return rawNews.map((item) => ({
        title: String(item?.title || "").trim(),
        publisher: String(item?.publisher || "Yahoo Finance").trim(),
        link: String(item?.link || "").trim(),
        time: Number(item?.providerPublishTime || 0)
      }));
    } catch (_) {
      return [];
    }
  }

  async function fetchGoogleRss(queryStr, suffix = "stock", hl = "en-US", gl = "US", ceid = "US:en") {
    try {
      const rssUrl = `https://news.google.com/rss/search?q=${encodeURIComponent(`${queryStr} ${suffix}`)}&hl=${hl}&gl=${gl}&ceid=${ceid}`;
      const r = await fetch(rssUrl, { headers });
      if (!r.ok) return [];
      const xml = await r.text();
      const items = [...xml.matchAll(/<item>([\s\S]*?)<\/item>/g)];
      return items.slice(0, 8).map((m) => {
        const block = m[1];
        const rawTitle = (block.match(/<title><!\[CDATA\[([\s\S]*?)\]\]><\/title>|<title>([\s\S]*?)<\/title>/) || [])[1] || (block.match(/<title>([\s\S]*?)<\/title>/) || [])[1] || "";
        const link = (block.match(/<link>([\s\S]*?)<\/link>/) || [])[1] || "";
        const pubDate = (block.match(/<pubDate>([\s\S]*?)<\/pubDate>/) || [])[1] || "";
        const sourceMatch = block.match(/<source[^>]*>([\s\S]*?)<\/source>/);
        const cleanTitle = rawTitle.replace(/&amp;/g, "&").replace(/&quot;/g, '"').replace(/&#39;/g, "'").trim();
        const publisher = sourceMatch ? sourceMatch[1].replace(/<!\[CDATA\[|\]\]>/g, "").trim() : "Google News";
        const ts = pubDate ? Math.floor(new Date(pubDate).getTime() / 1000) : 0;
        return {
          title: cleanTitle,
          publisher,
          link: link.trim(),
          time: Number.isFinite(ts) && ts > 0 ? ts : 0
        };
      });
    } catch (_) {
      return [];
    }
  }

  try {
    const [yh, gStockEn, gMarketEn, gIt] = await Promise.all([
      fetchYahooNews(q),
      fetchGoogleRss(q, "stock", "en-US", "US", "US:en"),
      fetchGoogleRss(q, "earnings OR guidance OR analyst", "en-US", "US", "US:en"),
      fetchGoogleRss(q, "azioni OR borsa", "it", "IT", "IT:it")
    ]);

    const merged = [...yh, ...gStockEn, ...gMarketEn, ...gIt].filter((n) => n.title && n.title.length > 4);
    const seen = new Set();
    const deduped = [];

    for (const item of merged) {
      const key = item.title.toLowerCase().replace(/[^a-z0-9]+/g, " ").trim().slice(0, 70);
      if (!key || seen.has(key)) continue;
      seen.add(key);
      deduped.push(item);
    }

    deduped.sort((a, b) => (b.time || 0) - (a.time || 0));

    return res.status(200).json({ news: deduped.slice(0, 8), updatedAt: Date.now() });
  } catch (_) {
    return res.status(200).json({ news: [], updatedAt: Date.now() });
  }
}
