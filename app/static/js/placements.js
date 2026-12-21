// News pages can stay at the edge. Only the current campaign response can mount a creative.
(() => {
    const slots = [...document.querySelectorAll('[data-placement]')];
    if (!slots.length) return;
    const url = '/api/placements?slots=' + slots.map(s => s.dataset.placement).join(',');
    const dialog = document.getElementById('sponsor-dialog');
    const seen = new Set();
    const impressions = 'IntersectionObserver' in window && new IntersectionObserver(entries => {
        for (const entry of entries) {
            const id = entry.target.dataset.adId;
            if (!entry.isIntersecting || entry.intersectionRatio < .35 || seen.has(id)) continue;
            seen.add(id);
            const path = '/api/ads/' + encodeURIComponent(id) + '/impression';
            if (!navigator.sendBeacon?.(path)) fetch(path, {method:'POST',keepalive:true}).catch(() => {});
        }
    }, {threshold:.35});
    const active = new Map();
    function mount(slot, html) {
        if (active.get(slot)?.html === html) return;
        const popup = slot.dataset.placement === 'popup';
        if (popup && dialog.open) dialog.close();
        if (impressions) slot.querySelectorAll('[data-ad-id]').forEach(s => impressions.unobserve(s));
        slot.innerHTML = html;
        // The same trusted, admin-only HTML campaigns as the server template.
        slot.querySelectorAll('.bbc-ad-slide--html script').forEach(node => {
            const script = document.createElement('script');
            for (const attr of node.attributes) script.setAttribute(attr.name, attr.value);
            script.text = node.text;
            node.replaceWith(script);
        });
        const slides = [...slot.querySelectorAll('.bbc-ad-slide[data-ad-id]')];
        const dots = [...slot.querySelectorAll('.bbc-ad-dot')];
        const state = {html, slides, index:0, popup, elapsed:0, select(index) {
            state.elapsed = 0;
            state.index = index;
            slides.forEach((el,i) => el.classList.toggle('active', i === index));
            dots.forEach((dot,i) => dot.classList.toggle('active', i === index));
        }};
        active.set(slot, state);
        dots.forEach((dot,i) => dot.addEventListener('click', () => state.select(i)));
        for (const slide of slides) {
            if (impressions) impressions.observe(slide);
            const image = slide.querySelector('img');
            if (!image) continue;
            const fit = () => {
                const wide = image.naturalWidth === 1080 && image.naturalHeight === 360;
                slide.classList.toggle('story-banner', wide);
                const vertical = image.naturalHeight > image.naturalWidth;
                slide.classList.toggle('portrait-creative', vertical);
                if (vertical) slide.style.setProperty('--creative','url(' + JSON.stringify(image.currentSrc) + ')');
            };
            image.addEventListener('load', fit);
            if (image.complete) fit();
        }
    }

    let pending;
    function refresh() {
        if (pending) return pending;
        pending = fetch(url,{cache:'no-store'}).then(r => {
            if (!r.ok) throw Error();
            return r.json();
        }).then(data => {
            slots.forEach(slot => mount(slot, data[slot.dataset.placement] || ''));
            return true;
        }).catch(() => false).finally(() => { pending = null; });
        return pending;
    }
    refresh();
    window.addEventListener('storage', e => {
        if (e.key === 'psg-campaign-refresh') {
            if (pending) pending.then(refresh);
            else refresh();
        }
    });
    window.addEventListener('pageshow', event => { if (event.persisted) refresh(); });
    document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });
    setInterval(() => { if (!document.hidden) refresh(); }, 60000);
    setInterval(() => {
        if (document.hidden || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
        for (const [slot, state] of active) {
            if (state.popup || state.slides.length < 2 || slot.matches(':hover,:focus-within')) continue;
            // Give multi-scene banners time to show the whole offer.
            const slide = state.slides[state.index];
            if (slide.classList.contains('story-banner') && (state.elapsed += 5) < 30) continue;
            state.select((state.index + 1) % state.slides.length);
        }
    }, 5000);

    if (!dialog) return;
    dialog.addEventListener('close', () => { window.newsletterResumeAt = Date.now() + 10000; });
    setTimeout(async () => {
        const slot = dialog.querySelector('[data-placement]');
        if (!active.get(slot)?.slides.length && !pending) return;
        if (!await refresh() || document.hidden || window.newsletterShown || document.body.classList.contains('reading') ||
            document.querySelector('dialog[open], .bbc-drawer.is-open, .bbc-cmd-overlay.is-open, :focus:is(input,textarea), .is-playing')) return;
        const state = active.get(slot);
        const key = slide => 'psg-sponsored-' + slide.dataset.adId;
        try {
            const index = state.slides.findIndex(slide => !sessionStorage.getItem(key(slide)));
            if (index < 0) return;
            state.select(index);
            dialog.showModal();
            sessionStorage.setItem(key(state.slides[index]), '1');
        } catch { /* Storage may be disabled. */ }
    }, 12000);
})();
