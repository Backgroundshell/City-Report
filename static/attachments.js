/* Shared report evidence queue; Files/UUIDs remain in memory across navigation. */
(() => {
    const formats={jpg:['image/jpeg',10000000],jpeg:['image/jpeg',10000000],png:['image/png',10000000],webp:['image/webp',10000000],
        mp4:['video/mp4',100000000],mov:['video/quicktime',100000000],webm:['video/webm',100000000],
        pdf:['application/pdf',20000000],txt:['text/plain',20000000],docx:['application/vnd.openxmlformats-officedocument.wordprocessingml.document',20000000]};
    const t=key=>CityReportI18n.t('attachments.'+key);
    const node=(tag,text)=>{const e=document.createElement(tag);if(text)e.textContent=text;return e;};
    function preview(parent,file,url,urls) {
        const button=node('button',t('preview'));button.type='button';parent.append(button);
        button.onclick=()=>{
            button.remove();
            if(file.media_type.startsWith('image/')){const image=node('img');image.loading='lazy';image.alt=file.filename;image.src=url();parent.append(image);}
            else if(file.media_type.startsWith('video/')){
                const video=node('video');video.controls=true;video.preload='none';video.src=url();
                video.addEventListener('error',()=>parent.append(node('p',t('fallback'))),{once:true});parent.append(video);
            } else parent.append(node('p',t('fallback')));
        };
    }
    function create(parent,report,draft,signal) {
        parent.hidden=false;parent.className='attachment-controls';draft.files ||= [];
        const urls=new Set();let busy=false;
        const input=node('input');input.type='file';input.multiple=true;input.className='sr-only';input.tabIndex=-1;input.accept=Object.keys(formats).map(x=>'.'+x).join(',');input.setAttribute('aria-label',t('choose'));
        const choose=node('button',t('choose'));choose.type='button';choose.className='ghost';choose.onclick=()=>input.click();
        const help=node('p',t('limits'));const feedback=node('p');feedback.setAttribute('role','status');
        const list=node('ul');parent.append(input,choose,help,list,feedback);
        PhotoCapture.button(parent,input,signal);
        function urlFor(entry){const url=URL.createObjectURL(entry.file);urls.add(url);return url;}
        function cancel(entry){entry.xhr?.abort();}
        function draw() {
            list.querySelectorAll('video').forEach(video=>{video.pause();video.removeAttribute('src');video.load();});
            for(const url of urls)URL.revokeObjectURL(url);urls.clear();
            list.replaceChildren();input.disabled=busy;
            parent.querySelectorAll(':scope > button').forEach(button=>{button.disabled=busy;});
            for(const entry of draft.files){
                const row=node('li');row.append(node('span',entry.file.name+' · '+CityReportI18n.number(entry.file.size)+' B'));
                const progress=node('progress');progress.max=100;progress.value=entry.progress||0;progress.setAttribute('aria-label',entry.file.name);row.append(progress);entry.progressNode=progress;
                row.append(node('span',t(entry.id?'ready':entry.error?'failed':entry.xhr?'uploading':'pending')));
                const remove=node('button',entry.xhr?t('cancel'):t('remove'));remove.type='button';remove.disabled=busy&&!entry.xhr;
                remove.onclick=async()=>{
                    if(entry.xhr){cancel(entry);return;}
                    if(entry.id){
                        remove.disabled=true;
                        entry.removal=fetch('/api/attachments/'+entry.id+'/cancel',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'})
                            .then(response=>{if(!response.ok&&response.status!==404)throw new Error(t('failed'));});
                        try{await entry.removal;}catch{feedback.textContent=t('failed');remove.disabled=false;return;}
                        finally{entry.removal=null;}
                    }
                    draft.files=draft.files.filter(item=>item!==entry);draw();
                };row.append(remove);
                const retry=node('button',t('retry'));retry.type='button';retry.disabled=busy||!!entry.id||!!entry.xhr;
                retry.onclick=()=>upload(entry).catch(error=>{feedback.textContent=error.message;});row.append(retry);
                preview(row,{filename:entry.file.name,media_type:entry.media},()=>urlFor(entry),urls);list.append(row);
            }
        }
        function upload(entry) {
            if(entry.id)return Promise.resolve(entry.id);
            if(entry.promise)return entry.promise;
            if(signal.aborted)return Promise.reject(new Error(t('cancelled')));
            entry.error=false;entry.progress=0;
            entry.promise=new Promise((resolve,reject)=>{
                const xhr=new XMLHttpRequest();entry.xhr=xhr;
                xhr.open('POST','/api/reports/'+report.id+'/attachments');xhr.timeout=200000;
                xhr.setRequestHeader('Content-Type',entry.media);xhr.setRequestHeader('X-Filename',encodeURIComponent(entry.file.name));
                xhr.upload.onprogress=event=>{if(event.lengthComputable){entry.progress=Math.round(event.loaded/event.total*100);if(entry.progressNode)entry.progressNode.value=entry.progress;}};
                const finish=(error,result)=>{
                    entry.xhr=null;entry.error=!!error;
                    if(result){entry.id=result.id;entry.progress=100;}
                    if(!signal.aborted)draw();
                    if(error)reject(new Error(error));else resolve(entry.id);
                };
                xhr.onload=()=>{
                    let result;try{result=JSON.parse(xhr.responseText);}catch{finish(t('failed'));return;}
                    if(xhr.status===201)finish(null,result);
                    else finish(xhr.status===507?t('quota'):[413,415].includes(xhr.status)?t('large'):t('failed'));
                };
                xhr.onerror=()=>finish(t('failed'));xhr.ontimeout=()=>finish(t('failed'));xhr.onabort=()=>finish(t('cancelled'));
                draw();xhr.send(entry.file);
            });
            return entry.promise.finally(()=>{entry.promise=null;});
        }
        input.onchange=()=>{
            feedback.textContent='';
            for(const file of input.files){
                const format=formats[file.name.split('.').pop().toLowerCase()];
                if(!format||file.size<1||file.size>format[1]||draft.files.length>=10||draft.files.reduce((sum,e)=>sum+e.file.size,0)+file.size>150000000){feedback.textContent=t('large');continue;}
                draft.files.push({file,media:format[0],progress:0});
            }
            input.value='';draw();
        };
        signal.addEventListener('abort',()=>{for(const entry of draft.files)cancel(entry);for(const url of urls)URL.revokeObjectURL(url);urls.clear();},{once:true});
        draw();
        return {async stage(){busy=true;draw();try{await Promise.all(draft.files.map(e=>e.removal));for(const entry of draft.files)await upload(entry);return draft.files.map(e=>e.id);}finally{busy=false;if(!signal.aborted)draw();}},
            dispose(){for(const url of urls)URL.revokeObjectURL(url);urls.clear();}};
    }
    function render(parent,files,signal){
        for(const file of files||[]){
            const row=node('div');row.className='attachment-download';
            const link=node('a',file.filename+' · '+CityReportI18n.number(file.size)+' B · '+t('download'));
            link.href='/api/attachments/'+file.id;link.setAttribute('download',file.filename);row.append(link);
            preview(row,file,()=>link.href);parent.append(row);
            signal.addEventListener('abort',()=>{row.querySelectorAll('video').forEach(video=>{video.pause();video.removeAttribute('src');video.load();});},{once:true});
        }
    }
    window.AttachmentControls={create,render};
})();
