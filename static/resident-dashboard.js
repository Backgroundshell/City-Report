(() => {
    let request;
    const t=key=>CityReportI18n.t('dashboard.'+key);
    async function render(){
        request?.abort();request=new AbortController();const signal=request.signal;
        const feedback=document.querySelector('#resident-dashboard-feedback');feedback.textContent=t('loading');
        try{
            const response=await fetch('/api/resident/dashboard',{signal,headers:CityReportI18n.headers()});
            if(!response.ok)throw new Error();const data=await response.json();if(signal.aborted)return;
            const stats=document.querySelector('#stats');stats.replaceChildren();
            for(const code of ['total','new','in_progress','resolved','rejected']){
                const link=document.createElement('a');link.href='#/my-reports'+(code==='total'?'':'?status='+code);link.className='resident-stat-link';
                const label=document.createElement('small');label.textContent=code==='total'?t('total'):CityReportI18n.t('status.'+code);
                const count=document.createElement('strong');count.textContent=CityReportI18n.number(data.metrics[code]||0);
                link.append(label,count);stats.append(link);
            }
            const recent=document.querySelector('#recent');
            const focused=recent.contains(document.activeElement)?document.activeElement.getAttribute('href'):null;
            const markup=data.recent_reports.map(card).join('') || '<p class="empty"></p>';
            if(recent.innerHTML!==markup){
                recent.innerHTML=markup;
                if(focused)[...recent.querySelectorAll('a')].find(link=>link.getAttribute('href')===focused)?.focus({preventScroll:true});
            }
            if(!data.recent_reports.length)document.querySelector('#recent .empty').textContent=CityReportI18n.t('resident.you_have_no_reports_yet');
            const activity=document.querySelector('#resident-activity');activity.replaceChildren();
            for(const event of data.activity){
                const item=document.createElement('li');const link=document.createElement('a');link.href='#/reports/'+event.report_id+'/history';
                link.textContent='#'+event.report_id+' '+event.title+' · '+t(event.event_type)+' · '+CityReportI18n.date(event.created_at,{dateStyle:'short',timeStyle:'short'});
                item.append(link);activity.append(item);
            }
            const unread=document.querySelector('#resident-unread');unread.replaceChildren();
            for(const report of data.unread_reports){const item=document.createElement('li');const link=document.createElement('a');
                link.href='#/reports/'+report.id+'/history';link.textContent='#'+report.id+' '+report.title+' · '+CityReportI18n.t('unread.count',{},report.unread_count);
                item.append(link);unread.append(item);}
            document.querySelector('#resident-unread-count').textContent=CityReportI18n.t('unread.count',{},data.unread_count);
            feedback.textContent='';
        }catch(error){if(!signal.aborted)feedback.textContent=t('failed');}
    }
    document.addEventListener('cityreport:viewchange',event=>{if(event.detail==='home')render();else request?.abort();});
    document.addEventListener('cityreport:read',()=>{if(document.body.dataset.view==='home')render();});
    document.querySelector('#resident-dashboard-retry').onclick=render;
    window.ResidentDashboard={render};
})();
