'use strict';
const fs = require('node:fs');
const path = require('node:path');
const read = file => fs.readFileSync(file, 'utf8');
const root = 'atlas-work/09/';
const source = read(process.env.ATLAS_SHELL || 'atlas-work/06/minion-runner-atlas.html');
const plugin = name => read('semantic-zoom-poc/'+name+'.js');
const patch = (source,start,end,replacement) => {
    const i=source.indexOf(start),j=source.indexOf(end,i+1);
    if (i<0 || j<0) throw new Error('Check viewer compatibility: '+start);
    return source.slice(0,i)+replacement+source.slice(j);
};
function build(name) {
    const xml = read(root + name + '.drawio');
    const data = read(root + name + '.json');
    const runtime = ['popup.js','navigator.js'].map(f=>read(path.join(__dirname,f))).join('\n');
    const css = read(path.join(__dirname,'popup.css'))+read(path.join(__dirname,'world.css'));
    const zoom = plugin('semantic-zoom');
    const sidebar = plugin('atlas-sidebar');
    if (!source.includes(zoom) || !source.includes(sidebar)) throw new Error('Export unified HTML with the current plugins first');
    const route = runtime.replace('/* layers */[]',()=>JSON.stringify(JSON.parse(data)).replaceAll('<','\\u003c'));
    let custom = patch(zoom,'    function scheduleZoom(', '    const validate = view.validate;',route);
    custom = custom.replace('(level === active || level === preview?.level)', 'paired(level,active)')
        .replace('        paintPreview();','        paintAtlas();');
    if(!custom.includes('paired(level,active)') || !custom.includes('paintAtlas();')) throw Error('Incompatible viewer');
    custom = patch(custom,'    const executeCustomActions = graph.executeCustomActions;', '    toggle.addEventListener(', '');
    custom = custom.replace('        syncSidebar();','').replace('        drawOverview();','')
        .replace('function navigate(level, move, stagger = false)', 'function navigate(level, move, stagger = false, anchor)')
        .replace('const focus = focusIn(container);','const focus = anchor || focusIn(container);')
        .replace('scaleAround(newFocus, focus, deeper', 'scaleAround(anchor || newFocus, focus, deeper');
    const panel = sidebar.replace("recall: 'Самопроверка'", "back: 'Назад'").replace("recall: '✓'", "back: '↩'")
        .replace("overview: 'Обзор', fit: 'Весь слой'", "overview: 'Карта уровня', fit: 'Вместить схему'")
        .replace("collapsed = false;\n        build();", "collapsed = window.innerWidth < 860;\n        build();\n        setCollapsed(collapsed);")
        .replace("Math.min(topic.viewbox.width * view.scale", "Math.max(topic.viewbox.width * view.scale")
        .replace("const right = properties ?", "const right = properties && innerWidth >= 650 ?")
        .replace("badge.textContent = 'L' + number;", "badge.textContent = number.padStart(2,'0');")
        .replace("'Темы ' + (state.active || '').replace('lod-', 'L')", "'Темы'")
        .replace("Открыть обзор уровня ", "Открыть слой ");
    const escaped = xml.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
    const output = patch(source,'<textarea hidden id="atlas-xml">','</textarea>', '<textarea hidden id="atlas-xml">'+escaped)
        .replace(sidebar,()=>panel).replace(zoom,()=>custom)
        .replace('</style>',()=>css+'\n</style>')
        .replace('IT Atlas · Единая карта с Semantic Zoom','IT Atlas · Программа и ОС');
    fs.writeFileSync(root + name + '.html',output);
    console.log(name,output.length);
}
for (const name of process.argv.slice(2)) build(name);
