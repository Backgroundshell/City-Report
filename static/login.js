const I18n=window.CityReportI18n;
const form = document.querySelector('#login-form');
const password = document.querySelector('#password');
const error = document.querySelector('#login-error');
const submit = document.querySelector('#login-submit');
const passwordToggles = document.querySelectorAll('[data-password-toggle]');

function postLoginRoute() {
  if (/^#\/my-reports(?:\?[^#]*)?$/.test(location.hash)) return location.hash;
  return /^#\/(?:settings|home|admin(?:\/(?:reports|map|audit))?|ai|city(?:\/[1-9]\d{0,18})?|reports\/[1-9]\d{0,18}(?:\/history)?)$/.test(location.hash)
    ? location.hash : '';
}

function setPasswordVisibility(button, visible) {
  const field = document.getElementById(button.getAttribute('aria-controls'));
  field.type = visible ? 'text' : 'password';
  button.textContent = visible ? I18n.t("resident.hide") : I18n.t("resident.show");
  button.setAttribute('aria-label', (visible ? I18n.t("resident.hide_prefix") : I18n.t("resident.show_prefix")) + I18n.t(button.dataset.passwordLabel ? 'resident.repeated_password' : 'resident.password_noun'));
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
  submit.textContent = I18n.t("resident.signing_in");
  form.setAttribute('aria-busy', 'true');
  setAuthBusy(true);
  try {
    const response = await fetch('/api/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...I18n.headers() },
      body: JSON.stringify({ email: form.elements.email.value.trim(), password: password.value })
    });
    const result = await response.json();
    if(result.verification_required)showVerification(form.elements.email.value.trim());
    if (!response.ok) throw Object.assign(new Error(result.error || I18n.t('resident.could_not_sign_in_try_again')), {translationKey:result.error_code});
    await I18n.syncUser(result.user);
    const report = postLoginRoute();
    window.location.replace('/' + report);
  } catch (failure) {
    error.textContent = failure instanceof TypeError ? I18n.t("resident.cannot_connect_to_the_server_try_again") : failure.message;
    error.dataset.i18n = failure instanceof TypeError ? 'resident.cannot_connect_to_the_server_try_again' : failure.translationKey || 'resident.could_not_sign_in_try_again';
    error.hidden = false;
  } finally {
    submit.disabled = false;
    restoreSubmit(submit, 'resident.sign_in');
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
  refreshAuthLabels();
  error.hidden = registerError.hidden = true;
  registrationFeedback.hidden = true;
  password.value = registration.elements.password.value = registration.elements.confirm.value = '';
  passwordToggles.forEach(button => setPasswordVisibility(button, false));
  registration.elements.confirm.setCustomValidity('');
  checkPasswordRequirements();
  (creatingAccount ? registration.elements.name : form.elements.email).focus();
}
function restoreSubmit(button, key) {
  button.textContent = I18n.t(key) + ' ';
  const arrow=document.createElement('span');arrow.setAttribute('aria-hidden','true');arrow.textContent='→';button.append(arrow);
}
function refreshAuthLabels() {
  document.querySelector('#login-title').textContent = creatingAccount ? I18n.t("resident.create_a_resident_account") : I18n.t("resident.sign_in_to_cityreport");
  document.querySelector('.signin-heading p').textContent = creatingAccount
    ? I18n.t("resident.report_problems_nearby_and_follow_their_progress")
    : I18n.t("resident.your_reports_and_city_matters_in_one_place");
  document.title = (creatingAccount ? I18n.t("resident.create_account") : I18n.t("resident.sign_in")) + ' — CityReport';
  document.querySelector('#auth-switch-description').textContent = creatingAccount ? I18n.t("resident.already_have_an_account") : I18n.t("resident.new_to_cityreport");
  switchButton.textContent = creatingAccount ? I18n.t("resident.sign_in") : I18n.t("resident.create_account");
  passwordToggles.forEach(button => setPasswordVisibility(button, document.getElementById(button.getAttribute('aria-controls')).type === 'text'));
  if (!submit.disabled) restoreSubmit(submit,'resident.sign_in');
  if (!registerSubmit.disabled) restoreSubmit(registerSubmit,'resident.create_account');
  checkPasswordRequirements();
  checkConfirmation();
}
switchButton.addEventListener('click', () => setAuthMode(!creatingAccount));

function checkConfirmation() {
  registration.elements.confirm.setCustomValidity(
    registration.elements.confirm.value && registration.elements.confirm.value !== registration.elements.password.value
      ? I18n.t("resident.passwords_must_match") : ''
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
    item.setAttribute('aria-label', (met ? I18n.t("resident.met") : I18n.t("resident.required")) + item.textContent);
  });
  registration.elements.password.setCustomValidity(
    value && !Object.values(rules).every(Boolean)
      ? I18n.t("resident.use_8_128_characters_an_uppercase_and_lowercase_letter_a_number_and_a_special_charact") : ''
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
  registerSubmit.textContent = I18n.t("resident.creating_account");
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
    if (!response.ok) throw Object.assign(new Error(result.error || I18n.t("resident.could_not_create_an_account_try_again")), {translationKey:result.error_code});
    const email = registration.elements.email.value.trim();
    setAuthMode(false);
    form.elements.email.value = email;
    registrationFeedback.textContent = result.message || I18n.t("resident.you_can_now_try_signing_in");
    registrationFeedback.dataset.i18n = 'resident.registration_confirmation';
    registrationFeedback.hidden = false;
    showVerification(email);
  } catch (failure) {
    registerError.textContent = failure instanceof TypeError ? I18n.t("resident.cannot_connect_to_the_server_try_again") : failure.message;
    registerError.dataset.i18n = failure instanceof TypeError ? 'resident.cannot_connect_to_the_server_try_again' : failure.translationKey || 'resident.could_not_create_an_account_try_again';
    registerError.hidden = false;
  } finally {
    registerSubmit.disabled = false;
    restoreSubmit(registerSubmit,'resident.create_account');
    registration.removeAttribute('aria-busy');
    setAuthBusy(false);
  }
});
I18n.ready.then(refreshAuthLabels);
document.addEventListener('cityreport:languagechange', refreshAuthLabels);

