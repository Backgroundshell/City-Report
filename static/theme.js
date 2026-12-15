/* Blocking head script: apply only an enum before styles/first paint. */
(() => {
    const modes=['light','dark','system'],key='cityreport.theme';
    const system=matchMedia('(prefers-color-scheme: dark)');
    let mode='system',user=null;
    try {const saved=localStorage.getItem(key);if(modes.includes(saved))mode=saved;}catch{}
    function apply(value){
        mode=modes.includes(value)?value:'system';
        document.documentElement.dataset.themeMode=mode;
        document.documentElement.dataset.theme=mode==='system'?(system.matches?'dark':'light'):mode;
        document.querySelectorAll('[data-theme-select]').forEach(select=>select.value=mode);
        try{localStorage.setItem(key,mode);}catch{}
        document.dispatchEvent(new CustomEvent('cityreport:themechange',{detail:{mode}}));
    }
    apply(mode);system.addEventListener('change',()=>{if(mode==='system')apply(mode);});
    function control(){
        const label=document.createElement('label');label.className='theme-control';
        const text=document.createElement('span');text.dataset.i18n='theme.label';label.append(text);
        const select=document.createElement('select');select.dataset.themeSelect='';select.dataset.i18nLabel='theme.label';
        for(const value of modes){const option=new Option('',value);option.dataset.i18n='theme.'+value;select.append(option);}
        select.value=mode;label.append(select);
        const feedback=document.createElement('span');feedback.className='theme-feedback';feedback.setAttribute('role','status');feedback.setAttribute('aria-live','polite');
        label.append(feedback);
        select.addEventListener('change',async()=>{
            const previous=mode,next=select.value;feedback.textContent='';select.disabled=true;
            try{
                if(user){
                    const response=await fetch('/api/preferences/theme',{method:'POST',headers:{'Content-Type':'application/json',...CityReportI18n.headers()},body:JSON.stringify({theme:next})});
                    if(!response.ok)throw new Error();user.theme=next;
                }
                apply(next);feedback.dataset.i18n='theme.saved';feedback.textContent=CityReportI18n.t('theme.saved');
            }catch{
                apply(previous);feedback.dataset.i18n='theme.error';feedback.textContent=CityReportI18n.t('theme.error');
            }finally{select.disabled=false;}
        });
        return label;
    }
    document.addEventListener('DOMContentLoaded',()=>{
        document.querySelectorAll('.page-language-control,.signin-language').forEach(container=>container.append(control()));
        window.CityReportI18n?.ready.then(()=>CityReportI18n.render());
    });
    window.CityReportTheme={syncUser(value){user=value;apply(user.theme);},mode:()=>mode,apply,control};
})();
