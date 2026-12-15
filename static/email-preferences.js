(() => {
    const kinds=['response','status','resolved','rejected','information'];
    const t=key=>CityReportI18n.t('notifications.'+key);
    function form(){
        const element=document.createElement('form');element.className='email-preferences-form';
        const group=document.createElement('fieldset'),legend=document.createElement('legend');legend.dataset.i18n='notifications.title';legend.textContent=t('title');group.append(legend);
        for(const kind of kinds){
            const label=document.createElement('label'),input=document.createElement('input'),text=document.createElement('span');input.type='checkbox';input.name=kind;input.disabled=true;text.dataset.i18n='notifications.'+kind;text.textContent=t(kind);label.append(input,text);group.append(label);
        }
        const policy=document.createElement('p');policy.dataset.i18n='notifications.policy';policy.textContent=t('policy');
        const save=document.createElement('button');save.type='submit';save.className='primary';save.disabled=true;save.dataset.i18n='notifications.save';save.textContent=t('save');
        const retry=document.createElement('button');retry.type='button';retry.className='ghost';retry.dataset.i18n='notifications.reload';retry.textContent=t('reload');
        const feedback=document.createElement('p');feedback.setAttribute('role','status');feedback.setAttribute('aria-live','polite');element.append(group,policy,save,retry,feedback);
        const announce=key=>{feedback.dataset.i18n='notifications.'+key;feedback.textContent=t(key);};
        async function load(){
            retry.disabled=true;save.disabled=true;announce('loading');
            try{
                const response=await fetch('/api/preferences',{headers:CityReportI18n.headers()});if(!response.ok)throw new Error();const data=await response.json();
                for(const kind of kinds){element.elements[kind].checked=data.report_emails[kind];element.elements[kind].disabled=false;}
                save.disabled=false;feedback.textContent='';delete feedback.dataset.i18n;
            }catch{announce('error');}finally{retry.disabled=false;}
        }
        retry.onclick=load;
        element.addEventListener('submit',async event=>{
            event.preventDefault();save.disabled=true;retry.disabled=true;announce('loading');
            const data=Object.fromEntries(kinds.map(kind=>[kind,element.elements[kind].checked]));
            try{
                const response=await fetch('/api/preferences/report-emails',{method:'POST',headers:{'Content-Type':'application/json',...CityReportI18n.headers()},body:JSON.stringify(data)});
                if(!response.ok)throw new Error();announce('saved');
            }catch{announce('error');}finally{save.disabled=false;retry.disabled=false;}
        });
        queueMicrotask(load);return element;
    }
    function open(){
        const dialog=document.createElement('dialog');dialog.className='password-dialog';
        const title=document.createElement('h2');title.id='notifications-dialog-title';title.dataset.i18n='notifications.title';title.textContent=t('title');dialog.setAttribute('aria-labelledby',title.id);
        const close=document.createElement('button');close.type='button';close.dataset.i18n='resident.close';close.textContent=CityReportI18n.t('resident.close');close.onclick=()=>dialog.close();dialog.append(title,form(),close);dialog.addEventListener('close',()=>dialog.remove());document.body.append(dialog);dialog.showModal();close.focus();
    }
    CityReportI18n.ready.then(()=>{const parent=document.querySelector('.page-language-control');if(!parent)return;const button=document.createElement('button');button.type='button';button.className='ghost';button.dataset.i18n='notifications.title';button.textContent=t('title');button.onclick=open;parent.append(button);});
    window.CityReportEmailPreferences={form};
})();
