/**
 * WorthItGoods click tracker — Cloudflare Pages Function.
 * Handles /go/asin/:asin — records click to chipradar (wig_clicks), redirects to Amazon.
 *
 * Usage: /go/asin/B08LVJ87M6?src=homepage → amazon.com/dp/B08LVJ87M6?tag=worthitgoods-20
 * v4.97 (owner 2026-12-02): optional ?src= tag (homepage|blog|comparison|made-in-usa|email…)
 * is forwarded to the click log ONLY — never appended to the Amazon redirect.
 */

const ALLOWED_SRC = new Set(["homepage", "blog", "comparison", "made-in-usa", "email", "digest", "social"]);

export async function onRequest(context) {
  const { request, params } = context;
  const asin = params.asin;
  const tag = "worthitgoods-20";
  const referrer = request.headers.get("Referer") || "";
  const rawSrc = (new URL(request.url).searchParams.get("src") || "").toLowerCase();
  const src = ALLOWED_SRC.has(rawSrc) ? rawSrc : null;

  const redirectUrl = `https://www.amazon.com/dp/${asin}?tag=${tag}`;

  // Log click to chipradar (internal analytics — zero external deps)
  context.waitUntil(
    fetch("https://chipradar.io/api/worthitgoods/click", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ asin: asin, referrer: referrer, src: src }),
    }).catch(() => {})
  );

  return Response.redirect(redirectUrl, 301);
}
