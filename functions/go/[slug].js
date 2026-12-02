/**
 * WorthItGoods legacy click shim (added 2026-11-24).
 * Old emails/newsletters (Aug-Oct 2026, Worker era) link /go/{slug}?asin=B0XXXX.
 * The replacement Pages Function only matches /go/asin/:asin — this keeps the
 * query form alive: valid asin -> 301 tagged Amazon, anything else -> home.
 * v4.97: optional &src= forwarded to the click log only, never to Amazon.
 */

const ALLOWED_SRC = new Set(["homepage", "blog", "comparison", "made-in-usa", "email", "digest", "social"]);

export async function onRequest(context) {
  const { request } = context;
  const url = new URL(request.url);
  const asin = (url.searchParams.get("asin") || "").trim().toUpperCase();
  const rawSrc = (url.searchParams.get("src") || "").toLowerCase();
  const src = ALLOWED_SRC.has(rawSrc) ? rawSrc : null;
  const tag = "worthitgoods-20";
  let target = "https://www.worthitgoods.com/";
  let status = 302;
  if (/^[A-Z0-9]{10}$/.test(asin)) {
    target = `https://www.amazon.com/dp/${asin}?tag=${tag}&linkCode=ll1&language=en_US&ref_=as_li_ss_tl`;
    status = 301;
    context.waitUntil(
      fetch("https://chipradar.io/api/worthitgoods/click", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ asin: asin, referrer: request.headers.get("Referer") || "", src: src }),
      }).catch(() => {})
    );
  }
  return Response.redirect(target, status);
}
