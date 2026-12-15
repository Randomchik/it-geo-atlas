window.createAtlasWorld = function ({ui, graph, view, layerCells, reducedMotion, camera, contains, center,
    navigate, handOff, cancelNavigation, isPending, follow}) {
    const layers=[];
    const controller=new AbortController();
    const signal=controller.signal;
    function visit(parent,accept){
        for(const c of parent.children || []){
            accept(c);
            if(c.children) visit(c,accept);
        }
    }
    for(const [name,cells] of layerCells){
        if(!/^map-\d+$/.test(name)) continue;
        const index=cells[0].children.find(c=>c.getAttribute('atlasIndex'));
        const p=JSON.parse(index.getAttribute('atlasIndex'));
        p.portals=[];
        layers.push(p);
    }
    layers.sort((a,b)=>a.lod-b.lod);
    const id=n=>typeof n==='number'?'lod-'+n:n;
    const coords=(cell)=>{
        let x=cell.geometry.width/2, y=cell.geometry.height/2;
        for(let c=cell;c?.geometry;c=c.parent){
            x+=c.geometry.x;
            y+=c.geometry.y;
        }
        return {x,y};
    };
    let active=layers[0].map;
    const pair = level=>layers.find(p=>id(p.map)===level || id(p.detail)===level);
    const canvas=graph.container;
    if(!document.getElementById('atlas-world-style')){
        const style=document.createElement('style');
        style.id='atlas-world-style';
        style.textContent=`.atlas-world {background-color:#f0f6f7!important;background-image:radial-gradient(#b6ced38c 1px,transparent 1px)!important;background-size:23px 23px!important}
.atlas-world [data-ink=land] {opacity:var(--land)}
.atlas-world [data-ink=label] {opacity:var(--label)}
.atlas-world [data-ink=hint] {opacity:var(--hint)}
.atlas-world [data-ink=map] {opacity:calc(var(--map) * var(--emphasis,1))}
.atlas-world [data-ink=detail] {opacity:calc(var(--detail) * var(--emphasis,1))}
.atlas-world[data-hit=map] [data-ink=detail], .atlas-world[data-hit=map] [data-ink=detail] *,
.atlas-world[data-hit=detail] [data-ink=map], .atlas-world[data-hit=detail] [data-ink=map] *,
.atlas-world :is([data-ink=land],[data-ink=label],[data-ink=hint]),
.atlas-world :is([data-ink=land],[data-ink=label],[data-ink=hint]) * {pointer-events:none!important}
.atlas-world[data-hit=map] [data-ink=map]:not([data-spot]),.atlas-world[data-hit=map] [data-ink=map]:not([data-spot]) * {pointer-events:none!important}
.atlas-world [data-spot][data-tracked] rect {fill-opacity:.24!important}
.atlas-world [data-spot][data-current=true] rect {stroke:#247978;stroke-width:10;stroke-dasharray:32 22}
.atlas-world [data-cross-frame] {--emphasis:.42}
.atlas-world[data-highlighting] [data-arrow] {--emphasis:.32}
.atlas-world[data-highlighting] [data-cross-frame] {--emphasis:.14}
.atlas-world[data-highlighting] [data-arrow][data-tracked] {--emphasis:1;filter:drop-shadow(0 0 2px #fff) saturate(1.55)}
.atlas-world [data-arrow][data-tracked] path[stroke]:not([stroke="none"]) {stroke-width:var(--weight)!important}
.atlas-side-footer .geo-zoom {display:flex;gap:6px;align-items:center;justify-content:center}
.geo-zoom button {width:34px;height:30px;border:0;background:#303c49;border-radius:5px;font-size:18px!important}
.geo-zoom button:hover {background:#405164}
.geo-zoom output {font-variant-numeric:tabular-nums;text-align:center;width:55px}
.geo-scale {display:flex;gap:6px;align-items:center;color:#bdcfde;font-size:11px;margin:12px 2px 4px}
.geo-scale input {accent-color:#73cfbc;flex:1;min-width:0;cursor:ew-resize}
[data-collapsed=true] .geo-zoom {flex-direction:column}
[data-collapsed=true] :is(.geo-scale,.geo-zoom output,.geo-note) {display:none}
[data-atlas-action=back]:disabled {opacity:.4;cursor:default}
.geo-note {padding:10px 16px;color:#adbfcd;font-size:12px;line-height:1.55}
.geo-note strong {display:block;color:#80d4c5;margin-bottom:5px}
.geo-note div {margin:4px 0}
.geo09-topic-popups,
.geo09-topic-popups * { box-sizing:border-box; }
.geo09-topic-popups { position:fixed; inset:0; z-index:10005; pointer-events:none; font-family:Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif; }
.geo09-topic-popups [hidden] { display:none!important; }
.geo09-topic-marker { position:fixed; width:20px; height:20px; display:grid; place-items:center; padding:0; border:1px solid #b8d8d3; border-radius:50%; background:#f8fffd; color:#155a60; box-shadow:0 2px 8px #173a3d2b; font-family:inherit; font-size:13px; font-weight:650; line-height:1; cursor:pointer; pointer-events:auto; transition:background-color .12s,border-color .12s,transform .12s; }
.geo09-topic-marker:hover { background:#d9f1e9; border-color:#5eaaa0; transform:scale(1.06); }
.geo09-topic-marker:focus-visible,
.geo09-topic-follow:focus-visible { outline:3px solid #318b82; outline-offset:2px; }
.geo09-topic-popover { position:fixed; width:min(260px,calc(100vw - 32px)); max-height:min(220px,calc(100vh - 24px)); overflow:auto; padding:14px 15px 13px; border:1px solid #c9d9d8; border-radius:11px; background:#fbfdfc; color:#28484b; box-shadow:0 10px 30px #183c3d30; pointer-events:auto; }
.geo09-topic-heading { margin:0 0 8px; color:#174f52; font-size:15px; font-weight:650; line-height:1.3; letter-spacing:-.15px; }
.geo09-topic-entry + .geo09-topic-entry { margin-top:10px; padding-top:9px; border-top:1px solid #e2ebea; }
.geo09-topic-title { margin:0 0 4px; color:#174f52; font-size:13px; font-weight:650; line-height:1.3; }
.geo09-topic-question { margin:0 0 8px; color:#526b6c; font-size:12px; line-height:1.4; }
.geo09-topic-follow { display:inline-flex; align-items:center; min-height:30px; padding:5px 9px; border:0; border-radius:6px; background:#e5f2ee; color:#155a60; font-family:inherit; font-size:12px; font-weight:600; line-height:1.25; cursor:pointer; }
.geo09-topic-follow:hover { background:#cde8df; }
@media (prefers-reduced-motion:reduce) { .geo09-topic-marker { transition:none; } }
`;
        document.head.append(style);
    }
    canvas.classList.add('atlas-world');
    const memory=new Map(layers.map(p=>[p,p.home]));
    const history=[];
    function createTopicPopups({graph,canvas,signal,follow}) {
        const root=document.createElement('div');
        root.className='geo09-topic-popups';
        root.setAttribute('data-geo09-popups','');
        document.body.append(root);
        const pop=document.createElement('section');
        pop.className='geo09-topic-popover';
        pop.setAttribute('role','dialog');
        pop.setAttribute('aria-modal','false');
        pop.hidden=true;
        root.append(pop);
        let active;
        let restoring=false;
        let hideTimer;
        const buttons=new Map();
        const visibleRect=()=>{
            const c=canvas.getBoundingClientRect();
            const sidebar=document.querySelector('[data-atlas-sidebar]');
            const side=sidebar && !sidebar.hidden ? sidebar.getBoundingClientRect().right : 0;
            return {left:Math.max(8,c.left,side+8),right:Math.min(innerWidth-8,c.right),top:Math.max(8,c.top),bottom:Math.min(innerHeight-8,c.bottom)};
        };
        const close=({restore=false}={})=>{
            clearTimeout(hideTimer);
            if(pop.hidden) return;
            const wasFocused=pop.contains(document.activeElement);
            const lastSource=active?.source;
            pop.hidden=true;
            active=undefined;
            for(const group of buttons.values()) group.button.setAttribute('aria-expanded','false');
            if(wasFocused && (!restore || buttons.get(lastSource)?.button.hidden!==false)){
                document.querySelector('[data-atlas-lod][aria-current=true]')?.focus({preventScroll:true});
            } else if(restore && wasFocused){
                restoring=true;
                buttons.get(lastSource)?.button.focus({preventScroll:true});
                restoring=false;
            }
        };
        const position=()=>{
            if(pop.hidden || !active) return;
            const marker=buttons.get(active.source)?.button;
            const mr=marker?.getBoundingClientRect();
            if(!mr || marker.hidden) return close();
            const v=visibleRect();
            pop.style.maxWidth=`${Math.max(80,Math.min(260,v.right-v.left))}px`;
            pop.style.removeProperty('max-height');
            pop.style.left='0px'; pop.style.top='0px';
            const pr=pop.getBoundingClientRect();
            let left=mr.right+8;
            let top=mr.top-pr.height/2;
            if(left+pr.width>v.right) left=mr.left-pr.width-8;
            if(left<v.left){
                const below=v.bottom-mr.bottom-8,above=mr.top-v.top-8;
                const height=Math.min(pr.height,Math.max(above,below));
                pop.style.maxHeight=height+'px';
                top=below>=above?mr.bottom+8:mr.top-8-height;
                left=mr.left+(mr.width-pr.width)/2;
            }else{
                top=Math.max(v.top,Math.min(top,v.bottom-pr.height));
            }
            left=Math.max(v.left,Math.min(left,v.right-pr.width));
            pop.style.left=`${left}px`; pop.style.top=`${top}px`;
        };
        const show=source=>{
            clearTimeout(hideTimer);
            const group=buttons.get(source);
            if(!group || group.button.hidden) return;
            if(active?.source===source && !pop.hidden) return;
            close();
            active={source};
            pop.replaceChildren();
            const heading=document.createElement('h2');
            heading.className='geo09-topic-heading';
            heading.id='geo09-topic-heading';
            heading.textContent=group.items.length>1?'Связанные темы':(group.items[0]?.label || 'Перейти к теме');
            pop.setAttribute('aria-labelledby',heading.id);
            pop.append(heading);
            for(const item of group.items){
                const entry=document.createElement('div');
                entry.className='geo09-topic-entry';
                if(group.items.length>1){
                    const title=document.createElement('h3');
                    title.className='geo09-topic-title';
                    title.textContent=item.label || 'Перейти к теме';
                    entry.append(title);
                }
                if(item.why){
                    const question=document.createElement('p');
                    question.className='geo09-topic-question';
                    question.textContent=item.why;
                    entry.append(question);
                }
                const go=document.createElement('button');
                go.type='button'; go.className='geo09-topic-follow';
                go.dataset.geo09Follow='';
                go.dataset.address=item.address || '';
                go.dataset.atlasPortal=item.buttons[0];
                go.dataset.atlasButtons=item.buttons.join(' ');
                go.textContent='L'+item.layer+' · '+item.level+' →';
                go.setAttribute('aria-label',`Открыть: ${item.label || 'цель перехода'}`);
                go.addEventListener('click',event=>{
                    event.preventDefault(); event.stopPropagation();
                    close(); follow(item);
                });
                entry.append(go);
                pop.append(entry);
            }
            pop.hidden=false;
            root.append(pop);
            group.button.setAttribute('aria-expanded','true');
            position();
        };
        const scheduleClose=()=>{clearTimeout(hideTimer); hideTimer=setTimeout(()=>{if(!pop.contains(document.activeElement)) close();},180);};
        pop.addEventListener('focusout',event=>{
            if(!pop.contains(event.relatedTarget)) scheduleClose();
        });
        pop.addEventListener('pointerenter',()=>clearTimeout(hideTimer));
        pop.addEventListener('pointerleave',scheduleClose);
        pop.addEventListener('click',event=>event.stopPropagation());
        const onOutside=event=>{
            if(!pop.hidden && !root.contains(event.target)) close();
        };
        const onKey=event=>{
            if(event.key==='Escape' && !pop.hidden){event.preventDefault(); close({restore:true});}
        };
        document.addEventListener('pointerdown',onOutside,{capture:true,signal});
        document.addEventListener('keydown',onKey,{capture:true,signal});
        window.addEventListener('resize',position,{signal});
        canvas.addEventListener('scroll',position,{passive:true,signal});
        const bounds=visibleRect;
        function refresh(nextItems=[]) {
            const items=Array.isArray(nextItems)?nextItems:[];
            const wanted=new Map();
            for(const item of items) if(item?.source){
                const group=wanted.get(item.source) || [];
                group.push(item); wanted.set(item.source,group);
            }
            for(const [source,group] of buttons) if(!wanted.has(source)){group.button.remove();buttons.delete(source);}
            for(const [source,groupItems] of wanted){
                let group=buttons.get(source);
                if(!group){
                    const button=document.createElement('button');
                    button.type='button'; button.className='geo09-topic-marker';
                    button.dataset.geo09Marker=''; button.dataset.source=source;
                    button.textContent='↗';
                    button.addEventListener('click',event=>{event.preventDefault();event.stopPropagation();show(source);});
                    button.addEventListener('pointerenter',()=>{clearTimeout(hideTimer);show(source);});
                    button.addEventListener('pointerleave',scheduleClose);
                    button.addEventListener('focus',()=>{if(!restoring) show(source);});
                    button.addEventListener('keydown',event=>{
                        if(event.key==='Tab' && !event.shiftKey){
                            event.preventDefault(); show(source); pop.querySelector('[data-geo09-follow]')?.focus();
                        }
                    });
                    group={button,items:[]};
                    buttons.set(source,group); root.insertBefore(button,pop);
                }
                group.items=groupItems;
                const button=group.button;
                button.setAttribute('aria-label',`Переходы: ${groupItems.map(x=>x.label).filter(Boolean).join(', ') || 'цель'}`);
                button.setAttribute('aria-haspopup','dialog');
                button.setAttribute('aria-expanded',String(active?.source===source && !pop.hidden));
            }
            const model=graph.getModel();
            const area=bounds();
            for(const [source,group] of buttons){
                const button=group.button;
                const sourceItems=wanted.get(source);
                const cell=model.getCell(source);
                const state=cell && graph.view.getState(cell);
                const node=state?.shape?.node;
                const rect=node?.getBoundingClientRect();
                let opacity=1;
                for(let parent=node;parent && parent!==canvas;parent=parent.parentElement) {
                    const alpha=Number.parseFloat(getComputedStyle(parent).opacity);
                    if(Number.isFinite(alpha)) opacity*=alpha;
                }
                const visible=Boolean(sourceItems && rect && node.isConnected && opacity>.02 && rect.width>0 && rect.height>0 &&
                    rect.right>area.left && rect.left<area.right && rect.bottom>area.top && rect.top<area.bottom);
                button.hidden=!visible;
                if(!visible) continue;
                const size=20;
                const x=Math.max(area.left,Math.min(rect.right+3,area.right-size));
                const y=Math.max(area.top,Math.min(rect.top-3,area.bottom-size));
                button.style.left=`${x}px`; button.style.top=`${y}px`;
            }
            if(active && (!wanted.has(active.source) || buttons.get(active.source)?.button.hidden)) close();
            else position();
        }
        function hide(){
            close();
            for(const group of buttons.values()) group.button.hidden=true;
            pop.hidden=true;
        }
        return {refresh,hide,destroy(){clearTimeout(hideTimer);root.remove();}};
    }
    const popups=createTopicPopups({graph,canvas,signal,follow:item=>open(item.layer,item.address)});
    const levels=layers.map(p=>({id:id(p.lod),label:p.title}));
    for(const p of layers){
        visit(layerCells.get(id(p.lod))[0],c=>{
            const source=c.getAttribute('atlasSource');
            if(!source) return;
            const box=JSON.parse(c.getAttribute('link').slice('data:action/json,'.length)).actions.at(-1).viewbox;
            const dest=pair(box.atlasLod);
            const target=dest?.topics.find(t=>t.box.x===box.x && t.box.y===box.y);
            const at=coords(graph.model.getCell(source));
            const origin=p.topics.find(t=>contains(t.box,at));
            if(!target || !origin) throw Error('Broken portal '+c.id);
            const existing=p.portals.find(r=>r.source===source && r.address===target.address);
            if(existing){existing.buttons.push(c.id);return;}
            p.portals.push({buttons:[c.id],origin:origin.address,address:target.address,layer:dest.lod,
                label:target.label,source,why:c.getAttribute('atlasWhy'),level:dest.title});
        });
    }
    const note=document.createElement('section');
    note.className='geo-note';
    const tools=document.createElement('div');
    tools.innerHTML=`<div class="geo-zoom"><button aria-label="Уменьшить" data-zoom="-1">−</button><output></output>
        <button aria-label="Увеличить" data-zoom="1">+</button></div>
        <label class="geo-scale">Карта<input aria-label="От областей к деталям" type="range" min="0" max="100" step="1">Детали</label>`;
    const slider=tools.querySelector('input');
    const panelData=p=>({levels,active:id(p.lod),topics:p.topics.flatMap(t=>t.items.map(item=>({
        label:item.label,id:item.id,viewbox:active===p.map?null:{...t.box,atlasLod:id(p.detail)}
    })))});
    let panel, lastLevel, motion, tick, gesture, highlighted, lastAnchor;
    const bridges=new Map();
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
                add(p.question, 'strong');
                add('Наведите на тему, чтобы выделить её связи. Нажмите, чтобы открыть схему.');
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
    const listen=(el,name,fn,options={})=>el.addEventListener(name,fn,{...options,signal});
    let pressed;
    listen(canvas,'pointerdown',event=>{
        pressed={x:event.clientX,y:event.clientY,level:active};
    },{capture:true});
    listen(canvas,'click',event=>{
        const p=pair(active);
        if(!p || active!==p.map || motion || isPending() || pressed?.level!==active ||
            Math.hypot(event.clientX-pressed.x,event.clientY-pressed.y)>5) return;
        const r=canvas.getBoundingClientRect();
        const t=topicAt(p,worldAt({x:event.clientX-r.left,y:event.clientY-r.top}));
        if(!t) return;
        event.preventDefault();
        event.stopImmediatePropagation();
        open(p.detail,t.address);
    },{capture:true});
    listen(canvas,'pointermove',event=>{
        const p=pair(active);
        if(!p || motion || isPending() || event.buttons) return;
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
    listen(canvas,'pointerleave',()=>track(undefined));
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
                        node.toggleAttribute('data-cross-frame',c.getAttribute('atlasCrossFrame')==='1');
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
            const topics=p.topics.filter(t=>h.key==='region-title-'+p.lod+'-'+t.domain);
            arrows.set(h.key,topics.flatMap(t=>arrows.get('pin-'+t.address) || []));
        }
        blend(p,view.scale);
    }
    const getCellAt=graph.getCellAt;
    graph.getCellAt=function(x,y,parent,...rest){
        if(!parent || parent===graph.getModel().getRoot()) {
            parent=layerCells.get(active)?.[0] || parent;
        }
        const hit=getCellAt.call(this,x,y,parent,...rest);
        if(hit && active===pair(active)?.map && !hit.id.startsWith('spot-')){
            const t=topicAt(pair(active),{x:x/view.scale-view.translate.x,y:y/view.scale-view.translate.y});
            if(t) return graph.model.getCell('spot-'+t.address);
        }
        return hit;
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
        panel.updateSelection();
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
        active=layersAt(p,scale);
        handOff(id(p.lod),scale,world,focus);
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
        if(!p || signal.aborted) return;
        const current=pair(active);
        gesture=undefined;
        if(!initial) remember();
        const t=p.topics.find(t=>t.address===address) || saved(p);
        if(address) memory.set(p,t.address);
        bridges.clear();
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
            void navigate(id(p.lod),()=>commit(p,s,world,mid()),false,mid());
        }
    }
    let blockedUntil=0,blockedDirection=0;
    function cross(p,g){
        cancelMotion();
        suspend();
        remember();
        gesture=undefined;
        const deeper=g.dir>0;
        const dest=layers[p.lod+g.dir];
        const bridge=bridges.get(p.lod);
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
        if(deeper) bridges.set(dest.lod,{from:source.address,to:next.address,world:g.world});
        else bridges.delete(p.lod);
        const scale=deeper?overview(dest):detail(dest);
        void navigate(id(dest.lod),()=>commit(dest,scale,world,g.focus),false,g.focus);
    }
    function zoomBy(factor,focus,button=false) {
        if(!active || isPending()) return;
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
        if(!fromMap && dir>0 && p.lod<layers.length-1 && to>Math.min(4.8,detail(p)*1.85) && topicAt(p,g.world)){
            cross(p,g);
            blockedUntil=now+390;
            blockedDirection=dir;
            return;
        }
        if(fromMap && dir<0 && p.lod>0 && to<overview(p)*.86){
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
    listen(window,'wheel',e=>{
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
    function action(box,initial=false){
        const p=box.atlasLod==='current'?pair(active):pair(box.atlasLod);
        if(!p) return false;
        const t=p.topics.find(t=>t.box.x===box.x && t.box.y===box.y);
        open(t?p.detail:p.map,t?.address,initial);
        return true;
    }
    for(const b of tools.querySelectorAll('[data-zoom]')) b.onclick=()=>{
        gesture=undefined;
        zoomBy(Math.pow(1.36,+b.dataset.zoom),mid(),true);
    };
    function goBack(){
        cancelNavigation();
        bridges.clear();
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
    listen(canvas,'pointerdown',()=>{gesture=undefined;cancelMotion();track(undefined);},{capture:true});
    let scrollTimer;
    listen(canvas,'scroll',()=>{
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
    panel=ui.atlasSidebar.mount({
        graph,...panelData(layers[0]),world:true,
        onLevel:level=>open(pair(level).map),
        onTopic:uid=>{
            const p=pair(active);
            open(p.detail,p.topics.find(t=>t.items.some(item=>item.id===uid)).address);
        },
        onOverview:()=>open(pair(active).map),
        onFit:()=>open(pair(active).detail,memory.get(pair(active))),
        onRecall:()=>follow('nav-recall'),
        onBack:goBack,onResize:layout
    });
    document.querySelector('.atlas-side-footer').append(tools);
    document.querySelector('.atlas-side-scroll').append(note);
    listen(window,'resize',layout);
    const fitMap=()=>open(pair(active).map,undefined,true);
    const init=requestAnimationFrame(()=>{if(lastLevel===undefined && !signal.aborted) fitMap();});
    return {paint:paintAtlas,fit:fitMap,action,zoom:factor=>zoomBy(factor,mid(),true),
        destroy(){
            controller.abort();
            cancelAnimationFrame(init);
            cancelAnimationFrame(tick);
            clearTimeout(resize);
            clearTimeout(scrollTimer);
            graph.getCellAt=getCellAt;
            popups.destroy();
            panel.destroy();
            canvas.classList.remove('atlas-world');
            for(const node of canvas.querySelectorAll('[data-ink]')) node.removeAttribute('data-ink');
            canvas.removeAttribute('data-hit');
            canvas.removeAttribute('data-highlighting');
            const host=svg();
            host.style.removeProperty('transform');
            host.style.removeProperty('transform-origin');
        }
    };
};
