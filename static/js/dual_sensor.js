if (typeof window.dualTempEventSource !== 'undefined') {
    window.dualTempEventSource.close();
}
window.dualTempEventSource = new EventSource('/dual-temperature-stream');

window.dualTempEventSource.onmessage = function(event) {
    try {
        const element = document.getElementById('dual-temp-displays');
        if (element) {
            element.outerHTML = event.data;
        }
    } catch (e) {
        console.error('Error updating dual temperature display:', e);
    }
};

window.dualTempEventSource.onerror = function(event) {
    console.error('Dual temperature SSE error:', event);
};