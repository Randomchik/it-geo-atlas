function createTopicPopups({graph,canvas,follow}) {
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
        pop.style.left='0px'; pop.style.top='0px';
        const pr=pop.getBoundingClientRect();
        let left=mr.right+8;
        if(left+pr.width>v.right) left=mr.left-pr.width-8;
        left=Math.max(v.left,Math.min(left,v.right-pr.width));
        let top=mr.top-pr.height/2;
        top=Math.max(v.top,Math.min(top,v.bottom-pr.height));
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
            go.textContent=(item.layer===2?'Программа':'ОС и runtime')+' · открыть →';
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
    document.addEventListener('pointerdown',onOutside,true);
    document.addEventListener('keydown',onKey,true);
    window.addEventListener('resize',position);
    canvas.addEventListener('scroll',position,{passive:true});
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
    return {refresh,hide};
}
