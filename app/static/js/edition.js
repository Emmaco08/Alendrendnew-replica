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

for (const button of document.querySelectorAll('#article-audio-play,#briefing-play-btn')) {
    const wave = document.createElement('span');
    wave.className = 'voice-wave';
    wave.ariaHidden = 'true';
    for (let i = 0; i < 5; i++) wave.append(document.createElement('i'));
    button.append(wave);
}

// An optional distraction-free view keeps the story tools and full text.
const story = document.getElementById('story-body');
if (story) {
    const focus = document.createElement('button');
    focus.type = 'button';
    focus.className = 'reading-view';
    focus.textContent = 'Reading view';
    focus.ariaPressed = 'false';
    focus.onclick = () => {
        focus.ariaPressed = String(document.body.classList.toggle('reading'));
    };
    document.querySelector('.bbc-article-meta-actions')?.append(focus);
}
