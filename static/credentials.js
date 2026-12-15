(() => {
    const t=key=>CityReportI18n.t('password.'+key);
    function form(){
        const element=document.createElement('form');element.className='password-form';
        for(const [name,autocomplete] of [['current_password','current-password'],['new_password','new-password'],['confirm_password','new-password']]){
            const label=document.createElement('label'),text=document.createElement('span'),input=document.createElement('input');
            text.dataset.i18n='password.'+name;text.textContent=t(name);input.type='password';input.name=name;input.autocomplete=autocomplete;input.required=true;input.maxLength=128;
            label.append(text,input);element.append(label);
        }
        const policy=document.createElement('p');policy.dataset.i18n='password.policy';policy.textContent=t('policy');element.append(policy);
        const button=document.createElement('button');button.type='submit';button.className='primary';button.dataset.i18n='password.save';button.textContent=t('save');
        const feedback=document.createElement('p');feedback.setAttribute('role','status');feedback.setAttribute('aria-live','polite');element.append(button,feedback);
        element.addEventListener('submit',async event=>{
            event.preventDefault();feedback.textContent='';
            const data=new FormData(element),controls=[...element.querySelectorAll('input,button')];
            if(data.get('new_password')!==data.get('confirm_password')){feedback.dataset.i18n='password.mismatch';feedback.textContent=t('mismatch');return;}
            controls.forEach(control=>control.disabled=true);
            try{
                const response=await fetch('/api/account/password',{method:'POST',headers:{'Content-Type':'application/json',...CityReportI18n.headers()},body:JSON.stringify({current_password:data.get('current_password'),new_password:data.get('new_password')})});
                const result=await response.json();if(!response.ok)throw new Error(result.error||t('error'));
                element.reset();feedback.dataset.i18n='password.success';feedback.textContent=t('success');
            }catch(error){delete feedback.dataset.i18n;feedback.textContent=error.message||t('error');}
            finally{controls.forEach(control=>control.disabled=false);}
        });
        return element;
    }
    function open(){
        const dialog=document.createElement('dialog');dialog.className='password-dialog';
        const heading=document.createElement('h2');heading.id='password-dialog-title';heading.dataset.i18n='password.title';heading.textContent=t('title');dialog.setAttribute('aria-labelledby',heading.id);
        const close=document.createElement('button');close.type='button';close.dataset.i18n='resident.close';close.textContent=CityReportI18n.t('resident.close');close.onclick=()=>dialog.close();
        dialog.append(heading,form(),close);dialog.addEventListener('close',()=>dialog.remove());document.body.append(dialog);dialog.showModal();dialog.querySelector('input').focus();
    }
    CityReportI18n.ready.then(()=>{
        const parent=document.querySelector('.page-language-control');if(!parent)return;
        const button=document.createElement('button');button.type='button';button.className='ghost';button.dataset.i18n='password.title';button.textContent=t('title');button.onclick=open;parent.append(button);
    });
    window.CityReportCredentials={form};
})();
