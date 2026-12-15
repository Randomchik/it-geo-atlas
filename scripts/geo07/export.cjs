'use strict';
const fs = require('node:fs');
const path = require('node:path');
const read = file => fs.readFileSync(file, 'utf8');
const root = 'atlas-work/07/';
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
    const runtime = read(path.join(__dirname,'navigator.js'));
    const css = read(path.join(__dirname,'navigator.css'));
    const zoom = plugin('semantic-zoom');
    const sidebar = plugin('atlas-sidebar');
    if (!source.includes(zoom) || !source.includes(sidebar)) throw new Error('Export unified HTML with the current plugins first');
    const route = runtime.replace('/* layers */[]',()=>JSON.stringify(JSON.parse(data)).replaceAll('<','\\u003c'));
    let custom = patch(zoom,'    function scheduleZoom(', '    const validate = view.validate;',route);
    custom = patch(custom,'    const executeCustomActions = graph.executeCustomActions;', '    toggle.addEventListener(', '');
    const escaped = xml.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
    const output = patch(source,'<textarea hidden id="atlas-xml">','</textarea>', '<textarea hidden id="atlas-xml">'+escaped)
        .replace(sidebar,'').replace(zoom,()=>custom)
        .replace('</style>',()=>css+'\n</style>')
        .replace('IT Atlas · Единая карта с Semantic Zoom','Инженерный атлас · От HTTP до сокета');
    fs.writeFileSync(root + name + '.html',output);
    console.log(name,output.length);
}
for (const name of process.argv.slice(2)) build(name);
