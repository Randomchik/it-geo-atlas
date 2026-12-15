    const layers = /* layers */[];
    const pageFor = n => layers.find(p => p.map === n || p.detail === n);
    const number = () => Number(active?.slice(4));
    const layerId = n => 'lod-'+n;
    const memory = new Map(layers.map(p=>[p.map,p.home]));
    const history = [];
    let carryFocus;
    const markers = new Map();
    const bar = document.createElement('header');
    const footer = document.createElement('footer');
    bar.id='pilot-head';
    footer.id='pilot-foot';
    bar.innerHTML = `<strong><svg width="31" height="31" viewBox="0 0 32 32" fill="none">
        <rect width="32" height="32" rx="9" fill="#154d4d"/>
        <path d="M4 18 Q7 5 17 9 T28 7 M4 23 Q10 10 18 14 T29 12 M5 28 Q11 16 19 20 T28 18"
          stroke="#9fe0c8" stroke-width="1.8" fill="none"/></svg>IT Atlas</strong>
        <nav aria-label="Слои атласа"></nav>
        <div class="zoom"><button aria-label="Уменьшить" data-zoom="-1">−</button><output></output><button aria-label="Увеличить" data-zoom="1">+</button></div>`;
    footer.innerHTML = `<button data-cmd="back">← Назад</button>
        <select aria-label="Открыть тему"></select>
        <button data-cmd="home">Карта</button><button data-cmd="fit">Весь слой</button>
        <span class="help">Ctrl + колесо или щипок меняют слой</span>
        <button data-cmd="next"></button>`;
    document.body.append(bar,footer);
    const canvas = graph.container;
    canvas.style.marginTop='68px';
    canvas.style.marginBottom='57px';
    canvas.style.background='#f6f8f7';
    const cmd = key => footer.querySelector('[data-cmd="'+key+'"]');
    const select = footer.querySelector('select');
    const selected = p => p.topics.find(t => t.address===memory.get(p.map));
    const at = (p,world) => p.topics.find(t => contains(t.box,world));
    const midpoint = () => {
        const c=camera();
        return {x:(canvas.clientWidth/2-c.x)/c.scale,y:(canvas.clientHeight/2-c.y)/c.scale};
    };
    const nearest = (p,world) => {
        const possible = [...p.steps,...p.topics].map(t=>{
            const [x,y,w,h]=t.hit;
            return {address:t.group || t.address,dist:Math.hypot(x+w/2-world.x,y+h/2-world.y)};
        }).sort((a,b)=>a.dist-b.dist);
        return possible[0]?.dist < 330 ? possible[0].address : memory.get(p.map);
    };
    const topicAtCenter = () => {
        const p=pageFor(number());
        return p && number()===p.detail && at(p,midpoint());
    };
    let lastDrawn;
    function refresh() {
        const n=number(),p=pageFor(n);
        if (!p) return;
        if (lastDrawn!==n) {
            for (const b of bar.querySelectorAll('[data-layer]')) b.setAttribute('aria-current',String(+b.dataset.layer===n));
            select.replaceChildren(new Option('Выберите тему',''));
            for (const t of p.topics) select.add(new Option(t.label,t.address));
            cmd('home').hidden=n===p.map;
            cmd('fit').hidden=n===p.map;
            lastDrawn=n;
        }
        const current=view.scale>entryScale(overviewBounds())*.55 && topicAtCenter();
        if(current) {
            memory.set(p.map,current.address);
            markers.set(p.map,current.address);
        }
        select.value=current?.address || '';
        if(n===p.map) {
            for(const topic of p.topics) {
                const state=view.getState(graph.getModel().getCell(topic.entry));
                const rect=state?.shape?.node?.querySelector('rect,path');
                if (!rect) continue;
                rect.classList.add('topic-hit');
                rect.classList.toggle('located',p.topics.some(t=>t.entry===topic.entry && t.address===markers.get(n)));
            }
        }
        cmd('back').disabled=!history.length;
        cmd('next').textContent=n===p.map ? 'К схеме →' : n===layers.at(-1).detail?'К карте ↑':'К уровню ОС →';
        cmd('next').title=n===p.map?selected(p).label:'';
        bar.querySelector('output').textContent=Math.round(view.scale*100)+'%';
    }
    function show(n,address,options={}) {
        const p=pageFor(n);
        if (!p || !overviewBounds()) return;
        const source=pageFor(number());
        carryFocus=options.focus;
        if (source && !options.back) {
            const previous = {n:number(),address:memory.get(source.map)};
            if (previous.n!==n || (address && previous.address!==address)) history.push(previous);
        }
        const topic=p.topics.find(t=>t.address===address) || selected(p);
        memory.set(p.map,topic.address);
        if(options.unlinked) markers.delete(n);
        else if(address || n===p.detail) markers.set(p.map,topic.address);
        const box = n===p.map ? overviewBounds() : topic.box;
        const move=()=>{
            handOff(layerId(n),entryScale(box),center(box),{x:canvas.clientWidth/2,y:canvas.clientHeight/2});
            refresh();
        };
        if(n===number() || options.immediate) {
            cancelNavigation();
            move();
        } else {
            void navigate(layerId(n),move);
        }
    }
    function linked(t,next) {
        return t.links?.find(addr=>next.topics.some(item=>item.address===addr));
    }
    function choose(p,group) {
        const dialog=document.createElement('dialog');
        dialog.className='pilot-choose';
        dialog.innerHTML='<header>Темы области<button aria-label="Закрыть">×</button></header>';
        dialog.querySelector('button').onclick=()=>dialog.close();
        for(const t of p.topics.filter(t=>t.group===group)) {
            const button=document.createElement('button');
            button.textContent=t.label;
            button.onclick=()=>{dialog.close();show(p.detail,t.address);};
            dialog.append(button);
        }
        dialog.onclose=()=>dialog.remove();
        document.body.append(dialog);
        dialog.showModal();
    }
    function step(direction,world,focus) {
        const n=number(),p=pageFor(n);
        const sameFocus=carryFocus && focus && Math.hypot(carryFocus.x-focus.x,carryFocus.y-focus.y)<12;
        if (n===p.map && direction>0) {
            const address=world && !sameFocus ? nearest(p,world) : memory.get(p.map);
            if(address.startsWith('group:')) {
                show(n,undefined,{back:true});
                return choose(p,address);
            }
            return show(p.detail,address);
        }
        if (n===p.detail && direction<0) return show(p.map,memory.get(p.map),{focus});
        const to=pageFor(n+direction);
        if(!to) return;
        if (direction<0) return show(to.detail,memory.get(to.map));
        const t=(world && at(p,world)) || selected(p);
        const dest=linked(t,to);
        show(to.map,dest || to.home,{focus:dest && focus,unlinked:!dest});
    }
    for (const p of layers) {
        for(const n of [p.map,p.detail]){
            const b=document.createElement('button');
            b.dataset.layer=n;
            const name=p.title+' · '+(n===p.map?'карта':'схемы');
            b.setAttribute('aria-label',name);
            b.title=name;
            b.innerHTML='<span>'+String(n).padStart(2,'0')+'</span><i>'+name+'</i>';
            b.onclick=()=>show(n);
            bar.querySelector('nav').append(b);
        }
    }
    cmd('home').onclick=()=>show(pageFor(number()).map);
    cmd('next').onclick=()=>step(number()===layers.at(-1).detail?-1:1);
    cmd('back').onclick=()=>{
        const target=history.pop();
        if(target) show(target.n,target.address,{back:true});
    };
    cmd('fit').onclick=()=>{
        const p=pageFor(number());
        const boxes=p.topics.map(t=>t.box);
        const x=Math.min(...boxes.map(b=>b.x)),y=Math.min(...boxes.map(b=>b.y));
        const width=Math.max(...boxes.map(b=>b.x+b.width))-x, height=Math.max(...boxes.map(b=>b.y+b.height))-y;
        const box={x,y,width,height};
        cancelNavigation();
        handOff(active,entryScale(box),center(box),{x:canvas.clientWidth/2,y:canvas.clientHeight/2});
        refresh();
    };
    select.onchange=()=>{ if(select.value) show(pageFor(number()).detail,select.value); };
    const originalRun=graph.executeCustomActions;
    graph.executeCustomActions=function(actions,done) {
        const group=actions?.[0]?.atlasGroup;
        if(group) {
            choose(pageFor(number()),group);
            done?.();
            return;
        }
        const b=actions?.length===1 && actions[0].viewbox;
        if(!b?.atlasLod) return originalRun.apply(this,arguments);
        const n=Number(b.atlasLod.slice(4)),p=pageFor(n);
        if(p) show(n,n===p.map?undefined:at(p,center(b))?.address);
        done?.();
    };
    let lastWheel=0,lockedDirection=0,request;
    window.addEventListener('wheel',event=>{
        if(!event.deltaY || (!graph.isZoomWheelEvent(event) && !event.ctrlKey && !event.metaKey)) return;
        const dir=-Math.sign(event.deltaY),now=performance.now();
        if(now-lastWheel>380 || lockedDirection!==dir) lockedDirection=0;
        lastWheel=now;
        if(lockedDirection || pending) {
            event.preventDefault();
            event.stopImmediatePropagation();
        }
    },{capture:true,passive:false});
    function scheduleZoom(scale,settled,focus,previousScale=view.scale) {
        if(!settled || handingOff || pending || !active || scale===previousScale) return;
        if(lockedDirection===Math.sign(scale-previousScale) && performance.now()-lastWheel<380) return;
        cancelAnimationFrame(request);
        const n=number();
        request=requestAnimationFrame(()=>{
            refresh();
            if(pending || n!==number() || !overviewBounds()) return;
            const p=pageFor(n), dir=Math.sign(scale-previousScale),fit=entryScale(overviewBounds());
            const threshold=n===p.map ? 1.55 : 2.4;
            if (!pageFor(n+dir) || (dir>0 ? scale<Math.min(4.5,fit*threshold) : scale>fit*.64)) return;
            const c=camera();
            const world=zoomAnchor?.world || {x:(focus.x-c.x)/c.scale,y:(focus.y-c.y)/c.scale};
            if (dir>0 && n===p.detail && pointer && !at(p,world)) return;
            if (dir>0 && n===p.map && pointer && !contains(overviewBounds(),world)) return;
            lockedDirection=dir;
            step(dir,zoomAnchor || pointer ? world : null,focus);
        });
    }
    canvas.addEventListener('pointermove',e=>{
        if(!carryFocus) return;
        const r=canvas.getBoundingClientRect();
        if(Math.hypot(e.clientX-r.left-carryFocus.x,e.clientY-r.top-carryFocus.y)>12) carryFocus=undefined;
    });
    for (const b of bar.querySelectorAll('[data-zoom]')) b.onclick=()=>{
        pointer=undefined;
        resetAnchor();
        if (+b.dataset.zoom>0) graph.zoomIn(); else graph.zoomOut();
    };
    ui.lightboxFit=()=>show(number()||layers[0].map,undefined,{immediate:true,back:true});
    let layoutTimer,scrollTimer;
    canvas.addEventListener('scroll',()=>{
        clearTimeout(scrollTimer);
        scrollTimer=setTimeout(refresh,170);
    });
    function layout(){
        clearTimeout(layoutTimer);
        layoutTimer=setTimeout(()=>{
            const side=document.querySelector('.atlas-details-panel:not([hidden])');
            const width=side && innerWidth>850 ? side.getBoundingClientRect().width : 0;
            canvas.style.marginRight=width+'px';
            if(active) ui.lightboxFit();
        },160);
    }
    window.addEventListener('resize',layout);
    setTimeout(()=>{
        const side=document.querySelector('.atlas-details-panel');
        if (side) new MutationObserver(layout).observe(side,{attributes:true,attributeFilter:['hidden']});
        if(ui.chromelessToolbar) ui.chromelessToolbar.style.setProperty('display','none','important');
        ui.lightboxFit();
    },50);
