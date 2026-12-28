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
  // A bot-protection challenge page is not the source: report it as a failure, never cache it.
  const challenged = /_Incapsula_Resource|cf-chl-|captcha/i.test(body.slice(0, 4000)) && body.length < 20000;
  const ok = r.ok && !challenged;
  return new Response(ok ? body : (challenged ? 'The source served a bot-protection challenge instead of the page' : body), {
    status: ok ? 200 : 502,
    headers: {
      'Content-Type': 'text/plain; charset=utf-8',
      'X-Source-Url': url,
      'X-Source-Status': challenged ? 'challenge' : String(r.status),
      'Cache-Control': 'no-store',
      'Netlify-CDN-Cache-Control': ok ? 'public, s-maxage=1800' : 'no-store',
    },
  });
};

export const config = { path: '/api/source/:key' };
