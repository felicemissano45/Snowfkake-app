export default async function handler(req, res) {
  res.setHeader("Access-Control-Allow-Origin", "*");
  res.setHeader("Access-Control-Allow-Methods", "GET, OPTIONS");
  res.setHeader("Cache-Control", "s-maxage=60, stale-while-revalidate=300");

  if (req.method === "OPTIONS") {
    return res.status(200).end();
  }

  const q = String(req.query.q || req.query.symbol || "").trim();
  if (!q) {
    return res.status(200).json({ news: [] });
  }

  const headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept": "application/json,text/plain,*/*"
  };

  try {
    const url = `https://query1.finance.yahoo.com/v1/finance/search?q=${encodeURIComponent(q)}&quotesCount=2&newsCount=6&listsCount=0`;
    const r = await fetch(url, { headers });
    if (!r.ok) return res.status(200).json({ news: [] });
    const data = await r.json();
    const rawNews = Array.isArray(data?.news) ? data.news : [];

    const news = rawNews.slice(0, 5).map((item) => ({
      title: String(item?.title || "").trim(),
      publisher: String(item?.publisher || "").trim(),
      link: String(item?.link || "").trim(),
      time: Number(item?.providerPublishTime || 0)
    })).filter((n) => n.title);

    return res.status(200).json({ news });
  } catch (_) {
    return res.status(200).json({ news: [] });
  }
}
