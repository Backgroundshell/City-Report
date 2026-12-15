/* Only visible, successfully rendered administrator messages are acknowledged. */
(() => {
    function observe(reportId,signal,user) {
        if(user.role!=='Mieszkaniec')return {add(){}};
        const visible=new Map(), acknowledged=new Set();let timer,running=false;
        const observer=new IntersectionObserver(entries=>{
            for(const entry of entries)visible.set(entry.target,entry.isIntersecting);
            schedule();
        });
        function schedule(){if(!timer&&!running&&!signal.aborted&&document.visibilityState==='visible')timer=setTimeout(flush,150);}
        async function flush(){
            timer=null;
            if(signal.aborted||document.visibilityState!=='visible')return;
            const ids=[...visible].filter(([element,shown])=>{
                const rect=element.getBoundingClientRect();
                return shown&&element.isConnected&&rect.width>0&&rect.height>0&&rect.bottom>0&&rect.top<innerHeight&&!acknowledged.has(Number(element.dataset.eventId));
            })
                .map(([element])=>Number(element.dataset.eventId)).slice(0,100);
            if(!ids.length)return;
            running=true;
            try{
                const response=await fetch('/api/reports/'+reportId+'/read',{method:'POST',
                    headers:{'Content-Type':'application/json'},body:JSON.stringify({event_ids:ids}),signal});
                if(response.ok){for(const id of ids)acknowledged.add(id);document.dispatchEvent(new CustomEvent('cityreport:read',{detail:reportId}));}
            }catch{}
            finally{running=false;}
        }
        document.addEventListener('visibilitychange',schedule);window.addEventListener('online',schedule);
        signal.addEventListener('abort',()=>{clearTimeout(timer);observer.disconnect();document.removeEventListener('visibilitychange',schedule);window.removeEventListener('online',schedule);},{once:true});
        return {add(element,event){if(event.actor_role==='administrator'&&event.event_type==='message')observer.observe(element);}};
    }
    window.ReportReadReceipts={observe};
})();
