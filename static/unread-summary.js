/* One aggregate request per visible resident tab per minute; no history polling. */
(() => {
    let userId=null,timer,request,version=null,delay=60000,nextAt=0,urgent=false;
    const badge=document.querySelector('#resident-unread-badge');
    function clear(){clearTimeout(timer);timer=null;}
    function schedule(ms){clear();if(ms===0)nextAt=Date.now();else if(!nextAt)nextAt=Date.now()+delay;if(userId&&document.visibilityState==='visible'&&navigator.onLine)timer=setTimeout(refresh,Math.max(0,nextAt-Date.now()));}
    function stop(){clear();request?.abort();request=null;userId=null;version=null;badge.hidden=true;}
    async function refresh(){
        clear();if(request){urgent=true;return;}if(!userId||document.visibilityState!=='visible'||!navigator.onLine)return;
        const current=new AbortController();request=current;
        const timeout=setTimeout(()=>current.abort(),10000);
        try{
            const response=await fetch('/api/resident/unread',{signal:current.signal});
            if(response.status===401){stop();return;}
            if(!response.ok)throw new Error();const result=await response.json();
            if(current.signal.aborted||!userId)return;
            badge.hidden=result.unread_count===0;badge.textContent=CityReportI18n.number(result.unread_count);
            badge.setAttribute('aria-label',CityReportI18n.t('unread.count',{},result.unread_count));
            const changed=version!==null&&version!==result.version;version=result.version;delay=60000;
            if(changed){
                if(document.body.dataset.view==='resident-reports')ResidentReports.render();
                if(document.body.dataset.view==='home')ResidentDashboard.render();
            }
        }catch{if(userId)delay=Math.min(delay*2,300000);}
        finally{clearTimeout(timeout);if(request===current)request=null;nextAt=Date.now()+(urgent?0:delay);urgent=false;schedule();}
    }
    function resume(){
        if(document.visibilityState!=='visible'||!navigator.onLine){clear();request?.abort();return;}
        schedule(0);
    }
    document.addEventListener('visibilitychange',resume);window.addEventListener('online',resume);window.addEventListener('offline',resume);
    document.addEventListener('cityreport:read',()=>schedule(0));
    document.addEventListener('cityreport:viewchange',()=>schedule());
    document.querySelector('#logout').addEventListener('click',stop,{capture:true});window.addEventListener('pagehide',stop);
    window.UnreadSummary={start(user){if(user.role!=='Mieszkaniec'){stop();return;}if(userId===user.id)return;stop();userId=user.id;version=null;delay=60000;nextAt=0;refresh();},stop,refresh};
})();
