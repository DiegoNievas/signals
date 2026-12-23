// GET /api/source/:key — reads one of a fixed list of public pages whose bot protection refuses GitHub's servers,
// so the collector can read them. It fetches only these addresses, returns the page unchanged as plain text
// (never rendered as HTML on this site), and Netlify's CDN keeps each copy for 30 minutes.
const SOURCES = {
  'mbie-fuel': 'https://www.mbie.govt.nz/building-and-energy/energy-and-natural-resources/energy-generation-and-markets/liquid-fuel-market/fuel-supply-disruption-response/fuel-stock-and-shipping-updates',
  'ncsc-alerts': 'https://www.ncsc.govt.nz/alerts/',
};
const UA = 'signals.diegonievas.com collector (+https://signals.diegonievas.com)';

export default async (req, context) => {
  const url = SOURCES[context.params.key];
  if (!url) return new Response('Not found', { status: 404, headers: { 'Cache-Control': 'no-store' } });
  let r;
  try {
    r = await fetch(url, { headers: { 'User-Agent': UA, Accept: 'text/html' }, redirect: 'follow', signal: AbortSignal.timeout(20000) });
  } catch (e) {
    return new Response('Source unreachable', { status: 502, headers: { 'Cache-Control': 'no-store' } });
  }
  const body = await r.text();
  return new Response(body, {
    status: r.ok ? 200 : 502,
    headers: {
      'Content-Type': 'text/plain; charset=utf-8',
      'X-Source-Url': url,
      'X-Source-Status': String(r.status),
      'Cache-Control': 'no-store',
      'Netlify-CDN-Cache-Control': r.ok ? 'public, s-maxage=1800' : 'no-store',
    },
  });
};

export const config = { path: '/api/source/:key' };
