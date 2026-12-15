/* Report-scoped drafts stay in memory; retries retain their exact UUID/payload. */
(() => {
    const drafts=new Map();
    const types=['message','progress','work_planned','work_completed','repair_confirmed','rejection_explanation','information_request'];
    const root=document.querySelector('#report-conversation-composer');
    const t=key=>CityReportI18n.t('conversation.'+key);
    function element(tag,text) { const node=document.createElement(tag);if(text)node.textContent=text;return node; }
    function field(form,name,control,label) {
        const wrapper=element('label');wrapper.append(element('span',label),control);
        control.name=name;control.id='report-message-'+name;form.append(wrapper);return control;
    }
    function select(options) {
        const control=element('select');
        for(const [value,label] of options)control.add(new Option(label,value));
        return control;
    }
    function open(report,user,signal,onSent) {
        const administrator=user.role==='Administrator';
        root.replaceChildren();root.hidden=!administrator && user.role!=='Mieszkaniec';
        if(root.hidden)return;
        const key=user.id+':'+report.id;
        const draft=drafts.get(key) || {body:'',type:'message',status:'',reason:''};drafts.set(key,draft);
        const title=t(administrator?'admin_title':'resident_title');root.append(element('h3',title));
        const form=element('form');form.id='report-message-form';form.setAttribute('aria-label',title);root.append(form);
        const kind=administrator ? field(form,'type',select(types.map(code=>[code,t('type.'+code)])),t('type')) : {value:'message'};
        if(administrator)kind.value=draft.type;
        const body=field(form,'body',element('textarea'),t('body'));
        body.maxLength=4000;body.required=true;body.rows=5;body.value=draft.body;
        const status=administrator ? field(form,'status',select([['',t('keep_status')],...['new','in_progress','resolved','rejected'].map(code=>[code,CityReportI18n.t('status.'+code)])]),t('status')) : {value:''};
        const reason=administrator ? field(form,'reason',element('textarea'),CityReportI18n.t('rejection.reason')) : {value:''};
        if(administrator){status.value=draft.status;reason.maxLength=2000;reason.value=draft.reason;}
        function showReason(){if(administrator){reason.parentElement.hidden=status.value!=='rejected';reason.required=status.value==='rejected';}}
        showReason();
        const evidence=element('div');evidence.id='report-evidence-controls';evidence.hidden=true;form.append(evidence);
        const attachments=AttachmentControls.create(evidence,report,draft,signal);
        const feedback=element('p',draft.sent?t('sent'):'');feedback.id='report-message-feedback';feedback.setAttribute('role','status');feedback.setAttribute('aria-live','polite');form.append(feedback);
        const button=element('button',t('send'));button.type='submit';button.className='primary';button.id='report-message-send';form.append(button);
        function saveDraft(){Object.assign(draft,{body:body.value,type:kind.value,status:status.value,reason:reason.value,sent:false});}
        form.addEventListener('input',()=>{saveDraft();feedback.textContent='';});
        form.addEventListener('change',()=>{saveDraft();showReason();feedback.textContent='';});
        form.addEventListener('submit',async event=>{
            event.preventDefault();if(button.disabled || signal.aborted)return;
            saveDraft();
            if(!draft.body.trim()){feedback.textContent=t('empty');body.focus();return;}
            button.disabled=true;feedback.textContent=t('sending');
            let files;
            try{files=await attachments.stage();}catch(error){if(!signal.aborted){feedback.textContent=error.message;button.disabled=false;}return;}
            if(signal.aborted)return;
            const content={body:draft.body,type:draft.type,status:draft.status,reason:draft.status==='rejected'?draft.reason:'',attachments:files};
            const attemptKey=JSON.stringify(content);
            if(attemptKey!==draft.attemptKey) {
                const payload={body:draft.body,type:draft.type,request_id:crypto.randomUUID()};
                if(files.length)payload.attachments=files;
                if(draft.status){payload.status=draft.status;payload.expected_status_version=report.status_version;}
                if(draft.status==='rejected')payload.reason=draft.reason;
                Object.assign(draft,{attemptKey,payload});
            }
            const controls=[...form.elements];controls.forEach(control=>{control.disabled=true;});
            form.setAttribute('aria-busy','true');feedback.textContent=t('sending');
            try {
                const response=await fetch('/api/reports/'+report.id+'/messages',{
                    method:'POST',headers:{'Content-Type':'application/json',...CityReportI18n.headers()},body:JSON.stringify(draft.payload),signal,
                });
                if(response.status===401){location.replace('/login'+location.hash);return;}
                const result=await response.json();
                if(!response.ok)throw new Error(result.error || t('failed'));
                if(signal.aborted)return;
                attachments.dispose();
                drafts.set(key,{body:'',type:'message',status:'',reason:'',sent:true});
                await onSent();
            } catch(error) {
                if(!signal.aborted)feedback.textContent=error instanceof TypeError?t('failed'):error.message;
            } finally {
                if(!signal.aborted){controls.forEach(control=>{control.disabled=false;});form.setAttribute('aria-busy','false');}
            }
        });
    }
    window.ReportConversation={open};
})();
