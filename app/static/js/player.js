/**
 * PSG Global Media — Human Two-Host BBC AI Podcast Player v4.0
 *
 * - Homepage & /audio flagship hero: Multi-story Daily Newsroom Podcast Show (/api/audio/roundup)
 *   discussing today's top breaking & latest stories (never displaying a single news title).
 * - Article pages & /audio episode cards: Deep-dive 2.5–3.5 minute two-host studio podcast.
 * - Silent idle background prefetching -> warm Cloudflare R2 MP3 plays immediately on click.
 * - Continuous 60fps monochrome waveform animation, crimson playhead, -15s/+15s, 1×–2× speed, sticky mini-bar.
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

    function fetchJsonAudio(key, url) {
        if (audioCache.has(key)) return Promise.resolve(audioCache.get(key));
        if (inflight.has(key)) return inflight.get(key);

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

    function fetchPodcastTrack(slug, mode) {
        const cleanMode = mode === 'brief' ? 'brief' : 'full';
        const url = `/api/audio/article/${encodeURIComponent(slug)}?mode=${encodeURIComponent(cleanMode)}`;
        return fetchJsonAudio(`story|${slug}|${cleanMode}`, url);
    }

    function fetchRoundupShow(desk) {
        const d = (desk || '').trim();
        const url = d ? `/api/audio/roundup?desk=${encodeURIComponent(d)}` : '/api/audio/roundup';
        return fetchJsonAudio(`roundup|${d || 'all'}`, url);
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
                duration_seconds: Number(root.dataset.duration) || 175,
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
        const hostsEl = q('.voice-hosts');
        const statusEl = q('.voice-status');
        const titleLink = q('.voice-title');
        const kickerTitle = q('.voice-kicker strong');
        const trackButtons = isBriefing ? [...document.querySelectorAll('[data-track]')] : [];

        const audio = new Audio();
        audio.preload = 'auto';

        let playingRoundup = supportsRoundup;
        let roundupDuration = Number(root.dataset.duration) || 215;
        let currentIdx = 0;
        let rateIdx = getSavedRateIndex();
        let state = 'idle'; // idle | loading | playing | paused
        let rafId = null;
        let loadGen = 0;
        let isSeeking = false;
        let preloadedIdx = -1;

        // Deterministic monochrome broadcast waveform bars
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
            return tracks[currentIdx] || tracks[0] || null;
        }

        function activeTitle() {
            if (playingRoundup) return showTitle;
            const tr = currentTrack();
            return tr ? tr.title : showTitle;
        }

        function estimatedDuration() {
            if (playingRoundup) return roundupDuration;
            const tr = currentTrack();
            return (tr && Number(tr.duration_seconds)) || 175;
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
                    const isCardActive = !playingRoundup && idx === currentIdx;
                    card.classList.toggle('is-active', isCardActive);
                    card.classList.toggle('is-playing', isCardActive && state === 'playing');
                    if (fill) {
                        fill.style.width = (isCardActive && state !== 'idle') ? (pct * 100).toFixed(1) + '%' : '0%';
                    }
                });
            }

            if (activeController === controller && !stickyBar.hidden) {
                const fill = stickyBar.querySelector('.psg-mini-progress-fill');
                const timeEl = stickyBar.querySelector('.psg-mini-time');
                if (fill) fill.style.width = (pct * 100).toFixed(2) + '%';
                if (timeEl) timeEl.textContent = `${fmtTime(cur)} / ${fmtTime(dur)}`;
            }

            // Gapless prefetch of next story deep-dive when listening to /audio episode queue
            if (isBriefing && !playingRoundup && state === 'playing' && pct >= 0.55 && currentIdx + 1 < tracks.length && preloadedIdx !== currentIdx + 1) {
                preloadedIdx = currentIdx + 1;
                fetchPodcastTrack(tracks[currentIdx + 1].slug, 'full').catch(() => {});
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
                    title: activeTitle(),
                    artist: `PSG Global Media · ${hostsEl?.textContent || 'Podcast Studio'}`,
                    album: playingRoundup ? 'Daily Newsroom Show' : (tr?.category || 'News Podcasts'),
                    artwork: (!playingRoundup && tr?.image) ? [{ src: tr.image, sizes: '512x512', type: 'image/webp' }] : [],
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

            if (kickerTitle && supportsRoundup) {
                kickerTitle.textContent = playingRoundup ? showTitle : 'Story Deep-Dive';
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

            trackButtons.forEach(btn => {
                const idx = Number(btn.dataset.track);
                const isThisPlaying = !playingRoundup && idx === currentIdx && state === 'playing';
                const isThisLoading = !playingRoundup && idx === currentIdx && state === 'loading';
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
            const myGen = ++loadGen;
            const tr = currentTrack();
            const cacheKey = playingRoundup
                ? `roundup|${deskSlug || 'all'}`
                : `story|${tr?.slug || ''}|full`;
            const cached = audioCache.has(cacheKey);

            state = 'loading';
            statusEl.textContent = cached ? '' : (playingRoundup ? 'Tuning into studio show…' : 'Starting studio podcast…');
            syncUI();

            try {
                const payload = playingRoundup
                    ? await fetchRoundupShow(deskSlug)
                    : await fetchPodcastTrack(tr.slug, 'full');
                if (myGen !== loadGen) return;

                if (payload.duration_seconds) {
                    if (playingRoundup) roundupDuration = payload.duration_seconds;
                    else if (tr) tr.duration_seconds = payload.duration_seconds;
                }
                if (hostsEl && payload.hosts) {
                    hostsEl.textContent = playingRoundup
                        ? `${payload.hosts} · Top Stories Round-Up`
                        : `${payload.hosts} · Studio Podcast`;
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
            if (playingRoundup && state === 'playing') {
                pausePlayback();
                return;
            }
            if (!playingRoundup) {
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
            audio.currentTime = Math.max(0, Math.min(audio.duration - 0.1, audio.currentTime + deltaSeconds));
            updateProgressUI();
        }

        function selectTrack(index, autoplay) {
            if (!tracks.length) return;
            const next = Math.max(0, Math.min(tracks.length - 1, index));
            if (!playingRoundup && next === currentIdx && state === 'playing' && autoplay) {
                pausePlayback();
                return;
            }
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
                if (playingRoundup) roundupDuration = audio.duration;
                else if (currentTrack()) currentTrack().duration_seconds = audio.duration;
                updateProgressUI();
            }
        });

        audio.addEventListener('waiting', () => {
            if (state === 'playing') root.classList.add('is-buffering');
        });

        audio.addEventListener('playing', () => {
            root.classList.remove('is-buffering');
        });

        audio.addEventListener('ended', () => {
            stopRaf();
            if (isBriefing && !playingRoundup && currentIdx + 1 < tracks.length) {
                selectTrack(currentIdx + 1, true);
            } else {
                state = 'idle';
                try { audio.currentTime = 0; } catch {}
                syncUI();
            }
        });

        audio.addEventListener('error', () => {
            if (state === 'playing' || state === 'loading') {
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

        root.querySelectorAll('[data-step]').forEach(btn => {
            btn.addEventListener('click', () => {
                if (playingRoundup && tracks.length) {
                    selectTrack(0, state === 'playing');
                } else {
                    selectTrack(currentIdx + (Number(btn.dataset.step) || 0), state === 'playing');
                }
            });
        });

        seekInput.addEventListener('pointerdown', () => { isSeeking = true; });
        seekInput.addEventListener('input', () => {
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
            if (audio.src && Number.isFinite(audio.duration) && audio.duration > 0) {
                audio.currentTime = pct * audio.duration;
                updateProgressUI();
            }
        };
        seekInput.addEventListener('change', finishSeek);
        seekInput.addEventListener('pointerup', finishSeek);
        seekInput.addEventListener('pointercancel', finishSeek);

        if (isBriefing) {
            trackButtons.forEach(btn => {
                btn.addEventListener('click', () => {
                    const idx = Number(btn.dataset.track);
                    if (!Number.isFinite(idx)) return;
                    selectTrack(idx, true);
                    root.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
                });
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

        const controller = { togglePlay, pausePlayback, stopAll, skipBy };
        syncUI();

        // Intent-based prefetch (hover/focus only) so casual readers trigger zero background function calls,
        // while listeners hovering or focusing Play still start instantaneously from Cloudflare R2.
        let prefetched = false;
        const prefetchPrimary = () => {
            if (prefetched) return;
            prefetched = true;
            const req = supportsRoundup
                ? fetchRoundupShow(deskSlug)
                : (tracks[0]?.slug ? fetchPodcastTrack(tracks[0].slug, 'full') : null);
            if (!req) return;
            req.then(payload => {
                if (payload?.duration_seconds) {
                    if (supportsRoundup) roundupDuration = payload.duration_seconds;
                    else if (tracks[0]) tracks[0].duration_seconds = payload.duration_seconds;
                }
                if (hostsEl && payload?.hosts) {
                    hostsEl.textContent = supportsRoundup
                        ? `${payload.hosts} · Top Stories Round-Up`
                        : `${payload.hosts} · Studio Podcast`;
                }
                if (state === 'idle') updateProgressUI();
            }).catch(() => { prefetched = false; });
        };
        root.addEventListener('pointerenter', prefetchPrimary, { once: true });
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
