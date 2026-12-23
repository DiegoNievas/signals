// Netlify Identity event: runs when someone finishes signing up.
// Only people Diego invited get the "desk" role that unlocks /desk/. Anyone who signs up any other
// way (if registration were ever left open) gets no role, so the Desk stays closed to them.
// Remove access by deleting the user (or the role) in the Netlify Identity dashboard.
export const handler = async (event) => {
  let user = {};
  try { user = JSON.parse(event.body || '{}').user || {}; } catch (e) {}
  const meta = user.app_metadata || {};
  const roles = new Set(meta.roles || []);
  if (user.invited_at) roles.add('desk');
  return { statusCode: 200, body: JSON.stringify({ app_metadata: { ...meta, roles: [...roles] } }) };
};
