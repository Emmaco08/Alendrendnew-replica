// Preserve crawlable page links and a visible retry path on slow connections.
function extendFeed(nav) {
    const feed = document.querySelector('main .bbc-feed-list');
    const nextLink = '.bbc-pagination a[aria-label="Next page"]';
    let next = nav.querySelector(nextLink);
    if (!feed || !next || !window.IntersectionObserver) return;
    const status = document.createElement('p');
    status.className = 'feed-status';
    status.role = 'status';
    nav.before(status);
    const observer = new IntersectionObserver(async ([entry]) => {
        if (!entry.isIntersecting) return;
        observer.disconnect();
        status.textContent = 'Loading more stories…';
        try {
            const response = await fetch(next.href, {signal: AbortSignal.timeout(12000)});
            if (!response.ok) throw Error();
            const page = new DOMParser().parseFromString(await response.text(), 'text/html');
            const rows = page.querySelectorAll('main .bbc-feed-list > .bbc-feed-row');
            if (!rows.length) throw Error();
            feed.append(...rows);
            window.psgScanPortraitFrames?.(feed);
            status.textContent = rows.length + ' more stories loaded';
            const newNav = page.querySelector('.bbc-pagination');
            if (newNav) {
                nav.replaceWith(newNav);
                nav = newNav;
            }
            next = newNav?.querySelector(nextLink);
            if (next) observer.observe(nav);
            else {
                nav.remove();
                status.textContent = 'You’ve reached the end.';
            }
        } catch {
            status.textContent = 'Use the page links below to continue.';
        }
    }, {rootMargin: '180px'});
    observer.observe(nav);
}
document.querySelectorAll('main .bbc-pagination').forEach(extendFeed);

const sponsor = document.querySelector('#sponsor-dialog');
if (sponsor) {
    setTimeout(() => {
        if (document.hidden || document.body.classList.contains('reading') || document.querySelector('.is-open, :focus:is(input,textarea), .is-playing')) return;
        try {
            if (sessionStorage.getItem('psg-sponsored')) return;
            sessionStorage.setItem('psg-sponsored', '1');
        } catch { return; }
        window.sponsorShown = true;
        sponsor.showModal();
    }, 12000);
}

// Keep keyboard navigation inside the visible modal.
document.addEventListener('keydown', event => {
    if (event.key !== 'Tab') return;
    const modal = document.querySelector('.bbc-sub-modal.is-open, .bbc-drawer.is-open, .bbc-cmd-overlay.is-open');
    if (!modal) return;
    const stops = [...modal.querySelectorAll('a[href],button:enabled,input:enabled,summary')]
        .filter(el => el.getClientRects().length);
    const first = stops[0], last = stops.at(-1);
    if (!first) return;
    if (!modal.contains(document.activeElement) || document.activeElement === (event.shiftKey ? first : last)) {
        event.preventDefault();
        (event.shiftKey ? last : first).focus();
    }
});

// An optional distraction-free view keeps the story tools and full text.
const story = document.getElementById('story-body');
if (story) {
    const focus = document.createElement('button');
    focus.type = 'button';
    focus.className = 'reading-view';
    focus.title = 'Reading view';
    focus.setAttribute('aria-label', focus.title);
    focus.innerHTML = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14"/></svg>';
    focus.ariaPressed = 'false';
    focus.onclick = () => {
        focus.ariaPressed = String(document.body.classList.toggle('reading'));
    };
    document.querySelector('.bbc-article-meta-actions')?.append(focus);
}

// Broadcast Ambient-Blur Portrait Framing for 9:16, 3:4, 4:5, and 1:1 editorial photos inside 16:9 frames.
(function initPortraitFrames() {
    const FRAME_SELECTOR = [
        '.bbc-article-media-frame',
        '.ed-lead-media',
        '.ed-bbc-side-media',
        '.ed-card-media',
        '.ed-only-media',
        '.ed-spot-lead-media',
        '.ed-spot-row-media',
        '.ed-split-lead-media',
        '.ed-compact-media',
        '.ed-wire-thumb',
        '.ed-ranked-thumb',
        '.ed-mini-thumb',
        '.ed-matrix-mini-thumb',
        '.bbc-cat-hero-img-wrap',
        '.bbc-cat-side-thumb',
        '.bbc-cat-card-thumb',
        '.bbc-feed-thumb',
        '.bbc-sr-thumb',
        '.bbc-related-card-media',
        '.bbc-inline-rel-media',
        '.bbc-inline-related-thumb',
        '.bbc-auth-dispatch-media',
        '.bbc-liverpool-thumb',
    ].join(',');

    function evaluateImg(img) {
        if (!img || img.tagName !== 'IMG') return;
        const frame = img.parentElement && img.parentElement.matches(FRAME_SELECTOR)
            ? img.parentElement
            : img.closest(FRAME_SELECTOR);
        if (!frame) return;
        const w = img.naturalWidth;
        const h = img.naturalHeight;
        if (!w || !h) return;
        const ratio = w / h;
        if (ratio < 1.15) {
            const src = img.currentSrc || img.src || '';
            if (src) {
                frame.style.setProperty('--psg-blur-bg', `url(${JSON.stringify(src)})`);
                frame.classList.add('is-portrait-frame');
            }
        } else {
            frame.classList.remove('is-portrait-frame');
            frame.style.removeProperty('--psg-blur-bg');
        }
    }

    function scanRoot(root) {
        (root || document).querySelectorAll(FRAME_SELECTOR).forEach(frame => {
            const img = frame.querySelector('img');
            if (img && img.complete && img.naturalWidth > 0) evaluateImg(img);
        });
    }

    // Catch every lazy-loaded or dynamically injected image as soon as it finishes decoding.
    document.addEventListener('load', event => {
        if (event.target && event.target.tagName === 'IMG') evaluateImg(event.target);
    }, true);

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', () => scanRoot(document));
    } else {
        scanRoot(document);
    }
    window.addEventListener('load', () => scanRoot(document), { once: true });

    window.psgScanPortraitFrames = scanRoot;
})();

// Exact BBC Search Clear (x) Button Toggle
(function initBbcSearchClear() {
    const input = document.getElementById('bbc-sr-input');
    const clearBtn = document.getElementById('bbc-sr-clear');
    if (!input || !clearBtn) return;

    function sync() {
        clearBtn.hidden = input.value.trim().length === 0;
    }

    input.addEventListener('input', sync);
    clearBtn.addEventListener('click', () => {
        input.value = '';
        sync();
        input.focus();
    });
    sync();
})();


