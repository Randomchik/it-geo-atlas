    const layers = /* layers */[];
    const id = n=>'lod-'+n;
    const pair = level=>layers.find(p=>id(p.map)===level || id(p.detail)===level);
    const paired = (a,b)=>pair(a)===pair(b);
    const canvas=graph.container;
    canvas.classList.add('atlas-world');
    canvas.style.marginTop='68px';
    canvas.style.marginBottom='57px';
    const memory=new Map(layers.map(p=>[p,p.home]));
    const history=[];
    const head=document.createElement('header'),foot=document.createElement('footer'),key=document.createElement('aside');
    head.id='pilot-head';
    foot.id='pilot-foot';
    key.id='geo-key';
    head.innerHTML=`<strong><svg width="31" height="31" viewBox="0 0 32 32" fill="none">
        <rect width="32" height="32" rx="9" fill="#154d4d"/>
        <path d="M4 18 Q7 5 17 9 T28 7 M4 23 Q10 10 18 14 T29 12 M5 28 Q11 16 19 20 T28 18"
          stroke="#9fe0c8" stroke-width="1.8" fill="none"/></svg>IT Atlas</strong>
        <nav aria-label="Слои атласа"></nav>
        <div class="zoom"><button aria-label="Уменьшить" data-zoom="-1">−</button><output></output><button aria-label="Увеличить" data-zoom="1">+</button></div>`;
    foot.innerHTML=`<button data-cmd="back">← Назад</button><select aria-label="Открыть тему"></select>
        <button data-cmd="home">Вся карта</button>
        <label class="scrub">Области<input aria-label="От областей к деталям" type="range" min="0" max="100" step="1">Детали</label>
        <button data-cmd="next"></button>`;
    key.innerHTML=`<span class="caption"></span><h1></h1>
        <p><b>●</b>Узел на схеме</p><p><b>⇢</b>Связанная тема</p>
        <p class="causes"><b>→</b>Причина или управление</p>
        <div class="note">Наведите курсор на точку и приблизьте её щипком или Ctrl + колесо.</div>`;
    const aside=document.createElement('aside');
    aside.id='geo-relations';
    document.body.append(head,foot,key,aside);
    const cmd=name=>foot.querySelector('[data-cmd="'+name+'"]');
    const slider=foot.querySelector('input'), select=foot.querySelector('select');
    const mid=()=>({x:canvas.clientWidth/2,y:canvas.clientHeight/2});
    const worldAt=(focus,c=camera())=>({x:(focus.x-c.x)/c.scale,y:(focus.y-c.y)/c.scale});
    const topicAt=(p,world)=>p.topics.find(t=>contains(t.box,world));
    const saved=p=>p.topics.find(t=>t.address===memory.get(p)) || p.topics[0];
    const fit=box=>Math.max(.025,Math.min(5,(canvas.clientWidth-48)/box.width,(canvas.clientHeight-44)/box.height));
    const overview=p=>fit(p.bounds);
    const detail=p=>fit(p.topics[0].box);
    const clamp=a=>Math.max(0,Math.min(1,a));
    const ease=a=>clamp(a)**2*(3-2*clamp(a));
    const progress=(p,s)=>clamp(Math.log(s/overview(p))/Math.log(detail(p)/overview(p)));
    const scaleFor=(p,t)=>overview(p)*(detail(p)/overview(p))**t;
    const layersAt=(p,s)=>id(progress(p,s)<.5?p.map:p.detail);
    const memoryFor=(p,focus)=>topicAt(p,worldAt(focus)) || saved(p);
    const assignInk=(node,kind)=>{
        if(node?.isConnected && node.dataset?.ink!==kind) node.setAttribute('data-ink',kind);
    };
    let lastPair, motion, tick, gesture, highlighted, inspected, lastAnchor;
    function inspect(p,t){
        if(inspected===t) return;
        inspected=t;
        aside.replaceChildren();
        const caption=document.createElement('span');
        caption.className='caption';
        caption.textContent='СВЯЗИ ТЕМЫ';
        const label=document.createElement('h2');
        label.textContent=t.label;
        aside.append(caption,label);
        const related=p.relations.filter(r=>r.source===t.address || r.target===t.address);
        for(const r of related){
            const outgoing=r.source===t.address;
            const other=p.topics.find(u=>u.address===(outgoing?r.target:r.source));
            const row=document.createElement('div');
            const direction=outgoing?'→ ':'← ';
            const target=document.createElement('strong');
            target.textContent=direction+other.label;
            row.append(target,document.createTextNode(r.label));
            aside.append(row);
        }
        if(!related.length) aside.append(document.createTextNode('У этой темы нет прямых связей с соседними кадрами.'));
        for(const node of canvas.querySelectorAll('[data-spot]')) {
            node.dataset.tracked=String(node.dataset.spot===t.address);
        }
    }
    canvas.addEventListener('pointermove',event=>{
        const p=pair(active);
        if(!p || motion || key.hidden || active!==id(p.map)) return;
        const r=canvas.getBoundingClientRect();
        const t=topicAt(p,worldAt({x:event.clientX-r.left,y:event.clientY-r.top}));
        if(t) inspect(p,t);
    });
    function paintAtlas() {
        const p=pair(active);
        if(!p) return;
        for (const n of [p.map,p.detail]) {
            const children=layerCells.get(id(n))[0].children.slice();
            while(children.length) {
                const c=children.pop();
                if(c.children) children.push(...c.children);
                const state=view.getState(c);
                if(!state) continue;
                const kind=n===p.detail?'detail':c.id.startsWith('land-')?'land':
                    c.id.startsWith('hint-')?'hint':/^(title-|region-title-)/.test(c.id)?'label':'map';
                for(const shape of [state.shape,state.text,...(state.overlays?.getValues() || [])]){
                    assignInk(shape?.node,kind);
                }
                if(n===p.map && c.id.startsWith('spot-') && state.shape?.node) {
                    state.shape.node.dataset.spot=c.id.slice(5);
                }
            }
        }
        blend(p,view.scale);
    }
    const getCellAt=graph.getCellAt;
    graph.getCellAt=function(x,y,parent,...rest){
        if(!parent || parent===graph.getModel().getRoot()) {
            parent=layerCells.get(active)?.[0] || parent;
        }
        return getCellAt.call(this,x,y,parent,...rest);
    };
    function blend(p,scale) {
        const u=progress(p,scale);
        const read=ease((u-.24)/.40), map=1-ease((u-.28)/.32);
        const mode=u<.5?'map':'detail';
        canvas.style.setProperty('--land',1-.91*ease((u-.17)/.56));
        canvas.style.setProperty('--label',1-ease((u-.15)/.25));
        canvas.style.setProperty('--hint',1-ease((u-.11)/.20));
        canvas.style.setProperty('--map',map);
        canvas.style.setProperty('--detail',read);
        canvas.dataset.hit=mode;
        if(lastPair!==p){
            select.replaceChildren(new Option('Выберите тему',''));
            for(const t of p.topics) select.add(new Option(t.label,t.address));
            key.querySelector('.caption').textContent=p.title.toUpperCase()+'   /   '+p.topics.length+' ТЕМ';
            key.querySelector('h1').textContent=p.map===1?'Как байты становятся запросом?':'Как программа получает байты от ОС?';
            key.querySelector('.causes').hidden=p.map===1;
            lastPair=p;
        }
        key.style.opacity=1-ease(u/.19);
        const pos=camera();
        const left=p.bounds.x*pos.scale+pos.x;
        const right=canvas.clientWidth-left-p.bounds.width*pos.scale;
        const hide=Math.min(left,right)<292 || u>.20 || canvas.clientHeight<520;
        aside.style.opacity=key.style.opacity;
        key.hidden=aside.hidden=hide;
        if(!hide && !p.topics.includes(inspected)) inspect(p,saved(p));
        for(const b of head.querySelectorAll('[data-layer]')) b.setAttribute('aria-current',String(+b.dataset.layer===p[mode]));
        head.querySelector('output').textContent=Math.round(scale*100)+'%';
        slider.value=Math.round(u*100);
        cmd('back').disabled=!history.length;
        cmd('next').textContent=mode==='map'?'К схеме →':p===layers[0]?'К карте ОС →':'К областям ↑';
    }
    function updatePosition(){
        if(motion) return;
        const p=pair(active);
        if(!p) return;
        const detailView=active===id(p.detail);
        const t=detailView && topicAt(p,worldAt(mid()));
        if(t) memory.set(p,t.address);
        select.value=t?.address || '';
        for(const node of canvas.querySelectorAll('[data-spot]')) {
            node.dataset.current=String(highlighted===node.dataset.spot && !detailView);
        }
    }
    const svg=()=>view.getDrawPane().ownerSVGElement;
    function commit(p,scale,world,focus) {
        const host=svg();
        host.style.removeProperty('transform');
        host.style.removeProperty('transform-origin');
        motion=undefined;
        handOff(layersAt(p,scale),scale,world,focus);
        if(gesture && gesture.world===world) lastAnchor={focus,world,p,cam:camera()};
        else lastAnchor=undefined;
        updatePosition();
        blend(p,scale);
    }
    function cancelMotion(){
        cancelAnimationFrame(tick);
        if(!motion) return;
        const {p,scale,world,focus}=motion;
        commit(p,scale,world,focus);
    }
    function paintFrame(now){
        const job=motion;
        if(!job) return;
        const u=reducedMotion.matches ? 1 : clamp((now-job.start)/job.duration);
        const k=1-(1-u)**3;
        const s=job.from.scale*(job.to/job.from.scale)**k;
        const f={x:job.a.x+(job.b.x-job.a.x)*k,y:job.a.y+(job.b.y-job.a.y)*k};
        job.scale=s;
        job.focus=f;
        if(u>=1) return commit(job.p,s,job.world,f);
        const factor=s/job.base.scale;
        const dx=f.x-(job.world.x*s+job.base.x*factor)+canvas.scrollLeft*(1-factor);
        const dy=f.y-(job.world.y*s+job.base.y*factor)+canvas.scrollTop*(1-factor);
        const host=svg();
        host.style.transformOrigin='0 0';
        host.style.transform='matrix('+factor+',0,0,'+factor+','+dx+','+dy+')';
        blend(job.p,s);
        tick=requestAnimationFrame(paintFrame);
    }
    function animate(p,to,world,focus,duration=300){
        cancelAnimationFrame(tick);
        const base=camera();
        const from=motion ? {scale:motion.scale,x:motion.focus.x-motion.world.x*motion.scale,
            y:motion.focus.y-motion.world.y*motion.scale} : base;
        const start={x:world.x*from.scale+from.x,y:world.y*from.scale+from.y};
        motion={p,world,base,from,to,a:start,b:focus,scale:from.scale,focus:start,start:performance.now(),duration};
        tick=requestAnimationFrame(paintFrame);
    }
    function remember(){
        if(!active) return;
        history.push({p:pair(active),s:view.scale,world:worldAt(mid()),address:memory.get(pair(active))});
        if(history.length>60) history.shift();
    }
    function open(n,address,initial=false){
        cancelMotion();
        const p=pair(id(n));
        if(!p || !overviewBounds()) return;
        const current=pair(active);
        gesture=undefined;
        if(!initial) remember();
        const t=p.topics.find(t=>t.address===address) || saved(p);
        if(address) memory.set(p,t.address);
        if(n===p.map) inspected=null;
        highlighted=address || (current===p && active===id(p.detail) ? memory.get(p) : null);
        const box=n===p.map?p.bounds:t.box;
        const s=fit(box),world=center(box);
        if(initial || reducedMotion.matches) {
            cancelNavigation();
            commit(p,s,world,mid());
        } else if(current===p) {
            cancelNavigation();
            animate(p,s,world,mid(),430);
        } else {
            void navigate(id(n),()=>commit(p,s,world,mid()));
        }
    }
    let blockedUntil=0,blockedDirection=0;
    function cross(p,direction,t){
        if(direction<0) return open(layers[0].detail,memory.get(layers[0]));
        const next=layers[1];
        const target=t.links?.find(addr=>next.topics.some(u=>u.address===addr));
        open(next.map,target);
    }
    function zoomBy(factor,focus,button=false) {
        if(!active || pending) return;
        const p=pair(active);
        const now=performance.now(),dir=Math.sign(factor-1);
        if(!gesture || gesture.dir!==dir || now-gesture.time>330 ||
           Math.hypot(gesture.focus.x-focus.x,gesture.focus.y-focus.y)>12){
            cancelMotion();
            const c=camera();
            const anchored=lastAnchor?.p===p && c.scale===lastAnchor.cam.scale &&
                Math.hypot(c.x-lastAnchor.cam.x,c.y-lastAnchor.cam.y)<1 &&
                Math.hypot(focus.x-lastAnchor.focus.x,focus.y-lastAnchor.focus.y)<1;
            const world=anchored ? lastAnchor.world : worldAt(focus);
            const t=topicAt(p,world);
            if(t) memory.set(p,t.address);
            gesture={dir,world,focus,from:active,goal:view.scale,time:now};
        }
        gesture.time=now;
        const g=gesture;
        let to=g.goal*factor;
        const fromMap=g.from===id(p.map);
        if(fromMap && dir>0) to=Math.min(detail(p),to);
        if(!fromMap && dir<0) to=Math.max(overview(p),to);
        if(!fromMap && dir>0 && p===layers[0] && to>Math.min(4.8,detail(p)*2.55) && topicAt(p,g.world)){
            cross(p,1,topicAt(p,g.world));
            blockedUntil=now+390;
            blockedDirection=dir;
            return;
        }
        if(fromMap && dir<0 && p===layers[1] && to<overview(p)*.74){
            cross(p,-1);
            blockedUntil=now+390;
            blockedDirection=dir;
            return;
        }
        to=Math.min(5,Math.max(overview(p),to));
        if(to===g.goal) return;
        g.goal=to;
        animate(p,to,g.world,g.focus,button?230:145);
    }
    window.addEventListener('wheel',e=>{
        if(!e.deltaY || !(e.ctrlKey || e.metaKey)) return;
        const r=canvas.getBoundingClientRect();
        if(e.clientX<r.left || e.clientY<r.top || e.clientX>r.right || e.clientY>r.bottom) return;
        e.preventDefault();
        e.stopImmediatePropagation();
        if(blockedDirection===-Math.sign(e.deltaY) && performance.now()<blockedUntil){
            blockedUntil=performance.now()+390;
            return;
        }
        const delta=e.deltaY*(e.deltaMode===1?16:1);
        zoomBy(Math.exp(Math.max(-.34,Math.min(.34,-delta*.006))),{x:e.clientX-r.left,y:e.clientY-r.top});
    },{capture:true,passive:false});
    function scheduleZoom() {}
    const run=graph.executeCustomActions;
    graph.executeCustomActions=function(actions,done){
        const box=actions?.length===1 && actions[0].viewbox;
        if(!box?.atlasLod) return run.apply(this,arguments);
        const p=pair(box.atlasLod);
        if(!p) return;
        const isMap=box.atlasLod===id(p.map);
        const t=isMap ? null : topicAt(p,center(box));
        open(isMap?p.map:p.detail,t?.address);
        done?.();
    };
    for(const p of layers) for(const n of [p.map,p.detail]){
        const b=document.createElement('button');
        b.dataset.layer=n;
        const name=p.title+' · '+(n===p.map?'карта':'схемы');
        b.title=name;
        b.setAttribute('aria-label',name);
        b.innerHTML='<span>'+String(n).padStart(2,'0')+'</span><i>'+name+'</i>';
        b.onclick=()=>open(n);
        head.querySelector('nav').append(b);
    }
    for(const b of head.querySelectorAll('[data-zoom]')) b.onclick=()=>{
        gesture=undefined;
        zoomBy(Math.pow(1.36,+b.dataset.zoom),mid(),true);
    };
    cmd('home').onclick=()=>open(pair(active).map);
    cmd('back').onclick=()=>{
        cancelMotion();
        const h=history.pop();
        if(!h) return;
        gesture=undefined;
        memory.set(h.p,h.address);
        highlighted=h.address;
        commit(h.p,h.s,h.world,mid());
    };
    cmd('next').onclick=()=>{
        const p=pair(active);
        if(active===id(p.map)) return open(p.detail,memory.get(p));
        if(p===layers[1]) return open(p.map);
        cross(p,1,memoryFor(p,mid()));
    };
    select.onchange=()=>{if(select.value) open(pair(active).detail,select.value);};
    let scrubAnchor;
    slider.onpointerdown=()=>{
        cancelMotion();
        const p=pair(active),c=camera();
        const t=p.topics.includes(inspected)?inspected:saved(p);
        const world=active===id(p.map)?{x:t.point[0],y:t.point[1]}:worldAt(mid());
        let focus={x:world.x*c.scale+c.x,y:world.y*c.scale+c.y};
        if(focus.x<0 || focus.x>canvas.clientWidth || focus.y<0 || focus.y>canvas.clientHeight) focus=mid();
        scrubAnchor={world:worldAt(focus),focus};
    };
    slider.onchange=()=>{scrubAnchor=undefined;};
    slider.oninput=()=>{
        const p=pair(active);
        gesture=undefined;
        const k=+slider.value/100;
        const a=scrubAnchor || {world:worldAt(mid()),focus:mid()};
        animate(p,scaleFor(p,k),a.world,a.focus,120);
    };
    canvas.addEventListener('pointerdown',()=>{gesture=undefined;cancelMotion();},true);
    let scrollTimer;
    canvas.addEventListener('scroll',()=>{
        clearTimeout(scrollTimer);
        scrollTimer=setTimeout(()=>{
            if(motion || !pair(active)) return;
            const c=camera();
            if(!lastAnchor || Math.hypot(c.x-lastAnchor.cam.x,c.y-lastAnchor.cam.y)>1) gesture=undefined;
            updatePosition();
            blend(pair(active),view.scale);
        },110);
    });
    ui.lightboxFit=()=>open(1,undefined,true);
    let resize;
    function layout(){
        clearTimeout(resize);
        resize=setTimeout(()=>{
            const side=document.querySelector('.atlas-details-panel:not([hidden])');
            canvas.style.marginRight=(side && innerWidth>850 ? side.getBoundingClientRect().width : 0)+'px';
            if(active) open(Number(active.slice(4)),undefined,true);
        },150);
    }
    window.addEventListener('resize',layout);
    setTimeout(()=>{
        ui.chromelessToolbar?.classList.add('geo-unused');
        const panel=document.querySelector('.atlas-details-panel');
        if(panel) new MutationObserver(layout).observe(panel,{attributes:true,attributeFilter:['hidden']});
        ui.lightboxFit();
    },75);
