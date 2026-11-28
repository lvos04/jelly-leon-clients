// Alleen in de serverweb van de wegwerpserver. De release-app schrijft console.info onder de logtag WebView.
(() => {
    function meet(pogingen) {
        const shell = window.NativeShell;
        if (typeof shell?.AppHost?.getDeviceProfile !== 'function' && pogingen > 0) {
            // De Android-app laadt haar eigen NativeShell voordat de webclient opstart.
            setTimeout(() => meet(pogingen - 1), 250);
            return;
        }

        let marker = 'ontbreekt';
        if (shell && 'jellyLeonBuild' in shell) {
            marker = Object.prototype.hasOwnProperty.call(shell, 'jellyLeonBuild') &&
                shell.jellyLeonBuild === true ? 'waar' : 'ongeldig';
        }
        let doorgegeven = false;
        if (typeof shell?.AppHost?.getDeviceProfile === 'function') {
            const proefprofiel = Object.freeze({});
            let aanroepen = 0;
            try {
                const resultaat = shell.AppHost.getDeviceProfile(() => {
                    aanroepen++;
                    return proefprofiel;
                });
                doorgegeven = resultaat === proefprofiel && aanroepen === 1;
            } catch {
                // Deze aanroep gebruikt uitsluitend het proefprofiel.
            }
        }
        console.info(`JLC-F5-S2 shell=${shell ? 'aanwezig' : 'afwezig'} marker=${marker} doorgegeven=${doorgegeven}`);
    }
    meet(60);
})();
