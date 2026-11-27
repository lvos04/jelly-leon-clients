// Voer de echte nativeshell.js uit met alleen de lokale opstartgegevens van een testapparaat.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { runInNewContext } from 'node:vm';

const { upstream, fork } = JSON.parse(readFileSync(0, 'utf8'));
const apparaat = { deviceId: 'proef', deviceName: 'Testapparaat', appName: 'Jellyfin for Android', appVersion: '1.0' };

function startShell(bron, extraVelden = {}) {
    const window = {
        NativeInterface: {
            getDeviceInformation: () => JSON.stringify({ ...apparaat, ...extraVelden }),
            getCodecCapabilities: () => '{}'
        },
        sessionStorage: { getItem: () => null },
        jmpInfo: { settings: { main: {} }, deviceName: apparaat.deviceName, version: apparaat.appVersion },
        // Qt verbindt bij DOMContentLoaded. De apparaatgegevens zijn al beschikbaar.
        document: { addEventListener() {} }
    };
    window.window = window;
    runInNewContext(bron, window);
    return window.NativeShell;
}

const officieel = startShell(upstream);
const eigen = startShell(fork, { jellyLeonBuild: true });
assert.equal(Object.hasOwn(officieel, 'jellyLeonBuild'), false);
assert.equal(eigen.jellyLeonBuild, true);
for (const veld of ['appName', 'appVersion', 'deviceName']) {
    assert.equal(eigen.AppHost[veld](), officieel.AppHost[veld](), veld);
}

if (process.argv[2] === 'android') {
    assert.equal(eigen.AppHost.deviceId(), officieel.AppHost.deviceId());
    for (const velden of [{}, { jellyLeonBuild: false }, { jellyLeonBuild: 'true' }]) {
        const shell = startShell(fork, velden);
        assert.equal(Object.hasOwn(shell, 'jellyLeonBuild'), false);
        assert.equal(shell.AppHost.appName(), officieel.AppHost.appName());
    }
} else {
    const gegevens = await eigen.AppHost.init();
    assert.deepEqual({ ...gegevens }, { ...await officieel.AppHost.init(), jellyLeonBuild: true });
}
