/**
 * PSG Global Media — Fast Two-Host BBC AI Podcast Player v3.0
 *
 * - Instant background prefetching on load (warm R2 MP3 ready before user clicks Play)
 * - Two-host natural studio discussions (no voice picker clutter)
 * - Continuous 60fps monochrome waveform animation + crimson sweeping playhead
 * - Real MM:SS elapsed / total duration, -15s/+15s skip, 1x–2x speed, Media Session API
 * - Floating BBC sticky mini-player when scrolled past the main deck
 */
(function () {
    'use strict';

    const RATES = [1, 1.25, 1.5, 1.75, 2, 0.85];
    const BAR_COUNT = 64;
    const RATE_STORAGE_KEY = 'psg_audio_rate';
    const audioCache = new Map();
    const inflight = new Map();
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

    function fetchPodcastTrack(slug, mode) {
        const key = `${slug}|${mode}`;
        if (audioCache.has(key)) return Promise.resolve(audioCache.get(key));
        if (inflight.has(key)) return inflight.get(key);

        const url = `/api/audio/article/${encodeURIComponent(slug)}?mode=${encodeURIComponent(mode)}`;
        const p = fetch(url, { headers: { Accept: 'application/json' } })
            .then(async res => {
                const data = await res.json();
                if (!res.ok || !data.ok || !data.audio_url) {
                    throw new Error(data.error || 'Podcast unavailable');
                }
                audioCache.set(key, data);
                return data;
            })
            .finally(() => inflight.delete(key));

        inflight.set(key, p);
        return p;
    }

    function mountVoice(root) {
        const isBriefing = Boolean(root.dataset.briefing);
        let tracks = [];

        if (isBriefing) {
            try { tracks = JSON.parse(root.dataset.briefing) || []; } catch { tracks = []; }
        } else if (root.dataset.slug) {
            tracks = [{
                slug: root.dataset.slug,
                title: root.dataset.title || document.querySelector('.bbc-article-headline')?.textContent?.trim() || 'AI Podcast',
                category: root.dataset.category || 'News',
                image: root.dataset.image || '',
                duration_seconds: Number(root.dataset.duration) || 88,
                brief_seconds: 52,
            }];
        }

        if (!tracks.length) {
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
        const hostsEl = q('.voice-hosts');
        const statusEl = q('.voice-status');
        const titleLink = q('.voice-title');
        const trackButtons = isBriefing ? [...document.querySelectorAll('[data-track]')] : [];

        const audio = new Audio();
        audio.preload = 'auto';

        const mode = root.dataset.mode || (isBriefing ? 'brief' : 'full');
        let currentIdx = 0;
        let rateIdx = getSavedRateIndex();
        let state = 'idle'; // idle | loading | playing | paused
        let rafId = null;
        let loadGen = 0;
        let isSeeking = false;
        let preloadedIdx = -1;

        // Deterministic broadcast waveform bars
        const barElements = [];
        for (let i = 0; i < BAR_COUNT; i++) {
            const bar = document.createElement('i');
            const wave = Math.abs(Math.sin(i * 0.44 + 0.5) * 0.56 + Math.cos(i * 0.21) * 0.44);
            const h = Math.round(18 + wave * 78);
            bar.style.height = h + '%';
            bar.style.animationDelay = -((i * 7) % 17) * 0.085 + 's';
            barsWrap.appendChild(bar);
            barElements.push(bar);
        }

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
            return tracks[currentIdx] || tracks[0];
        }

        function estimatedDuration(t) {
            const tr = t || currentTrack();
            if (!tr) return 75;
            return mode === 'brief' ? (Number(tr.brief_seconds) || 52) : (Number(tr.duration_seconds) || 90);
        }

        function activeDuration() {
            return Number.isFinite(audio.duration) && audio.duration > 0 ? audio.duration : estimatedDuration();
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
                stickyBar.querySelector('.psg-mini-title').textContent = currentTrack().title;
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
            totalEl.textContent = fmtTime(dur);

            if (!isSeeking) {
                seekInput.value = String(Math.round(pct * 1000));
            }
            seekInput.setAttribute('aria-valuetext', `${fmtTime(cur)} of ${fmtTime(dur)}`);

            const activeIndex = Math.floor(pct * BAR_COUNT);
            for (let i = 0; i < BAR_COUNT; i++) {
                const el = barElements[i];
                el.classList.toggle('played', i < activeIndex);
                el.classList.toggle('near-head', state === 'playing' && Math.abs(i - activeIndex) <= 2);
            }
            if (playhead) {
                playhead.style.left = (pct * 100).toFixed(2) + '%';
                playhead.style.opacity = showElapsed ? '1' : '0';
            }

            if (isBriefing) {
                document.querySelectorAll('.audio-ep-card').forEach(card => {
                    const idx = Number(card.dataset.epIndex);
                    const fill = card.querySelector('.audio-ep-progress-fill');
                    card.classList.toggle('is-active', idx === currentIdx);
                    card.classList.toggle('is-playing', idx === currentIdx && state === 'playing');
                    if (fill) {
                        fill.style.width = (idx === currentIdx && state !== 'idle') ? (pct * 100).toFixed(1) + '%' : '0%';
                    }
                });
            }

            if (activeController === controller && !stickyBar.hidden) {
                const fill = stickyBar.querySelector('.psg-mini-progress-fill');
                const timeEl = stickyBar.querySelector('.psg-mini-time');
                if (fill) fill.style.width = (pct * 100).toFixed(2) + '%';
                if (timeEl) timeEl.textContent = `${fmtTime(cur)} / ${fmtTime(dur)}`;
            }

            // Gapless pre-fetch of next episode at 55%
            if (isBriefing && state === 'playing' && pct >= 0.55 && currentIdx + 1 < tracks.length && preloadedIdx !== currentIdx + 1) {
                preloadedIdx = currentIdx + 1;
                fetchPodcastTrack(tracks[currentIdx + 1].slug, mode).catch(() => {});
            }
        }

        function startRaf() {
            stopRaf();
            const tick = () => {
                updateProgressUI();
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
                    title: tr.title,
                    artist: `PSG Global Media · ${hostsEl?.textContent || 'AI Podcast'}`,
                    album: isBriefing ? 'News Podcasts' : tr.category,
                    artwork: tr.image ? [{ src: tr.image, sizes: '512x512', type: 'image/webp' }] : [],
                });
                navigator.mediaSession.playbackState = state === 'playing' ? 'playing' : state === 'paused' ? 'paused' : 'none';
                navigator.mediaSession.setActionHandler('play', () => togglePlay());
                navigator.mediaSession.setActionHandler('pause', () => pausePlayback());
                navigator.mediaSession.setActionHandler('seekbackward', () => skipBy(-15));
                navigator.mediaSession.setActionHandler('seekforward', () => skipBy(15));
                if (isBriefing && tracks.length > 1) {
                    navigator.mediaSession.setActionHandler('previoustrack', () => selectTrack(currentIdx - 1, true));
                    navigator.mediaSession.setActionHandler('nexttrack', () => selectTrack(currentIdx + 1, true));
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

            if (titleLink && tr) {
                titleLink.textContent = tr.title;
                titleLink.href = '/article/' + encodeURIComponent(tr.slug);
            }

            trackButtons.forEach(btn => {
                const idx = Number(btn.dataset.track);
                const isThisPlaying = idx === currentIdx && state === 'playing';
                const isThisLoading = idx === currentIdx && state === 'loading';
                btn.setAttribute('aria-pressed', String(isThisPlaying));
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

        async function playCurrent(resumeTime = 0) {
            claimExclusive();
            const tr = currentTrack();
            const myGen = ++loadGen;
            const cached = audioCache.has(`${tr.slug}|${mode}`);

            state = 'loading';
            statusEl.textContent = cached ? '' : 'Starting studio podcast…';
            syncUI();

            try {
                const payload = await fetchPodcastTrack(tr.slug, mode);
                if (myGen !== loadGen) return;

                if (payload.duration_seconds) {
                    if (mode === 'brief') tr.brief_seconds = payload.duration_seconds;
                    else tr.duration_seconds = payload.duration_seconds;
                }
                if (hostsEl && payload.hosts) {
                    hostsEl.textContent = `${payload.hosts} · Studio Podcast`;
                }

                const targetSrc = new URL(payload.audio_url, window.location.origin).href;
                if (audio.src !== targetSrc) {
                    audio.src = payload.audio_url;
                }
                audio.playbackRate = RATES[rateIdx];
                if (resumeTime > 0) {
                    audio.currentTime = resumeTime;
                }

                await audio.play();
                if (myGen !== loadGen) return;
                state = 'playing';
                statusEl.textContent = '';
                syncUI();
                startRaf();
            } catch (err) {
                if (myGen !== loadGen) return;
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
            loadGen++;
            stopRaf();
            audio.pause();
            try { audio.currentTime = 0; } catch {}
            state = 'idle';
            statusEl.textContent = '';
            if (activeController === controller) stickyBar.hidden = true;
            syncUI();
        }

        function togglePlay() {
            if (state === 'playing' || state === 'loading') pausePlayback();
            else if (state === 'paused') resumePlayback();
            else playCurrent(0);
        }

        function skipBy(deltaSeconds) {
            const dur = activeDuration();
            if (audio.src && audio.readyState >= 1 && dur > 0) {
                audio.currentTime = Math.max(0, Math.min(dur - 0.3, (audio.currentTime || 0) + deltaSeconds));
                updateProgressUI();
            }
        }

        function selectTrack(index, autoplay = true) {
            if (!tracks.length) return;
            currentIdx = (index + tracks.length) % tracks.length;
            audio.pause();
            try { audio.currentTime = 0; } catch {}
            if (autoplay) playCurrent(0);
            else {
                state = 'idle';
                syncUI();
            }
        }

        audio.addEventListener('loadedmetadata', () => updateProgressUI());
        audio.addEventListener('timeupdate', () => {
            if (state !== 'playing') updateProgressUI();
        });
        audio.addEventListener('ended', () => {
            stopRaf();
            if (isBriefing && currentIdx + 1 < tracks.length) selectTrack(currentIdx + 1, true);
            else stopAll();
        });

        playBtn.addEventListener('click', togglePlay);
        speedBtn.addEventListener('click', () => {
            rateIdx = (rateIdx + 1) % RATES.length;
            saveRateIndex(rateIdx);
            audio.playbackRate = RATES[rateIdx];
            syncUI();
        });

        root.querySelectorAll('[data-seek]').forEach(btn => {
            btn.addEventListener('click', () => skipBy(Number(btn.dataset.seek)));
        });
        root.querySelectorAll('[data-step]').forEach(btn => {
            btn.addEventListener('click', () => selectTrack(currentIdx + Number(btn.dataset.step), state === 'playing' || state === 'loading'));
        });

        seekInput.addEventListener('input', () => {
            isSeeking = true;
            const pct = Number(seekInput.value) / 1000;
            updateProgressUI(pct);
            if (scrubTip) {
                scrubTip.hidden = false;
                scrubTip.textContent = fmtTime(pct * activeDuration());
                scrubTip.style.left = Math.max(6, Math.min(94, pct * 100)) + '%';
            }
        });
        seekInput.addEventListener('change', () => {
            const pct = Number(seekInput.value) / 1000;
            isSeeking = false;
            if (scrubTip) scrubTip.hidden = true;
            if (audio.src && audio.readyState >= 1) {
                audio.currentTime = pct * activeDuration();
                updateProgressUI();
            } else if (state === 'idle') {
                playCurrent(pct * activeDuration());
            }
        });
        seekInput.addEventListener('pointerleave', () => {
            if (!isSeeking && scrubTip) scrubTip.hidden = true;
        });

        trackButtons.forEach(btn => {
            btn.addEventListener('click', () => {
                const idx = Number(btn.dataset.track);
                if (idx === currentIdx && (state === 'playing' || state === 'paused' || state === 'loading')) {
                    togglePlay();
                } else {
                    selectTrack(idx, true);
                }
            });
        });

        const playAllBtn = document.getElementById('audio-play-all-btn');
        if (playAllBtn && isBriefing) {
            playAllBtn.addEventListener('click', () => {
                selectTrack(0, true);
                root.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
            });
        }

        const controller = { togglePlay, pausePlayback, skipBy, stopAll };
        if (!stickyBar.dataset.bound) {
            stickyBar.dataset.bound = '1';
            stickyBar.querySelector('.psg-mini-play').addEventListener('click', () => activeController?.togglePlay());
            stickyBar.querySelector('.psg-mini-close').addEventListener('click', () => activeController?.stopAll());
            stickyBar.querySelectorAll('[data-mini-seek]').forEach(btn => {
                btn.addEventListener('click', () => activeController?.skipBy(Number(btn.dataset.miniSeek)));
            });
        }

        window.addEventListener('pagehide', () => audio.pause());

        // Silent idle prefetch of Track 0 so clicking Play is instantaneous!
        const warmFirst = () => {
            const tr0 = tracks[0];
            if (!tr0 || !tr0.slug) return;
            fetchPodcastTrack(tr0.slug, mode).then(data => {
                if (data.duration_seconds) {
                    if (mode === 'brief') tr0.brief_seconds = data.duration_seconds;
                    else tr0.duration_seconds = data.duration_seconds;
                }
                if (hostsEl && data.hosts) hostsEl.textContent = `${data.hosts} · Studio Podcast`;
                if (state === 'idle' && currentIdx === 0) {
                    audio.src = data.audio_url;
                    updateProgressUI();
                }
            }).catch(() => {});
        };
        if ('requestIdleCallback' in window) {
            requestIdleCallback(warmFirst, { timeout: 1400 });
        } else {
            setTimeout(warmFirst, 450);
        }

        syncUI();
    }

    document.querySelectorAll('.voice').forEach(mountVoice);
})();
