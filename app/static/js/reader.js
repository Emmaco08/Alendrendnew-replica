(() => {
    const reduced = matchMedia('(prefers-reduced-motion: reduce)');
    const flash = document.querySelector('.newsflash');
    if (flash) {
        const viewport = flash.querySelector('.flash-window');
        const links = [...viewport.children];
        const toggle = flash.querySelector('.flash-motion');
        const next = flash.querySelector('.flash-next');
        let paused = false;
        let current = 0;
        let animation;
        let timer;
        let lastWidth = 0;

        function advance() {
            links[current].hidden = true;
            current = (current + 1) % links.length;
            links[current].hidden = false;
            render();
        }

        function render() {
            animation?.cancel();
            clearTimeout(timer);
            const activeLink = links[current];
            const span = activeLink && activeLink.firstElementChild;
            if (!span) return;
            lastWidth = viewport.clientWidth;
            const still = reduced.matches || paused || viewport.matches(':focus-within');
            flash.classList.toggle('rolling', !still);
            const overflowPx = Math.ceil(span.getBoundingClientRect().width - viewport.clientWidth);
            if (toggle) {
                toggle.hidden = reduced.matches || (!next && (still ? false : overflowPx <= 0));
            }
            if (still || document.hidden) return;
            if (overflowPx > 0) {
                const duration = overflowPx * 30 + 3200;
                animation = span.animate([
                    {transform: 'translateX(0)', offset: 1400 / duration},
                    {transform: 'translateX(-' + overflowPx + 'px)', offset: 1 - 1800 / duration},
                    {transform: 'translateX(-' + overflowPx + 'px)', offset: 1}
                ], {duration, fill: 'both'});
                animation.onfinish = advance;
            } else if (next) {
                timer = setTimeout(advance, 7500);
            }
        }
        if (next) {
            next.hidden = false;
            next.onclick = advance;
        }
        if (toggle) {
            toggle.onclick = () => {
                paused = !paused;
                toggle.setAttribute('aria-label', paused ? 'Resume headlines' : 'Pause headlines');
                toggle.querySelector('path').setAttribute('d', paused ? 'M3 1l11 7L3 15Z' : 'M3 2h3v12H3zm7 0h3v12h-3z');
                render();
            };
        }
        viewport.addEventListener('focusin', render);
        viewport.addEventListener('focusout', () => requestAnimationFrame(render));
        document.addEventListener('visibilitychange', render);
        reduced.addEventListener('change', render);
        window.addEventListener('resize', () => {
            if (viewport.clientWidth !== lastWidth) render();
        });
        document.fonts?.ready?.then(render);
        render();
    }

    if (!reduced.matches && 'IntersectionObserver' in window) {
        const enter = new IntersectionObserver(entries => {
            for (const entry of entries) {
                if (!entry.isIntersecting) continue;
                enter.unobserve(entry.target);
                entry.target.animate([{opacity:.55, transform:'translateY(9px)'}, {opacity:1, transform:'none'}],
                    {duration:340, easing:'ease-out'});
            }
        });
        document.querySelectorAll('.bbc-highlights,.bbc-quote,.ed-band-head,.briefing-preview,.audio-ep-card,.company-section')
            .forEach(node => { if (node.getBoundingClientRect().top > innerHeight) enter.observe(node); });
    }
    for (const image of document.querySelectorAll('.bbc-ad-slide img')) {
        const fit = () => {
            const slide = image.closest('.bbc-ad-slide');
            const vertical = image.naturalHeight > image.naturalWidth;
            slide.classList.toggle('portrait-creative', vertical);
            if (vertical) slide.style.setProperty('--creative', 'url(' + JSON.stringify(image.currentSrc) + ')');
        };
        image.addEventListener('load', fit);
        if (image.complete) fit();
    }
})();

const section = document.body.dataset.readerPage;
if (section && navigator.doNotTrack !== '1' && navigator.sendBeacon) {
    const key = ['index', 'article', 'category', 'audio'].includes(section) ? section : 'other';
    navigator.sendBeacon('/api/audience/' + key);
}
