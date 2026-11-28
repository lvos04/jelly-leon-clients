// Voer de echte nativeshell.js uit met alleen de lokale opstartgegevens van een testapparaat.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { runInNewContext } from 'node:vm';

const { upstream, fork } = JSON.parse(readFileSync(0, 'utf8'));
const android = process.argv[2] === 'android';
const apparaat = { deviceId: 'proef', deviceName: 'Testapparaat', appName: 'Jellyfin for Android', appVersion: '1.0' };

function startShell(bron, extraVelden = {}) {
    const window = {};
    if (android) {
        window.NativeInterface = {
            getDeviceInformation: () => JSON.stringify({ ...apparaat, ...extraVelden }),
            getCodecCapabilities: () => '{}'
        };
    } else {
        window.sessionStorage = { getItem: () => null };
        window.jmpInfo = { settings: { main: {} }, deviceName: apparaat.deviceName, version: apparaat.appVersion };
        // Qt verbindt bij DOMContentLoaded. De apparaatgegevens zijn al beschikbaar.
        window.document = { addEventListener() {} };
    }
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

if (android) {
    // Dezelfde meetcode als in de serverweb van de telefoonproef, tegen beide vastgezette NativeShells.
    const proef = readFileSync(new URL('../compat/rolproef.js', import.meta.url), 'utf8');
    function meet(shell) {
        const regels = [];
        runInNewContext(proef, {
            window: { NativeShell: shell },
            console: { info: regel => regels.push(regel) },
            setTimeout: callback => callback()
        });
        assert.equal(regels.length, 1);
        return regels[0];
    }
    assert.equal(meet(officieel), 'JLC-F5-S2 shell=aanwezig marker=ontbreekt doorgegeven=true');
    assert.equal(meet(eigen), 'JLC-F5-S2 shell=aanwezig marker=waar doorgegeven=true');
    assert.match(meet({ ...officieel, jellyLeonBuild: 'true' }), /marker=ongeldig/);
    assert.match(meet({ ...officieel, AppHost: { getDeviceProfile: () => ({}) } }), /doorgegeven=false/);
    assert.match(meet(undefined), /shell=afwezig marker=ontbreekt doorgegeven=false/);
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
