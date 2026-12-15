const I18n=window.CityReportI18n;
const form = document.querySelector('#login-form');
const password = document.querySelector('#password');
const error = document.querySelector('#login-error');
const submit = document.querySelector('#login-submit');
const passwordToggles = document.querySelectorAll('[data-password-toggle]');

function postLoginRoute() {
  if (/^#\/my-reports(?:\?[^#]*)?$/.test(location.hash)) return location.hash;
  return /^#\/(?:home|admin(?:\/(?:reports|map|audit))?|ai|city(?:\/[1-9]\d{0,18})?|reports\/[1-9]\d{0,18}(?:\/history)?)$/.test(location.hash)
    ? location.hash : '';
}

function setPasswordVisibility(button, visible) {
  const field = document.getElementById(button.getAttribute('aria-controls'));
  field.type = visible ? 'text' : 'password';
  button.textContent = visible ? 'Ukryj' : 'Pokaż';
  button.setAttribute('aria-label', (visible ? 'Ukryj ' : 'Pokaż ') + (button.dataset.passwordLabel || 'hasło'));
  button.setAttribute('aria-pressed', String(visible));
}
passwordToggles.forEach(button => {
  button.addEventListener('click', () => {
    const field = document.getElementById(button.getAttribute('aria-controls'));
    setPasswordVisibility(button, field.type === 'password');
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
      headers: { 'Content-Type': 'application/json', ...I18n.headers() },
      body: JSON.stringify({ email: form.elements.email.value.trim(), password: password.value })
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || 'Nie udało się zalogować. Spróbuj ponownie.');
    await I18n.syncUser(result.user);
    const report = postLoginRoute();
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
const registrationFeedback = document.querySelector('#registration-feedback');
let creatingAccount = false;

function setAuthBusy(busy) {
  switchButton.disabled = busy;
  document.querySelectorAll('[data-language-select]').forEach(select=>{select.disabled=busy;});
}

function setAuthMode(registering) {
  creatingAccount = registering;
  form.hidden = creatingAccount;
  registration.hidden = !creatingAccount;
  document.querySelector('#login-title').textContent = creatingAccount ? 'Utwórz konto mieszkańca' : 'Zaloguj się do CityReport';
  document.querySelector('.signin-heading p').textContent = creatingAccount
    ? 'Zgłaszaj problemy w swojej okolicy i śledź postępy spraw.'
    : 'Twoje zgłoszenia i sprawy miasta w jednym miejscu.';
  document.title = (creatingAccount ? 'Utwórz konto' : 'Zaloguj się') + ' — CityReport';
  document.querySelector('#auth-switch-description').textContent = creatingAccount ? 'Masz już konto?' : 'Nie masz jeszcze konta?';
  switchButton.textContent = creatingAccount ? 'Zaloguj się' : 'Utwórz konto';
  error.hidden = registerError.hidden = true;
  registrationFeedback.hidden = true;
  password.value = registration.elements.password.value = registration.elements.confirm.value = '';
  passwordToggles.forEach(button => setPasswordVisibility(button, false));
  registration.elements.confirm.setCustomValidity('');
  checkPasswordRequirements();
  (creatingAccount ? registration.elements.name : form.elements.email).focus();
}
switchButton.addEventListener('click', () => setAuthMode(!creatingAccount));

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
      headers: {'Content-Type': 'application/json', ...I18n.headers()},
      body: JSON.stringify({
        name: registration.elements.name.value,
        email: registration.elements.email.value,
        password: registration.elements.password.value,
        locale: I18n.locale(), locale_explicit: I18n.explicit(),
      }),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || 'Nie udało się utworzyć konta. Spróbuj ponownie.');
    const email = registration.elements.email.value.trim();
    setAuthMode(false);
    form.elements.email.value = email;
    registrationFeedback.textContent = result.message || 'Możesz teraz spróbować się zalogować.';
    registrationFeedback.hidden = false;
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
