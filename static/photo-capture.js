/* Camera access only follows an explicit action; nothing uploads before confirmation. */
(() => {
    let active;
    const t=key=>CityReportI18n.t('camera.'+key);
    const node=(tag,text)=>{const e=document.createElement(tag);if(text)e.textContent=text;return e;};
    const localized=(tag,key)=>{const e=node(tag);CityReportI18n.text(e,'camera.'+key);return e;};
    function open({signal,onConfirm}){
        active?.();
        const dialog=node('dialog');dialog.className='photo-capture';dialog.setAttribute('aria-label',t('title'));dialog.dataset.i18nLabel='camera.title';
        const title=localized('h2','title'),feedback=node('p'),video=node('video'),image=node('img'),actions=node('div');
        feedback.setAttribute('role','status');video.autoplay=true;video.muted=true;video.playsInline=true;
        image.hidden=true;image.alt=t('preview');image.dataset.i18nAlt='camera.preview';image.style.imageOrientation='from-image';
        const shutter=localized('button','take'),retake=localized('button','retake'),confirm=localized('button','confirm'),
            gallery=localized('button','gallery'),close=localized('button','close'),input=node('input');
        for(const button of [shutter,retake,confirm,gallery,close])button.type='button';
        shutter.disabled=true;confirm.disabled=true;retake.hidden=true;
        input.type='file';input.accept='image/jpeg,image/png,image/webp';input.hidden=true;
        actions.append(shutter,retake,confirm,gallery,close);dialog.append(title,video,image,feedback,actions,input);document.body.append(dialog);
        let stream,blob,url,disposed=false,generation=0;
        function stop(){generation++;stream?.getTracks().forEach(track=>track.stop());stream=null;video.pause();video.srcObject=null;}
        function revoke(){if(url)URL.revokeObjectURL(url);url=null;}
        function finish(){if(disposed)return;disposed=true;stop();revoke();dialog.close();dialog.remove();signal?.removeEventListener('abort',finish);if(active===finish)active=null;}
        active=finish;signal?.addEventListener('abort',finish,{once:true});
        close.onclick=finish;dialog.addEventListener('cancel',event=>{event.preventDefault();finish();});
        dialog.showModal();
        async function start(){
            stop();revoke();blob=null;image.hidden=true;video.hidden=false;confirm.disabled=true;shutter.hidden=false;retake.hidden=true;shutter.disabled=true;
            const attempt=generation;
            feedback.textContent=t('starting');
            try{
                if(!window.isSecureContext||!navigator.mediaDevices?.getUserMedia)throw new Error();
                const pending=await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:'environment'},width:{ideal:1920,max:4096},height:{ideal:1080,max:4096}},audio:false});
                if(disposed||generation!==attempt){pending.getTracks().forEach(track=>track.stop());return;}
                stream=pending;video.srcObject=stream;await video.play();if(disposed||generation!==attempt)return;
                shutter.disabled=false;feedback.textContent=t('ready');
            }catch{if(!disposed&&generation===attempt){stop();feedback.textContent=t('fallback');shutter.disabled=true;}}
        }
        function selected(value){
            if(disposed)return;stop();revoke();blob=value;url=URL.createObjectURL(value);image.src=url;image.hidden=false;video.hidden=true;
            shutter.hidden=true;retake.hidden=false;confirm.disabled=false;feedback.textContent=t('review');
        }
        shutter.onclick=()=>{
            if(!video.videoWidth||!video.videoHeight)return;
            const canvas=document.createElement('canvas');canvas.width=video.videoWidth;canvas.height=video.videoHeight;
            canvas.getContext('2d').drawImage(video,0,0);
            canvas.toBlob(value=>{if(value)selected(value);else feedback.textContent=t('failed');},'image/jpeg',0.9);
        };
        retake.onclick=start;gallery.onclick=()=>input.click();
        input.onchange=()=>{
            const file=input.files[0];input.value='';
            if(!file)return;
            if(!['image/jpeg','image/png','image/webp'].includes(file.type)||file.size>8*1024*1024){feedback.textContent=t('failed');return;}
            selected(file);
        };
        confirm.onclick=async()=>{
            if(!blob)return;confirm.disabled=true;
            try{
                const bitmap=window.createImageBitmap?await createImageBitmap(blob,{imageOrientation:'from-image'}):await new Promise((resolve,reject)=>{
                    if(image.complete&&image.naturalWidth)resolve(image);else{image.onload=()=>resolve(image);image.onerror=reject;}
                });
                if(disposed){bitmap.close?.();return;}
                const width=bitmap.naturalWidth||bitmap.width,height=bitmap.naturalHeight||bitmap.height;
                if(width*height>25000000){bitmap.close?.();throw new Error();}
                const canvas=document.createElement('canvas');canvas.width=width;canvas.height=height;
                canvas.getContext('2d').drawImage(bitmap,0,0);bitmap.close?.();
                const clean=await new Promise(resolve=>canvas.toBlob(resolve,'image/jpeg',0.9));
                if(disposed)return;
                if(!clean||clean.size>8*1024*1024)throw new Error();
                const file=new File([clean],'camera-'+Date.now()+'.jpg',{type:'image/jpeg'});finish();onConfirm(file);
            }catch{if(!disposed){feedback.textContent=t('failed');confirm.disabled=false;}}
        };
        start();return finish;
    }
    function button(parent,input,signal){
        const capture=localized('button','open');capture.type='button';capture.className='ghost';
        capture.onclick=()=>open({signal,onConfirm(file){const transfer=new DataTransfer();transfer.items.add(file);input.files=transfer.files;input.dispatchEvent(new Event('change',{bubbles:true}));}});
        const gallery=localized('button','gallery');gallery.type='button';gallery.className='ghost';gallery.onclick=()=>input.click();
        parent.append(capture,gallery);
        if(!input.multiple){
            const remove=localized('button','remove');remove.type='button';remove.className='ghost';remove.disabled=!input.files.length;
            input.addEventListener('change',()=>{remove.disabled=!input.files.length;});
            remove.onclick=()=>{input.value='';input.dispatchEvent(new Event('change',{bubbles:true}));};parent.append(remove);
        }
        return capture;
    }
    window.PhotoCapture={open,button};
})();
