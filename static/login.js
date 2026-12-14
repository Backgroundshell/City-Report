const form = document.querySelector('#login-form');
const password = document.querySelector('#password');
const error = document.querySelector('#login-error');
const submit = document.querySelector('#login-submit');
const toggle = document.querySelector('#toggle-password');

toggle.addEventListener('click', () => {
  const visible = password.type === 'password';
  password.type = visible ? 'text' : 'password';
  toggle.textContent = visible ? 'Ukryj' : 'Pokaż';
  toggle.setAttribute('aria-label', visible ? 'Ukryj hasło' : 'Pokaż hasło');
  toggle.setAttribute('aria-pressed', String(visible));
});

document.querySelectorAll('[data-demo]').forEach(button => {
  button.addEventListener('click', () => {
    const admin = button.dataset.demo === 'admin';
    form.elements.email.value = admin ? 'anna@cityreport.local' : 'jan@cityreport.local';
    password.value = admin ? 'CityReportAdmin123!' : 'CityReport123!';
    error.hidden = true;
    submit.focus();
  });
});

form.addEventListener('input', () => { error.hidden = true; });
form.addEventListener('submit', async event => {
  event.preventDefault();
  error.hidden = true;
  submit.disabled = true;
  submit.textContent = 'Logowanie…';
  form.setAttribute('aria-busy', 'true');
  setAuthBusy(true);
  try {
    const response = await fetch('/api/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email: form.elements.email.value.trim(), password: password.value })
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || 'Nie udało się zalogować. Spróbuj ponownie.');
    const report = /^#\/reports\/[1-9]\d{0,18}$/.test(location.hash) ? location.hash : '';
    window.location.replace('/' + report);
  } catch (failure) {
    error.textContent = failure instanceof TypeError ? 'Nie można połączyć się z serwerem. Spróbuj ponownie.' : failure.message;
    error.hidden = false;
  } finally {
    submit.disabled = false;
    submit.innerHTML = 'Zaloguj się <span aria-hidden="true">→</span>';
    form.removeAttribute('aria-busy');
    setAuthBusy(false);
  }
});

const registration = document.querySelector('#register-form');
const registerError = document.querySelector('#register-error');
const registerSubmit = document.querySelector('#register-submit');
const switchButton = document.querySelector('#auth-switch');
let creatingAccount = false;

function setAuthBusy(busy) {
  switchButton.disabled = busy;
  document.querySelectorAll('[data-demo]').forEach(button => { button.disabled = busy; });
}

switchButton.addEventListener('click', () => {
  creatingAccount = !creatingAccount;
  form.hidden = creatingAccount;
  registration.hidden = !creatingAccount;
  document.querySelector('.signin-demo').hidden = creatingAccount;
  document.querySelector('#login-title').textContent = creatingAccount ? 'Utwórz konto mieszkańca' : 'Zaloguj się do CityReport';
  document.querySelector('.signin-heading p').textContent = creatingAccount
    ? 'Zgłaszaj problemy w swojej okolicy i śledź postępy spraw.'
    : 'Twoje zgłoszenia i sprawy miasta w jednym miejscu.';
  document.title = (creatingAccount ? 'Utwórz konto' : 'Zaloguj się') + ' — CityReport';
  document.querySelector('#auth-switch-description').textContent = creatingAccount ? 'Masz już konto?' : 'Nie masz jeszcze konta?';
  switchButton.textContent = creatingAccount ? 'Zaloguj się' : 'Utwórz konto';
  error.hidden = registerError.hidden = true;
  password.value = registration.elements.password.value = registration.elements.confirm.value = '';
  registration.elements.confirm.setCustomValidity('');
  checkPasswordRequirements();
  (creatingAccount ? registration.elements.name : form.elements.email).focus();
});

function checkConfirmation() {
  registration.elements.confirm.setCustomValidity(
    registration.elements.confirm.value && registration.elements.confirm.value !== registration.elements.password.value
      ? 'Hasła muszą być takie same.' : ''
  );
}
function checkPasswordRequirements() {
  const value = registration.elements.password.value;
  const length = [...value].length;
  const rules = {
    length: length >= 8 && length <= 128,
    upper: /\p{Uppercase}/u.test(value),
    lower: /\p{Lowercase}/u.test(value),
    number: /\p{Nd}/u.test(value),
    special: /[\p{P}\p{S}]/u.test(value),
  };
  document.querySelectorAll('[data-password-rule]').forEach(item => {
    const met = rules[item.dataset.passwordRule];
    item.classList.toggle('met', met);
    item.setAttribute('aria-label', (met ? 'Spełnione: ' : 'Wymagane: ') + item.textContent);
  });
  registration.elements.password.setCustomValidity(
    value && !Object.values(rules).every(Boolean)
      ? 'Hasło musi mieć 8–128 znaków, małą i wielką literę, cyfrę oraz znak specjalny (np. %, @ lub !).' : ''
  );
}
registration.addEventListener('input', () => {
  registerError.hidden = true;
  checkPasswordRequirements();
  checkConfirmation();
});
registration.addEventListener('submit', async event => {
  event.preventDefault();
  checkPasswordRequirements();
  checkConfirmation();
  if (!registration.reportValidity()) return;
  registerError.hidden = true;
  registerSubmit.disabled = true;
  registerSubmit.textContent = 'Tworzenie konta…';
  registration.setAttribute('aria-busy', 'true');
  setAuthBusy(true);
  try {
    const response = await fetch('/api/register', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({
        name: registration.elements.name.value,
        email: registration.elements.email.value,
        password: registration.elements.password.value,
      }),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || 'Nie udało się utworzyć konta. Spróbuj ponownie.');
    const report = /^#\/reports\/[1-9]\d{0,18}$/.test(location.hash) ? location.hash : '';
    window.location.replace('/' + report);
  } catch (failure) {
    registerError.textContent = failure instanceof TypeError ? 'Nie można połączyć się z serwerem. Spróbuj ponownie.' : failure.message;
    registerError.hidden = false;
  } finally {
    registerSubmit.disabled = false;
    registerSubmit.innerHTML = 'Utwórz konto <span aria-hidden="true">→</span>';
    registration.removeAttribute('aria-busy');
    setAuthBusy(false);
  }
});
