/**
 * The Certificate Agent — Master Web Animations API Engine (Phase 2)
 * HackIndia PS-01
 * 
 * Timeline Architecture (~8s intro, then smooth 4s idle loop):
 * - 0.0 - 1.0s: Paper fades in; double border draws itself (stroke-dashoffset).
 * - 1.0 - 3.2s: Mandala draws stroke-by-stroke from center outward, layer-by-layer; fills fade in softly.
 * - 3.0 - 4.6s: "Proudly presented to" fades in; NAME reveals left-to-right (clip-path, works for Hindi).
 * - 4.6 - 5.6s: Tier, achievement sentence, and event details appear in sequence.
 * - 5.4 - 6.6s: Rank number rolls up from 0 to final rank.
 * - 6.4 - 7.2s: Seal stamps in (scale 1.4 -> 1 with spring bounce & shadow pulse).
 * - 7.0 - 8.0s: Gold-foil light sweep passes left-to-right across canvas.
 * - 8.0s+:      Idle loop (repeating 4s): mandala breathes (1 to 1.015), border glow pulses, light sweep repeats.
 *               Intro does NOT replay.
 * 
 * Exposes window.certAnim: { play(), pause(), seek(ms), duration(), reset(), isPaused() }
 */

(function () {
    var INTRO_DURATION = 8000;
    var IDLE_CYCLE = 4000;

    var managedAnims = [];
    var idleAnims = [];
    var isPlaying = false;
    var currentTimelineMs = 0;
    var rafId = null;
    var lastRafTime = 0;

    // Elements cache
    var dom = {};

    function queryDom() {
        dom.canvas = document.getElementById('certificate-canvas');
        dom.borderOuter = document.querySelector('.border-outer');
        dom.borderInner = document.querySelector('.border-inner');
        dom.corners = document.querySelectorAll('.cert-corner');
        dom.frame = document.querySelector('.cert-frame');
        dom.mandalaBox = document.querySelector('#mandala-container');
        dom.mandalaSvg = document.querySelector('.mandala-svg');
        dom.mandalaLayers = document.querySelectorAll('.mandala-layer');
        dom.presents = document.querySelector('.cert-presents');
        dom.name = document.querySelector('.cert-participant-name');
        dom.nameUnderline = document.querySelector('.cert-name-underline');
        dom.brandKicker = document.querySelector('.cert-brand-kicker');
        dom.achievementBox = document.querySelector('.cert-achievement-box');
        dom.leftBottom = document.querySelector('.cert-left-bottom');
        dom.seal = document.querySelector('.cert-seal-badge');
        dom.rankPill = document.querySelector('.seal-rank-pill');
        dom.qrCard = document.querySelector('.cert-qr-card');
        dom.beamPrimary = document.getElementById('gold-beam-primary');
        dom.beamSparkle = document.getElementById('gold-beam-sparkle');
        dom.replayBtn = document.getElementById('cert-replay-btn');
        dom.loopFade = document.getElementById('cert-loop-fade');
    }

    /**
     * Helper to register an animation with its start offset and duration
     */
    function registerAnim(element, keyframes, options, startMs, isIdle) {
        if (!element) return null;

        var animOptions = Object.assign({}, options);
        // We manage playback and seeking manually for absolute determinism
        var anim = element.animate(keyframes, animOptions);
        anim.pause();

        var entry = {
            anim: anim,
            element: element,
            startMs: startMs,
            duration: typeof animOptions.duration === 'number' ? animOptions.duration : 1000,
            isIdle: !!isIdle,
            cycleDuration: typeof animOptions.duration === 'number' ? animOptions.duration : IDLE_CYCLE
        };

        if (isIdle) {
            idleAnims.push(entry);
        } else {
            managedAnims.push(entry);
        }
        return anim;
    }

    /**
     * Builds the orchestrated animation graph
     */
    function buildTimeline() {
        queryDom();
        managedAnims = [];
        idleAnims = [];

        // 1. Paper Background Fade In (0 - 800ms)
        if (dom.canvas) {
            registerAnim(dom.canvas, [
                { opacity: 0 },
                { opacity: 1 }
            ], { duration: 800, fill: 'forwards', easing: 'ease-out' }, 0);
        }

        // 2. Double Border Stroke Drawing (0 - 1000ms)
        if (dom.borderOuter) {
            registerAnim(dom.borderOuter, [
                { strokeDashoffset: 1 },
                { strokeDashoffset: 0 }
            ], { duration: 1000, fill: 'forwards', easing: 'cubic-bezier(0.4, 0, 0.2, 1)' }, 0);
        }
        if (dom.borderInner) {
            registerAnim(dom.borderInner, [
                { strokeDashoffset: 1 },
                { strokeDashoffset: 0 }
            ], { duration: 950, fill: 'forwards', easing: 'cubic-bezier(0.4, 0, 0.2, 1)' }, 50);
        }

        // Corner ornaments scale & fade in (600 - 1000ms)
        dom.corners.forEach(function (corner) {
            registerAnim(corner, [
                { opacity: 0, transform: 'scale(0.6)' },
                { opacity: 1, transform: 'scale(1)' }
            ], { duration: 400, fill: 'forwards', easing: 'ease-out' }, 600);
        });

        // Brand Kicker badge & title (800 - 1400ms)
        if (dom.brandKicker) {
            registerAnim(dom.brandKicker, [
                { opacity: 0, transform: 'translateY(-12px)' },
                { opacity: 1, transform: 'translateY(0)' }
            ], { duration: 600, fill: 'forwards', easing: 'ease-out' }, 800);
        }

        // 3. Mandala Draws from Centre Outward, Layer by Layer (1000 - 3200ms)
        if (dom.mandalaLayers && dom.mandalaLayers.length > 0) {
            var totalLayers = dom.mandalaLayers.length;
            var layerTimeSlice = 2200 / Math.max(totalLayers, 1);

            dom.mandalaLayers.forEach(function (layerEl, idx) {
                var layerStart = 1000 + idx * (layerTimeSlice * 0.75);
                var layerDuration = Math.min(layerTimeSlice * 1.5, 900);

                // Animate paths inside this layer
                var paths = layerEl.querySelectorAll('path, circle');
                paths.forEach(function (p) {
                    // Stroke drawing
                    registerAnim(p, [
                        { strokeDashoffset: 1 },
                        { strokeDashoffset: 0 }
                    ], { duration: layerDuration, fill: 'forwards', easing: 'cubic-bezier(0.25, 1, 0.5, 1)' }, layerStart);

                    // Soft fill opacity reveal towards end of stroke draw
                    registerAnim(p, [
                        { fillOpacity: 0 },
                        { fillOpacity: 1 }
                    ], { duration: layerDuration * 0.7, fill: 'forwards', easing: 'ease-in' }, layerStart + layerDuration * 0.3);
                });
            });
        }

        // 4. "Proudly presented to" fades in (3000 - 3600ms)
        if (dom.presents) {
            registerAnim(dom.presents, [
                { opacity: 0, transform: 'translateY(8px)' },
                { opacity: 1, transform: 'translateY(0)' }
            ], { duration: 600, fill: 'forwards', easing: 'ease-out' }, 3000);
        }

        // 5. Hero Name Reveal (Gold Ink Write: clip-path inset, 3300 - 4500ms)
        // Works seamlessly for English, Hindi (Devanagari), and all scripts
        if (dom.name) {
            registerAnim(dom.name, [
                { clipPath: 'inset(0 100% 0 0)', opacity: 0.9 },
                { clipPath: 'inset(0 0% 0 0)', opacity: 1 }
            ], { duration: 1200, fill: 'forwards', easing: 'cubic-bezier(0.2, 0.8, 0.25, 1)' }, 3300);
        }

        // Name Underline expands left-to-right (3700 - 4500ms)
        if (dom.nameUnderline) {
            registerAnim(dom.nameUnderline, [
                { transform: 'scaleX(0)', opacity: 0 },
                { transform: 'scaleX(1)', opacity: 1 }
            ], { duration: 800, fill: 'forwards', easing: 'cubic-bezier(0.2, 0.8, 0.25, 1)' }, 3700);
        }

        // 6. Tier & Achievement sentence appear (4600 - 5200ms)
        if (dom.achievementBox) {
            registerAnim(dom.achievementBox, [
                { opacity: 0, transform: 'translateY(14px)' },
                { opacity: 1, transform: 'translateY(0)' }
            ], { duration: 600, fill: 'forwards', easing: 'ease-out' }, 4600);
        }

        // 7. Event details & signatures appear (5000 - 5600ms)
        if (dom.leftBottom) {
            registerAnim(dom.leftBottom, [
                { opacity: 0, transform: 'translateY(14px)' },
                { opacity: 1, transform: 'translateY(0)' }
            ], { duration: 600, fill: 'forwards', easing: 'ease-out' }, 5000);
        }

        // 8. QR Card fades in at ~4800 - 5400ms and stays still & crisp
        if (dom.qrCard) {
            registerAnim(dom.qrCard, [
                { opacity: 0, transform: 'translateY(16px)' },
                { opacity: 1, transform: 'translateY(0)' }
            ], { duration: 600, fill: 'forwards', easing: 'ease-out' }, 4800);
        }

        // 9. Seal Stamps In with spring bounce & shadow pulse (6400 - 7200ms)
        if (dom.seal) {
            registerAnim(dom.seal, [
                { opacity: 0, transform: 'scale(1.4)' },
                { opacity: 1, transform: 'scale(0.96)', offset: 0.6 },
                { transform: 'scale(1.03)', offset: 0.8 },
                { transform: 'scale(1)', offset: 1.0 }
            ], { duration: 800, fill: 'forwards', easing: 'cubic-bezier(0.34, 1.56, 0.64, 1)' }, 6400);
        }

        // 10. Gold-Foil Light Sweep (7000 - 8000ms)
        if (dom.beamPrimary) {
            registerAnim(dom.beamPrimary, [
                { transform: 'translateX(-150%) rotate(12deg)', opacity: 0 },
                { opacity: 0.85, offset: 0.3 },
                { opacity: 0.85, offset: 0.7 },
                { transform: 'translateX(550%) rotate(12deg)', opacity: 0 }
            ], { duration: 1000, fill: 'forwards', easing: 'cubic-bezier(0.4, 0, 0.2, 1)' }, 7000);
        }

        // Winner tier sparkle beam
        if (dom.beamSparkle) {
            registerAnim(dom.beamSparkle, [
                { transform: 'translateX(-150%) rotate(12deg)', opacity: 0 },
                { opacity: 0.7, offset: 0.35 },
                { opacity: 0.7, offset: 0.65 },
                { transform: 'translateX(550%) rotate(12deg)', opacity: 0 }
            ], { duration: 1100, fill: 'forwards', easing: 'cubic-bezier(0.4, 0, 0.2, 1)' }, 7200);
        }

        // =========================================================================
        // IDLE LOOP (Active for ms >= 8000ms, repeats every 4000ms cycle)
        // Intro does NOT replay; only idle breathing, subtle glow and sweep repeat.
        // =========================================================================

        // Idle 1: Mandala gentle breathing (scale 1 to 1.015)
        if (dom.mandalaBox) {
            registerAnim(dom.mandalaBox, [
                { transform: 'translate(-45%, -55%) scale(1)' },
                { transform: 'translate(-45%, -55%) scale(1.015)', offset: 0.5 },
                { transform: 'translate(-45%, -55%) scale(1)' }
            ], { duration: IDLE_CYCLE, iterations: Infinity, easing: 'ease-in-out' }, 8000, true);
        }

        // Idle 2: Border subtle gold pulse
        if (dom.frame) {
            registerAnim(dom.frame, [
                { borderColor: '#D8C7A5', boxShadow: '0 0 0 rgba(197, 155, 39, 0)' },
                { borderColor: '#BFAD88', boxShadow: '0 0 16px rgba(197, 155, 39, 0.16)', offset: 0.5 },
                { borderColor: '#D8C7A5', boxShadow: '0 0 0 rgba(197, 155, 39, 0)' }
            ], { duration: IDLE_CYCLE, iterations: Infinity, easing: 'ease-in-out' }, 8000, true);
        }

        // Idle 3: Repeating gold light sweep
        if (dom.beamPrimary) {
            registerAnim(dom.beamPrimary, [
                { transform: 'translateX(-150%) rotate(12deg)', opacity: 0 },
                { opacity: 0.75, offset: 0.25 },
                { opacity: 0.75, offset: 0.75 },
                { transform: 'translateX(550%) rotate(12deg)', opacity: 0 }
            ], { duration: IDLE_CYCLE, iterations: Infinity, easing: 'cubic-bezier(0.4, 0, 0.2, 1)' }, 8000, true);
        }
    }

    /**
     * Updates the rank roll-up counter deterministically for given timeline time (ms)
     */
    function updateRankCounter(ms) {
        if (!dom.rankPill) return;

        var rawRank = dom.rankPill.getAttribute('data-final-rank');
        if (!rawRank) return; // Non-ranked tier (e.g. Participant HONOR)

        var finalRank = parseInt(rawRank, 10);
        if (isNaN(finalRank)) return;

        // Roll up from 0 to finalRank between 5400ms and 6600ms
        var startRoll = 5400;
        var endRoll = 6600;

        if (ms < startRoll) {
            dom.rankPill.textContent = "RANK #0";
        } else if (ms >= endRoll) {
            dom.rankPill.textContent = "RANK #" + finalRank;
        } else {
            var progress = (ms - startRoll) / (endRoll - startRoll);
            // Ease out cubic
            var ease = 1 - Math.pow(1 - progress, 3);
            var currentNum = Math.round(ease * finalRank);
            dom.rankPill.textContent = "RANK #" + currentNum;
        }
    }

    /**
     * Deterministic seek: sets every animation and counter to exact millisecond
     * @param {number} ms - Milliseconds from timeline origin
     */
    function seekTimeline(ms) {
        currentTimelineMs = Math.max(0, ms);

        // 1. Process intro animations
        for (var i = 0; i < managedAnims.length; i++) {
            var item = managedAnims[i];
            var anim = item.anim;
            var start = item.startMs;
            var dur = item.duration;

            if (currentTimelineMs < start) {
                anim.currentTime = 0;
            } else if (currentTimelineMs >= start + dur) {
                anim.currentTime = dur;
            } else {
                anim.currentTime = currentTimelineMs - start;
            }
            anim.pause();
        }

        // 2. Process idle animations (active only after INTRO_DURATION)
        for (var j = 0; j < idleAnims.length; j++) {
            var idle = idleAnims[j];
            var iAnim = idle.anim;
            if (currentTimelineMs < INTRO_DURATION) {
                iAnim.currentTime = 0;
            } else {
                var cycleTime = (currentTimelineMs - INTRO_DURATION) % idle.cycleDuration;
                iAnim.currentTime = cycleTime;
            }
            iAnim.pause();
        }

        // 3. Update rank counter roll-up
        updateRankCounter(currentTimelineMs);

        // 4. Update loop seam fade (12000 - 12600ms: 0.6s dissolve to clean paper)
        if (dom.loopFade) {
            if (currentTimelineMs <= 12000) {
                dom.loopFade.style.opacity = '0';
            } else if (currentTimelineMs < 12600) {
                var fadeProgress = (currentTimelineMs - 12000) / 600;
                dom.loopFade.style.opacity = Math.min(1, Math.max(0, fadeProgress)).toFixed(4);
            } else {
                dom.loopFade.style.opacity = '1';
            }
        }
    }

    /**
     * Main animation tick for smooth 60fps playback
     */
    function tick(timestamp) {
        if (!isPlaying) return;

        if (!lastRafTime) lastRafTime = timestamp;
        var delta = timestamp - lastRafTime;
        lastRafTime = timestamp;

        currentTimelineMs += delta;

        // Update intro animations
        for (var i = 0; i < managedAnims.length; i++) {
            var item = managedAnims[i];
            var start = item.startMs;
            var dur = item.duration;
            if (currentTimelineMs < start) {
                item.anim.currentTime = 0;
            } else if (currentTimelineMs >= start + dur) {
                item.anim.currentTime = dur;
            } else {
                item.anim.currentTime = currentTimelineMs - start;
            }
        }

        // Update idle animations
        for (var j = 0; j < idleAnims.length; j++) {
            var idle = idleAnims[j];
            if (currentTimelineMs < INTRO_DURATION) {
                idle.anim.currentTime = 0;
            } else {
                var cycleTime = (currentTimelineMs - INTRO_DURATION) % idle.cycleDuration;
                idle.anim.currentTime = cycleTime;
            }
        }

        updateRankCounter(currentTimelineMs);

        // Update loop seam fade
        if (dom.loopFade) {
            if (currentTimelineMs <= 12000) {
                dom.loopFade.style.opacity = '0';
            } else if (currentTimelineMs < 12600) {
                var fp = (currentTimelineMs - 12000) / 600;
                dom.loopFade.style.opacity = Math.min(1, Math.max(0, fp)).toFixed(4);
            } else {
                dom.loopFade.style.opacity = '1';
            }
        }

        rafId = requestAnimationFrame(tick);
    }

    function playTimeline() {
        if (isPlaying) return;
        isPlaying = true;
        lastRafTime = 0;
        rafId = requestAnimationFrame(tick);
    }

    function pauseTimeline() {
        isPlaying = false;
        if (rafId) {
            cancelAnimationFrame(rafId);
            rafId = null;
        }
        for (var i = 0; i < managedAnims.length; i++) managedAnims[i].anim.pause();
        for (var j = 0; j < idleAnims.length; j++) idleAnims[j].anim.pause();
    }

    function resetTimeline() {
        pauseTimeline();
        seekTimeline(0);
    }

    // Public API
    window.certAnim = {
        play: function () {
            playTimeline();
        },
        pause: function () {
            pauseTimeline();
        },
        seek: function (ms) {
            pauseTimeline();
            seekTimeline(ms);
        },
        duration: function () {
            return INTRO_DURATION;
        },
        reset: function () {
            resetTimeline();
        },
        isPaused: function () {
            return !isPlaying;
        }
    };

    /**
     * Initializer checking URL query params (?static=1, ?autoplay=0) and prefers-reduced-motion
     */
    function init() {
        buildTimeline();

        var params = new URLSearchParams(window.location.search);
        var isStatic = params.get('static') === '1';
        var isAutoplayDisabled = params.get('autoplay') === '0';
        var prefersReducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

        // Hide Replay button in static or non-autoplay modes
        if (isStatic || isAutoplayDisabled) {
            if (dom.replayBtn) dom.replayBtn.style.display = 'none';
        } else if (dom.replayBtn) {
            dom.replayBtn.addEventListener('click', function () {
                window.certAnim.reset();
                window.certAnim.play();
            });
        }

        if (prefersReducedMotion || isStatic) {
            // Render directly in settled composed state (time = 8000ms)
            window.certAnim.seek(INTRO_DURATION);
            window.certAnim.pause();
        } else if (isAutoplayDisabled) {
            // Load paused at time 0
            window.certAnim.seek(0);
            window.certAnim.pause();
        } else {
            // Start default playback from 0ms
            window.certAnim.seek(0);
            window.certAnim.play();
        }
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
