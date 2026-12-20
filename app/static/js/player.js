(function () {
    'use strict';

    const RATES = [1, 1.25, 1.5, 1.75, 2, 0.85];
    const BAR_COUNT = 96;
    const RATE_STORAGE_KEY = 'psg_audio_rate';
    const audioCache = new Map();
    const inflight = new Map();
    const knownUncached = new Set();
    let activeController = null;

    function fmtTime(seconds) {
        const s = Math.max(0, Math.floor(Number(seconds) || 0));
        const hrs = Math.floor(s / 3600);
        const mins = Math.floor((s % 3600) / 60);
        const secs = s % 60;
        const pad = n => (n < 10 ? '0' + n : String(n));
        return hrs > 0 ? `${hrs}:${pad(mins)}:${pad(secs)}` : `${mins}:${pad(secs)}`;
    }

    function getSavedRateIndex() {
        try {
            const idx = Number(localStorage.getItem(RATE_STORAGE_KEY));
            return Number.isInteger(idx) && idx >= 0 && idx < RATES.length ? idx : 0;
        } catch {
            return 0;
        }
    }

    function saveRateIndex(idx) {
        try { localStorage.setItem(RATE_STORAGE_KEY, String(idx)); } catch {}
    }

    function createStickyBar() {
        let bar = document.getElementById('psg-sticky-audio');
        if (bar) return bar;
        bar = document.createElement('div');
        bar.id = 'psg-sticky-audio';
        bar.className = 'psg-mini-player';
        bar.hidden = true;
        bar.setAttribute('role', 'region');
        bar.setAttribute('aria-label', 'Now playing podcast');
        bar.innerHTML = `
            <div class="psg-mini-progress"><span class="psg-mini-progress-fill"></span></div>
            <div class="psg-mini-inner">
                <button type="button" class="psg-mini-play" aria-label="Pause podcast">
                    <svg class="mini-ico-play" width="15" height="15" viewBox="0 0 24 24" fill="currentColor"><path d="M7 4.2L20 12 7 19.8Z"/></svg>
                    <svg class="mini-ico-pause" width="15" height="15" viewBox="0 0 24 24" fill="currentColor"><rect x="6" y="4" width="4.5" height="16" rx="1"/><rect x="13.5" y="4" width="4.5" height="16" rx="1"/></svg>
                </button>
                <div class="psg-mini-meta">
                    <span class="psg-mini-title"></span>
                    <span class="psg-mini-sub"><span class="voice-eq" aria-hidden="true"><i></i><i></i><i></i></span><span class="psg-mini-time">0:00 / 0:00</span></span>
                </div>
                <div class="psg-mini-actions">
                    <button type="button" class="psg-mini-skip" data-mini-seek="-15" aria-label="Back 15 seconds">-15s</button>
                    <button type="button" class="psg-mini-skip" data-mini-seek="15" aria-label="Forward 15 seconds">+15s</button>
                    <button type="button" class="psg-mini-close" aria-label="Close mini player">&times;</button>
                </div>
            </div>
        `;
        document.body.appendChild(bar);
        return bar;
    }

    function fetchJsonAudio(key, url) {
        const saved = audioCache.get(key);
        if (saved && Date.now() < saved.until) return Promise.resolve(saved.data);
        audioCache.delete(key);
        if (inflight.has(key)) return inflight.get(key);

        const p = fetch(url, { headers: { Accept: 'application/json' } })
            .then(async res => {
                const data = await res.json();
                if (!res.ok || !data.ok || !data.audio_url) {
                    throw new Error(data.error || 'Podcast unavailable');
                }
                knownUncached.delete(key);
                if (audioCache.size >= 32) audioCache.delete(audioCache.keys().next().value);
                audioCache.set(key, {data, until: Date.now() + (key.startsWith('roundup') ? 120000 : 3600000)});
                return data;
            })
            .finally(() => inflight.delete(key));

        inflight.set(key, p);
        return p;
    }

    function fetchStageIntro(url, fullKey) {
        return fetch(url, { headers: { Accept: 'application/json' } })
            .then(async res => {
                const data = await res.json();
                if (!res.ok || !data.ok || !data.audio_url) {
                    throw new Error(data.error || 'Podcast unavailable');
                }
                if (data.stage === 'full' || data.cached) {
                    knownUncached.delete(fullKey);
                    audioCache.set(fullKey, {data, until: Date.now() + (fullKey.startsWith('roundup') ? 120000 : 3600000)});
                }
                return data;
            });
    }

    function fetchPodcastTrack(slug, mode) {
        const cleanMode = mode === 'brief' ? 'brief' : 'full';
        const url = `/api/audio/article/${encodeURIComponent(slug)}?mode=${encodeURIComponent(cleanMode)}`;
        return fetchJsonAudio(`story|${slug}|${cleanMode}`, url);
    }

    function fetchPodcastIntro(slug, mode) {
        const cleanMode = mode === 'brief' ? 'brief' : 'full';
        const url = `/api/audio/article/${encodeURIComponent(slug)}?mode=${encodeURIComponent(cleanMode)}&stage=intro`;
        return fetchStageIntro(url, `story|${slug}|${cleanMode}`);
    }

    function fetchRoundupShow(desk) {
        const d = (desk || '').trim();
        const url = d ? `/api/audio/roundup?desk=${encodeURIComponent(d)}` : '/api/audio/roundup';
        return fetchJsonAudio(`roundup|${d || 'all'}`, url);
    }

    function fetchRoundupIntro(desk) {
        const d = (desk || '').trim();
        const url = d ? `/api/audio/roundup?desk=${encodeURIComponent(d)}&stage=intro` : '/api/audio/roundup?stage=intro';
        return fetchStageIntro(url, `roundup|${d || 'all'}`);
    }

    function mountVoice(root) {
        const supportsRoundup = root.dataset.roundup === '1';
        const deskSlug = (root.dataset.desk || '').trim();
        const showTitle = root.dataset.showTitle || 'PSG Daily Newsroom Podcast';
        const isBriefing = Boolean(root.dataset.briefing);
        let tracks = [];

        if (isBriefing) {
            try { tracks = JSON.parse(root.dataset.briefing) || []; } catch { tracks = []; }
        } else if (root.dataset.slug) {
            tracks = [{
                slug: root.dataset.slug,
                title: root.dataset.title || document.querySelector('.bbc-article-headline')?.textContent?.trim() || 'PSG Podcast',
                category: root.dataset.category || 'News',
                image: root.dataset.image || '',

            }];
        }

        if (!supportsRoundup && !tracks.length) {
            root.hidden = true;
            return;
        }

        const q = sel => root.querySelector(sel);
        const playBtn = q('.voice-play');
        const speedBtn = q('.voice-speed');
        const barsWrap = q('.voice-bars');
        const playhead = q('.voice-playhead');
        const scrubTip = q('.voice-scrub-tip');
        const seekInput = q('.voice-waveform input[type="range"]');
        const elapsedEl = q('.voice-elapsed');
        const sepEl = q('.voice-sep');
        const totalEl = q('.voice-total');
        const statusEl = q('.voice-status');
        const titleLink = q('.voice-title');
        const kickerTitle = q('.voice-kicker strong');
        const programmeTitle = kickerTitle.textContent;
        const trackButtons = isBriefing ? [...document.querySelectorAll('[data-track]')] : [];

        const audio = new Audio();
        audio.preload = 'auto';

        let playingRoundup = supportsRoundup;
        let measuredDuration = 0;
        let currentHosts = '';
        let introMode = false;
        let introDuration = 0;
        let pendingFull = null;
        let prewarmAudio = null;
        let currentIdx = 0;
        let rateIdx = getSavedRateIndex();
        let state = 'idle'; // idle | loading | playing | paused
        let rafId = null;
        let loadGen = 0;
        let isSeeking = false;
        let preloadedIdx = -1;

        const barElements = Array.from({length: BAR_COUNT}, () => {
            const bar = document.createElement('i');
            barsWrap.appendChild(bar);
            return bar;
        });
        function setRecording(payload = {}) {
            measuredDuration = Number(payload.duration_seconds) || 0;
            const hasWave = Array.isArray(payload.waveform) && payload.waveform.length > 0;
            barElements.forEach((bar, i) => {
                let level = hasWave ? (payload.waveform[i] || 0) : 0;
                if (!hasWave && payload.stage === 'intro') {
                    // Clean broadcast cadence preview until the measured 96-bar RMS profile arrives
                    level = 18 + Math.round(Math.abs(Math.sin(i * 0.42) * 44) + ((i * 19) % 24));
                }
                bar.style.height = Math.max(5, Math.min(100, level)) + '%';
            });
        }
        setRecording();

        const stickyBar = createStickyBar();
        let playerVisible = true;
        if ('IntersectionObserver' in window) {
            const io = new IntersectionObserver(entries => {
                playerVisible = entries[0]?.isIntersecting ?? true;
                syncStickyVisibility();
            }, { threshold: 0.15 });
            io.observe(root);
        }

        function currentTrack() {
            return tracks[currentIdx] || tracks[0] || null;
        }

        function activeTitle() {
            if (playingRoundup) return showTitle;
            const tr = currentTrack();
            return tr ? tr.title : showTitle;
        }

        function activeDuration() {
            if (introMode && measuredDuration > 0) return measuredDuration;
            return Number.isFinite(audio.duration) && audio.duration > 0 ? audio.duration : measuredDuration;
        }

        function activeCurrentTime() {
            return Number.isFinite(audio.currentTime) ? audio.currentTime : 0;
        }

        function syncStickyVisibility() {
            if (activeController !== controller) return;
            const show = !playerVisible && (state === 'playing' || state === 'paused' || state === 'loading');
            stickyBar.hidden = !show;
            stickyBar.classList.toggle('is-playing', state === 'playing');
            if (show) {
                stickyBar.querySelector('.psg-mini-title').textContent = activeTitle();
                stickyBar.querySelector('.psg-mini-play').setAttribute('aria-label', state === 'playing' ? 'Pause podcast' : 'Resume podcast');
            }
        }

        function updateProgressUI(forcePct) {
            const dur = activeDuration();
            const cur = forcePct !== undefined ? (forcePct * dur) : activeCurrentTime();
            const pct = dur > 0 ? Math.max(0, Math.min(1, cur / dur)) : 0;

            const showElapsed = state !== 'idle' || cur > 0;
            elapsedEl.hidden = !showElapsed;
            sepEl.hidden = !showElapsed;
            elapsedEl.textContent = fmtTime(cur);
            totalEl.textContent = dur ? fmtTime(dur) : '–:––';
            seekInput.disabled = !audio.readyState;

            if (!isSeeking) {
                seekInput.value = String(Math.round(pct * 1000));
            }
            seekInput.setAttribute('aria-valuetext', `${fmtTime(cur)} of ${fmtTime(dur)}`);

            const activeIndex = Math.floor(pct * BAR_COUNT);
            for (let i = 0; i < BAR_COUNT; i++) {
                const el = barElements[i];
                el.classList.toggle('played', i < activeIndex);

            }
            if (playhead) {
                playhead.style.left = (pct * 100).toFixed(2) + '%';
                playhead.style.opacity = showElapsed ? '1' : '0';
            }

            if (isBriefing && !playingRoundup) {
                const fill = trackButtons[currentIdx]?.closest('li').querySelector('.audio-ep-progress-fill');
                if (fill) fill.style.width = (pct * 100).toFixed(1) + '%';
            }

            if (activeController === controller && !stickyBar.hidden) {
                const fill = stickyBar.querySelector('.psg-mini-progress-fill');
                const timeEl = stickyBar.querySelector('.psg-mini-time');
                if (fill) fill.style.width = (pct * 100).toFixed(2) + '%';
                if (timeEl) timeEl.textContent = `${fmtTime(cur)} / ${fmtTime(dur)}`;
            }

        }

        const autoplay = document.getElementById('auto-next');
        const more = document.getElementById('more-episodes');
        const queueState = document.getElementById('queue-state');
        const seen = new Set();
        const known = new Set(tracks.map(item => item.slug));
        const fresh = [];
        let pageRetryAfter = 0;
        let cursor = tracks.at(-1)?.id;
        let hasMore = tracks.length >= 18;
        let loadingPage = null;
        let refreshAt = Date.now() + 90000;
        let waiting = false;

        function appendEpisode(item) {
            const index = tracks.length;
            tracks.push(item);
            known.add(item.slug);
            const card = trackButtons[0].closest('li').cloneNode(true);
            card.classList.remove('is-playing', 'is-active');
            card.dataset.epIndex = index;
            const button = card.querySelector('[data-track]');
            button.dataset.track = index;
            button.setAttribute('aria-pressed', 'false');
            button.setAttribute('aria-describedby', 'headline-' + (index + 1));
            card.querySelector('h3').id = 'headline-' + (index + 1);
            const link = card.querySelector('h3 a');
            link.href = '/article/' + encodeURIComponent(item.slug);
            link.textContent = item.title;
            card.querySelector('p').textContent = item.summary;
            card.querySelector('.audio-ep-cat').textContent = item.category;
            card.querySelector('.audio-ep-time').textContent = item.published_ago;
            card.querySelector('.audio-ep-dur-pill').hidden = true;
            card.querySelector('.audio-ep-progress-fill').style.width = '0%';
            card.querySelector('.ep-btn-label').textContent = 'Listen';
            const cover = card.querySelector('.audio-ep-thumb');
            cover.querySelector('img, .audio-ep-thumb-fallback')?.remove();
            if (item.image) {
                const image = new Image();
                image.loading = 'lazy';
                image.alt = '';
                image.src = item.image;
                cover.prepend(image);
            } else {
                const fallback = document.createElement('div');
                fallback.className = 'audio-ep-thumb-fallback';
                fallback.textContent = 'PSG';
                cover.prepend(fallback);
            }
            trackButtons.push(button);
            document.querySelector('.audio-ep-list').append(card);
            return index;
        }

        async function loadEpisodes(latest = false) {
            if (loadingPage) return loadingPage;
            if ((!hasMore && !latest) || Date.now() < pageRetryAfter) return;
            const params = new URLSearchParams({category: deskSlug, limit: 12});
            if (!latest && cursor) params.set('before', cursor);
            more.disabled = true;
            loadingPage = fetch('/api/audio/briefing?' + params).then(async response => {
                if (!response.ok) throw new Error();
                const page = await response.json();
                queueState.textContent = '';
                if (!latest) {
                    cursor = page.tracks.at(-1)?.id;
                    hasMore = page.has_more;
                    more.hidden = !hasMore;
                }
                for (const item of page.tracks) {
                    if (known.has(item.slug)) continue;
                    const idx = appendEpisode(item);
                    if (latest) fresh.push(idx);
                }
            }).catch(() => {
                pageRetryAfter = Date.now() + 10000;
                queueState.textContent = 'Could not update the queue. Try again.';
            }).finally(() => {
                loadingPage = null;
                more.disabled = false;
            });
            return loadingPage;
        }

        function nextIndex() {
            const priority = fresh.find(i => !seen.has(tracks[i].slug));
            if (priority !== undefined) return priority;
            const upcoming = tracks.findIndex((item, i) => (playingRoundup || i > currentIdx) && !seen.has(item.slug));
            return upcoming >= 0 ? upcoming : tracks.findIndex(item => !seen.has(item.slug));
        }

        async function advance() {
            const generation = loadGen;
            if (nextIndex() < 0 && hasMore) await loadEpisodes();
            if (generation !== loadGen || !autoplay.checked) return;
            const next = nextIndex();
            if (next >= 0) return selectTrack(next, true);
            waiting = true;
            state = 'idle';
            syncUI();
            queueState.textContent = 'You’re caught up. Listening for new stories…';
        }

        if (isBriefing && more) {
            more.hidden = !hasMore;
            more.onclick = () => loadEpisodes();
            if ('IntersectionObserver' in window) {
                new IntersectionObserver(entries => {
                    if (entries[0].isIntersecting) loadEpisodes();
                }, {rootMargin: '350px'}).observe(more);
            }
            autoplay.onchange = () => {
                waiting = false;
                queueState.textContent = '';
            };
            setInterval(async () => {
                if (!autoplay.checked || (!waiting && state !== 'playing') || Date.now() < refreshAt) return;
                refreshAt = Date.now() + 90000;
                await loadEpisodes(true);
                if (waiting && nextIndex() >= 0) advance();
            }, 30000);
            audio.addEventListener('timeupdate', () => {
                if (!autoplay.checked || state !== 'playing' || audio.currentTime < audio.duration * .55) return;
                const next = nextIndex();
                if (next === -1) {
                    if (hasMore) loadEpisodes();
                } else if (preloadedIdx !== next) {
                    preloadedIdx = next;
                    fetchPodcastTrack(tracks[next].slug, 'full').catch(() => {});
                }
            });
        }

        function startRaf() {
            stopRaf();
            let lastFrame = 0;
            const tick = now => {
                if (!isSeeking && now - lastFrame > 48) {
                    updateProgressUI();
                    lastFrame = now;
                }
                if (state === 'playing') rafId = requestAnimationFrame(tick);
            };
            rafId = requestAnimationFrame(tick);
        }

        function stopRaf() {
            if (rafId !== null) {
                cancelAnimationFrame(rafId);
                rafId = null;
            }
        }

        function updateMediaSession() {
            if (!('mediaSession' in navigator)) return;
            const tr = currentTrack();
            try {
                navigator.mediaSession.metadata = new MediaMetadata({
                    title: activeTitle(),
                    artist: `PSG Global Media · ${currentHosts || 'Podcast Studio'}`,
                    album: playingRoundup ? 'Daily Newsroom Show' : (tr?.category || 'News Podcasts'),
                    artwork: (!playingRoundup && tr?.image) ? [{ src: tr.image, sizes: '512x512', type: 'image/webp' }] : [],
                });
                navigator.mediaSession.playbackState = state === 'playing' ? 'playing' : state === 'paused' ? 'paused' : 'none';
                navigator.mediaSession.setActionHandler('play', () => { if (state !== 'playing' && state !== 'loading') togglePlay(); });
                navigator.mediaSession.setActionHandler('pause', () => pausePlayback());
                navigator.mediaSession.setActionHandler('seekbackward', () => skipBy(-15));
                navigator.mediaSession.setActionHandler('seekforward', () => skipBy(15));
                if (isBriefing && tracks.length > 1) {
                    navigator.mediaSession.setActionHandler('previoustrack', () => stepEpisode(-1));
                    navigator.mediaSession.setActionHandler('nexttrack', () => stepEpisode(1));
                }
            } catch {}
        }

        function syncUI() {
            const tr = currentTrack();
            root.classList.toggle('is-playing', state === 'playing');
            root.classList.toggle('is-loading', state === 'loading');
            root.classList.toggle('is-paused', state === 'paused');

            playBtn.setAttribute(
                'aria-label',
                state === 'loading' ? 'Preparing podcast' : state === 'playing' ? 'Pause podcast' : state === 'paused' ? 'Resume podcast' : 'Play podcast'
            );
            speedBtn.textContent = RATES[rateIdx] + '×';
            speedBtn.setAttribute('aria-label', `Playback speed ${RATES[rateIdx]}×`);

            if (kickerTitle && supportsRoundup) {
                kickerTitle.textContent = playingRoundup ? programmeTitle : 'Now playing';
            }
            if (titleLink) {
                if (playingRoundup || !tr) {
                    titleLink.hidden = true;
                } else {
                    titleLink.hidden = false;
                    titleLink.textContent = tr.title;
                    titleLink.href = '/article/' + encodeURIComponent(tr.slug);
                }
            }

            const hint = q('.listen-hint');
            if (hint) hint.hidden = state !== 'playing';
            const daily = document.getElementById('audio-play-all-btn');
            if (daily) daily.hidden = playingRoundup;
            trackButtons.forEach(btn => {
                const idx = Number(btn.dataset.track);
                const isThisPlaying = !playingRoundup && idx === currentIdx && state === 'playing';
                const isThisLoading = !playingRoundup && idx === currentIdx && state === 'loading';
                btn.setAttribute('aria-pressed', String(isThisPlaying));
                const card = btn.closest('li');
                card.classList.toggle('is-active', !playingRoundup && idx === currentIdx);
                card.classList.toggle('is-playing', isThisPlaying);
                if (idx !== currentIdx || playingRoundup) card.querySelector('.audio-ep-progress-fill').style.width = '0%';
                const lbl = btn.querySelector('.ep-btn-label');
                if (lbl) lbl.textContent = isThisLoading ? 'Loading…' : isThisPlaying ? 'Pause' : 'Listen';
            });

            updateProgressUI();
            syncStickyVisibility();
            updateMediaSession();
        }

        function claimExclusive() {
            if (activeController && activeController !== controller) {
                activeController.pausePlayback();
            }
            activeController = controller;
        }

        function resetIntroState() {
            introMode = false;
            introDuration = 0;
            pendingFull = null;
            if (prewarmAudio) {
                try { prewarmAudio.removeAttribute('src'); prewarmAudio.load(); } catch {}
                prewarmAudio = null;
            }
        }

        function startAudioAt(url, targetTime, shouldPlay, myGen) {
            const targetSrc = url.startsWith('data:') ? url : new URL(url, window.location.origin).href;
            const needsLoad = audio.src !== targetSrc;
            if (needsLoad) {
                audio.src = url;
            }
            audio.playbackRate = RATES[rateIdx];
            const seekAndPlay = async () => {
                if (myGen !== loadGen) return;
                if (targetTime > 0 && Number.isFinite(audio.duration) && audio.duration > 0) {
                    audio.currentTime = Math.min(Math.max(0, targetTime), Math.max(0, audio.duration - 0.25));
                } else if (targetTime > 0) {
                    try { audio.currentTime = targetTime; } catch {}
                }
                if (shouldPlay) {
                    await audio.play();
                    if (myGen !== loadGen) return;
                    state = 'playing';
                    statusEl.textContent = '';
                    syncUI();
                    startRaf();
                } else {
                    updateProgressUI();
                }
            };
            if (!needsLoad && audio.readyState >= 1) {
                return seekAndPlay();
            }
            return new Promise((resolve, reject) => {
                const onReady = () => {
                    cleanup();
                    seekAndPlay().then(resolve, reject);
                };
                const onErr = () => {
                    cleanup();
                    reject(new Error('Audio failed to load'));
                };
                const cleanup = () => {
                    audio.removeEventListener('loadedmetadata', onReady);
                    audio.removeEventListener('canplay', onReady);
                    audio.removeEventListener('error', onErr);
                };
                audio.addEventListener('loadedmetadata', onReady, { once: true });
                audio.addEventListener('canplay', onReady, { once: true });
                audio.addEventListener('error', onErr, { once: true });
                if (needsLoad) audio.load();
            });
        }

        async function swapToFull(fullPayload, targetSec, shouldPlay, myGen) {
            if (myGen !== loadGen || !fullPayload?.audio_url) return;
            resetIntroState();
            setRecording(fullPayload);
            if (fullPayload.hosts) currentHosts = fullPayload.hosts;
            if (playingRoundup) {
                for (const slug of fullPayload.covered_slugs || []) seen.add(slug);
            } else {
                const tr = currentTrack();
                if (tr) seen.add(tr.slug);
            }
            await startAudioAt(fullPayload.audio_url, targetSec, shouldPlay, myGen);
        }

        async function playCurrent(resumeTime = 0) {
            waiting = false;
            if (queueState) queueState.textContent = '';
            claimExclusive();
            const myGen = ++loadGen;
            resetIntroState();
            const tr = currentTrack();
            const cacheKey = playingRoundup
                ? `roundup|${deskSlug || 'all'}`
                : `story|${tr?.slug || ''}|full`;
            const cachedEntry = audioCache.get(cacheKey);
            const hasFullCached = Boolean(cachedEntry && Date.now() < cachedEntry.until);

            state = 'loading';
            statusEl.textContent = hasFullCached ? '' : (playingRoundup ? 'Tuning into studio show…' : 'Starting podcast…');
            syncUI();

            try {
                // Fast path 1: Full episode is already cached in memory / R2 -> plays in ~0.1s
                if (hasFullCached || resumeTime > 0) {
                    const payload = playingRoundup
                        ? await fetchRoundupShow(deskSlug)
                        : await fetchPodcastTrack(tr.slug, 'full');
                    if (myGen !== loadGen) return;
                    await swapToFull(payload, resumeTime, true, myGen);
                    return;
                }

                // Fast path 2: Launch sub-3s fast-start intro (and parallel full generation if known uncached)
                const launchFull = () => (
                    playingRoundup
                        ? fetchRoundupShow(deskSlug)
                        : fetchPodcastTrack(tr.slug, 'full')
                );
                const fullPromiseEarly = knownUncached.has(cacheKey) ? launchFull() : null;
                const introPayload = playingRoundup
                    ? await fetchRoundupIntro(deskSlug)
                    : await fetchPodcastIntro(tr.slug, 'full');
                if (myGen !== loadGen) return;

                // If Cloudflare R2 already had the finished full MP3, play it directly right away!
                if (introPayload.stage === 'full' || introPayload.cached) {
                    await swapToFull(introPayload, 0, true, myGen);
                    return;
                }

                // Stage 1 (sub-3s startup): Play inline Turn 1 intro immediately while full episode completes
                introMode = true;
                introDuration = Number(introPayload.intro_duration_seconds) || 0;
                if (introPayload.hosts) currentHosts = introPayload.hosts;
                setRecording(introPayload);

                const fullPromise = fullPromiseEarly || launchFull();
                const holder = { promise: fullPromise, payload: null, gen: myGen };
                pendingFull = holder;

                fullPromise.then(fullPayload => {
                    if (myGen !== loadGen || pendingFull !== holder) return;
                    holder.payload = fullPayload;
                    // Upgrade waveform & exact duration live while intro continues playing
                    setRecording(fullPayload);
                    if (fullPayload.hosts) currentHosts = fullPayload.hosts;
                    // Pre-warm the full R2 MP3 in browser cache so Turn 1 -> Turn 2 handoff is instantaneous
                    if (fullPayload.audio_url && !fullPayload.audio_url.startsWith('data:')) {
                        prewarmAudio = new Audio();
                        prewarmAudio.preload = 'auto';
                        prewarmAudio.src = fullPayload.audio_url;
                    }
                    updateProgressUI();
                }).catch(() => {});

                await startAudioAt(introPayload.audio_url, 0, true, myGen);
            } catch (err) {
                if (myGen !== loadGen) return;
                resetIntroState();
                state = 'idle';
                statusEl.textContent = 'Podcast audio could not load right now. Tap play to try again.';
                syncUI();
            }
        }

        function pausePlayback() {
            loadGen++;
            stopRaf();
            audio.pause();
            if (state === 'playing' || state === 'loading') {
                state = 'paused';
                statusEl.textContent = '';
                syncUI();
            }
        }

        function resumePlayback() {
            claimExclusive();
            if (audio.src && audio.readyState >= 1) {
                audio.playbackRate = RATES[rateIdx];
                audio.play().then(() => {
                    state = 'playing';
                    syncUI();
                    startRaf();
                }).catch(() => playCurrent(audio.currentTime || 0));
                return;
            }
            playCurrent(0);
        }

        function stopAll() {
            waiting = false;
            setSleep(0);
            loadGen++;
            resetIntroState();
            stopRaf();
            audio.pause();
            try { audio.currentTime = 0; } catch {}
            state = 'idle';
            statusEl.textContent = '';
            if (activeController === controller) {
                stickyBar.hidden = true;
            }
            syncUI();
        }

        function togglePlay() {
            if (state === 'playing' || state === 'loading') {
                pausePlayback();
            } else if (state === 'paused') {
                resumePlayback();
            } else {
                playCurrent(0);
            }
        }

        function playDailyShow() {
            if (playingRoundup && state !== 'idle') {
                togglePlay();
                return;
            }
            if (!playingRoundup) {
                currentHosts = '';
                resetIntroState();
                setRecording();
                playingRoundup = true;
                audio.pause();
                audio.removeAttribute('src');
                audio.load();
                state = 'idle';
            }
            playCurrent(0);
            root.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        }

        function skipBy(deltaSeconds) {
            if (!audio.src || !Number.isFinite(audio.duration)) return;
            const target = Math.max(0, audio.currentTime + deltaSeconds);
            if (introMode && pendingFull?.payload && target >= (audio.duration - 0.25)) {
                const myGen = ++loadGen;
                swapToFull(pendingFull.payload, target, state === 'playing', myGen).catch(() => {});
                return;
            }
            audio.currentTime = Math.max(0, Math.min(audio.duration - 0.1, target));
            updateProgressUI();
        }

        function selectTrack(index, autoplay) {
            waiting = false;
            if (!tracks.length) return;
            const next = Math.max(0, Math.min(tracks.length - 1, index));
            if (!playingRoundup && next === currentIdx && state === 'playing' && autoplay) {
                pausePlayback();
                return;
            }
            loadGen++;
            currentHosts = '';
            resetIntroState();
            setRecording();
            playingRoundup = false;
            currentIdx = next;
            preloadedIdx = -1;
            audio.pause();
            audio.removeAttribute('src');
            audio.load();
            state = 'idle';
            syncUI();
            if (autoplay) playCurrent(0);
        }

        audio.addEventListener('loadedmetadata', () => {
            if (Number.isFinite(audio.duration) && audio.duration > 0) {
                if (!introMode) {
                    measuredDuration = audio.duration;
                    if (!playingRoundup && trackButtons[currentIdx]) {
                        const pill = trackButtons[currentIdx].closest('li').querySelector('.audio-ep-dur-pill');
                        pill.textContent = fmtTime(audio.duration);
                        pill.hidden = false;
                    }
                } else if (!introDuration) {
                    introDuration = audio.duration;
                }
                updateProgressUI();
            }
        });

        audio.addEventListener('waiting', () => {
            if (state === 'playing') root.classList.add('is-buffering');
        });

        audio.addEventListener('playing', () => {
            root.classList.remove('is-buffering');
        });

        audio.addEventListener('ended', async () => {
            if (introMode && pendingFull) {
                const holder = pendingFull;
                const myGen = loadGen;
                const fallbackOffset = introDuration || (Number.isFinite(audio.duration) ? audio.duration : 0);
                stopRaf();
                try {
                    let fullPayload = holder.payload;
                    if (!fullPayload) {
                        state = 'loading';
                        statusEl.textContent = 'Continuing discussion…';
                        syncUI();
                        fullPayload = await holder.promise;
                    }
                    if (myGen !== loadGen) return;
                    const handoffAt = Math.max(0, (Number(fullPayload.intro_duration_seconds) || fallbackOffset) - 0.08);
                    await swapToFull(fullPayload, handoffAt, true, myGen);
                    return;
                } catch {
                    if (myGen !== loadGen) return;
                    resetIntroState();
                    state = 'idle';
                    statusEl.textContent = 'Tap play to continue the full episode.';
                    syncUI();
                    return;
                }
            }
            stopRaf();
            if (autoplay?.checked) {
                advance();
            } else {
                state = 'idle';
                try { audio.currentTime = 0; } catch {}
                syncUI();
            }
        });

        audio.addEventListener('error', () => {
            if (state === 'playing' || state === 'loading') {
                resetIntroState();
                stopRaf();
                state = 'idle';
                statusEl.textContent = 'Stream interrupted. Tap play to reconnect.';
                syncUI();
            }
        });

        playBtn.addEventListener('click', togglePlay);

        speedBtn.addEventListener('click', () => {
            rateIdx = (rateIdx + 1) % RATES.length;
            saveRateIndex(rateIdx);
            audio.playbackRate = RATES[rateIdx];
            syncUI();
        });

        root.querySelectorAll('[data-seek]').forEach(btn => {
            btn.addEventListener('click', () => skipBy(Number(btn.dataset.seek) || 0));
        });

        async function stepEpisode(direction) {
            if (!tracks.length) return;
            const generation = loadGen;
            const play = state === 'playing' || state === 'loading';
            if (direction < 0 && (playingRoundup || currentIdx === 0)) {
                if (audio.src) audio.currentTime = 0;
                updateProgressUI();
                return;
            }
            const index = playingRoundup ? 0 : currentIdx + direction;
            if (index >= tracks.length && hasMore) await loadEpisodes();
            if (generation !== loadGen) return;
            if (index < tracks.length) selectTrack(index, play);
            else if (queueState) queueState.textContent = 'You’re at the end of the queue.';
        }

        root.querySelectorAll('[data-step]').forEach(btn => {
            btn.addEventListener('click', () => stepEpisode(Number(btn.dataset.step)));
        });

        seekInput.addEventListener('pointerdown', () => { isSeeking = true; });
        seekInput.addEventListener('input', () => {
            isSeeking = true;
            const pct = Number(seekInput.value) / 1000;
            updateProgressUI(pct);
            if (scrubTip) {
                scrubTip.hidden = false;
                scrubTip.textContent = fmtTime(pct * activeDuration());
                scrubTip.style.left = (pct * 100).toFixed(1) + '%';
            }
        });
        const finishSeek = () => {
            if (!isSeeking) return;
            isSeeking = false;
            if (scrubTip) scrubTip.hidden = true;
            const pct = Number(seekInput.value) / 1000;
            const target = pct * activeDuration();
            if (introMode && pendingFull?.payload) {
                const myGen = ++loadGen;
                swapToFull(pendingFull.payload, target, state === 'playing', myGen).catch(() => {});
                return;
            }
            if (audio.src && Number.isFinite(audio.duration) && audio.duration > 0) {
                audio.currentTime = Math.min(audio.duration - 0.1, target);
                updateProgressUI();
            }
        };
        seekInput.addEventListener('change', finishSeek);
        seekInput.addEventListener('pointerup', finishSeek);
        seekInput.addEventListener('pointercancel', finishSeek);

        if (isBriefing) {
            document.querySelector('.audio-ep-list').addEventListener('click', event => {
                const button = event.target.closest('[data-track]');
                if (!button) return;
                const index = Number(button.dataset.track);
                if (!playingRoundup && index === currentIdx) togglePlay();
                else selectTrack(index, true);
            });
            const playAllBtn = document.getElementById('audio-play-all-btn');
            if (playAllBtn) {
                playAllBtn.addEventListener('click', () => {
                    if (supportsRoundup) playDailyShow();
                    else if (state === 'playing') pausePlayback();
                    else selectTrack(0, true);
                });
            }
        }

        if (!stickyBar.dataset.bound) {
            stickyBar.dataset.bound = '1';
            stickyBar.querySelector('.psg-mini-play').addEventListener('click', () => {
                if (activeController) activeController.togglePlay();
            });
            stickyBar.querySelectorAll('[data-mini-seek]').forEach(btn => {
                btn.addEventListener('click', () => {
                    if (activeController) activeController.skipBy(Number(btn.dataset.miniSeek) || 0);
                });
            });
            stickyBar.querySelector('.psg-mini-close').addEventListener('click', () => {
                if (activeController) activeController.stopAll();
            });
        }

        const timer = q('.voice-timer');
        const options = q('.sleep-options');
        let timeout;
        function setSleep(minutes) {
            clearTimeout(timeout);
            timer.querySelector('span').textContent = minutes ? minutes + ' min' : 'Sleep';
            timer.classList.toggle('is-set', minutes > 0);
            timer.setAttribute('aria-label', minutes ? 'Sleep timer set for ' + minutes + ' minutes' : 'Set sleep timer');
            options.querySelectorAll('[aria-pressed]').forEach(btn => {
                btn.setAttribute('aria-pressed', Number(btn.value) === minutes ? 'true' : 'false');
            });
            if (minutes) timeout = setTimeout(() => {
                waiting = false;
                pausePlayback();
                setSleep(0);
            }, minutes * 60000);
        }
        timer.onclick = () => {
            options.returnValue = 'cancel';
            options.showModal();
        };
        options.onclose = () => {
            if (options.returnValue !== 'cancel') setSleep(Number(options.returnValue));
        };

        // A normal document navigation destroys its media. Keep the listening tab alive.
        document.addEventListener('click', event => {
            const link = event.target.closest('a[href]');
            if (event.defaultPrevented || !link || link.target || link.hasAttribute('download') ||
                !['playing', 'loading'].includes(state) || event.button || event.metaKey || event.ctrlKey ||
                event.shiftKey || event.altKey || !/^https?:$/.test(link.protocol) ||
                (link.pathname === location.pathname && link.search === location.search && link.hash)) return;
            link.target = '_blank';
            link.relList.add('noopener');
            setTimeout(() => link.removeAttribute('target'), 0);
        });

        const controller = { togglePlay, pausePlayback, stopAll, skipBy };
        syncUI();

        // Viewport cache check: if R2 already holds the finished episode, pre-buffer audio immediately
        // for ~0.1s playback; if uncached, mark knownUncached so clicking Play launches sub-3s intro + full in parallel.
        let prefetched = false;
        const prefetchPrimary = () => {
            if (prefetched) return;
            prefetched = true;
            const req = supportsRoundup
                ? fetchRoundupShow(deskSlug)
                : (tracks[0]?.slug ? fetchPodcastTrack(tracks[0].slug, 'full') : null);
            if (!req) return;
            req.then(payload => {
                if (state !== 'idle' || playingRoundup !== supportsRoundup || currentIdx !== 0) return;
                setRecording(payload);
                if (payload?.hosts) currentHosts = payload.hosts;
                if (payload?.audio_url && !audio.src) {
                    audio.src = payload.audio_url;
                    audio.preload = 'auto';
                }
                if (state === 'idle') updateProgressUI();
            }).catch(() => { prefetched = false; });
        };
        if (!navigator.connection?.saveData) {
            root.addEventListener('pointerenter', prefetchPrimary, { once: true });
            if ('IntersectionObserver' in window) {
                const warm = new IntersectionObserver(entries => {
                    if (!entries[0].isIntersecting) return;
                    warm.disconnect();
                    if (prefetched || state !== 'idle') return;
                    const key = supportsRoundup ? 'roundup|' + (deskSlug || 'all') : 'story|' + tracks[0].slug + '|full';
                    const path = supportsRoundup ? 'roundup?cached=1&desk=' + encodeURIComponent(deskSlug) :
                        'article/' + encodeURIComponent(tracks[0].slug) + '?cached=1';
                    fetch('/api/audio/' + path).then(response => response.json()).then(data => {
                        if (!data.ok || !data.audio_url) {
                            knownUncached.add(key);
                            return;
                        }
                        if (prefetched || state !== 'idle' || playingRoundup !== supportsRoundup || currentIdx !== 0) return;
                        knownUncached.delete(key);
                        audioCache.set(key, {data, until: Date.now() + (supportsRoundup ? 120000 : 3600000)});
                        prefetchPrimary();
                    }).catch(() => {});
                }, {rootMargin: '240px'});
                warm.observe(root);
            }
        }
        if (playBtn) playBtn.addEventListener('focus', prefetchPrimary, { once: true });
    }

    function boot() {
        document.querySelectorAll('.voice[data-slug], .voice[data-briefing], .voice[data-roundup]').forEach(mountVoice);
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', boot);
    } else {
        boot();
    }
})();