const verificationPanel=document.createElement('form');
verificationPanel.id='verification-form';verificationPanel.hidden=true;
verificationPanel.innerHTML='<h2 data-i18n="verification.title"></h2><label><span data-i18n="resident.email_address"></span><input name="email" type="email" required maxlength="254" autocomplete="email"></label><label><span data-i18n="verification.code"></span><input name="code" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9]{6}" maxlength="6" required></label><p role="status" id="verification-feedback"></p><button class="primary" type="submit" data-i18n="verification.confirm"></button><button type="button" class="link" id="verification-resend" data-i18n="verification.resend"></button>';
registration.after(verificationPanel);
function showVerification(email){verificationPanel.hidden=false;verificationPanel.elements.email.value=email;I18n.render(verificationPanel);}
async function verificationAction(confirm){
  const feedback=document.querySelector('#verification-feedback');const controls=[...verificationPanel.elements];
  controls.forEach(control=>control.disabled=true);
  try{
    const response=await fetch('/api/verification/'+(confirm?'confirm':'request'),{method:'POST',headers:{'Content-Type':'application/json',...I18n.headers()},body:JSON.stringify({email:verificationPanel.elements.email.value,code:verificationPanel.elements.code.value})});
    const result=await response.json();
    feedback.textContent=result.delivery_available===false?I18n.t('verification.unavailable'):(result.error||result.message);
    feedback.dataset.i18n=result.delivery_available===false?'verification.unavailable':result.error?'verification.invalid':confirm?'verification.success':'verification.sent';
    if(!confirm)verificationCooldownUntil=Date.now()+1000*(result.retry_after||60);
    if(confirm&&response.ok){verificationPanel.elements.code.value='';form.elements.email.value=verificationPanel.elements.email.value;}
  }catch{feedback.textContent=I18n.t('resident.cannot_connect_to_the_server_try_again');}
  finally{controls.forEach(control=>control.disabled=false);refreshVerificationCooldown();}
}
verificationPanel.onsubmit=event=>{event.preventDefault();verificationAction(true);};
document.querySelector('#verification-resend').onclick=()=>verificationAction(false);
let verificationCooldownUntil=0;
function refreshVerificationCooldown(){
  const remaining=Math.max(0,Math.ceil((verificationCooldownUntil-Date.now())/1000));
  const button=document.querySelector('#verification-resend');button.disabled=remaining>0;
  button.textContent=I18n.t('verification.resend')+(remaining?' · '+I18n.number(remaining)+' s':'');
}
const verificationTimer=setInterval(refreshVerificationCooldown,1000);
window.addEventListener('pagehide',()=>clearInterval(verificationTimer),{once:true});
