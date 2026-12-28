// Source for assets/login.js. Build with: npm run build:login
import { login, logout, getUser, handleAuthCallback, acceptInvite, refreshSession, requestPasswordRecovery, updateUser } from '@netlify/identity';

const ROLE = 'desk';
const $ = (id) => document.getElementById(id);
const show = (id, on) => { const e = $(id); if (e) e.hidden = !on; };
const say = (msg, bad) => { const e = $('bf-msg'); e.textContent = msg || ''; e.classList.toggle('bad', !!bad); if (msg) e.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); };
const goTab = () => {};

let mode = 'login', token = null;
function setMode(m) {
  mode = m;
  $('bf-title').textContent = { login: 'Sign in', invite: 'Accept your invitation', recover: 'Choose a new password' }[m];
  $('bf-submit').textContent = { login: 'Sign in', invite: 'Create my access', recover: 'Save password' }[m];
  show('bf-email-row', m === 'login'); show('bf-forgot', m === 'login');
  // A hidden field that is still "required" makes the browser silently refuse to submit the form,
  // so the email box is switched off whenever it is hidden (invite and recovery modes).
  $('bf-email').required = m === 'login'; $('bf-email').disabled = m !== 'login';
  $('bf-pass').autocomplete = m === 'login' ? 'current-password' : 'new-password';
}

async function render() {
  let u = null;
  try { u = await getUser(); } catch (e) {}
  const ok = !!(u && (u.roles || []).includes(ROLE));
  // A recovery link signs the person in, but they still need the form to choose their new password.
  const needForm = !u || mode === 'recover';
  show('bf-form', needForm); show('bf-in', !!u && !needForm);
  if (u) {
    $('bf-who').textContent = u.email || 'you';
    show('bf-open', ok); show('bf-noaccess', !ok);
  }
}

async function main() {
  if (!$('bf-form')) return;
  setMode('login');
  const kind = /recovery_token=/.test(location.hash) ? 'recovery' : /invite_token=/.test(location.hash) ? 'invite' : /confirmation_token=/.test(location.hash) ? 'confirm' : '';
  try {
    const r = await handleAuthCallback();
    if (r) {
      history.replaceState(null, '', location.pathname); goTab();
      if (r.type === 'invite' && r.token) { token = r.token; setMode('invite'); say('Welcome. Pick a password (12+ characters) to finish setting up your access.'); }
      else if (r.type === 'recovery') { setMode('recover'); say('Choose a new password.'); }
      else say('Signed in.');
    }
  } catch (e) {
    // A failed link keeps its token in the address bar, so every reload retried the same dead token. Drop it.
    history.replaceState(null, '', location.pathname); goTab();
    say(kind === 'recovery'
      ? 'That reset link has already been used, or a newer one has been sent since. Open the most recent reset email, or type your email below and press "Forgot password" for a fresh link.'
      : kind === 'invite'
        ? 'That invitation link has already been used. If you never chose a password, type your email below and press "Forgot password" to set one.'
        : 'That link is invalid or has expired. Ask Diego for a new one.', true);
  }
  // Sessions last an hour. Refresh an expiring or expired one so the nf_jwt cookie that unlocks
  // /desk/ is current; otherwise the page says "signed in" while the Desk keeps bouncing back here.
  try { await refreshSession(); } catch (e) {}
  if (new URLSearchParams(location.search).has('locked')) { goTab(); say('The Desk is restricted. Sign in with an invited account.', true); }
  await render();

  $('bf-form').addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const pw = $('bf-pass').value;
    $('bf-submit').disabled = true; say('Working…');
    try {
      if (mode === 'invite') {
        if (pw.length < 12) throw new Error('Use at least 12 characters.');
        const nu = await acceptInvite(token, pw);
        // acceptInvite leaves no nf_jwt cookie, so getUser() would report "signed out" and the
        // /desk/ role check would fail. Signing in with the new password sets the cookie and
        // returns a token that carries the Desk role added by identity-signup.
        await login(nu.email, pw);
      } else if (mode === 'recover') {
        if (pw.length < 12) throw new Error('Use at least 12 characters.');
        const u = await getUser(); if (!u) throw new Error('Recovery link expired.');
        await updateUser({ password: pw });
      } else {
        await login($('bf-email').value.trim(), pw);
      }
      const done = mode === 'invite' ? 'You\u2019re in. Your access is ready.' : mode === 'recover' ? 'Password saved.' : '';
      $('bf-pass').value = ''; setMode('login'); say(done); await render();
    } catch (e) {
      say(e && e.status === 429 ? 'Too many attempts. Wait 15 minutes and try again.' : (e && e.message && mode !== 'login' ? e.message : 'Sign-in failed. Check your email and password.'), true);
    } finally { $('bf-submit').disabled = false; }
  });
  $('bf-forgot').addEventListener('click', async () => {
    const em = $('bf-email').value.trim();
    if (!em) { say('Type your email first, then press "Forgot password".', true); return; }
    try { await requestPasswordRecovery(em); say('If that address has access, a reset link is on its way.'); }
    catch (e) { say(e && e.status === 429 ? 'A reset email was sent recently. Check your inbox or wait 15 minutes.' : 'If that address has access, a reset link is on its way.'); }
  });
  $('bf-out').addEventListener('click', async () => { try { await logout(); } catch (e) {} say('Signed out.'); await render(); });
}
main();
