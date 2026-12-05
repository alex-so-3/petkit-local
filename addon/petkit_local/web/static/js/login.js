// The sign-in page. The token goes in the request body, never in a URL.
const form = document.getElementById('login');
const msg = document.getElementById('msg');
const BASE = location.pathname.endsWith('/') ? location.pathname : location.pathname + '/';
form.addEventListener('submit', async e => {
  e.preventDefault();
  msg.textContent = '';
  let r;
  try {
    r = await fetch(BASE + 'api/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-LocalPaw-CSRF': '1' },
      body: JSON.stringify({ token: document.getElementById('token').value }),
    });
  } catch (err) {
    msg.textContent = 'Network error';
    return;
  }
  if (r.ok) location.reload();
  else if (r.status === 429) msg.textContent = 'Too many attempts. Try again later.';
  else msg.textContent = 'That token was not accepted.';
});
