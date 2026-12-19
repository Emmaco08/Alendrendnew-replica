/**
 * PSG Global Media — BBC-Grade Neural Studio Audio Player v2.0
 *
 * Streams natural free neural MP3 narration from /api/audio/article/<slug>
 * (backed by Microsoft Edge Neural Voices & Cloudflare R2 CDN caching),
 * with exact MM:SS live timers, 60fps animated broadcast waveform scrubbing,
 * -15s/+15s skip controls, presenter voice selector, seamless next-track
 * preloading, native OS Media Session controls, and a sticky BBC mini-bar.
 */
(function () {
    'use strict';

    const RATES = [1, 1.25, 1.5, 1.75, 2, 0.8];
    const BAR_COUNT = 72;
    const VOICE_STORAGE_KEY = 'psg_audio_voice';
    const RATE_STORAGE_KEY = 'psg_audio_rate';
    const audioCache = new Map(); // key: `${slug}|${voice}|${mode}` -> { audio_url, duration_seconds }
    let activeController = null;

    function fmtTime(seconds) {
        const s = Math.max(0, Math.floor(Number(seconds) || 0));
        const hrs = Math.floor(s / 3600);
        const mins = Math.floor((s % 3600) / 60);
        const secs = s % 60;
        const pad = n => (n < 10 ? '0' + n : String(n));
        return hrs > 0 ? `${hrs}:${pad(mins)}:${pad(secs)}` : `${mins}:${pad(secs)}`;
    }

    function getSavedVoice(fallback) {
        try {
            return localStorage.getItem(VOICE_STORAGE_KEY) || fallback || 'en-GB-SoniaNeural';
        } catch {
            return fallback || 'en-GB-SoniaNeural';
        }
    }

    function saveVoice(v) {
        try { localStorage.setItem(VOICE_STORAGE_KEY, v); } catch {}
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

    function pickBestBrowserVoice(preferredId) {
        const synth = window.speechSynthesis;
        if (!synth) return null;
        const voices = synth.getVoices() || [];
        if (!voices.length) return null;
        const wantNg = (preferredId || '').startsWith('en-NG');
        const wantMale = /Ryan|Abeo/i.test(preferredId || '');

        const ranked = [
            v => /Neural|Natural|Online/i.test(v.name) && (wantNg ? /en[-_]NG/i.test(v.lang) : /en[-_]GB/i.test(v.lang)),
            v => /Google UK English/i.test(v.name) && (wantMale ? /Male/i.test(v.name) : /Female/i.test(v.name)),
            v => /Google UK English|Microsoft Sonia|Microsoft Ryan|Microsoft Libby|Serena|Daniel|Arthur|Martha/i.test(v.name),
            v => /en[-_]GB/i.test(v.lang) && !/eSpeak/i.test(v.name),
            v => /Samantha|Alex|Karen|Moira|Tessa|Google US English/i.test(v.name),
            v => /^en/i.test(v.lang),
        ];
        for (const test of ranked) {
            const hit = voices.find(test);
            if (hit) return hit;
        }
        return voices[0];
    }

    function createStickyBar() {
        let bar = document.getElementById('psg-sticky-audio');
        if (bar) return bar;
        bar = document.createElement('div');
        bar.id = 'psg-sticky-audio';
        bar.className = 'psg-mini-player';
        bar.hidden = true;
        bar.setAttribute('role', 'region');
        bar.setAttribute('aria-label', 'Now playing audio');
        bar.innerHTML = `
            <div class="psg-mini-progress"><span class="psg-mini-progress-fill"></span></div>
            <div class="psg-mini-inner">
                <button type="button" class="psg-mini-play" aria-label="Pause audio">
                    <svg class="mini-ico-play" width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><path d="M7 4.2L20 12 7 19.8Z"/></svg>
                    <svg class="mini-ico-pause" width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><rect x="6" y="4" width="4.5" height="16" rx="1"/><rect x="13.5" y="4" width="4.5" height="16" rx="1"/></svg>
                </button>
                <div class="psg-mini-meta">
                    <span class="psg-mini-kicker"><span class="voice-eq" aria-hidden="true"><i></i><i></i><i></i></span><span class="psg-mini-label">ON AIR</span></span>
                    <span class="psg-mini-title"></span>
                </div>
                <div class="psg-mini-actions">
                    <span class="psg-mini-time">0:00 / 0:00</span>
                    <button type="button" class="psg-mini-skip" data-mini-seek="-15" aria-label="Rewind 15 seconds">-15s</button>
                    <button type="button" class="psg-mini-skip" data-mini-seek="15" aria-label="Forward 15 seconds">+15s</button>
                    <button type="button" class="psg-mini-close" aria-label="Close mini player" title="Stop audio">&times;</button>
                </div>
            </div>
        `;
        document.body.appendChild(bar);
        return bar;
    }

    function mountVoice(root) {
        const isBriefing = Boolean(root.dataset.briefing);
        let tracks = [];

        if (isBriefing) {
            try {
                tracks = JSON.parse(root.dataset.briefing) || [];
            } catch {
                tracks = [];
            }
        } else if (root.dataset.slug) {
            tracks = [{
                slug: root.dataset.slug,
                title: root.dataset.title || document.querySelector('.bbc-article-headline')?.textContent?.trim() || 'Story Audio',
                category: root.dataset.category || 'News',
                image: root.dataset.image || '',
                duration_seconds: Number(root.dataset.duration) || 90,
                brief_seconds: 35,
            }];
        }

        if (!tracks.length) {
            root.hidden = true;
            return;
        }

        const q = sel => root.querySelector(sel);
        const playBtn = q('.voice-play');
        const stopBtn = q('.voice-stop');
        const speedBtn = q('.voice-speed');
        const voiceSelect = q('.voice-select');
        const barsWrap = q('.voice-bars');
        const playhead = q('.voice-playhead');
        const scrubTip = q('.voice-scrub-tip');
        const seekInput = q('.voice-waveform input[type="range"]');
        const elapsedEl = q('.voice-elapsed');
        const sepEl = q('.voice-sep');
        const totalEl = q('.voice-total');
        const liveBadge = q('.voice-badge-live');
        const statusEl = q('.voice-status');
        const titleLink = q('.voice-title');
        const catEl = q('.voice-cat');
        const coverWrap = q('.voice-cover');
        const coverImg = q('.voice-cover-img');
        const modeButtons = root.querySelectorAll('[data-audio-mode]');
        const trackButtons = isBriefing ? [...document.querySelectorAll('[data-track]')] : [];

        const audio = new Audio();
        audio.preload = 'metadata';

        let currentIdx = 0;
        let mode = root.dataset.mode || (isBriefing ? 'brief' : 'full');
        let voiceId = getSavedVoice(root.dataset.defaultVoice);
        let rateIdx = getSavedRateIndex();
        let state = 'idle'; // idle | loading | playing | paused
        let rafId = null;
        let loadGen = 0;
        let isSeeking = false;
        let preloadedKey = '';
        let fallbackActive = false;
        let fallbackTimer = null;
        let fallbackStartedAt = 0;
        let fallbackElapsedBefore = 0;

        if (voiceSelect && [...voiceSelect.options].some(o => o.value === voiceId)) {
            voiceSelect.value = voiceId;
        } else if (voiceSelect) {
            voiceId = voiceSelect.value;
        }

        // Build deterministic BBC broadcast waveform bars
        const barElements = [];
        for (let i = 0; i < BAR_COUNT; i++) {
            const bar = document.createElement('i');
            const wave = Math.abs(Math.sin(i * 0.42 + 0.6) * 0.55 + Math.cos(i * 0.19) * 0.45);
            const h = Math.round(18 + wave * 78);
            bar.style.setProperty('--bar-h', h + '%');
            bar.style.height = h + '%';
            bar.style.animationDelay = -((i * 7) % 19) * 0.08 + 's';
            barsWrap.appendChild(bar);
            barElements.push(bar);
        }

        // Sticky mini-player wired to this player when scrolled out of view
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
            if (!tr) return 60;
            return mode === 'brief' ? (Number(tr.brief_seconds) || 35) : (Number(tr.duration_seconds) || 90);
        }

        function activeDuration() {
            if (!fallbackActive && Number.isFinite(audio.duration) && audio.duration > 0) {
                return audio.duration;
            }
            return estimatedDuration();
        }

        function activeCurrentTime() {
            if (fallbackActive) {
                const live = state === 'playing' ? ((performance.now() - fallbackStartedAt) / 1000) * RATES[rateIdx] : 0;
                return Math.min(activeDuration(), fallbackElapsedBefore + live);
            }
            return Number.isFinite(audio.currentTime) ? audio.currentTime : 0;
        }

        function syncStickyVisibility() {
            if (activeController !== controller) return;
            const show = !playerVisible && (state === 'playing' || state === 'paused' || state === 'loading');
            stickyBar.hidden = !show;
            stickyBar.classList.toggle('is-playing', state === 'playing');
            if (show) {
                const tr = currentTrack();
                stickyBar.querySelector('.psg-mini-title').textContent = tr.title;
                stickyBar.querySelector('.psg-mini-label').textContent = state === 'loading' ? 'PREPARING' : state === 'playing' ? 'ON AIR' : 'PAUSED';
                const playMini = stickyBar.querySelector('.psg-mini-play');
                playMini.setAttribute('aria-label', state === 'playing' ? 'Pause audio' : 'Resume audio');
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

            // Update waveform fill + glowing playhead + active tip
            const activeIndex = Math.floor(pct * BAR_COUNT);
            for (let i = 0; i < BAR_COUNT; i++) {
                const el = barElements[i];
                const isPlayed = i < activeIndex;
                const isHead = state === 'playing' && Math.abs(i - activeIndex) <= 2;
                el.classList.toggle('played', isPlayed);
                el.classList.toggle('near-head', isHead);
            }
            if (playhead) {
                playhead.style.left = (pct * 100).toFixed(2) + '%';
                playhead.style.opacity = showElapsed ? '1' : '0';
            }

            // Update per-row progress bar on /audio hub
            if (isBriefing) {
                document.querySelectorAll('.audio-ep-card').forEach(card => {
                    const idx = Number(card.dataset.epIndex);
                    const fill = card.querySelector('.audio-ep-progress-fill');
                    const isActive = idx === currentIdx && state !== 'idle';
                    card.classList.toggle('is-active', idx === currentIdx);
                    card.classList.toggle('is-playing', idx === currentIdx && state === 'playing');
                    if (fill) {
                        fill.style.width = isActive ? (pct * 100).toFixed(1) + '%' : '0%';
                    }
                });
            }

            // Sync sticky mini-bar
            if (activeController === controller && !stickyBar.hidden) {
                const fill = stickyBar.querySelector('.psg-mini-progress-fill');
                const timeEl = stickyBar.querySelector('.psg-mini-time');
                if (fill) fill.style.width = (pct * 100).toFixed(2) + '%';
                if (timeEl) timeEl.textContent = `${fmtTime(cur)} / ${fmtTime(dur)}`;
            }

            // Preload next briefing track at 70% for gapless transitions!
            if (isBriefing && state === 'playing' && pct >= 0.7 && currentIdx + 1 < tracks.length) {
                preloadTrack(currentIdx + 1);
            }
        }

        function startRaf() {
            stopRaf();
            const tick = () => {
                updateProgressUI();
                if (state === 'playing') {
                    rafId = requestAnimationFrame(tick);
                }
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
            const voiceLabel = voiceSelect?.selectedOptions?.[0]?.textContent || 'Studio Anchor';
            try {
                navigator.mediaSession.metadata = new MediaMetadata({
                    title: tr.title,
                    artist: `PSG Global Media · ${voiceLabel}`,
                    album: isBriefing ? 'Audio Briefing' : tr.category,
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

        function syncHeaderAndRows() {
            const tr = currentTrack();
            root.classList.toggle('is-playing', state === 'playing');
            root.classList.toggle('is-loading', state === 'loading');
            root.classList.toggle('is-paused', state === 'paused');

            if (liveBadge) liveBadge.hidden = state !== 'playing';
            if (stopBtn) stopBtn.hidden = state === 'idle';

            playBtn.setAttribute(
                'aria-label',
                state === 'loading' ? 'Preparing studio voice' : state === 'playing' ? 'Pause audio' : state === 'paused' ? 'Resume audio' : 'Play audio'
            );
            speedBtn.textContent = RATES[rateIdx] + '×';
            speedBtn.setAttribute('aria-label', `Playback speed ${RATES[rateIdx]}×`);

            if (titleLink && tr) {
                titleLink.textContent = tr.title;
                titleLink.href = '/article/' + encodeURIComponent(tr.slug);
            }
            if (catEl && tr) {
                catEl.textContent = tr.category || 'News';
            }
            if (coverWrap && coverImg && tr) {
                if (tr.image) {
                    coverImg.src = tr.image;
                    coverWrap.hidden = false;
                } else {
                    coverWrap.hidden = true;
                }
            }

            modeButtons.forEach(btn => {
                btn.classList.toggle('is-active', btn.dataset.audioMode === mode);
            });

            trackButtons.forEach(btn => {
                const idx = Number(btn.dataset.track);
                const isThisPlaying = idx === currentIdx && state === 'playing';
                const isThisLoading = idx === currentIdx && state === 'loading';
                btn.setAttribute('aria-pressed', String(isThisPlaying));
                const lbl = btn.querySelector('.ep-btn-label');
                if (lbl) {
                    lbl.textContent = isThisLoading ? 'Loading…' : isThisPlaying ? 'Pause' : 'Listen';
                } else {
                    btn.textContent = isThisLoading ? 'Loading…' : isThisPlaying ? 'Pause' : 'Play';
                }
            });

            updateProgressUI();
            syncStickyVisibility();
            updateMediaSession();
        }

        async function fetchNeuralTrack(tr, vId, m) {
            const cacheKey = `${tr.slug}|${vId}|${m}`;
            if (audioCache.has(cacheKey)) {
                return audioCache.get(cacheKey);
            }
            const url = `/api/audio/article/${encodeURIComponent(tr.slug)}?voice=${encodeURIComponent(vId)}&mode=${encodeURIComponent(m)}`;
            const res = await fetch(url, { headers: { Accept: 'application/json' } });
            const data = await res.json();
            if (!res.ok || !data.ok || !data.audio_url) {
                throw new Error(data.error || 'Neural audio unavailable');
            }
            audioCache.set(cacheKey, data);
            return data;
        }

        function preloadTrack(index) {
            const tr = tracks[index];
            if (!tr) return;
            const key = `${tr.slug}|${voiceId}|${mode}`;
            if (key === preloadedKey || audioCache.has(key)) return;
            preloadedKey = key;
            fetchNeuralTrack(tr, voiceId, mode).catch(() => {});
        }

        function stopFallbackSpeech() {
            fallbackActive = false;
            clearInterval(fallbackTimer);
            fallbackTimer = null;
            try { window.speechSynthesis?.cancel(); } catch {}
        }

        function startFallbackSpeech() {
            const synth = window.speechSynthesis;
            if (!synth || !window.SpeechSynthesisUtterance) {
                state = 'idle';
                statusEl.textContent = 'Audio narration is temporarily unavailable on this device.';
                syncHeaderAndRows();
                return;
            }
            const tr = currentTrack();
            let text = '';
            if (!isBriefing) {
                text = [...document.querySelectorAll('.bbc-article-headline,.bbc-article-standfirst,#story-body :is(.bbc-p,.bbc-h2,.bbc-quote p,.bbc-list li)')]
                    .map(n => n.textContent.trim()).filter(Boolean).join('. ');
            } else {
                text = [tr.title, tr.summary].filter(Boolean).join('. ');
            }
            if (!text) {
                state = 'idle';
                syncHeaderAndRows();
                return;
            }

            stopFallbackSpeech();
            fallbackActive = true;
            fallbackElapsedBefore = 0;
            fallbackStartedAt = performance.now();
            const chunks = text.replace(/\s+/g, ' ').match(/.{1,200}(?:[.!?]\s|\s|$)|\S+/g) || [text];
            const bestVoice = pickBestBrowserVoice(voiceId);
            const myGen = ++loadGen;
            let idx = 0;

            function speakNext() {
                if (myGen !== loadGen || !fallbackActive) return;
                if (idx >= chunks.length) {
                    fallbackActive = false;
                    handleTrackEnded();
                    return;
                }
                const utt = new SpeechSynthesisUtterance(chunks[idx++]);
                if (bestVoice) utt.voice = bestVoice;
                utt.lang = voiceId.startsWith('en-NG') ? 'en-NG' : 'en-GB';
                utt.rate = RATES[rateIdx];
                utt.onend = () => {
                    if (myGen === loadGen && fallbackActive) speakNext();
                };
                utt.onerror = () => {
                    if (myGen === loadGen) {
                        stopAll();
                    }
                };
                synth.speak(utt);
            }

            state = 'playing';
            statusEl.textContent = '';
            syncHeaderAndRows();
            startRaf();
            speakNext();
        }

        function claimExclusive() {
            if (activeController && activeController !== controller) {
                activeController.pausePlayback();
            }
            activeController = controller;
        }

        async function playCurrent(resumeTime = 0) {
            claimExclusive();
            stopFallbackSpeech();
            const tr = currentTrack();
            const myGen = ++loadGen;
            const cacheKey = `${tr.slug}|${voiceId}|${mode}`;
            const cached = audioCache.has(cacheKey);

            state = 'loading';
            statusEl.textContent = cached ? '' : 'Preparing natural studio voice…';
            syncHeaderAndRows();

            try {
                const payload = await fetchNeuralTrack(tr, voiceId, mode);
                if (myGen !== loadGen) return;

                if (payload.duration_seconds) {
                    if (mode === 'brief') tr.brief_seconds = payload.duration_seconds;
                    else tr.duration_seconds = payload.duration_seconds;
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
                syncHeaderAndRows();
                startRaf();
            } catch (err) {
                if (myGen !== loadGen) return;
                // Seamless fallback to best available device voice if neural endpoint fails
                startFallbackSpeech();
            }
        }

        function pausePlayback() {
            loadGen++;
            stopRaf();
            if (fallbackActive) {
                fallbackElapsedBefore = activeCurrentTime();
                try { window.speechSynthesis?.pause(); } catch {}
            } else {
                audio.pause();
            }
            if (state === 'playing' || state === 'loading') {
                state = 'paused';
                statusEl.textContent = '';
                syncHeaderAndRows();
            }
        }

        function resumePlayback() {
            claimExclusive();
            if (fallbackActive && window.speechSynthesis?.paused) {
                fallbackStartedAt = performance.now();
                window.speechSynthesis.resume();
                state = 'playing';
                syncHeaderAndRows();
                startRaf();
                return;
            }
            if (!fallbackActive && audio.src && audio.readyState >= 1) {
                audio.playbackRate = RATES[rateIdx];
                audio.play().then(() => {
                    state = 'playing';
                    syncHeaderAndRows();
                    startRaf();
                }).catch(() => playCurrent(audio.currentTime || 0));
                return;
            }
            playCurrent(0);
        }

        function stopAll() {
            loadGen++;
            stopRaf();
            stopFallbackSpeech();
            audio.pause();
            try { audio.currentTime = 0; } catch {}
            state = 'idle';
            statusEl.textContent = '';
            if (activeController === controller) {
                stickyBar.hidden = true;
            }
            syncHeaderAndRows();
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

        function skipBy(deltaSeconds) {
            if (fallbackActive) return;
            const dur = activeDuration();
            if (audio.src && audio.readyState >= 1 && dur > 0) {
                const next = Math.max(0, Math.min(dur - 0.3, (audio.currentTime || 0) + deltaSeconds));
                audio.currentTime = next;
                updateProgressUI();
            }
        }

        function selectTrack(index, autoplay = true) {
            if (!tracks.length) return;
            currentIdx = (index + tracks.length) % tracks.length;
            stopFallbackSpeech();
            audio.pause();
            try { audio.currentTime = 0; } catch {}
            if (autoplay) {
                playCurrent(0);
            } else {
                state = 'idle';
                syncHeaderAndRows();
            }
        }

        function handleTrackEnded() {
            stopRaf();
            if (isBriefing && currentIdx + 1 < tracks.length) {
                selectTrack(currentIdx + 1, true);
            } else {
                stopAll();
            }
        }

        // Audio element lifecycle hooks
        audio.addEventListener('loadedmetadata', () => updateProgressUI());
        audio.addEventListener('timeupdate', () => {
            if (state !== 'playing') updateProgressUI();
        });
        audio.addEventListener('ended', handleTrackEnded);
        audio.addEventListener('error', () => {
            if (state === 'playing' || state === 'loading') {
                startFallbackSpeech();
            }
        });

        // Controls wiring
        playBtn.addEventListener('click', togglePlay);
        if (stopBtn) stopBtn.addEventListener('click', stopAll);

        speedBtn.addEventListener('click', () => {
            rateIdx = (rateIdx + 1) % RATES.length;
            saveRateIndex(rateIdx);
            if (!fallbackActive) {
                audio.playbackRate = RATES[rateIdx];
            }
            syncHeaderAndRows();
        });

        if (voiceSelect) {
            voiceSelect.addEventListener('change', () => {
                voiceId = voiceSelect.value;
                saveVoice(voiceId);
                // Sync other voice selectors on page
                document.querySelectorAll('.voice-select').forEach(sel => {
                    if (sel !== voiceSelect) sel.value = voiceId;
                });
                const resumeAt = (!fallbackActive && Number.isFinite(audio.currentTime)) ? audio.currentTime : 0;
                const wasPlaying = state === 'playing' || state === 'loading';
                if (wasPlaying) {
                    playCurrent(resumeAt);
                } else {
                    stopAll();
                }
            });
        }

        root.querySelectorAll('[data-seek]').forEach(btn => {
            btn.addEventListener('click', () => skipBy(Number(btn.dataset.seek)));
        });

        root.querySelectorAll('[data-step]').forEach(btn => {
            btn.addEventListener('click', () => selectTrack(currentIdx + Number(btn.dataset.step), state === 'playing' || state === 'loading'));
        });

        modeButtons.forEach(btn => {
            btn.addEventListener('click', () => {
                const nextMode = btn.dataset.audioMode;
                if (!nextMode || nextMode === mode) return;
                mode = nextMode;
                const wasPlaying = state === 'playing' || state === 'loading';
                // Update episode duration badges on /audio hub
                document.querySelectorAll('[data-dur-full]').forEach(el => {
                    el.textContent = mode === 'brief' ? el.dataset.durBrief : el.dataset.durFull;
                });
                if (wasPlaying) {
                    playCurrent(0);
                } else {
                    stopAll();
                }
            });
        });

        // Interactive waveform scrubbing with live time tooltip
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
            if (!fallbackActive && audio.src && audio.readyState >= 1) {
                audio.currentTime = pct * activeDuration();
                updateProgressUI();
            } else if (state === 'idle') {
                playCurrent(pct * activeDuration());
            }
        });

        seekInput.addEventListener('pointerleave', () => {
            if (!isSeeking && scrubTip) scrubTip.hidden = true;
        });

        // Track list buttons on /audio hub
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

        // "Play Full Briefing" hero CTA button on /audio hub
        const playAllBtn = document.getElementById('audio-play-all-btn');
        if (playAllBtn && isBriefing) {
            playAllBtn.addEventListener('click', () => {
                selectTrack(0, true);
                root.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
            });
        }

        const controller = {
            togglePlay,
            pausePlayback,
            skipBy,
            stopAll,
        };

        // Wire sticky bar buttons once globally
        if (!stickyBar.dataset.bound) {
            stickyBar.dataset.bound = '1';
            stickyBar.querySelector('.psg-mini-play').addEventListener('click', () => activeController?.togglePlay());
            stickyBar.querySelector('.psg-mini-close').addEventListener('click', () => activeController?.stopAll());
            stickyBar.querySelectorAll('[data-mini-seek]').forEach(btn => {
                btn.addEventListener('click', () => activeController?.skipBy(Number(btn.dataset.miniSeek)));
            });
        }

        window.addEventListener('pagehide', () => {
            stopFallbackSpeech();
            audio.pause();
        });

        syncHeaderAndRows();
    }

    document.querySelectorAll('.voice').forEach(mountVoice);
})();
