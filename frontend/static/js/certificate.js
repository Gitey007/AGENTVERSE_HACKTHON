/**
 * The Certificate Agent — Responsive 16:9 Canvas Scaler & Initializer
 * Automatically scales the 1920x1080 fixed canvas to fit any container width,
 * handles long name typography auto-shrink, and mounts the deterministic mandala.
 */

(function () {
    function initCertificate() {
        var stage = document.querySelector('.cert-stage');
        var canvas = document.querySelector('.cert-canvas');
        var nameEl = document.querySelector('.cert-participant-name');
        var mandalaBox = document.querySelector('#mandala-container');

        if (!stage || !canvas) return;

        // 1. Dynamic 16:9 Scaling
        function resizeCanvas() {
            var stageWidth = stage.clientWidth;
            var scale = stageWidth / 1920;
            canvas.style.transform = 'scale(' + scale + ')';
            canvas.style.transformOrigin = 'top left';
            stage.style.height = (stageWidth * 1080 / 1920) + 'px';
        }

        window.addEventListener('resize', resizeCanvas);
        resizeCanvas();

        // 2. Name Length Auto-Fitting
        if (nameEl) {
            var nameLen = (nameEl.textContent || '').trim().length;
            if (nameLen > 36) {
                nameEl.classList.add('extra-long-name');
            } else if (nameLen > 24) {
                nameEl.classList.add('long-name');
            }
        }

        // 3. Mount Deterministic Vector Mandala
        if (mandalaBox && window.generateMandala) {
            var seed = mandalaBox.getAttribute('data-seed') || 'HI26DEFAULTSEED0000';
            var tier = mandalaBox.getAttribute('data-tier') || 'Participant';
            window.generateMandala(seed, tier, mandalaBox);
        }
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initCertificate);
    } else {
        initCertificate();
    }
})();
