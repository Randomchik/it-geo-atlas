'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const { chromium } = require('playwright');
const origin = require('../../viewer-origin.cjs');

(async () => {
    const browser = await chromium.launch({ channel: 'chrome', chromiumSandbox: true });
    try {
        const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
        const errors = [];
        page.on('pageerror', error => errors.push(error.message));
        page.setDefaultTimeout(7000);
        await page.route('**/plugins/atlas-details.js', async route => {
            const response = await route.fetch();
            const body = await response.text() + '\nDraw.loadPlugin(ui => { window.__geo11Graph = ui.editor.graph; });';
            await route.fulfill({response, body});
        });
        await page.goto(origin + '/atlas/open.html');
        await page.locator('#viewer').click();
        await page.locator('[data-atlas-action="legend"]').waitFor();
        const legend = page.locator('[data-atlas-legend]');
        await page.locator('[data-atlas-action="legend"]').click();
        await assert.doesNotReject(() => legend.waitFor({ state: 'visible' }));
        assert.equal(await legend.locator('.atlas-legend-line').count(), 5);
        assert.equal(await legend.locator('.atlas-legend-item svg').count(), 26);
        assert.ok(await legend.getByText('Граница доверия', { exact: false }).count());
        assert.equal(await legend.locator('[data-legend-close]').getAttribute('aria-label'), 'Закрыть легенду');
        const before = await legend.boundingBox();
        assert.ok(before && before.x >= 0 && before.x + before.width <= 390);
        await page.keyboard.press('Escape');
        await legend.waitFor({ state: 'hidden' });
        await page.locator('[data-atlas-action="legend"]').click();
        const scrollArea = legend;
        const scrollBefore = await scrollArea.evaluate(node => node.scrollTop);
        await scrollArea.evaluate(node => { node.scrollTop = node.scrollHeight; });
        assert.ok(await scrollArea.evaluate(node => node.scrollTop) > scrollBefore, 'legend should scroll on narrow viewport');
        await page.keyboard.press('Escape');
        await legend.waitFor({ state: 'hidden' });
        await page.locator('[data-atlas-action="collapse"]').click();
        const collapsedLegendButton = page.locator('[data-atlas-action="legend"]');
        assert.ok(await collapsedLegendButton.isVisible());
        await collapsedLegendButton.click();
        assert.equal(await collapsedLegendButton.getAttribute('aria-expanded'), 'true');
        await collapsedLegendButton.click();
        assert.equal(await collapsedLegendButton.getAttribute('aria-expanded'), 'false');
        await page.keyboard.press('Escape');
        await legend.waitFor({ state: 'hidden' });
        await page.locator('[data-atlas-action="legend"]').click();
        const scaleBefore = await page.evaluate(() => window.__geo11Graph.view.scale);
        await page.evaluate(() => window.__geo11Graph.view.setScale(window.__geo11Graph.view.scale * 1.2));
        assert.ok(await page.evaluate(() => window.__geo11Graph.view.scale) > scaleBefore);
        await legend.waitFor({ state: 'visible' });
        await page.locator('[data-atlas-lod="3"]').click();
        await page.waitForTimeout(400);
        await legend.waitFor({ state: 'visible' });
        await page.locator('[data-legend-close]').click();
        await legend.waitFor({ state: 'hidden' });

        await page.setViewportSize({ width: 1920, height: 1080 });
        await page.locator('[data-atlas-action="legend"]').click();
        await legend.waitFor({ state: 'visible' });
        if (process.env.ATLAS_EXPORT_DIR) {
            fs.mkdirSync(process.env.ATLAS_EXPORT_DIR, {recursive: true});
            await page.screenshot({ path: path.join(process.env.ATLAS_EXPORT_DIR, 'legend.png') });
        }

        const tooltipChecks = await page.evaluate(() => {
            const graph = window.__geo11Graph;
            if (!graph) return null;
            const cells = Object.values(graph.model.cells);
            const roleCell = cells.find(cell => graph.getAttributeForCell(cell, 'roleReason', ''));
            const explicitCell = cells.find(cell => graph.getAttributeForCell(cell, 'tooltip', ''));
            const noteCell = cells.find(cell => graph.getAttributeForCell(cell, 'note', ''));
            return {
                shortEdge: graph.getTooltipForCell(graph.model.getCell('machine-execution-dma-irq')),
                filtered: graph.getTooltipForCell(roleCell),
                preserved: graph.getTooltipForCell(explicitCell),
                note: graph.getNoteForCell(noteCell),
            };
        });
        assert.ok(tooltipChecks);
        assert.ok(!String(tooltipChecks.filtered).includes('roleReason'));
        assert.match(tooltipChecks.shortEdge, /Управление.*IRQ/);
        assert.ok(tooltipChecks.preserved);
        assert.ok(tooltipChecks.note);
        assert.deepEqual(errors, []);
        console.log('PASS geo11 legend, narrow viewport, Esc/close, LOD persistence, tooltip filtering');
    } finally {
        await browser.close();
    }
})().catch(error => { console.error(error); process.exitCode = 1; });
