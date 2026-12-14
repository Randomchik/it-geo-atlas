#!/usr/bin/env node
'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { spawnSync } = require('node:child_process');

const root = path.resolve(__dirname, '..');
const fixture = fs.mkdtempSync(path.join(require('node:os').tmpdir(), 'camera-v2-'));
const pilot = path.join(__dirname, 'fixtures', 'geography-1213-draft');

function createCopy(name, negative) {
    const dir = path.join(fixture, name);
    fs.mkdirSync(dir, { recursive: true });
    for (const file of ['draft.drawio', 'scenarios.json', 'geography.json']) {
        fs.copyFileSync(path.join(pilot, file), path.join(dir, file));
    }
    const registryFile = path.join(dir, 'geography.json');
    const registry = JSON.parse(fs.readFileSync(registryFile, 'utf8'));
    registry.frames = [{ domain: 'network', entries: ['geo-across-2', 'geo-across-3'], tolerance: 8 }];
    fs.writeFileSync(registryFile, JSON.stringify(registry, null, 2) + '\n');
    const scenariosFile = path.join(dir, 'scenarios.json');
    const pilotScenarios = JSON.parse(fs.readFileSync(scenariosFile, 'utf8'));
    const scenarios = pilotScenarios.filter(item => ['geo-across-2', 'geo-across-3'].includes(item.entry));
    scenarios.push({ lod: 2, via: [], entry: '@path', targets: ['route-after', 'network-relocation-new-host'] });
    if (negative) scenarios.splice(scenarios.findIndex(item => item.entry === 'geo-across-3'), 1);
    fs.writeFileSync(scenariosFile, JSON.stringify(scenarios, null, 2) + '\n');
    return dir;
}

function runCase(name, negative, legacy = false) {
    const dir = createCopy(name, negative);
    const output = path.join(dir, 'viewer');
    const result = spawnSync(process.execPath, [path.join(__dirname, 'viewer-check.cjs'), path.join(dir, 'draft.drawio'), output, path.join(dir, 'scenarios.json')], {
        cwd: root, encoding: 'utf8', stdio: 'inherit', env: { ...process.env, ATLAS_VIEWER_CHECK_LEGACY: legacy ? '1' : '0' }
    });
    const report = JSON.parse(fs.readFileSync(path.join(output, 'viewer.json'), 'utf8'));
    assert.equal(report.passed, !negative, `${name}: viewer.json passed`);
    assert.match(report.geographySha256, /^[a-f0-9]{64}$/);
    assert.ok(report.spatial, `${name}: spatial report exists`);
    if (negative) assert.ok(report.spatial.errors.some(error => error.includes('geo-across-3')));
    else {
        assert.equal(report.spatial.passed, true, JSON.stringify(report.spatial.errors));
        assert.ok(report.results.some(item => item.entry === '@path' && item.passed), '@path endpoints are visibly checked');
        assert.ok(report.results.every(item => item.checks.sidebarActiveMatches), 'sidebar follows the effective Auto LOD');
    }
    assert.equal(result.error, undefined);
    assert.equal(result.status, negative ? 1 : 0, `${name}: process status`);
}

runCase('positive', false);
runCase('negative-legacy', true, true);
console.log('PASS viewer-check sidebar positive and legacy negative FHD cases');
