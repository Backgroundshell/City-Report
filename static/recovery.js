(() => {
  const i18n=window.CityReportI18n;
  const open=document.querySelector('#recovery-open');
  const panel=document.createElement('section');
  panel.hidden=true;
  panel.id='recovery-panel';
  panel.innerHTML=`<h2 data-i18n="recovery.title"></h2>
    <form id="recovery-request"><label><span data-i18n="resident.email_address"></span><input name="email" type="email" autocomplete="email" maxlength="254" required></label><button class="primary" data-i18n="recovery.request"></button></form>
    <form id="recovery-reset"><label><span data-i18n="recovery.token"></span><input name="token" autocomplete="off" autocapitalize="none" spellcheck="false" pattern="[A-Za-z0-9_-]{43}" minlength="43" maxlength="43" required></label><label><span data-i18n="password.new_password"></span><input name="new_password" type="password" autocomplete="new-password" minlength="8" maxlength="128" required></label><p data-i18n="resident.use_8_128_characters_an_uppercase_and_lowercase_letter_a_number_and_a_special_charact"></p><button class="primary" data-i18n="recovery.reset"></button></form>
    <p id="recovery-feedback" role="status" aria-live="polite"></p><button type="button" class="link" id="recovery-back" data-i18n="recovery.back"></button>`;
  open.after(panel);
  const request=panel.querySelector('#recovery-request');
  const reset=panel.querySelector('#recovery-reset');
  const feedback=panel.querySelector('#recovery-feedback');
  open.onclick=()=>{panel.hidden=false;i18n.render(panel);request.elements.email.focus();};
  panel.querySelector('#recovery-back').onclick=()=>{
    panel.hidden=true;reset.reset();feedback.textContent='';open.focus();
  };
  let busy=false;
  async function send(event,confirm){
    event.preventDefault();
    if(busy)return;
    if(!request.reportValidity())return;
    busy=true;
    const body={email:request.elements.email.value.trim()};
    if(confirm){body.token=reset.elements.token.value;body.new_password=reset.elements.new_password.value;}
    const controls=[...panel.querySelectorAll('button,input')];
    controls.forEach(control=>control.disabled=true);
    try{
      const response=await fetch('/api/password/'+(confirm?'reset':'request'),{
        method:'POST',headers:{'Content-Type':'application/json',...i18n.headers()},body:JSON.stringify(body)});
      const result=await response.json();
      feedback.textContent=result.error||result.message||i18n.t('recovery.invalid');
      feedback.setAttribute('role',response.ok?'status':'alert');
      feedback.dataset.i18n=response.ok?(confirm?'recovery.success':'recovery.sent'):result.error_code||'recovery.invalid';
      if(confirm&&response.ok){reset.reset();document.querySelector('#email').value=body.email;}
    }catch{
      feedback.textContent=i18n.t('resident.cannot_connect_to_the_server_try_again');
      feedback.dataset.i18n='resident.cannot_connect_to_the_server_try_again';
      feedback.setAttribute('role','alert');
    }finally{busy=false;controls.forEach(control=>control.disabled=false);}
  }
  request.onsubmit=event=>send(event,false);
  reset.onsubmit=event=>send(event,true);
  window.addEventListener('pagehide',()=>reset.reset());
  i18n.ready.then(()=>i18n.render(panel));
})();
