/**
 * The Certificate Agent — Deterministic Generative Mandala Generator
 * HackIndia PS-01
 * 
 * Pure JavaScript function: generateMandala(seedHex, tier, targetElement)
 * - Deterministic PRNG (sfc32) seeded from the server-computed SHA-256 of the Verification ID.
 * - Same ID strictly produces the exact same mandala geometry across all browsers without crypto.subtle.
 * - Fully tagged with Phase 2 animation hooks:
 *   - Each layer enclosed in <g class="mandala-layer" data-layer="N">
 *   - All stroke paths include pathLength="1"
 *   - Root element includes data-anim="mandala"
 */

(function (root, factory) {
    if (typeof define === 'function' && define.amd) {
        define([], factory);
    } else if (typeof module === 'object' && module.exports) {
        module.exports = factory();
    } else {
        root.generateMandala = factory();
    }
}(typeof self !== 'undefined' ? self : this, function () {

    // Small Fast Counter (sfc32) - 32-bit PRNG
    function sfc32(a, b, c, d) {
        return function () {
            a >>>= 0; b >>>= 0; c >>>= 0; d >>>= 0;
            var t = (a + b | 0) + d | 0;
            d = d + 1 | 0;
            a = b ^ b >>> 9;
            b = c + (c << 3) | 0;
            c = (c << 21 | c >>> 11);
            c = c + t | 0;
            return (t >>> 0) / 4294967296;
        };
    }

    function createRngFromSeed(seedHex) {
        var clean = (seedHex || '').replace(/[^0-9a-fA-F]/g, '');
        if (clean.length < 32) {
            clean = (clean + 'abcdef0123456789abcdef0123456789').slice(0, 32);
        }
        var a = parseInt(clean.slice(0, 8), 16) >>> 0;
        var b = parseInt(clean.slice(8, 16), 16) >>> 0;
        var c = parseInt(clean.slice(16, 24), 16) >>> 0;
        var d = parseInt(clean.slice(24, 32), 16) >>> 0;
        return sfc32(a, b, c, d);
    }

    /**
     * Main Generator function
     * @param {string} seedHex - 64-char SHA-256 hex string
     * @param {string} tier - 'Winner', 'Runner-up', 'Finalist', or 'Participant'
     * @param {HTMLElement|string} [targetElement] - Optional container element or query selector
     * @returns {SVGSVGElement}
     */
    function generateMandala(seedHex, tier, targetElement) {
        var rng = createRngFromSeed(seedHex);

        function randInt(min, max) {
            return Math.floor(rng() * (max - min + 1)) + min;
        }
        function randChoice(arr) {
            return arr[randInt(0, arr.length - 1)];
        }

        var normalizedTier = (tier || 'Participant').toLowerCase();
        
        // Tier richness defines layer count
        var layerCount = 3; // Participant default
        var hasGoldFoil = false;
        if (normalizedTier.indexOf('winner') !== -1) {
            layerCount = 6;
            hasGoldFoil = true;
        } else if (normalizedTier.indexOf('runner') !== -1) {
            layerCount = 5;
        } else if (normalizedTier.indexOf('finalist') !== -1) {
            layerCount = 4;
        }

        // Geometric seed parameters
        var petalCount = randChoice([8, 10, 12, 14, 16]);
        var petalShape = randChoice(['lotus', 'pointed', 'rounded']);
        var ringStyle = randChoice(['dots', 'arcs', 'diamonds', 'lattice']);

        // Color palette variants with subtle seed shifts
        var colors = {
            orange: '#F47B20',
            green: '#1B8A3E',
            deepGreen: '#0F5B2A',
            gold: '#C9A227',
            lightGold: '#F5D77A',
            warmBrown: '#3D2F24'
        };

        var size = 900;
        var center = size / 2;
        var maxRadius = 410;

        // Create SVG element
        var svgNS = "http://www.w3.org/2000/svg";
        var svg = document.createElementNS(svgNS, "svg");
        svg.setAttribute("viewBox", "0 0 " + size + " " + size);
        svg.setAttribute("class", "mandala-svg tier-" + normalizedTier);
        svg.setAttribute("data-anim", "mandala");
        svg.setAttribute("data-seed", (seedHex || '').slice(0, 8));
        svg.setAttribute("data-petals", petalCount);
        svg.setAttribute("data-layers", layerCount);

        // Defs for gradients & filters
        var defs = document.createElementNS(svgNS, "defs");

        // Gold gradient
        var goldGrad = document.createElementNS(svgNS, "linearGradient");
        goldGrad.setAttribute("id", "mandala-gold-grad-" + (seedHex || '0').slice(0, 6));
        goldGrad.setAttribute("x1", "0%");
        goldGrad.setAttribute("y1", "0%");
        goldGrad.setAttribute("x2", "100%");
        goldGrad.setAttribute("y2", "100%");
        goldGrad.innerHTML = '<stop offset="0%" stop-color="#B8860B"/><stop offset="50%" stop-color="#F5D77A"/><stop offset="100%" stop-color="#C9A227"/>';
        defs.appendChild(goldGrad);

        // Soft orange gradient
        var orangeGrad = document.createElementNS(svgNS, "linearGradient");
        orangeGrad.setAttribute("id", "mandala-orange-grad-" + (seedHex || '0').slice(0, 6));
        orangeGrad.setAttribute("x1", "0%");
        orangeGrad.setAttribute("y1", "0%");
        orangeGrad.setAttribute("x2", "100%");
        orangeGrad.setAttribute("y2", "100%");
        orangeGrad.innerHTML = '<stop offset="0%" stop-color="#F47B20" stop-opacity="0.25"/><stop offset="100%" stop-color="#FF9E4A" stop-opacity="0.05"/>';
        defs.appendChild(orangeGrad);

        // Soft green gradient
        var greenGrad = document.createElementNS(svgNS, "linearGradient");
        greenGrad.setAttribute("id", "mandala-green-grad-" + (seedHex || '0').slice(0, 6));
        greenGrad.setAttribute("x1", "0%");
        greenGrad.setAttribute("y1", "0%");
        greenGrad.setAttribute("x2", "100%");
        greenGrad.setAttribute("y2", "100%");
        greenGrad.innerHTML = '<stop offset="0%" stop-color="#1B8A3E" stop-opacity="0.2"/><stop offset="100%" stop-color="#28B454" stop-opacity="0.05"/>';
        defs.appendChild(greenGrad);

        svg.appendChild(defs);

        // Master container group
        var masterGroup = document.createElementNS(svgNS, "g");
        masterGroup.setAttribute("class", "mandala-master-group");
        masterGroup.setAttribute("transform", "translate(" + center + "," + center + ")");
        svg.appendChild(masterGroup);

        // Helper to polar coordinates
        function polarToCartesian(r, angleDeg) {
            var rad = (angleDeg - 90) * Math.PI / 180.0;
            return {
                x: r * Math.cos(rad),
                y: r * Math.sin(rad)
            };
        }

        // Layer 0: Center Rosette Core
        var layer0 = document.createElementNS(svgNS, "g");
        layer0.setAttribute("class", "mandala-layer mandala-core");
        layer0.setAttribute("data-layer", "0");

        var coreCircle = document.createElementNS(svgNS, "circle");
        coreCircle.setAttribute("cx", "0");
        coreCircle.setAttribute("cy", "0");
        coreCircle.setAttribute("r", "34");
        coreCircle.setAttribute("fill", hasGoldFoil ? "url(#" + goldGrad.id + ")" : "rgba(244, 123, 32, 0.15)");
        coreCircle.setAttribute("stroke", hasGoldFoil ? colors.gold : colors.orange);
        coreCircle.setAttribute("stroke-width", "2");
        coreCircle.setAttribute("pathLength", "1");
        layer0.appendChild(coreCircle);

        // Inner rosette mini petals
        var innerPetalCount = 8;
        var innerD = "";
        for (var ip = 0; ip < innerPetalCount; ip++) {
            var iAngle = (360 / innerPetalCount) * ip;
            var p1 = polarToCartesian(18, iAngle - 15);
            var pTip = polarToCartesian(48, iAngle);
            var p2 = polarToCartesian(18, iAngle + 15);
            innerD += "M " + p1.x.toFixed(2) + " " + p1.y.toFixed(2) +
                      " Q " + (pTip.x * 0.9).toFixed(2) + " " + (pTip.y * 0.9).toFixed(2) + " " + pTip.x.toFixed(2) + " " + pTip.y.toFixed(2) +
                      " Q " + (pTip.x * 0.9).toFixed(2) + " " + (pTip.y * 0.9).toFixed(2) + " " + p2.x.toFixed(2) + " " + p2.y.toFixed(2) + " ";
        }
        var innerPath = document.createElementNS(svgNS, "path");
        innerPath.setAttribute("d", innerD);
        innerPath.setAttribute("fill", "rgba(27, 138, 62, 0.12)");
        innerPath.setAttribute("stroke", colors.deepGreen);
        innerPath.setAttribute("stroke-width", "1.5");
        innerPath.setAttribute("pathLength", "1");
        layer0.appendChild(innerPath);
        masterGroup.appendChild(layer0);

        // Generate layers from 1 to layerCount
        var stepRadius = (maxRadius - 60) / layerCount;

        for (var l = 1; l <= layerCount; l++) {
            var layerGroup = document.createElementNS(svgNS, "g");
            layerGroup.setAttribute("class", "mandala-layer");
            layerGroup.setAttribute("data-layer", l.toString());

            var rInner = 50 + (l - 1) * stepRadius;
            var rOuter = 50 + l * stepRadius;
            var rotOffset = (l % 2 === 0 ? (180 / petalCount) : 0) + (l * (randInt(0, 1) === 0 ? 0 : 5));
            var layerPetals = (l % 2 === 0) ? petalCount : petalCount;

            // Determine stroke & fill colors for this layer
            var strokeColor = (l % 2 === 0) ? colors.orange : colors.green;
            var fillColor = (l % 2 === 0) ? "url(#" + orangeGrad.id + ")" : "url(#" + greenGrad.id + ")";
            if (hasGoldFoil && (l === layerCount || l === 1)) {
                strokeColor = colors.gold;
            }

            // Draw concentric guide/accent ring
            var ringCircle = document.createElementNS(svgNS, "circle");
            ringCircle.setAttribute("cx", "0");
            ringCircle.setAttribute("cy", "0");
            ringCircle.setAttribute("r", (rInner + 10).toFixed(2));
            ringCircle.setAttribute("fill", "none");
            ringCircle.setAttribute("stroke", colors.warmBrown);
            ringCircle.setAttribute("stroke-width", "0.75");
            ringCircle.setAttribute("stroke-opacity", "0.25");
            ringCircle.setAttribute("pathLength", "1");
            if (l % 2 === 1) {
                ringCircle.setAttribute("stroke-dasharray", "3, 5");
            }
            layerGroup.appendChild(ringCircle);

            // Draw Petals for Layer l
            var petalsD = "";
            for (var p = 0; p < layerPetals; p++) {
                var angle = rotOffset + (360 / layerPetals) * p;
                var halfSpan = (360 / layerPetals) / 2;

                var ptBaseLeft = polarToCartesian(rInner, angle - halfSpan);
                var ptBaseRight = polarToCartesian(rInner, angle + halfSpan);
                var ptTip = polarToCartesian(rOuter, angle);

                if (petalShape === 'lotus') {
                    var ctrl1 = polarToCartesian(rInner + (rOuter - rInner) * 0.45, angle - halfSpan * 1.35);
                    var ctrl2 = polarToCartesian(rInner + (rOuter - rInner) * 0.85, angle - halfSpan * 0.25);
                    var ctrl3 = polarToCartesian(rInner + (rOuter - rInner) * 0.85, angle + halfSpan * 0.25);
                    var ctrl4 = polarToCartesian(rInner + (rOuter - rInner) * 0.45, angle + halfSpan * 1.35);

                    petalsD += "M " + ptBaseLeft.x.toFixed(2) + " " + ptBaseLeft.y.toFixed(2) +
                               " C " + ctrl1.x.toFixed(2) + " " + ctrl1.y.toFixed(2) + " " + ctrl2.x.toFixed(2) + " " + ctrl2.y.toFixed(2) + " " + ptTip.x.toFixed(2) + " " + ptTip.y.toFixed(2) +
                               " C " + ctrl3.x.toFixed(2) + " " + ctrl3.y.toFixed(2) + " " + ctrl4.x.toFixed(2) + " " + ctrl4.y.toFixed(2) + " " + ptBaseRight.x.toFixed(2) + " " + ptBaseRight.y.toFixed(2) + " ";
                } else if (petalShape === 'pointed') {
                    var ctrlLeft = polarToCartesian(rInner + (rOuter - rInner) * 0.6, angle - halfSpan * 0.6);
                    var ctrlRight = polarToCartesian(rInner + (rOuter - rInner) * 0.6, angle + halfSpan * 0.6);

                    petalsD += "M " + ptBaseLeft.x.toFixed(2) + " " + ptBaseLeft.y.toFixed(2) +
                               " Q " + ctrlLeft.x.toFixed(2) + " " + ctrlLeft.y.toFixed(2) + " " + ptTip.x.toFixed(2) + " " + ptTip.y.toFixed(2) +
                               " Q " + ctrlRight.x.toFixed(2) + " " + ctrlRight.y.toFixed(2) + " " + ptBaseRight.x.toFixed(2) + " " + ptBaseRight.y.toFixed(2) + " ";
                } else { // rounded
                    var midCtrlLeft = polarToCartesian(rOuter * 0.96, angle - halfSpan * 0.5);
                    var midCtrlRight = polarToCartesian(rOuter * 0.96, angle + halfSpan * 0.5);

                    petalsD += "M " + ptBaseLeft.x.toFixed(2) + " " + ptBaseLeft.y.toFixed(2) +
                               " C " + ptBaseLeft.x.toFixed(2) + " " + ptBaseLeft.y.toFixed(2) + " " + midCtrlLeft.x.toFixed(2) + " " + midCtrlLeft.y.toFixed(2) + " " + ptTip.x.toFixed(2) + " " + ptTip.y.toFixed(2) +
                               " C " + midCtrlRight.x.toFixed(2) + " " + midCtrlRight.y.toFixed(2) + " " + ptBaseRight.x.toFixed(2) + " " + ptBaseRight.y.toFixed(2) + " " + ptBaseRight.x.toFixed(2) + " " + ptBaseRight.y.toFixed(2) + " ";
                }
            }

            var petalPath = document.createElementNS(svgNS, "path");
            petalPath.setAttribute("d", petalsD);
            petalPath.setAttribute("fill", fillColor);
            petalPath.setAttribute("stroke", strokeColor);
            petalPath.setAttribute("stroke-width", l === layerCount && hasGoldFoil ? "2.5" : "1.75");
            petalPath.setAttribute("stroke-linejoin", "round");
            petalPath.setAttribute("pathLength", "1");
            layerGroup.appendChild(petalPath);

            // Ring ornament style (dots or arcs)
            if (ringStyle === 'dots' || l % 2 === 1) {
                var beadCount = layerPetals * 2;
                var beadRadius = (rInner + rOuter) / 2;
                var beadGroup = document.createElementNS(svgNS, "g");
                beadGroup.setAttribute("class", "mandala-beads");
                for (var b = 0; b < beadCount; b++) {
                    var bAngle = (360 / beadCount) * b;
                    var bPos = polarToCartesian(beadRadius, bAngle);
                    var bead = document.createElementNS(svgNS, "circle");
                    bead.setAttribute("cx", bPos.x.toFixed(2));
                    bead.setAttribute("cy", bPos.y.toFixed(2));
                    bead.setAttribute("r", (l === layerCount && hasGoldFoil ? "3.2" : "2.2"));
                    bead.setAttribute("fill", (b % 2 === 0 ? colors.orange : colors.green));
                    bead.setAttribute("opacity", "0.85");
                    beadGroup.appendChild(bead);
                }
                layerGroup.appendChild(beadGroup);
            }

            masterGroup.appendChild(layerGroup);
        }

        // Outer Ornamental Border Ring for top tiers
        if (layerCount >= 4) {
            var outerRingGroup = document.createElementNS(svgNS, "g");
            outerRingGroup.setAttribute("class", "mandala-layer mandala-outer-rim");
            outerRingGroup.setAttribute("data-layer", (layerCount + 1).toString());

            var rim = document.createElementNS(svgNS, "circle");
            rim.setAttribute("cx", "0");
            rim.setAttribute("cy", "0");
            rim.setAttribute("r", (maxRadius + 6).toFixed(2));
            rim.setAttribute("fill", "none");
            rim.setAttribute("stroke", hasGoldFoil ? colors.gold : colors.deepGreen);
            rim.setAttribute("stroke-width", "2");
            rim.setAttribute("pathLength", "1");
            outerRingGroup.appendChild(rim);

            var rimOuter = document.createElementNS(svgNS, "circle");
            rimOuter.setAttribute("cx", "0");
            rimOuter.setAttribute("cy", "0");
            rimOuter.setAttribute("r", (maxRadius + 14).toFixed(2));
            rimOuter.setAttribute("fill", "none");
            rimOuter.setAttribute("stroke", colors.orange);
            rimOuter.setAttribute("stroke-width", "1");
            rimOuter.setAttribute("stroke-dasharray", "4, 6");
            rimOuter.setAttribute("pathLength", "1");
            outerRingGroup.appendChild(rimOuter);

            masterGroup.appendChild(outerRingGroup);
        }

        // If target element provided, append or replace inside
        if (targetElement) {
            var target = typeof targetElement === 'string' ? document.querySelector(targetElement) : targetElement;
            if (target) {
                target.innerHTML = '';
                target.appendChild(svg);
            }
        }

        return svg;
    }

    return generateMandala;
}));
