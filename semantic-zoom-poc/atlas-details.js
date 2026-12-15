Draw.loadPlugin(function (ui) {
    'use strict';

    const graph = ui.editor.graph;
    graph.tooltipHandler.delay = 200;
    if (!graph.isLightboxView()) return;

    graph.getTooltipForCell = function (cell) {
        const explicit = this.getAttributeForCell(cell, 'tooltip', '').trim();
        if (explicit) return explicit;
        if (!cell?.edge) return '';
        const type = this.getAttributeForCell(cell, 'relationKind', '');
        const meaning = {data:'Данные', control:'Управление', cause:'Причина и следствие',
            branch:'Ветвь разбора', related:'Связанная тема'}[type];
        const text = this.getAttributeForCell(cell, 'label', '') || this.getLabel(cell);
        return [meaning, text].filter(Boolean).join(' · ');
    };

    let noteTimer;

    const style = document.createElement('style');
    style.textContent = `
        .atlas-details-panel {
            position: fixed; z-index: 10001; inset: 0 0 0 auto;
            width: min(390px, 85vw); overflow: auto; box-sizing: border-box;
            padding: 20px; border-left: 1px solid GrayText;
            background: Canvas; color: CanvasText; box-shadow: 0 0 16px #0003;
            font: 14px/1.5 system-ui, sans-serif;
        }
        body:has([data-atlas-sidebar]) .atlas-details-panel { width: min(390px, 55vw); }
        body:has([data-atlas-sidebar]):has(.atlas-details-panel:not([hidden])) [aria-label="Auto LOD"] {
            right: calc(min(390px, 55vw) + 12px) !important;
        }
        .atlas-details-panel header { display: flex; align-items: center; justify-content: space-between; }
        .atlas-details-panel h2 { margin: 0; font-size: 18px; }
        .atlas-details-panel button { cursor: pointer; }
        .atlas-details-panel section { margin-top: 14px; overflow-wrap: anywhere; overflow-x: auto; }
        .atlas-details-panel section :where(div, table, img) { max-width: 100% !important; }
        .atlas-details-panel pre { white-space: pre-wrap; overflow-wrap: anywhere; }
        .atlas-details-panel dl { margin: 16px 0; }
        .atlas-details-panel dt { font-weight: 600; }
        .atlas-details-panel dd { margin: 0 0 10px; white-space: pre-wrap; overflow-wrap: anywhere; }
        .atlas-details-panel summary { cursor: pointer; }
    `;
    document.head.append(style);

    const panel = document.createElement('aside');
    panel.className = 'atlas-details-panel';
    panel.setAttribute('aria-label', 'Properties');
    panel.hidden = true;
    document.body.append(panel);

    const noteFont = '600 15px system-ui';
    const labelMeasure = document.createElement('canvas').getContext('2d');
    labelMeasure.font = noteFont;
    const createNoteOverlay = graph.createNoteOverlay;
    graph.createNoteOverlay = function (cell) {
        const overlay = createNoteOverlay.apply(this, arguments);
        const title = this.getAttributeForCell(cell, 'noteTitle', '').trim();
        if (!overlay || !title) return overlay;

        const { src, width, height } = overlay.image;
        const labelX = width + 3;
        const padding = 5;
        const totalWidth = labelX + Math.ceil(labelMeasure.measureText(title).width) + 2 * padding;
        const markup = `<svg xmlns="http://www.w3.org/2000/svg" width="${totalWidth}" height="${height}"
            style="color-scheme:light dark">
            <image href="${mxUtils.htmlEntities(src)}" width="${width}" height="${height}"/>
            <rect x="${labelX + 0.5}" y="0.5" width="${totalWidth - labelX - 1}" height="${height - 1}" rx="3"
                fill="light-dark(#eff4fa,#243649)" stroke="light-dark(#b1c0d1,#52677d)"/>
            <text x="${labelX + padding}" y="${height / 2}" dominant-baseline="central"
                fill="light-dark(#244058,#e1ebf5)" style="font:${noteFont}">${mxUtils.htmlEntities(title)}</text>
        </svg>`;
        overlay.image = new mxImage('data:image/svg+xml,' + encodeURIComponent(markup), totalWidth, height);
        overlay.offset.x += (totalWidth - width) * overlay.defaultOverlap;
        return overlay;
    };

    const header = document.createElement('header');
    const title = document.createElement('h2');
    title.textContent = 'Properties';
    const close = document.createElement('button');
    close.type = 'button';
    close.textContent = '×';
    close.setAttribute('aria-label', 'Close Properties');
    header.append(title, close);

    function closePanel() {
        if (panel.hidden) return;
        panel.hidden = true;
        graph.container.dispatchEvent(new Event('atlas-properties'));
        panel.replaceChildren();
    }

    close.addEventListener('click', () => {
        closePanel();
        graph.container.focus();
    });

    function renderMarkup(element, html) {
        element.innerHTML = Graph.sanitizeHtml(html);
        Graph.scopeStyleElements(element);
    }

    function showProperties(cell) {
        const label = graph.getLabel(cell);
        const note = graph.convertValueToNote(cell);
        const sidebar = graph.getAttributeForCell(cell, 'sidebar', '').trim();
        const heading = graph.getAttributeForCell(cell, 'sidebarTitle', '').trim();
        title.textContent = (sidebar && heading) || 'Properties';
        panel.replaceChildren(header);

        const content = document.createElement('section');
        if (sidebar) {
            renderMarkup(content, sidebar);
        } else if (graph.isHtmlLabel(cell)) {
            renderMarkup(content, label);
        } else {
            content.textContent = label;
        }
        panel.append(content);

        const noteContent = document.createElement('section');
        if (note && !sidebar) {
            renderMarkup(noteContent, note);
            panel.append(noteContent);
        }

        const fields = document.createElement('dl');
        for (const { name, value } of Array.from(cell.value?.attributes || [])) {
            if (['label', 'note', 'noteTitle', 'sidebar', 'sidebarTitle', 'tooltip', 'placeholders', 'link'].includes(name) ||
                !value || noteContent.textContent.includes(value)) continue;

            const key = document.createElement('dt');
            key.textContent = name;
            const field = document.createElement('dd');
            if (/<[a-z][^>]*>/i.test(value)) {
                renderMarkup(field, value);
            } else {
                field.textContent = value;
            }
            fields.append(key, field);
        }
        if (fields.childElementCount) {
            if (sidebar) {
                const properties = document.createElement('details');
                const summary = document.createElement('summary');
                summary.textContent = 'Свойства объекта';
                properties.append(summary, fields);
                panel.append(properties);
            } else {
                panel.append(fields);
            }
        }

        const markup = sidebar ? [sidebar] : [graph.isHtmlLabel(cell) && label, note].filter(Boolean);
        if (markup.length) {
            const details = document.createElement('details');
            const summary = document.createElement('summary');
            summary.textContent = 'HTML';
            const source = document.createElement('pre');
            source.textContent = markup.join('\n\n');
            details.append(summary, source);
            panel.append(details);
        }

        panel.hidden = false;
        graph.container.dispatchEvent(new Event('atlas-properties'));
        panel.scrollTop = 0;
        close.focus();
    }

    function cancelNote() {
        window.clearTimeout(noteTimer);
        noteTimer = undefined;
    }

    const click = graph.click;
    graph.click = function (mouseEvent) {
        cancelNote();
        const result = click.apply(this, arguments);
        const cell = mouseEvent.getCell();
        if (cell && graph.getNoteForCell(cell) && !graph.getClickableLinkForCell(cell)) {
            const event = mouseEvent.getEvent();
            graph.tooltipHandler.hide();
            noteTimer = window.setTimeout(() => graph.showNoteBox(cell, event), 220);
        }
        return result;
    };

    const dblClick = graph.dblClick;
    graph.dblClick = function (event, cell) {
        cancelNote();
        if (!cell || graph.getClickableLinkForCell(cell)) {
            return dblClick.apply(this, arguments);
        }
        graph.hideNoteBox();
        graph.tooltipHandler.hide();
        showProperties(cell);
        mxEvent.consume(event);
    };

    function resetDetails() {
        cancelNote();
        graph.hideNoteBox();
        closePanel();
    }

    document.addEventListener('keydown', event => {
        if (event.key === 'Escape') resetDetails();
    });
    ui.editor.addListener('pageSelected', resetDetails);
    ui.editor.addListener('fileLoaded', resetDetails);
});
