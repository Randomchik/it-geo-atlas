'use strict';

const port = process.env.ATLAS_PORT || '8765';
if (!/^[1-9]\d{0,4}$/.test(port) || Number(port) > 65535) {
    throw new Error('ATLAS_PORT должен быть номером TCP-порта');
}
module.exports = process.env.ATLAS_VIEWER || `http://127.0.0.1:${port}`;
