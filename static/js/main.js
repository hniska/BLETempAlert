
document.addEventListener('DOMContentLoaded', function() {
    let alertsMuted = false;
    const alertDialog = document.getElementById('alert-dialog');
    
    function playAlert(audioId, message) {
        if (alertsMuted) return;
        
        const audio = document.getElementById(audioId);
        const alertMessage = document.getElementById('alert-message');
        
        if (audio && alertDialog && alertMessage) {
            audio.play().catch(error => console.warn('Audio playback failed:', error));
            alertMessage.textContent = message;
            alertDialog.showModal();
        }
    }

    function stopAllAlerts() {
        document.querySelectorAll('audio').forEach(audio => {
            audio.pause();
            audio.currentTime = 0;
        });
        alertDialog.close();
    }
    
    document.body.addEventListener('htmx:sseMessage', function(event) {
        const detail = event && event.detail ? event.detail : null;
        if (!detail) return;
        const evtName = detail.event || detail.name;
        const data = detail.data;
        if (evtName === 'ui-alert' && data) {
            try {
                const alertInfo = typeof data === 'string' ? JSON.parse(data) : data;
                if (alertInfo && alertInfo.audioId && alertInfo.message) {
                    playAlert(alertInfo.audioId, alertInfo.message);
                }
            } catch (e) {
                console.warn('Failed to parse ui-alert payload:', e);
            }
        }
    });
    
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
