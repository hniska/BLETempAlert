
// ABOUTME: Browser UI logic for alerts and keyboard handlers.
// ABOUTME: Integrates with HTMX SSE to surface alert dialogs or test toasts.

document.addEventListener('DOMContentLoaded', function() {
    console.log('=== MAIN.JS LOADED ===');
    console.log('HTMX version:', typeof htmx !== 'undefined' ? htmx.version : 'NOT LOADED');
    console.log('HTMX extensions:', typeof htmx !== 'undefined' && htmx.ext ? Object.keys(htmx.ext) : 'NO EXTENSIONS');
    
    let alertsMuted = false;
    const alertDialog = document.getElementById('alert-dialog');
    
    function playAlert(audioId, message) {
        console.log('playAlert called:', { audioId, message, alertsMuted });
        if (alertsMuted) return;
        if (window.TEST && window.TEST.noBlockingDialogs) {
            showTestToast(message);
            return;
        }
        
        const audio = document.getElementById(audioId);
        const alertMessage = document.getElementById('alert-message');
        
        console.log('playAlert elements:', { audio: !!audio, alertDialog: !!alertDialog, alertMessage: !!alertMessage });
        
        if (audio && alertDialog && alertMessage) {
            console.log('Playing audio and showing dialog...');
            audio.play().catch(error => console.warn('Audio playback failed:', error));
            alertMessage.textContent = message;
            alertDialog.showModal();
        }
    }

    function showTestToast(message) {
        let toast = document.getElementById('test-toast');
        if (!toast) {
            toast = document.createElement('div');
            toast.id = 'test-toast';
            toast.setAttribute('data-testid', 'alert-toast');
            toast.setAttribute('data-visible', '0');
            toast.setAttribute('aria-live', 'polite');
            toast.style.cssText = 'position:fixed;top:20px;right:20px;background:#333;color:white;padding:10px;border-radius:4px;z-index:9999;display:none;';
            document.body.appendChild(toast);
        }
        toast.textContent = message;
        toast.style.display = 'block';
        toast.setAttribute('data-visible', '1');
        setTimeout(() => {
            toast.setAttribute('data-visible', '0');
            toast.style.display = 'none';
        }, 2000);
    }

    function stopAllAlerts() {
        document.querySelectorAll('audio').forEach(audio => {
            audio.pause();
            audio.currentTime = 0;
        });
        alertDialog.close();
    }
    
    // Listen for ui-alert events from htmx-sse (check event type, not target element)
    console.log('Setting up htmx:sseMessage listener for ui-alert...');
    document.body.addEventListener('htmx:sseMessage', function(event) {
        console.log('=== htmx:sseMessage received ===');
        const d = event.detail || {};
        console.log('Event detail:', d);
        const evtName = d.event || d.name || d.type;
        let payload = d.data ?? d.message ?? (d.messageEvent && d.messageEvent.data);
        console.log('[sse] evtName:', evtName, 'payloadType:', typeof payload, 'target:', event.target?.id);

        if (evtName === 'ui-alert' && payload) {
            try {
                const alertInfo = typeof payload === 'string' ? JSON.parse(payload) : payload;
                console.log('Parsed alert info:', alertInfo);
                playAlert(alertInfo.audioId, alertInfo.message);
            } catch (e) {
                console.warn('Failed to parse ui-alert payload:', e, payload);
            }
        } else {
            console.log('SSE not ui-alert:', { evtName, target: event.target?.id });
        }
    });
    
    console.log('htmx:sseMessage listener setup complete');
    
    const dismissButton = document.getElementById('dismiss-alert');
    const muteButton = document.getElementById('mute-alerts');
    
    if (dismissButton) {
        dismissButton.addEventListener('click', stopAllAlerts);
    }
    
    if (muteButton) {
        muteButton.addEventListener('click', function() {
            alertsMuted = !alertsMuted;
            this.textContent = alertsMuted ? 'Unmute Alerts' : 'Mute Alerts';
            stopAllAlerts();
        });
    }
    
    document.addEventListener('keydown', function(e) {
        if (e.key === 'Escape') {
            stopAllAlerts();
        }
    });
});
