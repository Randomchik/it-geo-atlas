Draw.loadPlugin(function (ui) {
    'use strict';
    if (window.parent === window || typeof window.parent.reportLesson !== 'function') return;
    const graph = ui.editor.graph;
    const model = graph.getModel();
    const cell = id => model.getCell(id);
    const quota = new URLSearchParams(window.parent.location.search).get('map') === 'quota';
    const anchor = quota ? 'quota-setup' : 'orders';
    const history = [];
    const storageKey = 'live-lesson-v1:' + anchor;
    let root, version = 0, current = '', camera;
    const original = new Map();
    const custom = [];
    const boardHeight = 520;
    let chainKey = '', chainSize = 0;
    const initial = quota ? 'В бюджете осталось 5 vCPU. Пройдёт ли проверку запрос на 6 vCPU?' :
        'Клиент читает заказ № 42. В какой момент станет понятно, понадобится ли PostgreSQL?';

    function change(id, style, label, tooltip) {
        const node = cell(id);
        if (!node) throw new Error('На схеме отсутствует ' + id);
        if (!original.has(id)) original.set(id, { style: node.style, value: node.value });
        if (style) model.setStyle(node, node.style + ';' + style);
        if (label == null) return;
        if (node.value?.nodeType === 1) {
            const value = node.value.cloneNode(true);
            value.setAttribute('label',label);
            if (tooltip) value.setAttribute('tooltip',tooltip);
            model.setValue(node,value);
        } else model.setValue(node,label);
    }

    function restore(keepChain = false) {
        if (!keepChain) {
            chainKey = '';
            chainSize = 0;
        }
        while (custom.length > chainSize) {
            const item = custom.pop();
            if (item.edge) {
                model.setTerminal(item,null,true);
                model.setTerminal(item,null,false);
            }
            model.remove(item);
        }
        for (const [id, before] of original) {
            model.setStyle(cell(id),before.style);
            model.setValue(cell(id),before.value);
        }
        original.clear();
    }

    function admission(n) {
        const ok = n <= 5;
        const sign = ok ? '≤' : '&gt;';
        const color = ok ? '#146b59' : '#ab3345';
        const result = ok ? 'Квоты достаточно. Размещение ещё не проверено.' : 'Отказ до выбора хоста.';
        change('admission','strokeWidth=4;strokeColor='+color+';',
            '<b>Quota check</b><br><span style="font-size:18px">'+n+' '+sign+' 5 vCPU</span>',result);
        change('admission-denied','strokeColor='+color+';fontColor='+color+';fillColor='+(ok?'#e1f4ed':'#fbeef0')+';',
            ok ? 'Проходит' : 'Отказ');
        change('quota-denied','strokeColor='+color+';strokeWidth=4;');
        change('quota-check-input','strokeWidth=4;strokeColor=#245daa;');
        return 'Запрос на '+n+' vCPU при остатке 5. '+result;
    }

    const paths = {
        'запрос': [['req','proxy','cache-lookup'], 'API ищет заказ в кэше. Потребуется ли чтение из БД?'],
        'попадание': [['req','proxy','cache-lookup','cache-hit'], 'Ключ найден. API возвращает заказ без чтения PostgreSQL.'],
        'промах': [['req','proxy','cache-lookup','read'], 'Ключа нет. API читает заказ из PostgreSQL. События в очередь не поступают.'],
        'создание': [['req','proxy','create-publish'], 'Отдельная операция POST. API публикует событие создания заказа в очередь.']
    };
    function orders(command) {
        const [active, result] = paths[command];
        const endpoints = new Set(['orders']);
        for (const id of new Set(Object.values(paths).flatMap(([edges]) => edges))) {
            const selected = active.includes(id);
            const edge = cell(id);
            if (selected) {
                endpoints.add(edge.source.id);
                endpoints.add(edge.target.id);
            }
            change(id, selected ? 'strokeColor=#1759ad;strokeWidth=4;fontColor=#174985;fontStyle=1;' :
                'opacity=18;textOpacity=20;', id==='proxy' && command==='создание' ? 'POST /orders' : null);
        }
        for (const id of ['client','gateway','orders','cache','queue','storage']) {
            const dim = 'opacity=28;textOpacity=35;';
            change(id,endpoints.has(id) ? 'strokeWidth=4;' : dim);
            if (!endpoints.has(id)) {
                for (const child of cell(id).children || []) change(child.id,dim);
            }
        }
        if (command==='создание') change('orders','', '<b>Заказы · API</b><br>создаёт заказ');
        return result;
    }
    const roles = {
        'клиент':'client', 'lb':'gateway', 'балансировщик':'gateway', 'api':'orders',
        'кэш':'cache', 'кеш':'cache', 'очередь':'queue', 'бд':'storage', 'postgresql':'storage'
    };
    function draw(names,branch,key) {
        const layer = cell('1');
        const canvas = cell('canvas').geometry;
        const y = canvas.height + 90;
        const width = canvas.width / names.length;
        function vertex(name,index,top,id) {
            const alias = name.toLowerCase();
            const template = Object.hasOwn(roles,alias) && cell(roles[alias]);
            let node;
            if (template) {
                node = model.cloneCells([template],true)[0];
                node.setId(id);
                const geometry = node.geometry;
                geometry.x = index*width + (width-geometry.width)/2;
                geometry.y = top + (110-geometry.height)/2;
                model.add(layer,node);
            } else {
                node = graph.insertVertex(layer,id,name,index*width+(width-200)/2,top+16,200,78,
                    'html=0;whiteSpace=wrap;rounded=1;fillColor=#e9f1fe;strokeColor=#245daa;strokeWidth=2;fontSize=18;fontStyle=1;fontColor=#17283b;');
            }
            custom.push(node);
            return node;
        }
        const retained = chainKey === key;
        if (!retained) {
            custom.push(graph.insertVertex(layer,'live-board','Рисунок урока',0,canvas.height,
                canvas.width,boardHeight,'fillColor=#f4f8fd;strokeColor=none;align=left;verticalAlign=top;'+
                'fontSize=24;fontColor=#245daa;fontStyle=1;spacingLeft=38;spacingTop=24;'));
            const nodes = names.map((name,i)=>vertex(name,i,y,'live-node-'+i));
            for (let i=1;i<nodes.length;i++) {
                custom.push(graph.insertEdge(layer,'live-edge-'+i,'',nodes[i-1],nodes[i],
                    'endArrow=block;strokeWidth=3;strokeColor=#245daa;'));
            }
            chainSize = custom.length;
            chainKey = key;
        }
        if (branch) {
            const target = vertex(branch.name,branch.index,y+195,'live-branch');
            custom.push(graph.insertEdge(layer,'live-branch-edge','дозапрос',cell('live-node-'+branch.index),target,
                'endArrow=block;strokeWidth=3;strokeColor=#146b59;fontColor=#146b59;fontSize=17;labelBackgroundColor=#ffffff;'));
            return (retained ? 'Основная цепочка сохранена. ' : 'Построена цепочка и ветвь. ')+
                names[branch.index]+' → '+branch.name+' · дозапрос';
        }
        return 'Учебная цепочка из '+names.length+' узлов. '+names.join(' → ');
    }

    function prepare(input) {
        const command = input.toLowerCase();
        if (!input) return {render:()=>initial};
        if (quota) {
            const match = /^квота ([1-9]\d{0,2})$/.exec(command);
            if (!match) throw new Error('Введите «квота N», где N от 1 до 999.');
            return {render:()=>admission(Number(match[1]))};
        }
        if (Object.hasOwn(paths, command)) return {render:()=>orders(command)};
        if (command.startsWith('схема ')) {
            const parts = input.slice(6).split('+').map(path=>path.split(/→|->/).map(s=>s.trim()));
            const [names,extra] = parts;
            if (names.length < 2 || names.length > 4 || parts.length > 2 ||
                parts.flat().some(s=>!/^[-\p{L}\p{N} .,/_]{1,22}$/u.test(s))) {
                throw new Error('Укажите от 2 до 4 коротких названий через →. Например, схема Клиент → API → Кэш');
            }
            const keys = names.map(name=>name.toLowerCase());
            let branch;
            if (extra) {
                const from = extra[0].toLowerCase();
                const index = keys.indexOf(from);
                if (extra.length !== 2 || index < 0 || index !== keys.lastIndexOf(from)) {
                    throw new Error('Начало ветви должно встречаться в основной цепочке ровно один раз.');
                }
                branch = {index,name:extra[1]};
            }
            const key = JSON.stringify(keys);
            return {key,render:()=>draw(names,branch,key)};
        }
        throw new Error('Доступны запрос, попадание, промах, создание или схема A → B.');
    }

    function download() {
        const xml = mxUtils.parseXml(window.parent.lessonSource);
        const page = xml.querySelector('diagram');
        const encoded = new mxCodec().encode(model);
        const old = page.querySelector('mxGraphModel > root');
        old.replaceWith(xml.importNode(encoded.querySelector('root'),true));
        const url = URL.createObjectURL(new Blob([mxUtils.getXml(xml.documentElement)], {type:'application/xml'}));
        const link = document.createElement('a');
        link.download = 'lesson-'+anchor+'-'+version+'.drawio';
        link.href = url;
        link.click();
        setTimeout(()=>URL.revokeObjectURL(url),3000);
    }

    function focus() {
        let box = quota ? {x:15,y:160,width:765,height:380,atlasLod:'lod-0'} :
            {x:10,y:120,width:1420,height:405};
        if (custom.length) {
            const {width,height} = cell('canvas').geometry;
            box = {x:0,y:height,width,height:boardHeight};
        }
        graph.executeCustomActions([{viewbox:{...box,smooth:false}}]);
    }

    function apply(input, replay = false) {
        if (model.getRoot() !== root || !cell(anchor)) throw new Error('Вернитесь на основную страницу урока.');
        if (input==='download') return download();
        if (input==='focus') return focus();
        if (quota && !graph.view.getState(cell('admission'))) throw new Error('Для опыта вернитесь на уровень Infrastructure.');
        const undo = input === 'undo';
        const next = undo ? history.at(-1) ?? '' : input==='reset' ? '' : input;
        const plan = prepare(next);
        const keepChain = plan.key && plan.key === chainKey;
        const previous = current;
        let summary;
        model.beginUpdate();
        try {
            restore(keepChain);
            summary = plan.render();
        } catch (error) {
            restore();
            prepare(previous).render();
            throw error;
        } finally {
            model.endUpdate();
        }
        if (undo) history.pop();
        else if (previous!==next && !replay) history.push(previous);
        if (!replay && previous!==next) version++;
        current = next;
        const view = graph.view;
        if (custom.length) {
            camera ??= {scale:view.scale,x:view.translate.x,y:view.translate.y,
                left:graph.container.scrollLeft,top:graph.container.scrollTop};
            if (!keepChain) focus();
        } else if (camera) {
            view.scaleAndTranslate(camera.scale,camera.x,camera.y);
            graph.container.scrollLeft = camera.left;
            graph.container.scrollTop = camera.top;
            camera = null;
        }
        window.parent.reportLesson(summary,version,current,!!current,history.length>0);
        try { sessionStorage.setItem(storageKey,JSON.stringify({current,version,history:history.slice(-50)})); } catch {}
    }

    function start() {
        if (!cell(anchor) || root) return;
        root = model.getRoot();
        window.applyLesson = (command) => apply(command);
        let saved;
        try { saved = JSON.parse(sessionStorage.getItem(storageKey)); } catch {}
        version = saved?.version || 0;
        try {
            for (const item of saved?.history || []) {
                prepare(item);
                history.push(item);
            }
            apply(saved?.current || '',true);
        } catch {
            history.length = 0;
            apply('',true);
        }
        requestAnimationFrame(()=>requestAnimationFrame(focus));
    }
    ui.editor.addListener('fileLoaded',()=>requestAnimationFrame(start));
    start();
});
