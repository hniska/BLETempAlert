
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
    
    // Listen for ui-alert events from htmx-sse (on the alert-receiver div)
    console.log('Setting up htmx:sseMessage listener for ui-alert...');
    document.body.addEventListener('htmx:sseMessage', function(event) {
        console.log('=== htmx:sseMessage received ===');
        console.log('Event detail:', event.detail);
        console.log('Event target:', event.target?.id, 'Event type:', event.detail?.type);
        
        // Check if this is from the alert-receiver div
        if (event.target && event.target.id === 'alert-receiver') {
            console.log('UI-ALERT from alert-receiver!');
            console.log('Event detail data:', event.detail.data);
            
            try {
                const alertInfo = JSON.parse(event.detail.data);
                console.log('Parsed alert info:', alertInfo);
                playAlert(alertInfo.audioId, alertInfo.message);
            } catch (e) {
                console.error('Failed to parse ui-alert data:', e, event.detail.data);
            }
        } else {
            console.log('SSE message NOT from alert-receiver, target:', event.target?.id);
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
