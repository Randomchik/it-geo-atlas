// PostConfig.js runs after App is defined and before App.main loads plugins.
App.pluginRegistry['atlas-sidebar'] = 'plugins/atlas-sidebar.js';
App.pluginRegistry['atlas-lod'] = 'plugins/semantic-zoom.js';
App.pluginRegistry['atlas-lesson'] = 'plugins/lesson-scenarios.js';
App.pluginRegistry['atlas-details'] = 'plugins/atlas-details.js';
const atlasPlugins = ['atlas-lod', 'atlas-lesson'];
const requestedAtlasPlugins = (urlParams['p'] || '').split(';').filter(Boolean);
if (urlParams['lightbox'] === '1') {
    atlasPlugins.unshift('atlas-sidebar');
    atlasPlugins.push('atlas-details');
    if (urlParams['atlasLive'] === '1') {
        App.pluginRegistry['atlas-live'] = 'plugins/atlas-live.js';
        atlasPlugins.push('atlas-live');
    }
}
for (const plugin of requestedAtlasPlugins) {
    if (!(urlParams['lightbox'] === '1' && plugin === 'props')) {
        atlasPlugins.push(plugin);
    }
}
urlParams['p'] = [...new Set(atlasPlugins)].join(';');
