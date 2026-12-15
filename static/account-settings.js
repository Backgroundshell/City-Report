(() => {
    const root=document.querySelector('#view-settings');if(!root)return;
    const t=key=>CityReportI18n.t('settings.'+key);
    let activeUser,currentUser,request;
    function moveControls(){
        const active=document.body.dataset.view==='settings',toolbar=document.querySelector('.page-language-control');
        for(const [selector,slot] of [['.language-control','#settings-language'],['.theme-control','#settings-theme']]){
            const control=document.querySelector(selector);if(control)(active?root.querySelector(slot):toolbar).append(control);
        }
    }
    async function render(user){
        currentUser=user;moveControls();request?.abort();request=new AbortController();const feedback=root.querySelector('#settings-feedback');feedback.textContent=t('loading');
        try{
            const response=await fetch('/api/account',{signal:request.signal,headers:CityReportI18n.headers()});if(!response.ok)throw new Error();const account=await response.json();
            root.querySelector('#settings-name').textContent=account.name;root.querySelector('#settings-email').textContent=account.email;
            const verified=root.querySelector('#settings-verified');verified.dataset.i18n=account.email_verified?'settings.verified':'settings.unverified';verified.textContent=t(account.email_verified?'verified':'unverified');
            root.querySelector('#settings-password-unavailable').hidden=account.password_available;
            if(activeUser!==user.id){
                root.querySelector('#settings-password').replaceChildren(CityReportCredentials.form());
                root.querySelector('#settings-notifications').replaceChildren(CityReportEmailPreferences.form());
                root.querySelector('#settings-google').replaceChildren(CityReportGoogle.form(account));
                activeUser=user.id;
            }
            root.querySelector('#settings-password').hidden=!account.password_available;
            feedback.textContent='';CityReportI18n.render(root);
        }catch(error){if(error.name!=='AbortError')feedback.textContent=t('error');}
    }
    root.querySelector('#settings-retry').onclick=()=>{if(currentUser)render(currentUser);};
    root.querySelector('#settings-logout').onclick=()=>document.querySelector('#logout').click();
    document.addEventListener('cityreport:viewchange',event=>{moveControls();if(event.detail!=='settings')request?.abort();});
    window.CityReportSettings={render};
})();
