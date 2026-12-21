// OCR assets load only for advertisers who choose the automatic layout.
window.automaticBanner = function (send, invalidate) {
    const get = id => document.getElementById(id);
    const editor = get('story-editor'), progress = get('story-progress');
    const list = get('story-scenes'), colors = [...editor.querySelectorAll('[type=color]')];
    const edges = [...editor.querySelectorAll('[type=number]')];
    const single = ['brand','action','site'];
    let token = 0, worker, loading, original, ready;
    const byLine = text => text.split('\n').map(line=>line.trim()).filter(Boolean);
    function addScene(title='', items=[]) {
        const row = document.createElement('section');
        row.innerHTML = '<label>Heading<input class="nr-input" maxlength="80"></label>' +
            '<label>Details<textarea class="nr-input" rows="4"></textarea></label>' +
            '<button type="button">Remove scene</button>';
        row.querySelector('input').value = title;
        row.querySelector('textarea').value = items.join('\n');
        row.querySelector('button').onclick = () => { row.remove(); invalidate(); };
        list.append(row);
    }
    get('story-add').onclick = () => {
        addScene();
        list.lastChild.querySelector('input').focus();
        invalidate();
    };
    function drawCrop() {
        const [x,y,r,b] = edges.map(el=>Number(el.value));
        Object.assign(get('story-original').querySelector('span').style,
            {left:x+'%',top:y+'%',width:(r-x)+'%',height:(b-y)+'%'});
    }
    editor.addEventListener('input', () => { drawCrop(); invalidate(); });
    function populate(data) {
        single.forEach(key=>get('story-'+key).value=data[key]);
        get('story-phones').value = data.phones.join('\n');
        get('story-uncertain').textContent = data.uncertain.length ? 'Check these uncertain fragments against the original — '+data.uncertain.join(' · ') : '';
        get('story-raw').textContent = data.original.join('\n') || 'No text found.';
        list.replaceChildren();
        data.pages.forEach(scene=>addScene(scene.title, scene.items));
        colors.forEach((input,i)=>input.value=data.palette[i]);
        edges.forEach((input,i)=>input.value=(data.hero[i]*100).toFixed(1));
        drawCrop();
        editor.hidden = false;
    }
    function read() {
        return {
            ...Object.fromEntries(single.map(key=>[key,get('story-'+key).value])),
            phones:byLine(get('story-phones').value),
            palette:colors.map(input=>input.value),
            hero:edges.map(input=>Number(input.value)/100),
            pages:[...list.children].map(row=>({
                title:row.querySelector('input').value,
                items:byLine(row.querySelector('textarea').value)
            }))
        };
    }
    async function recognise(file, id) {
        if (!window.Tesseract) {
            if (!loading) loading = new Promise((resolve,reject) => {
                const el = document.createElement('script');
                el.src = '/static/ocr/tesseract.min.js';
                el.onload = resolve;
                el.onerror = () => { loading=null; reject(Error('Text reader unavailable.')); };
                document.head.append(el);
            });
            await loading;
        }
        if (id !== token) return [];
        const base = location.origin+'/static/ocr/';
        const engine = await Tesseract.createWorker('eng',1,{
            workerPath:base+'worker.min.js',corePath:base+'tesseract-core-lstm.wasm.js',
            langPath:base,workerBlobURL:false,cacheMethod:'none',logger:msg=>{
                if (id===token && msg.status==='recognizing text')
                    progress.textContent='Reading flyer · '+Math.round(msg.progress*100)+'%';
            }
        });
        try {
            if (id !== token) return [];
            worker = engine;
            const bitmap = await createImageBitmap(file);
            const canvas = document.createElement('canvas');
            const factor = Math.min(1620/bitmap.width,2180/bitmap.height,3);
            const w = canvas.width = Math.max(1,Math.round(bitmap.width*factor));
            const h = canvas.height = Math.max(1,Math.round(bitmap.height*factor));
            const ctx=canvas.getContext('2d');
            ctx.fillStyle='white';
            ctx.fillRect(0,0,w,h);
            ctx.imageSmoothingQuality='high';
            ctx.drawImage(bitmap,0,0,w,h);
            bitmap.close();
            await engine.setParameters({tessedit_pageseg_mode:'11'});
            const {data} = await engine.recognize(canvas,{}, {blocks:true,text:true});
            return (data.blocks || []).flatMap(block=>block.paragraphs.flatMap(p=>p.lines.map(line=>{
                const {x0,y0,x1,y1}=line.bbox;
                return {box:[x0/w,y0/h,x1/w,y1/h],confidence:line.confidence,text:line.text.trim()};
            })));
        } finally {
            if (worker===engine) worker=null;
            await engine.terminate();
        }
    }
    function reset() {
        token++;
        if (worker) worker.terminate();
        worker=null;
        ready=null;
        if (original) URL.revokeObjectURL(original);
        editor.hidden=true;
        list.replaceChildren();
    }
    async function scan(file) {
        if (ready===file) return true;
        reset();
        const id=token;
        original=URL.createObjectURL(file);
        get('story-original').querySelector('img').src=original;
        progress.textContent='Starting the text reader…';
        try {
            const lines = await recognise(file,id).catch(()=>[]);
            if (id!==token) return false;
            progress.textContent='Matching colours and arranging scenes…';
            const form=new FormData();
            form.append('layout','story');
            form.append('output','analyse');
            form.append('file',file);
            form.append('lines',JSON.stringify(lines));
            const data=await (await send(get('flyer-studio').dataset.render,form)).json();
            if (id!==token) return false;
            populate(data);
            ready=file;
            progress.textContent=lines.length
                ? data.pages.length+' scenes · '+lines.length+' lines detected. Review the text below.'
                : 'No reliable text detected. Fill in the details below or use Full artwork.';
            return lines.length>0;
        } catch(error) {
            if (id===token) progress.textContent=error.message;
            return false;
        }
    }
    return {read,scan,reset};
};
