    const layers = /* layers */[];
    const id = n=>'lod-'+n;
    const pair = level=>layers.find(p=>id(p.map)===level || id(p.detail)===level);
    const paired = (a,b)=>pair(a)===pair(b);
    const canvas=graph.container;
    canvas.classList.add('atlas-world');
    const memory=new Map(layers.map(p=>[p,p.home]));
    const history=[];
    const popups=createTopicPopups({graph,canvas,follow:item=>open(item.layer,item.address)});
    const levels=layers.flatMap(p=>[
        {id:id(p.map),label:p.title+' · карта'},
        {id:id(p.detail),label:p.title+' · схемы'}
    ]);
    const note=document.createElement('section');
    note.className='geo-note';
    const tools=document.createElement('div');
    tools.innerHTML=`<div class="geo-zoom"><button aria-label="Уменьшить" data-zoom="-1">−</button><output></output>
        <button aria-label="Увеличить" data-zoom="1">+</button></div>
        <label class="geo-scale">Карта<input aria-label="От областей к деталям" type="range" min="0" max="100" step="1">Детали</label>`;
    const slider=tools.querySelector('input');
    const panelData=p=>({levels,active,topics:p.topics.map(t=>({
        label:t.label,id:t.address,viewbox:{...t.box,atlasLod:id(p.detail)}
    }))});
    let panel, lastLevel, motion, tick, gesture, highlighted, lastAnchor, bridge;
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
    let tracked;
    const arrows=new Map();
    const headings=[];
    function describe(p,t){
        note.replaceChildren();
        const add=(text,tag='div')=>{
            const line=document.createElement(tag);
            line.textContent=text;
            note.append(line);
        };
        if(!t){
            if(active===id(p.map)){
                add('Наведите на область', 'strong');
                add('Пунктир связывает темы. Сплошные стрелки показывают причины и управление.');
            } else {
                add('↗  Подробнее о компоненте', 'strong');
                add('Наведите на стрелку у фигуры, чтобы увидеть связанные схемы.');
            }
            add('Для зума используйте щипок или Ctrl + колесо.');
            return;
        }
        add(t.label,'strong');
        for(const r of p.relations){
            if(r.source===t.address || r.target===t.address) add((r.source===t.address?'→ ':'← ')+r.label);
        }
        if(note.childElementCount===1) add('Нажмите, чтобы открыть схему.');
    }
    function track(key,t,domain){
        if(key===tracked) return;
        tracked=key;
        for(const node of canvas.querySelectorAll('[data-tracked]')) node.removeAttribute('data-tracked');
        const related=arrows.get(key);
        canvas.toggleAttribute('data-highlighting',!!related?.length);
        for(const node of related || []) node.setAttribute('data-tracked','');
        if(t) canvas.querySelector('[data-spot="'+t.address+'"]')?.setAttribute('data-tracked','');
        const p=pair(active);
        if(domain){
            note.replaceChildren();
            const heading=document.createElement('strong');
            heading.textContent=domain.label;
            note.append(heading,'Выделены связи всех тем области.');
        } else if(p) describe(p,t);
    }
    function suspend(){
        track(undefined);
        popups.hide();
    }
    canvas.addEventListener('pointermove',event=>{
        const p=pair(active);
        if(!p || motion || pending || event.buttons) return;
        if(active===id(p.map)){
            const r=canvas.getBoundingClientRect();
            const at=worldAt({x:event.clientX-r.left,y:event.clientY-r.top});
            const domain=headings.find(h=>contains(h.box,at));
            if(domain) return track(domain.key,null,domain);
            const t=topicAt(p,at);
            track(t && 'pin-'+t.address,t);
        } else {
            const node=event.target.closest('[data-participant]');
            track(node?.dataset.participant);
        }
    });
    canvas.addEventListener('pointerleave',()=>track(undefined));
    function paintAtlas(){
        const p=pair(active);
        if(!p) return;
        track(undefined);
        arrows.clear();
        headings.length=0;
        for (const n of [p.map,p.detail]){
            const children=layerCells.get(id(n))[0].children.slice();
            while(children.length){
                const c=children.pop();
                if(c.children) children.push(...c.children);
                const state=view.getState(c);
                if(!state) continue;
                const kind=n===p.detail?'detail':c.id.startsWith('land-')?'land':
                    c.id.startsWith('hint-')?'hint':/^(title-|region-title-)/.test(c.id)?'label':'map';
                if(c.id.startsWith('region-title-')){
                    headings.push({key:c.id,box:c.geometry,label:graph.convertValueToString(c)});
                }
                for(const shape of [state.shape,state.text,...(state.overlays?.getValues() || [])]){
                    const node=shape?.node;
                    if(!node?.isConnected) continue;
                    node.dataset.ink=kind;
                    if(c.edge){
                        node.dataset.arrow=c.id;
                        for(const end of [c.source,c.target]){
                            if(!end) continue;
                            if(!arrows.has(end.id)) arrows.set(end.id,[]);
                            arrows.get(end.id).push(node);
                        }
                        if(shape===state.shape) for(const path of node.querySelectorAll('path[stroke]')){
                            const w=Number(path.getAttribute('stroke-width') || 1);
                            path.style.setProperty('--weight',String(w*1.65));
                        }
                    } else if(n===p.detail) node.dataset.participant=c.id;
                    else if(c.id.startsWith('spot-')) node.dataset.spot=c.id.slice(5);
                }
            }
        }
        for(const h of headings){
            const topics=p.topics.filter(t=>h.key==='region-title-'+p.map+'-'+t.domain);
            arrows.set(h.key,topics.flatMap(t=>arrows.get('pin-'+t.address) || []));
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

        tools.querySelector('output').textContent=Math.round(scale*100)+'%';
        if(!scrubAnchor) slider.value=Math.round(u*100);
    }
    function updatePosition(){
        if(motion || !panel) return;
        const p=pair(active);
        if(!p) return;
        const detailView=active===id(p.detail);
        const t=detailView && topicAt(p,worldAt(mid()));
        if(t) memory.set(p,t.address);
        if(lastLevel!==active){
            panel.update(panelData(p));
            describe(p);
            lastLevel=active;
        }
        document.querySelector('[data-atlas-action=back]').disabled=!history.length;
        for(const node of canvas.querySelectorAll('[data-spot]')){
            node.dataset.current=String(highlighted===node.dataset.spot && !detailView);
        }
        popups.refresh(detailView?p.portals:[]);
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
        if(!motion) suspend();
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
        suspend();
        const p=pair(id(n));
        if(!p || !overviewBounds()) return;
        const current=pair(active);
        gesture=undefined;
        if(!initial) remember();
        const t=p.topics.find(t=>t.address===address) || saved(p);
        if(address) memory.set(p,t.address);
        bridge=undefined;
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
    function cross(p,g){
        cancelMotion();
        suspend();
        remember();
        gesture=undefined;
        const deeper=g.dir>0;
        const dest=deeper?layers[1]:layers[0];
        const source=topicAt(p,g.world);
        const returning=!deeper && bridge && (!source || source.address===bridge.to);
        const candidates=p.portals.filter(a=>a.origin===source?.address && a.layer===dest.detail);
        const distance=item=>{
            const state=view.getState(graph.model.getCell(item.source));
            if(!state) return Infinity;
            return Math.hypot(state.getCenterX()-canvas.scrollLeft-g.focus.x,state.getCenterY()-canvas.scrollTop-g.focus.y);
        };
        const link=candidates.sort((a,b)=>distance(a)-distance(b))[0];
        const address=returning?bridge.from:link?.address;
        const next=dest.topics.find(t=>t.address===address) || (deeper?dest.topics.find(t=>t.address===dest.home):saved(dest));
        memory.set(dest,next.address);
        highlighted=next.address;
        const world=returning?bridge.world:{x:next.point[0],y:next.point[1]};
        bridge=deeper?{from:source.address,to:next.address,world:g.world}:undefined;
        const scale=deeper?overview(dest):detail(dest);
        const level=deeper?dest.map:dest.detail;
        void navigate(id(level),()=>commit(dest,scale,world,g.focus),false,g.focus);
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
            let world=anchored ? lastAnchor.world : worldAt(focus);
            const t=topicAt(p,world);
            if(t){
                memory.set(p,t.address);
                if(!anchored && active===id(p.map) && Math.hypot(t.point[0]-world.x,t.point[1]-world.y)*c.scale<2){
                    world={x:t.point[0],y:t.point[1]};
                }
            }
            gesture={dir,world,focus,from:active,goal:view.scale,time:now};
        }
        gesture.time=now;
        const g=gesture;
        let to=(g.intent ?? g.goal)*factor;
        const fromMap=g.from===id(p.map);
        if(fromMap && dir>0) to=Math.min(detail(p),to);
        if(!fromMap && dir<0) to=Math.max(overview(p),to);
        if(!fromMap && dir>0 && p===layers[0] && to>Math.min(4.8,detail(p)*1.85) && topicAt(p,g.world)){
            cross(p,g);
            blockedUntil=now+390;
            blockedDirection=dir;
            return;
        }
        if(fromMap && dir<0 && p===layers[1] && to<overview(p)*.86){
            cross(p,g);
            blockedUntil=now+390;
            blockedDirection=dir;
            return;
        }
        g.intent=fromMap && dir<0 ? to : undefined;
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
    for(const b of tools.querySelectorAll('[data-zoom]')) b.onclick=()=>{
        gesture=undefined;
        zoomBy(Math.pow(1.36,+b.dataset.zoom),mid(),true);
    };
    function goBack(){
        cancelNavigation();
        bridge=undefined;
        cancelMotion();
        const h=history.pop();
        if(!h) return;
        gesture=undefined;
        memory.set(h.p,h.address);
        highlighted=h.address;
        commit(h.p,h.s,h.world,mid());
    }
    let scrubAnchor;
    slider.onpointerdown=()=>{
        cancelMotion();
        const p=pair(active),c=camera();
        const t=saved(p);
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
    canvas.addEventListener('pointerdown',()=>{gesture=undefined;cancelMotion();track(undefined);},true);
    let scrollTimer;
    canvas.addEventListener('scroll',()=>{
        suspend();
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
            if(!active || !panel) return;
            cancelNavigation();
            cancelMotion();
            gesture=undefined;
            const p=pair(active);
            const box=active===id(p.map)?p.bounds:saved(p).box;
            commit(p,fit(box),center(box),mid());
        },160);
    }
    setTimeout(()=>{
        ui.chromelessToolbar?.classList.add('geo-unused');
        panel=ui.atlasSidebar.mount({
            graph,...panelData(layers[0]),
            onLevel:level=>open(Number(level.slice(4))),
            onTopic:address=>open(pair(active).detail,address),
            onOverview:()=>open(pair(active).map),
            onFit:()=>open(pair(active).detail,memory.get(pair(active))),
            onBack:goBack,onResize:layout
        });
        document.querySelector('.atlas-side-footer').append(tools);
        document.querySelector('.atlas-side-scroll').append(note);
        const details=document.querySelector('.atlas-details-panel');
        if(details) new MutationObserver(()=>canvas.dispatchEvent(new Event('atlas-properties'))).observe(
            details,{attributes:true,attributeFilter:['hidden']});
        window.addEventListener('resize',layout);
        ui.lightboxFit();
    },75);
