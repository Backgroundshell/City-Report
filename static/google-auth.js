(() => {
    const t=key=>CityReportI18n.t('google.'+key);
    async function start(action,password){
        const statusResponse=await fetch('/api/auth/google/status',{headers:CityReportI18n.headers()});
        const status=await statusResponse.json();
        if(!statusResponse.ok||!status.available)throw new Error(t('unavailable'));
        if(status.origin_matches===false){
            if(action!=='signin')throw new Error(t('origin'));
            const entry=new URL(status.signin_entry);
            if(!['http:','https:'].includes(entry.protocol)||entry.username||entry.password||entry.pathname!=='/google-signin.html'||entry.search||entry.hash)throw new Error(t('failed'));
            location.assign(entry.href);return;
        }
        const data={action};if(action==='link')data.current_password=password;
        const response=await fetch('/api/auth/google/start',{method:'POST',headers:{'Content-Type':'application/json',...CityReportI18n.headers()},body:JSON.stringify(data)});
        const result=await response.json();if(!response.ok)throw new Error(result.error||t('failed'));
        if(!result.authorization_url?.startsWith('https://accounts.google.com/o/oauth2/v2/auth?'))throw new Error(t('failed'));
        location.assign(result.authorization_url);
    }
    function form(account){
        const element=document.createElement('form');element.className='google-account-form';
        const status=document.createElement('p'),label=document.createElement('label'),text=document.createElement('span'),password=document.createElement('input');
        text.dataset.i18n='password.current_password';text.textContent=CityReportI18n.t('password.current_password');password.type='password';password.autocomplete='current-password';password.required=true;password.maxLength=128;label.append(text,password);
        const button=document.createElement('button');button.type='submit';button.className='ghost';button.disabled=true;
        const feedback=document.createElement('p');feedback.setAttribute('role','status');feedback.setAttribute('aria-live','polite');element.append(status,label,button,feedback);let linked=false;
        async function load(){
            try{
                const response=await fetch('/api/auth/google/status',{headers:CityReportI18n.headers()});if(!response.ok)throw new Error();const data=await response.json();linked=data.linked;
                status.dataset.i18n=linked?'google.linked':'google.not_linked';status.textContent=t(linked?'linked':'not_linked');
                button.dataset.i18n=linked?'google.unlink':'google.link';button.textContent=t(linked?'unlink':'link');
                button.disabled=!account.password_available||(!linked&&!data.available);label.hidden=!account.password_available;password.disabled=!account.password_available;
                if(!account.password_available){feedback.dataset.i18n='google.last_method';feedback.textContent=t('last_method');}
                else if(!data.available&&!linked){feedback.dataset.i18n='google.unavailable';feedback.textContent=t('unavailable');}
                else if(data.origin_matches===false&&!linked){feedback.dataset.i18n='google.origin';feedback.textContent=t('origin');}
            }catch{feedback.textContent=t('unavailable');}
        }
        element.addEventListener('submit',async event=>{
            event.preventDefault();button.disabled=true;feedback.textContent='';delete feedback.dataset.i18n;
            try{
                if(!linked){await start('link',password.value);return;}
                const response=await fetch('/api/auth/google/unlink',{method:'POST',headers:{'Content-Type':'application/json',...CityReportI18n.headers()},body:JSON.stringify({current_password:password.value})});
                const result=await response.json();if(!response.ok)throw new Error(result.error||t('failed'));password.value='';feedback.dataset.i18n='google.unlinked';feedback.textContent=t('unlinked');await load();
            }catch(error){feedback.textContent=error.message||t('failed');button.disabled=false;}
        });
        queueMicrotask(load);return element;
    }
    CityReportI18n.ready.then(async()=>{
        const button=document.querySelector('#google-signin');if(!button)return;
        const feedback=document.querySelector('#google-feedback'),reason=new URLSearchParams(location.search).get('google');
        if(['failed','proof','unavailable','link_required'].includes(reason)){feedback.dataset.i18n='google.'+reason;feedback.textContent=t(reason);history.replaceState(null,'','/login'+location.hash);}
        try{const response=await fetch('/api/auth/google/status');const data=await response.json();button.disabled=!response.ok||!data.available;
            if(button.disabled&&!reason){feedback.dataset.i18n='google.unavailable';feedback.textContent=t('unavailable');}}
        catch{feedback.textContent=t('unavailable');}
        button.onclick=async()=>{button.disabled=true;try{await start('signin');}catch(error){feedback.textContent=error.message||t('failed');button.disabled=false;}};
        if(button.hasAttribute('data-google-auto')&&!button.disabled)button.click();
    });
    window.CityReportGoogle={form};
})();
