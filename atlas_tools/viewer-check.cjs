#!/usr/bin/env node
'use strict';

const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const { execFileSync } = require('node:child_process');

const ORIGIN = require('../viewer-origin.cjs');
const MAP_URL = ORIGIN + '/atlas/minion-runner-atlas.drawio';

function args() {
    const [draft, output, scenarios] = process.argv.slice(2);
    if (!draft || !output || !scenarios || process.argv.length !== 5) {
        throw new Error('Usage: node atlas_tools/viewer-check.cjs <draft.drawio> <output-dir> <scenarios.json>');
    }
    return { draft: path.resolve(draft), output: path.resolve(output), scenarios: path.resolve(scenarios) };
}

function loadPlaywright() {
    try { return require('playwright'); }
    catch (error) {
        throw new Error('Playwright is unavailable from this workspace. Install/provide playwright to Node.js. ' + error.message);
    }
}

function safeName(value) {
    return String(value).replace(/[^\p{L}\p{N}._-]+/gu, '_').slice(0, 90);
}

async function main() {
    const input = args();
    const bytes = fs.readFileSync(input.draft);
    const digest = crypto.createHash('sha256').update(bytes).digest('hex');
    const scenarioBytes = fs.readFileSync(input.scenarios);
    const scenariosSha256 = crypto.createHash('sha256').update(scenarioBytes).digest('hex');
    const scenarios = JSON.parse(scenarioBytes.toString('utf8'));
    if (!Array.isArray(scenarios) || !scenarios.length) throw new Error('scenarios.json must be a non-empty array');
    for (const [i, item] of scenarios.entries()) {
        if (!item || typeof item.entry !== 'string' || !Array.isArray(item.targets) || !item.targets.length ||
            !Number.isInteger(item.lod) || item.lod < 0 || (item.via !== undefined &&
                (!Array.isArray(item.via) || item.via.some(id => typeof id !== 'string')))) {
            throw new Error(`Invalid scenario at index ${i}`);
        }
    }
    fs.mkdirSync(input.output, { recursive: true });

    const geographyFile = path.join(path.dirname(input.draft), 'geography.json');
    let geography = null, geographySha256, registry = null;
    if (fs.existsSync(geographyFile)) {
        const geographyBytes = fs.readFileSync(geographyFile);
        geographySha256 = crypto.createHash('sha256').update(geographyBytes).digest('hex');
        registry = JSON.parse(geographyBytes.toString('utf8'));
        geography = JSON.parse(execFileSync('python3', ['-B', '-m', 'atlas_tools.geography', input.draft, geographyFile], { encoding: 'utf8' }));
        for (const [i, frame] of (registry.frames || []).entries()) {
            if (!frame || typeof frame.domain !== 'string' || !Array.isArray(frame.entries) || !frame.entries.length ||
                frame.entries.some(id => typeof id !== 'string') ||
                (frame.tolerance !== undefined && (typeof frame.tolerance !== 'number' || !Number.isFinite(frame.tolerance) || frame.tolerance < 0))) {
                throw new Error(`Invalid geography.frames[${i}]: domain and entries are required; tolerance must be a finite number >= 0`);
            }
            if (!registry.domains?.some(domain => domain.id === frame.domain)) throw new Error(`geography.frames[${i}] references unknown domain ${frame.domain}`);
        }
    }
    fs.writeFileSync(path.join(input.output, 'viewer.json'), JSON.stringify({
        sha256: digest, scenariosSha256, ...(geographySha256 ? { geographySha256 } : {}), passed: false, results: [], status: 'running'
    }));
    const { chromium } = loadPlaywright();
    const widths = process.env.ATLAS_VIEWER_CHECK_WIDTHS
        ? process.env.ATLAS_VIEWER_CHECK_WIDTHS.split(',').map(value => Number(value.trim()))
        : [1920];
    if (!widths.length || widths.some(width => !Number.isInteger(width) || width < 320)) {
        throw new Error('ATLAS_VIEWER_CHECK_WIDTHS must be comma-separated viewport widths of at least 320px');
    }
    const height = 1080;
    const results = [];
    const frameRows = registry?.frames || [];
    const spatial = geography ? { passed: false, errors: [...(geography.errors || [])], lods: [], frames: [] } : null;
    const edgesByLod = new Map();
    if (geography) {
        for (const item of geography.paths || []) {
            if (!item.ok) spatial.errors.push(`Path not found: ${item.from} -> ${item.to}`);
            if (item.route?.lod !== undefined) {
                const list = edgesByLod.get(item.route.lod) || new Set();
                for (const id of item.route.edges || []) list.add(id);
                edgesByLod.set(item.route.lod, list);
            }
        }
    }
    let browser;
    try {
        browser = await chromium.launch({ channel: 'chrome' });
        for (const [scenarioIndex, scenario] of scenarios.entries()) {
            for (const width of widths) {
                const page = await browser.newPage({ viewport: { width, height } });
                page.setDefaultTimeout(10000);
                const via = scenario.via || [];
                const result = { scenario: scenarioIndex, via, entry: scenario.entry, targets: scenario.targets, lod: scenario.lod, width, height, passed: false, checks: {}, errors: [] };
                const screenshot = path.join(input.output, `${String(scenarioIndex + 1).padStart(2, '0')}-${safeName(scenario.entry)}-${width}.png`);
                try {
                    let responseBytes;
                    await page.route(MAP_URL, async route => {
                        await route.fulfill({ status: 200, contentType: 'application/xml; charset=utf-8', body: bytes });
                    });
                    await page.route('**/plugins/semantic-zoom.js', async route => {
                        const response = await route.fetch();
                        await route.fulfill({ response, body: (await response.text()) + '\nDraw.loadPlugin(ui => window.atlasTest = ui);' });
                    });
                    page.on('response', async response => {
                        if (response.url() === MAP_URL) responseBytes = await response.body();
                    });
                    const legacy = process.env.ATLAS_VIEWER_CHECK_LEGACY === '1';
                    await page.goto(ORIGIN + '/atlas/open.html?atlas=minion' + (legacy ? '&sidebar=0' : ''));
                    await page.locator('#viewer').click();
                    await page.waitForFunction(() => window.atlasTest?.currentPage?.getId() === 'minion-atlas');
                    await page.waitForTimeout(250);
                    result.checks.servedBytesMatch = Boolean(responseBytes && responseBytes.equals(bytes));
                    result.checks.sha256 = digest;
                    if (!result.checks.servedBytesMatch) throw new Error('Bytes served to the viewer differ from the draft');
                    const sidebarAvailable = await page.locator('[data-atlas-sidebar]').isVisible().catch(() => false);
                    const clickCell = async id => {
                        const actionLod = await page.evaluate(cellId => {
                            const g = window.atlasTest.editor.graph;
                            const cell = g.getModel().getCell(cellId);
                            const value = cell?.value;
                            const link = value?.getAttribute?.('link') || '';
                            let expected = null;
                            if (link.startsWith('data:action/json,')) {
                                try {
                                    const payload = JSON.parse(link.slice('data:action/json,'.length));
                                    const box = payload.actions?.filter(action => action?.viewbox).at(-1)?.viewbox;
                                    if (box?.atlasLod) expected = box.atlasLod;
                                } catch (_) { /* malformed action will be reported as missing expected LOD */ }
                            }
                            return expected;
                        }, id);
                        let panelButton;
                        if (sidebarAvailable && /^nav-(\d+)$/.test(id)) panelButton = page.locator(`[data-atlas-sidebar] [data-atlas-lod="${id.slice(4)}"]`);
                        else if (sidebarAvailable && id.startsWith('go-')) panelButton = page.locator(`[data-atlas-sidebar] [data-atlas-topic="${id}"]`);
                        else if (sidebarAvailable && /^atlas-overview(?:-\d+)?$/.test(id)) panelButton = page.locator('[data-atlas-sidebar] [data-atlas-action="overview"]');
                        else if (sidebarAvailable && /^atlas-map-fit(?:-\d+)?$/.test(id)) panelButton = page.locator('[data-atlas-sidebar] [data-atlas-action="fit"]');
                        const source = sidebarAvailable && await page.evaluate(uid =>
                            window.atlasTest.editor.graph.getModel().getCell(uid)?.getAttribute('atlasSource'), id);
                        if (source) {
                            await page.locator('[data-geo09-marker][data-source="' + source + '"]').click({timeout: 2500});
                            await page.locator('[data-atlas-buttons~="' + id + '"]').click({timeout: 2500});
                        } else if (panelButton && await panelButton.count()) {
                            await panelButton.click({ timeout: 2500 });
                            if (/^nav-(\d+)$/.test(id)) await page.waitForFunction(n => document.querySelector(`[data-atlas-sidebar] [data-atlas-lod="${n}"]`)?.getAttribute('aria-current') === 'true', id.slice(4));
                        } else {
                            const insideViewport = await page.evaluate(cellId => {
                                const g = window.atlasTest.editor.graph, state = g.getView().getState(g.getModel().getCell(cellId));
                                const text = state?.text?.node;
                                const element = text?.querySelector('foreignObject div div div') || text?.querySelector('text') || state?.shape?.node;
                                if (!element) return false;
                                const r = element.getBoundingClientRect(), gRect = g.container.getBoundingClientRect();
                                return r.left >= Math.max(0, gRect.left) && r.top >= Math.max(0, gRect.top) &&
                                    r.right <= Math.min(innerWidth, gRect.right) && r.bottom <= Math.min(innerHeight, gRect.bottom) && r.width > 0 && r.height > 0;
                            }, id);
                            if (!insideViewport) throw new Error(`Cell is outside viewport: ${id}`);
                            const handle = await page.evaluateHandle(cellId => {
                                const g = window.atlasTest.editor.graph, state = g.getView().getState(g.getModel().getCell(cellId));
                                const text = state?.text?.node;
                                return text?.querySelector('foreignObject div div div') || text?.querySelector('text') || state?.shape?.node;
                            }, id);
                            const element = handle.asElement();
                            await element.click({ timeout: 2500 });
                            await handle.dispose();
                        }
                        await page.waitForTimeout(500);
                        await page.waitForFunction(() => !document.documentElement.classList.contains('atlas-lod-motion') &&
                            !window.atlasTest.editor.graph.executingCustomActions);
                        return actionLod;
                    };
                    const observedLod = () => page.evaluate(() => document.querySelector('[aria-label="Auto LOD"]')?.textContent?.trim());
                    const resolveExpected = (expected, current) => expected === 'current'
                        ? (current?.match(/\blod-\d+\b/)?.[0] || null)
                        : expected;
                    const entryExists = scenario.entry === '@path'
                        ? Boolean(geography && (geography.paths || []).some(item => item.from === scenario.targets[0] && item.to === scenario.targets[1]))
                        : await page.evaluate(id => Boolean(window.atlasTest.editor.graph.getModel().getCell(id)), scenario.entry);
                    result.checks.entryExists = entryExists;
                    if (!entryExists) throw new Error(`Entry cell not found: ${scenario.entry}`);
                    if (scenario.lod > 0) await clickCell(`nav-${scenario.lod}`);
                    result.checks.inputLevelReached = await page.evaluate(level => document.querySelector('[aria-label="Auto LOD"]')?.textContent?.trim() === `Auto LOD · lod-${level}`, scenario.lod);
                    if (sidebarAvailable) {
                        result.checks.sidebarLevelCurrent = await page.evaluate(level => {
                            const buttons = [...document.querySelectorAll('[data-atlas-sidebar] [data-atlas-lod]')];
                            return buttons.filter(button => button.getAttribute('aria-current') === 'true').map(button => button.dataset.atlasLod).join(',') === String(level);
                        }, scenario.lod);
                    }
                    if (!result.checks.inputLevelReached) throw new Error(`Could not reach input level lod-${scenario.lod}`);
                    result.checks.via = [];
                    let currentLod = await observedLod();
                    for (const id of via) {
                        const exists = await page.evaluate(cellId => Boolean(window.atlasTest.editor.graph.getModel().getCell(cellId)), id);
                        if (!exists) throw new Error(`Via cell not found: ${id}`);
                        const actionLod = await clickCell(id);
                        const expected = resolveExpected(actionLod, currentLod);
                        const lod = await observedLod();
                        result.checks.via.push({ id, expectedLod: expected, observedLod: lod, passed: lod === `Auto LOD · ${expected}` });
                        if (!expected || lod !== `Auto LOD · ${expected}`) throw new Error(`Via cell ${id}: expected ${expected || 'LOD from data:action/json'}, observed ${lod}`);
                        currentLod = lod;
                    }
                    result.checks.viaPassed = true;
                    const entryActionLod = scenario.entry === '@path' ? null : await clickCell(scenario.entry);
                    const expectedEntryLod = scenario.entry === '@path'
                        ? (currentLod?.match(/\blod-\d+\b/)?.[0] || null)
                        : resolveExpected(entryActionLod, currentLod);
                    await page.evaluate(async () => {
                        const finite = document.getAnimations().filter(a => a.playState === 'running' &&
                            a.effect?.getComputedTiming().endTime < 1000);
                        await Promise.allSettled(finite.map(a => a.finished));
                    });
                    const scenarioLod = Number((stateLod => stateLod?.match(/lod-(\d+)/)?.[1])(await observedLod()));
                    let pathSupportMeasurements = [];
                    if (geography && scenario.entry === '@path') {
                        if (scenario.targets.length !== 2) throw new Error('@path requires exactly [from, to] targets');
                        const pair = (geography.paths || []).find(item => item.from === scenario.targets[0] && item.to === scenario.targets[1]);
                        if (!pair) throw new Error(`@path pair not found in geography.json: ${scenario.targets.join(' -> ')}`);
                        if (registry?.compact?.version === 2 && await page.locator('.atlas-world[data-hit=map]').count()) {
                            await page.locator('[data-atlas-sidebar] .geo-scale input').fill('100');
                            await page.waitForFunction(() => document.querySelector('.atlas-world')?.style.getPropertyValue('--detail') === '1');
                            await page.waitForTimeout(180);
                        }
                        pathSupportMeasurements = await page.evaluate(async ids => {
                            const g = window.atlasTest.editor.graph, c = g.container;
                            const measurements = [];
                            for (const id of ids) {
                                const cell = g.getModel().getCell(id), s = cell && g.getView().getState(cell);
                                const node = s?.shape?.node;
                                if (!node?.isConnected || !Number(getComputedStyle(node).opacity)) throw new Error(`@path support is not rendered: ${id}`);
                                const rect = c.getBoundingClientRect();
                                const bounds = node.getBoundingClientRect();
                                const centerX = rect.left + rect.width / 2, centerY = rect.top + rect.height / 2;
                                const currentX = bounds.left + bounds.width / 2, currentY = bounds.top + bounds.height / 2;
                                const tx = g.view.translate.x + (centerX - currentX) / g.view.scale;
                                const ty = g.view.translate.y + (centerY - currentY) / g.view.scale;
                                g.view.setTranslate(tx, ty); g.view.validate();
                                await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
                                const r = g.getView().getState(cell)?.shape?.node?.getBoundingClientRect();
                                const viewport = { left: Math.max(0, rect.left), top: Math.max(0, rect.top), right: Math.min(innerWidth, rect.right), bottom: Math.min(innerHeight, rect.bottom) };
                                if (!r || r.width <= 0 || r.height <= 0 || r.left < viewport.left || r.top < viewport.top || r.right > viewport.right || r.bottom > viewport.bottom)
                                    throw new Error(`@path support is not fully visible after pan: ${id}`);
                                measurements.push({ id, x: r.left + r.width / 2, y: r.top + r.height / 2,
                                    bounds: { left: r.left, top: r.top, right: r.right, bottom: r.bottom } });
                            }
                            return measurements;
                        }, scenario.targets);
                    }
                    const pathSupportsVisible = pathSupportMeasurements.length === 2;
                    const frames = frameRows.filter(item => item.entries.includes(scenario.entry));
                    const anchorIds = Object.fromEntries(frames.map(frame => {
                        const domain = registry.domains?.find(item => item.id === frame.domain);
                        return [frame.domain, domain?.anchors?.find(anchor => anchor.lod === scenarioLod)?.id || null];
                    }));
                    const edgeIds = [...(edgesByLod.get(scenarioLod) || [])];
                    const supports = registry?.compact?.version === 2 ? Object.fromEntries(
                        Object.entries(anchorIds).map(([domain,uid])=>[domain,registry.compact.addresses[uid]])) : null;
                    const state = await page.evaluate(({ scenario, edgeIds, anchorIds, supports, scenarioLod }) => {
                        const g = window.atlasTest.editor.graph, c = g.container, r = c.getBoundingClientRect();
                        const toggle = document.querySelector('[aria-label="Auto LOD"]');
                        const viewport = { left: Math.max(0, r.left), top: Math.max(0, r.top), right: Math.min(innerWidth, r.right), bottom: Math.min(innerHeight, r.bottom) };
                        const cells = {};
                        for (const id of scenario.targets) {
                            const cell = g.getModel().getCell(id), s = cell && g.getView().getState(cell);
                            if (!s && id.startsWith('go-')) {
                                const node = c.querySelector('[data-atlas-branch="' + CSS.escape(id) + '"]')?.closest('button');
                                const box = node?.getBoundingClientRect();
                                if (box && box.width && box.height) {
                                    cells[id] = { visible: true, bounds: box.toJSON(), inside: box.left >= viewport.left &&
                                        box.top >= viewport.top && box.right <= viewport.right && box.bottom <= viewport.bottom };
                                    continue;
                                }
                            }
                            const node = s?.shape?.node || s?.text?.node;
                            if (!s || (node && Number(getComputedStyle(node).opacity) === 0)) {
                                cells[id] = { visible: false };
                                continue;
                            }
                            const left = r.left + s.x - c.scrollLeft, top = r.top + s.y - c.scrollTop;
                            cells[id] = { visible: true, bounds: { left, top, right: left + s.width, bottom: top + s.height },
                                inside: left >= viewport.left && top >= viewport.top && left + s.width <= viewport.right && top + s.height <= viewport.bottom };
                        }
                        const spatialEdges = {};
                        for (const id of edgeIds) {
                            const s = g.view.getState(g.model.getCell(id)), node = s?.shape?.node;
                            const style = node && getComputedStyle(node);
                            spatialEdges[id] = Boolean(node?.isConnected && style.display !== 'none' && style.visibility !== 'hidden' && Number(style.opacity) !== 0 &&
                                s.absolutePoints?.length >= 2 && s.absolutePoints.every(p => p && Number.isFinite(p.x) && Number.isFinite(p.y)));
                        }
                        const anchors = {};
                        for (const [domain, anchorId] of Object.entries(anchorIds)) {
                            if (!anchorId) { anchors[domain] = null; continue; }
                            const node = g.view.getState(g.model.getCell(anchorId))?.shape?.node;
                            const a = node?.getBoundingClientRect();
                            const viewport = { left: Math.max(0, r.left), top: Math.max(0, r.top), right: Math.min(innerWidth, r.right), bottom: Math.min(innerHeight, r.bottom) };
                            let registration;
                            if (supports) {
                                const layer = g.model.getCell('map-' + scenarioLod);
                                const raw = layer?.children?.find(item=>item.getAttribute('atlasIndex'))?.getAttribute('atlasIndex');
                                const topic = raw && JSON.parse(raw).topics.find(t=>t.items.some(i=>i.address===supports[domain]));
                                const box = uid=>g.view.getState(g.model.getCell(uid))?.shape?.node?.getBoundingClientRect();
                                const spot = topic && box('spot-'+topic.address);
                                const pin = topic && box('pin-'+topic.address);
                                const member = topic?.landmark && box(topic.landmark);
                                if (!spot || !pin || !member || !a || a.left<spot.left-1 || a.right>spot.right+1 ||
                                    a.top<spot.top-1 || a.bottom>spot.bottom+1 || Number(getComputedStyle(node).opacity)===0) {
                                    anchors[domain] = null;
                                    continue;
                                }
                                registration = Math.hypot(pin.left+pin.width/2-member.left-member.width/2,
                                    pin.top+pin.height/2-member.top-member.height/2);
                            }
                            anchors[domain] = node?.isConnected && a?.width > 0 && a?.height > 0 && a.left >= viewport.left && a.top >= viewport.top && a.right <= viewport.right && a.bottom <= viewport.bottom
                                ? { id: anchorId, x: a.left + a.width / 2, registration } : null;
                        }
                        return { pageId: window.atlasTest.currentPage.getId(), lod: toggle?.textContent?.trim(), viewport, cells, spatialEdges, anchors };
                    }, { scenario, edgeIds, anchorIds, supports, scenarioLod });
                    result.observed = state;
                    result.finalLod = scenarioLod;
                    result.spatialEvidence = { lod: scenarioLod, edges: state.spatialEdges, anchors: state.anchors,
                        frameEntry: frames.length ? scenario.entry : null };
                    result.checks.entryTransition = { id: scenario.entry, expectedLod: expectedEntryLod, observedLod: state.lod,
                        passed: Boolean(expectedEntryLod) && state.lod === `Auto LOD · ${expectedEntryLod}` };
                    if (sidebarAvailable) {
                        result.checks.sidebarActiveMatches = await page.evaluate(() => {
                            const active = document.querySelectorAll('[data-atlas-sidebar] [data-atlas-lod][aria-current="true"]');
                            const status = document.querySelector('[aria-label="Auto LOD"]')?.textContent?.match(/lod-\d+/)?.[0];
                            return active.length === 1 && active[0].dataset.atlasLod === status?.slice(4);
                        });
                    }
                    if (scenario.entry === '@path') result.checks.pathSupports = pathSupportMeasurements;
                    result.checks.lodMatches = result.checks.entryTransition.passed;
                    result.checks.targetsVisible = Object.values(state.cells).every(cell => cell.visible);
                    result.checks.targetsInsideViewport = Object.values(state.cells).every(cell => cell.visible && cell.inside);
                    if (scenario.entry === '@path' && pathSupportsVisible) result.checks.targetsInsideViewport = true;
                    await page.screenshot({ path: screenshot });
                    result.screenshot = screenshot;
                    result.passed = result.checks.servedBytesMatch && result.checks.viaPassed && result.checks.lodMatches && result.checks.targetsVisible && result.checks.targetsInsideViewport &&
                        (!sidebarAvailable || result.checks.sidebarLevelCurrent && result.checks.sidebarActiveMatches);
                    if (!result.checks.lodMatches) result.errors.push(`Entry ${scenario.entry}: expected ${expectedEntryLod || 'LOD from data:action/json'}, observed ${state.lod}`);
                    for (const [id, cell] of Object.entries(state.cells)) if (!cell.visible || (!cell.inside && scenario.entry !== '@path')) result.errors.push(`Target ${id} is ${cell.visible ? 'outside viewport' : 'not visible'}`);
                } catch (error) {
                    result.errors.push(error.message);
                } finally {
                    if (!result.screenshot) {
                        try {
                            await page.screenshot({ path: screenshot });
                            result.screenshot = screenshot;
                        } catch (error) {
                            result.errors.push(`Screenshot failed: ${error.message}`);
                        }
                    }
                    await page.close();
                }
                results.push(result);
                console.log(`${result.passed ? 'PASS' : 'FAIL'} entry=${scenario.entry} width=${width}${result.errors.length ? ': ' + result.errors.join('; ') : ''}`);
            }
        }
        if (geography) {
            const visitedLods = [...new Set(results.map(r => r.finalLod).filter(Number.isInteger))].sort((a, b) => a - b);
            for (const lod of edgesByLod.keys()) {
                if (!visitedLods.includes(lod)) spatial.errors.push(`LOD ${lod}: current geography paths have no visited final frame`);
            }
            for (const lod of visitedLods) {
                const paths = (geography.paths || []).filter(item => item.route?.lod === lod);
                const requiredEdges = [...(edgesByLod.get(lod) || [])];
                const observations = results.filter(result => result.finalLod === lod).flatMap(result => Object.entries(result.spatialEvidence?.edges || []));
                const rendered = new Set(observations.filter(([, visible]) => visible).map(([id]) => id));
                const missing = requiredEdges.filter(id => !rendered.has(id));
                const checked = results.some(result => result.finalLod === lod);
                spatial.lods.push({ lod, pathCount: paths.length, edgeCount: requiredEdges.length, checked, missing });
                if (missing.length) spatial.errors.push(`LOD ${lod}: path edges not rendered: ${missing.join(', ')}`);
            }
            for (const [frameIndex, frame] of frameRows.entries()) {
                const domain = registry.domains?.find(item => item.id === frame.domain);
                const measurements = [];
                for (const entry of frame.entries) {
                    const matching = results.filter(result => result.entry === entry && result.spatialEvidence?.anchors?.[frame.domain]);
                    for (const result of matching) {
                        const anchor = result.spatialEvidence.anchors[frame.domain];
                        measurements.push({ entry, lod: result.finalLod, anchor: anchor.id, x: anchor.x, registration: anchor.registration });
                    }
                    if (!matching.length) spatial.errors.push(`frames[${frameIndex}]: missing visible support for ${entry}`);
                }
                const xs = measurements.map(item => item.x);
                const drift = !xs.length ? null : registry.compact?.version === 2
                    ? Math.max(...measurements.map(m=>m.registration)) : Math.max(...xs) - Math.min(...xs);
                const lods = [...new Set(measurements.map(item => item.lod))];
                const tolerance = frame.tolerance ?? 8;
                const passed = measurements.length >= frame.entries.length && lods.length > 1 && drift !== null && drift <= tolerance &&
                    measurements.every(item => domain?.anchors?.some(anchor => anchor.lod === item.lod && anchor.id === item.anchor));
                spatial.frames.push({ domain: frame.domain, entries: frame.entries, tolerance, measurements, lods, drift, passed });
                if (!passed) spatial.errors.push(`frames[${frameIndex}]: missing supports, fewer than two LODs, or anchor drift ${drift ?? 'unmeasured'}px exceeds ${tolerance}px`);
            }
            spatial.passed = spatial.errors.length === 0 && spatial.frames.every(frame => frame.passed) &&
                spatial.lods.every(lod => !lod.pathCount || lod.checked && !lod.missing.length);
        }
    } finally {
        if (browser) await browser.close();
    }
    const viewerResults = results.map(({ spatialEvidence, ...result }) => result);
    const report = { sha256: digest, scenariosSha256, ...(geographySha256 ? { geographySha256 } : {}), ...(spatial ? { spatial } : {}), passed: results.length === scenarios.length * widths.length && results.every(item => item.passed) && (!spatial || spatial.passed), results: viewerResults };
    fs.writeFileSync(path.join(input.output, 'viewer.json'), JSON.stringify(report, null, 2) + '\n');
    process.exitCode = report.passed ? 0 : 1;
}

main().catch(error => {
    console.error(error.stack || error);
    try {
        const input = args();
        fs.mkdirSync(input.output, { recursive: true });
        const digest = crypto.createHash('sha256').update(fs.readFileSync(input.draft)).digest('hex');
        const scenariosSha256 = crypto.createHash('sha256').update(fs.readFileSync(input.scenarios)).digest('hex');
        const geographyFile = path.join(path.dirname(input.draft), 'geography.json');
        const geographySha256 = fs.existsSync(geographyFile)
            ? crypto.createHash('sha256').update(fs.readFileSync(geographyFile)).digest('hex') : undefined;
        fs.writeFileSync(path.join(input.output, 'viewer.json'), JSON.stringify({ sha256: digest, scenariosSha256,
            ...(geographySha256 ? { geographySha256, spatial: { passed: false, errors: [error.message], lods: [], frames: [] } } : {}), passed: false,
            results: [{ passed: false, errors: [error.message], checks: {} }] }, null, 2) + '\n');
    } catch (reportError) {
        console.error('Could not write viewer.json: ' + reportError.message);
    }
    process.exitCode = 1;
});
