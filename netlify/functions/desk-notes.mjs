// GET /api/desk-notes: the Desk's private notes (assessment and leads being checked), for signed-in
// users with the "desk" role only. The notes live in Netlify Blobs (store "desk"), never in the public repo.
import { getStore } from '@netlify/blobs';
import { getUser } from '@netlify/identity';

export default async () => {
  let user = null;
  try { user = await getUser(); } catch (e) {}
  if (!user || !(user.roles || []).includes('desk')) {
    return Response.json({ error: 'Sign in with an invited account.' }, { status: 401, headers: { 'Cache-Control': 'no-store' } });
  }
  const store = getStore('desk');
  const [assessment, leads] = await Promise.all([store.get('assessment', { type: 'json' }), store.get('leads', { type: 'json' })]);
  return Response.json({ assessment: assessment || null, leads: leads || null }, { headers: { 'Cache-Control': 'private, no-store' } });
};

export const config = { path: '/api/desk-notes' };
