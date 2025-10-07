if (typeof window.dualTempEventSource !== 'undefined') {
    window.dualTempEventSource.close();
}
window.dualTempEventSource = new EventSource('/dual-temperature-stream');

window.dualTempEventSource.onmessage = function(event) {
    try {
        const element = document.getElementById('dual-temp-displays');
        if (!element) {
            return;
        }

        const rawContent = (event.data || '').trim();
        const template = document.createElement('template');
        template.innerHTML = rawContent;

        const firstElement = template.content.firstElementChild;

        if (firstElement && firstElement.id === 'dual-temp-displays') {
            element.replaceWith(firstElement);
        } else {
            const childNodes = Array.from(template.content.childNodes);
            element.replaceChildren(...childNodes);
        }
    } catch (e) {
        console.error('Error updating dual temperature display:', e);
    }
};

window.dualTempEventSource.onerror = function(event) {
    console.error('Dual temperature SSE error:', event);
};
