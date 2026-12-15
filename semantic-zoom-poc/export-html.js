(() => {
    'use strict';

    const button = document.getElementById('export-html');
    const status = document.getElementById('export-status');

    function startViewer() {
        function controls(ui) {
            const graph = ui.editor.graph;
            const bar = document.createElement('nav');
            bar.id = 'atlas-controls';
            const pages = document.createElement('select');
            pages.setAttribute('aria-label', 'Лист атласа');
            for (const page of ui.pages || []) pages.add(new Option(page.getName(), page.getId()));
            const current = () => { pages.value = ui.currentPage?.getId(); };
            current();
            ui.editor.addListener('pageSelected', current);
            pages.onchange = () => {
                ui.selectPage(ui.getPageById(pages.value));
                ui.lightboxFit();
            };
            if (pages.length > 1) bar.append(pages);
            for (const [label, text, action] of [
                ['Уменьшить', '−', () => graph.zoomOut()],
                ['Увеличить', '+', () => graph.zoomIn()],
                ['Вернуться к обзору', 'Обзор', () => ui.lightboxFit()]
            ]) {
                const control = document.createElement('button');
                control.textContent = text;
                control.title = label;
                control.setAttribute('aria-label', label);
                control.onclick = action;
                bar.append(control);
            }
            document.body.append(bar);
        }

        try {
            const xml = document.getElementById('atlas-xml').textContent;
            const doc = new DOMParser().parseFromString(xml, 'application/xml');
            if (doc.documentElement.localName !== 'mxfile') throw new Error('Некорректный XML');
            Object.assign(urlParams, {
                lightbox: '1', 'viewer-ui': 'modern', 'tooltip-icons': '1',
                stealth: '1', math: '0', dark: '0'
            });
            GraphViewer.languageResources = true;
            const viewer = new GraphViewer(null, doc.documentElement, {
                toolbar: 'layers', nav: 1, editable: false, 'browser-translate': false
            });
            viewer.lightboxZIndex = 1;
            const ui = viewer.showLocalLightbox(document.getElementById('atlas'));
            ui.editor.graph.container.style.overflow = 'auto';
            for (const plugin of window.atlasPlugins) plugin(ui);
            // showLocalLightbox inserts the graph and loads the XML on the next task.
            setTimeout(() => {
                ui.lightboxFit();
                ui.chromelessToolbar.style.display = 'none';
                controls(ui);
            }, 0);
        } catch (error) {
            document.getElementById('atlas').textContent = 'Не удалось открыть атлас. Повторите экспорт.';
            console.error(error);
        }
    }

    async function resource(path) {
        const response = await fetch(path, { cache: 'no-store', mode: 'same-origin' });
        if (!response.ok) throw new Error('HTTP ' + response.status + ' ' + response.url);
        const text = await response.text();
        if (!text.trim() || /^\s*<!doctype html/i.test(text)) throw new Error('Неверный ресурс ' + path);
        return text;
    }

    async function makeHtml() {
        const [xml, runtime, sidebar, zoom, lessons, details, world] = await Promise.all([
            diagram, '../js/viewer-static.min.js', '../plugins/atlas-sidebar.js', '../plugins/semantic-zoom.js',
            '../plugins/lesson-scenarios.js', '../plugins/atlas-details.js', '../plugins/atlas-world.js'
        ].map(resource));
        const doc = new DOMParser().parseFromString(xml, 'application/xml');
        if (doc.documentElement.localName !== 'mxfile' || !doc.querySelector('mxfile > diagram')) {
            throw new Error('Не удалось прочитать карту');
        }
        const escape = text => text.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');
        const script = source => '<script>' + source.replace(/<\/script/gi, '<\\/script') + '</script>';
        return new Blob([
            '<!doctype html><html lang="ru"><meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width,initial-scale=1">',
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; script-src \'unsafe-inline\'; style-src \'unsafe-inline\'; img-src data: blob:; font-src data:; base-uri \'none\'; form-action \'none\'">',
            '<title>IT Atlas · ', escape(version.title), '</title>',
            `<style>
                body{margin:0;font:15px system-ui,sans-serif}
                #atlas{position:fixed;inset:0}
                #atlas-controls{position:fixed;z-index:4;bottom:12px;left:50%;transform:translateX(-50%);
                  display:flex;gap:3px;padding:4px;border:1px solid #d5deea;border-radius:12px;background:#fff;
                  box-shadow:0 3px 14px #16283e20}
                #atlas-controls :is(button,select){font:600 14px system-ui;color:#234c74;border:0;border-radius:7px;
                  background:#fff;min-width:32px;max-width:48vw;height:32px;padding:0 8px;cursor:pointer}
                body:has([data-atlas-sidebar]:not([hidden])) #atlas-controls button:last-child{display:none}
                #atlas-controls :is(button,select):hover{background:#edf4fe}
            </style>`,
            '<main id="atlas">Открываем атлас…</main><textarea hidden id="atlas-xml">',
            escape(xml), '</textarea>',
            script('window.onDrawioViewerLoad = function () {};window.atlasPlugins = [];'),
            '<!-- draw.io viewer-static.min.js · https://github.com/jgraph/drawio · bundled from local draw.io -->',
            script(runtime),
            script('window.Draw = {loadPlugin: fn => window.atlasPlugins.push(fn)};'),
            script(world), script(sidebar), script(zoom), script(lessons), script(details),
            script('(' + startViewer.toString() + ')();'), '</html>'
        ], { type: 'text/html;charset=utf-8' });
    }

    button.addEventListener('click', async () => {
        button.disabled = true;
        status.removeAttribute('data-error');
        status.textContent = 'Собираем карту и просмотрщик в один файл…';
        try {
            const blob = await makeHtml();
            const link = document.createElement('a');
            link.download = version.file.replace(/\.drawio$/, '.html');
            link.href = URL.createObjectURL(blob);
            try {
                link.click();
                status.textContent = 'Скачивание ' + link.download + ' началось. Файл содержит все листы и заметки.';
            } finally {
                setTimeout(() => URL.revokeObjectURL(link.href), 60000);
            }
        } catch (error) {
            console.error(error);
            status.setAttribute('data-error', '');
            status.textContent = 'Не удалось собрать HTML. Проверьте доступность стенда и повторите экспорт.';
        } finally {
            button.disabled = false;
        }
    });
})();
