/* Dedicated resident list; the URL owns filter/search/sort/page state. */
(() => {
    let request,currentUntil,currentRevision;
    const form=document.querySelector('#resident-report-filters');
    const results=document.querySelector('#resident-report-results');
    const feedback=document.querySelector('#resident-report-feedback');
    const retry=document.querySelector('#resident-report-retry');
    const pagination=document.querySelector('#resident-report-pagination');
    function parameters() { return new URLSearchParams(location.hash.split('?')[1] || ''); }
    function navigate(page=1,preserve=false) {
        const query=new URLSearchParams();
        const values={q:form.elements.q.value.trim(),status:form.elements.status.value,sort:form.elements.sort.value,page:String(page),until:preserve?String(currentUntil):'',revision:preserve?currentRevision:'',unread:form.elements.unread.checked?'1':''};
        for(const [key,value] of Object.entries(values)) if(value && value!==({status:'all',sort:'created',page:'1'}[key]))query.set(key,value);
        location.hash='/my-reports'+(query.size?'?'+query:'');
    }
    form.addEventListener('submit',event=>{event.preventDefault();navigate();});
    for(const name of ['status','sort','unread'])form.elements[name].addEventListener('change',()=>navigate());
    async function render() {
        request?.abort();request=new AbortController();const signal=request.signal;
        const query=parameters();
        form.elements.q.value=query.get('q') || '';
        form.elements.status.value=query.get('status') || 'all';
        form.elements.sort.value=query.get('sort') || 'created';
        form.elements.unread.checked=query.get('unread')==='1';
        feedback.textContent=CityReportI18n.t("resident.loading_reports");results.replaceChildren();pagination.replaceChildren();retry.hidden=true;
        results.setAttribute('aria-busy','true');
        try {
            const response=await fetch('/api/reports?'+query,{signal,headers:CityReportI18n.headers()});
            if(response.status===401){location.replace('/login'+location.hash);return;}
            if(response.status===409){feedback.textContent=CityReportI18n.t('performance.changed');retry.hidden=false;return;}if(!response.ok)throw new Error();
            const data=await response.json();if(signal.aborted)return;currentUntil=data.until;currentRevision=data.revision;
            feedback.textContent=data.total ? CityReportI18n.t('reports.count',{},data.total) : CityReportI18n.t("resident.no_reports_match_your_filters");
            for(const report of data.reports) {
                const template=document.createElement('template');template.innerHTML=card(report);
                const item=template.content.firstElementChild;
                if(report.thumbnail_url) {
                    const image=document.createElement('img');image.className='report-thumbnail';
                    image.alt='';image.loading='lazy';image.width=160;image.height=120;
                    image.src='/api/reports/'+report.id+'/thumbnail';
                    image.addEventListener('error',()=>image.remove());item.prepend(image);
                }
                const activity=document.createElement('time');activity.dateTime=report.latest_activity;
                activity.textContent=CityReportI18n.t("resident.latest_activity_509551")+CityReportI18n.date(report.latest_activity,{dateStyle:'short',timeStyle:'short'});
                const unread=document.createElement('span');unread.className='report-unread';unread.dataset.reportId=report.id;unread.hidden=true;
                unread.hidden=!report.unread_count;
                unread.textContent='✉ '+CityReportI18n.t('unread.count',{},report.unread_count||0)+(report.unread_attachments?' · 📎':'');
                item.classList.toggle('has-unread',!!report.unread_count);
                if(report.unread_count)item.querySelector('.report-card-link').href='#/reports/'+report.id+'/history';
                const history=document.createElement('a');history.className='report-history-link';history.href='#/reports/'+report.id+'/history';history.textContent=CityReportI18n.t("resident.report_history");
                item.append(activity,unread,history);results.append(item);
            }
            for(const [label,page,disabled] of [[CityReportI18n.t("resident.previous"),data.page-1,data.page===1],[CityReportI18n.t("resident.next"),data.page+1,!data.has_more]]) {
                const button=document.createElement('button');button.type='button';button.className='ghost';button.textContent=label;button.disabled=disabled;
                button.addEventListener('click',()=>navigate(page,true));pagination.append(button);
            }
        } catch(error) {
            if(!signal.aborted){feedback.textContent=CityReportI18n.t("resident.could_not_load_reports_try_again");retry.hidden=false;}
        } finally { if(!signal.aborted)results.setAttribute('aria-busy','false'); }
    }
    retry.addEventListener('click',()=>{if(parameters().has('revision'))navigate();else render();});
    window.ResidentReports={render,cancel:()=>request?.abort()};
})();
