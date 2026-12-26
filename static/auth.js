const signup = $('form').dataset.mode === 'signup';

$('eye').onchange = e => {
  for (const id of ['password', 'confirm']) if ($(id)) $(id).type = e.target.checked ? 'text' : 'password';
};

if (signup) $('password').oninput = e => {
  const v = e.target.value;
  const s = [v.length >= 8, /[A-Z]/.test(v), /\d/.test(v), /[^A-Za-z0-9]/.test(v)].filter(Boolean).length;
  $('strength').style.width = s * 25 + '%';
  $('strength').style.background = s < 2 ? '#ec4647' : s < 3 ? '#f2a600' : '#00b894';
  $('hint').textContent = v ? ['Very weak', 'Weak', 'Fair', 'Good', 'Strong'][s] : 'At least 8 characters';
};

$('form').onsubmit = e => {
  e.preventDefault();
  if (signup && $('password').value !== $('confirm').value) return toast('Passwords do not match');
  busy($('go'), async () => {
    await api(signup ? '/api/signup' : '/api/login',
      {name: signup ? $('name').value : '', email: $('email').value, password: $('password').value});
    location.href = '/app';
  });
};
