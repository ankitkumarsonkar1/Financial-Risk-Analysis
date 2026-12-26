const $ = id => document.getElementById(id);

function el(tag, text, parent, cls) {
  const e = document.createElement(tag);
  e.textContent = text;
  if (cls) e.className = cls;
  parent.append(e);
  return e;
}

let msgTimer;
function toast(text, ok) {
  const m = $('msg');
  m.textContent = text;
  m.className = ok ? 'ok' : '';
  clearTimeout(msgTimer);
  msgTimer = setTimeout(() => m.textContent = '', 5000);
}

async function api(url, body) {
  try {
    const r = await fetch(url, body && {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
    const d = await r.json();
    if (r.status === 401 && url !== '/api/login') location.href = '/login';
    if (!r.ok) throw Error(d.error);
    return d;
  } catch (e) {
    toast(e.message);
    throw e;
  }
}

async function busy(btn, fn) {
  btn.disabled = true;
  try { await fn(); } finally { btn.disabled = false; }
}
