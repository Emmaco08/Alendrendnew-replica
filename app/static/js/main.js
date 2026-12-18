/**
 * PSG Global Media — Interactive UI, Audio Briefing, Command Search & Motion Controller
 * Handles: sticky header, BBC slide-out drawer, GPU reading progress,
 * editorial scroll reveal & stagger choreography, Command Search (Ctrl+K / /),
 * Monochrome Dark/Light Mode, Daily Audio Headlines Briefing, Article Audio Reader,
 * Back-to-Top button, and flash toasts.
 */

document.addEventListener('DOMContentLoaded', function () {
    const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    /* ---------- 1. Sticky Header Elevation + Floating Back-to-Top ---------- */
    const siteHeader = document.getElementById('psg-header');
    const scrollTopBtn = document.getElementById('psg-scroll-top');
    if (siteHeader || scrollTopBtn) {
        let ticking = false;
        const updateScrollUI = () => {
            const y = window.scrollY || 0;
            if (siteHeader) siteHeader.classList.toggle('is-scrolled', y > 12);
            if (scrollTopBtn) scrollTopBtn.classList.toggle('is-visible', y > 520);
            ticking = false;
        };
        window.addEventListener('scroll', () => {
            if (!ticking) {
                window.requestAnimationFrame(updateScrollUI);
                ticking = true;
            }
        }, { passive: true });
        updateScrollUI();
    }

    if (scrollTopBtn) {
        scrollTopBtn.addEventListener('click', () => {
            window.scrollTo({ top: 0, behavior: prefersReducedMotion ? 'auto' : 'smooth' });
        });
    }

    /* ---------- 2. Monochrome Dark / Light Theme Toggle ---------- */
    const themeToggle = document.getElementById('psg-theme-toggle');
    const themeMeta = document.getElementById('psg-theme-color');
    function applyTheme(mode) {
        const isDark = mode === 'dark';
        if (isDark) {
            document.documentElement.setAttribute('data-theme', 'dark');
            if (themeMeta) themeMeta.setAttribute('content', '#0D0D0D');
        } else {
            document.documentElement.removeAttribute('data-theme');
            if (themeMeta) themeMeta.setAttribute('content', '#ffffff');
        }
        if (themeToggle) {
            themeToggle.setAttribute('aria-pressed', isDark ? 'true' : 'false');
            themeToggle.title = isDark ? 'Switch to light mode' : 'Switch to dark mode';
            themeToggle.setAttribute('aria-label', isDark ? 'Switch to light mode' : 'Switch to dark mode');
        }
    }
    if (themeToggle) {
        const currentDark = document.documentElement.getAttribute('data-theme') === 'dark';
        applyTheme(currentDark);
        themeToggle.addEventListener('click', () => {
            const next = document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
            try { localStorage.setItem('psg_theme', next); } catch (e) {}
            applyTheme(next);
        });
    }

    /* ---------- 3. Accessible BBC Left Slide-Out Accordion Drawer ---------- */
    const mobileMenuBtn = document.getElementById('mobile-menu-btn');
    const mobileDrawer = document.getElementById('psg-mobile-drawer');
    const mobileCloseBtn = document.getElementById('mobile-drawer-close');
    const mobileBackdrop = document.getElementById('mobile-drawer-backdrop');

    function setDrawerOpen(open) {
        if (!mobileDrawer) return;
        if (open && siteHeader) {
            const rect = siteHeader.getBoundingClientRect();
            const topPx = Math.max(54, Math.round(rect.bottom));
            mobileDrawer.style.setProperty('--bbc-drawer-top', topPx + 'px');
        }
        mobileDrawer.classList.toggle('is-open', open);
        mobileDrawer.inert = !open;
        if (open) mobileDrawer.querySelector('input')?.focus();
        else mobileMenuBtn?.focus();
        mobileDrawer.setAttribute('aria-hidden', open ? 'false' : 'true');
        if (mobileMenuBtn) {
            mobileMenuBtn.classList.toggle('is-open', open);
            mobileMenuBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
            mobileMenuBtn.setAttribute('aria-label', open ? 'Close menu' : 'Open menu and search');
        }
        document.body.style.overflow = open ? 'hidden' : '';
    }

    if (mobileMenuBtn && mobileDrawer) {
        mobileMenuBtn.addEventListener('click', () => {
            setDrawerOpen(!mobileDrawer.classList.contains('is-open'));
        });
    }
    if (mobileCloseBtn) mobileCloseBtn.addEventListener('click', () => setDrawerOpen(false));
    if (mobileBackdrop) mobileBackdrop.addEventListener('click', () => setDrawerOpen(false));

    // BBC-style accordion sub-sections inside drawer
    if (mobileDrawer) {
        mobileDrawer.inert = true;
        mobileDrawer.querySelectorAll('.bbc-drawer-acc-toggle').forEach((btn) => {
            btn.addEventListener('click', () => {
                const wrap = btn.closest('.bbc-drawer-acc');
                const sub = wrap ? wrap.querySelector('.bbc-drawer-sublist') : null;
                if (!wrap || !sub) return;
                const willExpand = !wrap.classList.contains('is-expanded');
                wrap.classList.toggle('is-expanded', willExpand);
                sub.hidden = !willExpand;
                btn.setAttribute('aria-expanded', willExpand ? 'true' : 'false');
            });
        });
    }

    /* ---------- 4. Instant BBC Command Search Overlay (/ or Ctrl+K) ---------- */
    const cmdOverlay = document.getElementById('psg-cmd-search');
    const cmdInput = document.getElementById('psg-cmd-input');
    const cmdResults = document.getElementById('psg-cmd-results');
    const initialCmdHtml = cmdResults ? cmdResults.innerHTML : '';
    let cmdTimer = null;
    let cmdAbort = null;

    let restoreFocus;
    function openCmdSearch() {
        if (!cmdOverlay || document.querySelector('dialog[open], .bbc-sub-modal.is-open')) return;
        restoreFocus = mobileDrawer?.classList.contains('is-open') ? mobileMenuBtn : document.activeElement;
        cmdOverlay.inert = false;
        if (mobileDrawer?.classList.contains('is-open')) setDrawerOpen(false);
        cmdOverlay.classList.add('is-open');
        cmdOverlay.setAttribute('aria-hidden', 'false');
        document.body.style.overflow = 'hidden';
        if (cmdInput) {
            setTimeout(() => { cmdInput.focus(); cmdInput.select(); }, 40);
        }
    }

    function closeCmdSearch() {
        if (!cmdOverlay || !cmdOverlay.classList.contains('is-open')) return;
        cmdOverlay.inert = true;
        restoreFocus?.focus();
        cmdOverlay.classList.remove('is-open');
        cmdOverlay.setAttribute('aria-hidden', 'true');
        document.body.style.overflow = '';
    }

    document.querySelectorAll('[data-cmd-open]').forEach((btn) => {
        btn.addEventListener('click', openCmdSearch);
    });
    document.querySelectorAll('[data-cmd-close]').forEach((btn) => {
        btn.addEventListener('click', closeCmdSearch);
    });

    document.addEventListener('keydown', (e) => {
        const tag = (e.target && e.target.tagName) ? e.target.tagName.toLowerCase() : '';
        const isTyping = tag === 'input' || tag === 'textarea' || tag === 'select' || (e.target && e.target.isContentEditable);

        if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
            e.preventDefault();
            if (cmdOverlay && cmdOverlay.classList.contains('is-open')) closeCmdSearch();
            else openCmdSearch();
            return;
        }
        if (e.key === '/' && !isTyping && !e.ctrlKey && !e.metaKey && !e.altKey) {
            if (cmdOverlay) {
                e.preventDefault();
                openCmdSearch();
            }
            return;
        }
        if (e.key === 'Escape') {
            if (cmdOverlay && cmdOverlay.classList.contains('is-open')) closeCmdSearch();
            if (mobileDrawer && mobileDrawer.classList.contains('is-open')) setDrawerOpen(false);
        }
    });

    function esc(str) {
        const d = document.createElement('div');
        d.textContent = String(str || '');
        return d.innerHTML.replaceAll('"', '&quot;').replaceAll("'", '&#39;');
    }

    if (cmdInput && cmdResults) {
        cmdInput.addEventListener('input', () => {
            const q = cmdInput.value.trim();
            if (cmdTimer) clearTimeout(cmdTimer);
            if (q.length < 2) {
                cmdResults.innerHTML = initialCmdHtml;
                return;
            }
            cmdTimer = setTimeout(() => {
                if (cmdAbort) cmdAbort.abort();
                cmdAbort = typeof AbortController !== 'undefined' ? new AbortController() : null;
                cmdResults.innerHTML = '<div class="bbc-cmd-hint">Searching headlines...</div>';
                fetch('/api/search/suggest?q=' + encodeURIComponent(q), cmdAbort ? { signal: cmdAbort.signal } : {})
                    .then((r) => r.json())
                    .then((data) => {
                        const items = Array.isArray(data.results) ? data.results : [];
                        if (!items.length) {
                            cmdResults.innerHTML = `<div class="bbc-cmd-hint">No instant matches for "<strong>${esc(q)}</strong>". Press Enter to search the full archive.</div>`;
                            return;
                        }
                        const listHtml = items.map((item) => `
                            <a href="${esc(item.url)}" class="bbc-cmd-item">
                                ${item.image ? `<img src="${esc(item.image)}" alt="" class="bbc-cmd-thumb" loading="lazy">` : '<span class="bbc-cmd-thumb bbc-cmd-thumb--empty"></span>'}
                                <div class="bbc-cmd-item-body">
                                    <span class="bbc-cmd-item-title">${esc(item.title)}</span>
                                    <span class="bbc-cmd-item-meta">${esc(item.category)}${item.published ? ' &middot; ' + esc(item.published) : ''}</span>
                                </div>
                                <span class="bbc-cmd-arrow" aria-hidden="true">&rsaquo;</span>
                            </a>
                        `).join('');
                        cmdResults.innerHTML = `
                            <div class="bbc-cmd-list">${listHtml}</div>
                            <a href="/search?q=${encodeURIComponent(q)}" class="bbc-cmd-all">View all results for "${esc(q)}" &rsaquo;</a>
                        `;
                    })
                    .catch((err) => {
                        if (err && err.name === 'AbortError') return;
                        cmdResults.innerHTML = '<div class="bbc-cmd-hint">Press Enter to search the archive.</div>';
                    });
            }, 180);
        });
    }

    /* ---------- 5. Daily Audio Headlines Briefing (Homepage Web Speech API) ---------- */
    const briefingBox = document.getElementById('psg-audio-briefing');
    if (briefingBox) {
        let items = [];
        try { items = JSON.parse(briefingBox.getAttribute('data-briefing') || '[]'); } catch (e) {}
        const playBtn = document.getElementById('briefing-play-btn');
        const nextBtn = document.getElementById('briefing-next-btn');
        const speedBtn = document.getElementById('briefing-speed-btn');
        const playLabel = document.getElementById('briefing-play-label');
        const headlineEl = document.getElementById('briefing-headline');
        const counterEl = document.getElementById('briefing-counter');
        const progressEl = document.getElementById('briefing-progress');

        const speeds = [1, 1.25, 1.5];
        let speechId = 0;
        let speedIdx = 0;
        let idx = 0;
        let isPlaying = false;

        const tracks = document.querySelectorAll('[data-track]');
        tracks.forEach(track => track.addEventListener('click', () => {
            const selected = Number(track.dataset.track);
            if (isPlaying && selected === idx) stopBriefing();
            else speakBriefingIndex(selected);
        }));

        function updateBriefingUI() {
            tracks.forEach(track => {
                const active = Number(track.dataset.track) === idx && isPlaying;
                track.setAttribute('aria-pressed', String(active));
                track.textContent = active ? 'Stop' : 'Play';
            });
            if (!items.length) return;
            const cur = items[idx];
            if (headlineEl) {
                headlineEl.textContent = cur.title;
                headlineEl.href = '/article/' + encodeURIComponent(cur.slug);
            }
            if (counterEl) counterEl.textContent = `${idx + 1} / ${items.length}`;
            if (progressEl) progressEl.style.width = `${Math.round(((idx + 1) / items.length) * 100)}%`;
            briefingBox.classList.toggle('is-playing', isPlaying);
            playBtn.setAttribute('aria-label', isPlaying ? 'Stop briefing' : 'Listen to briefing');
            if (playLabel) playLabel.textContent = isPlaying ? 'Stop' : 'Listen';
        }

        function stopBriefing() {
            speechId++;
            isPlaying = false;
            if ('speechSynthesis' in window) window.speechSynthesis.cancel();
            updateBriefingUI();
        }

        function speakBriefingIndex(i) {
            if (!('speechSynthesis' in window)) {
                if (window.psgToast) window.psgToast('Audio briefing is not supported in this browser.');
                return;
            }
            if (!items.length) return;
            const id = ++speechId;
            window.speechSynthesis.cancel();
            idx = ((i % items.length) + items.length) % items.length;
            isPlaying = true;
            updateBriefingUI();

            const item = items[idx];
            const cleanSummary = (item.summary || '').replace(/<[^>]+>/g, '');
            const text = `${item.category}. ${item.title}. ${cleanSummary}`;
            const utt = new SpeechSynthesisUtterance(text);
            utt.rate = speeds[speedIdx];
            utt.lang = 'en-GB';
            utt.onend = () => {
                if (id !== speechId) return;
                if (!isPlaying) return;
                if (idx + 1 < items.length) {
                    speakBriefingIndex(idx + 1);
                } else {
                    isPlaying = false;
                    updateBriefingUI();
                }
            };
            utt.onerror = () => {
                if (id !== speechId) return;
                isPlaying = false;
                updateBriefingUI();
                window.psgToast?.('Audio unavailable. Check your device’s speech settings.');
            };
            window.speechSynthesis.speak(utt);
        }

        if (playBtn) {
            playBtn.addEventListener('click', () => {
                if (isPlaying) stopBriefing();
                else speakBriefingIndex(idx);
            });
        }
        if (nextBtn) {
            nextBtn.addEventListener('click', () => {
                if (isPlaying) speakBriefingIndex(idx + 1);
                else {
                    idx = (idx + 1) % items.length;
                    updateBriefingUI();
                }
            });
        }
        if (speedBtn) {
            speedBtn.addEventListener('click', () => {
                speedIdx = (speedIdx + 1) % speeds.length;
                speedBtn.textContent = speeds[speedIdx] + 'x';
                if (isPlaying) speakBriefingIndex(idx);
            });
        }
        updateBriefingUI();
        window.addEventListener('beforeunload', () => {
            if ('speechSynthesis' in window) window.speechSynthesis.cancel();
        });
    }

    /* ---------- 6. Article "Listen to This Story" Audio Reader ---------- */
    const artAudio = document.getElementById('psg-article-audio');
    if (artAudio) {
        const playBtn = document.getElementById('article-audio-play');
        const labelEl = document.getElementById('article-audio-label');
        const statusEl = document.getElementById('article-audio-status');
        const initialDuration = statusEl.textContent;
        const progressEl = document.getElementById('article-audio-progress');
        const speedBtn = document.getElementById('article-audio-speed');
        const stopBtn = document.getElementById('article-audio-stop');
        const speeds = [1, 1.25, 1.5];
        let speechId = 0;
        let speedIdx = 0;
        let chunks = [];
        let chunkIdx = 0;
        let playing = false;
        let paused = false;

        function buildArticleChunks() {
            const list = [];
            const h1 = document.querySelector('.bbc-article-headline');
            if (h1 && h1.textContent.trim()) list.push(h1.textContent.trim());
            const standfirst = document.querySelector('.bbc-article-standfirst');
            if (standfirst && standfirst.textContent.trim()) list.push(standfirst.textContent.trim());
            document.querySelectorAll('.bbc-article-body :is(.bbc-p, .bbc-h2, .bbc-quote p, .bbc-pullquote p, .bbc-list li)').forEach((el) => {
                const t = el.textContent.trim().replace(/\s+/g, ' ');
                if (t.length > 2) list.push(t);
            });
            return list;
        }

        function updateArtAudioUI() {
            artAudio.classList.toggle('is-playing', playing && !paused);
            if (labelEl) labelEl.textContent = (playing && !paused) ? 'Pause audio' : (paused ? 'Resume audio' : 'Listen to this story');
            playBtn.setAttribute('aria-label', labelEl.textContent);
            if (!playing && !paused) statusEl.textContent = initialDuration;
            if (stopBtn) stopBtn.hidden = !playing && !paused;
            if (progressEl && chunks.length) {
                const pct = playing || paused ? Math.min(100, Math.round(((chunkIdx + 1) / chunks.length) * 100)) : 0;
                progressEl.style.width = pct + '%';
            }
            if (statusEl && (playing || paused) && chunks.length) {
                statusEl.textContent = `Part ${Math.min(chunkIdx + 1, chunks.length)} of ${chunks.length}`;
            }
        }

        function stopArtAudio() {
            speechId++;
            playing = false;
            paused = false;
            chunkIdx = 0;
            if ('speechSynthesis' in window) window.speechSynthesis.cancel();
            if (window.speechSynthesis?.paused) window.speechSynthesis.resume();
            if (progressEl) progressEl.style.width = '0%';
            updateArtAudioUI();
        }

        function speakChunk(i) {
            if (!('speechSynthesis' in window)) {
                if (window.psgToast) window.psgToast('Audio reader is not supported in this browser.');
                return;
            }
            if (!chunks.length) chunks = buildArticleChunks();
            if (!chunks.length) return;
            const id = ++speechId;
            window.speechSynthesis.cancel();
            chunkIdx = i;
            playing = true;
            paused = false;
            updateArtAudioUI();

            const utt = new SpeechSynthesisUtterance(chunks[chunkIdx]);
            utt.rate = speeds[speedIdx];
            utt.lang = 'en-GB';
            utt.onend = () => {
                if (id !== speechId) return;
                if (!playing || paused) return;
                if (chunkIdx + 1 < chunks.length) {
                    speakChunk(chunkIdx + 1);
                } else {
                    stopArtAudio();
                }
            };
            utt.onerror = () => {
                if (id !== speechId) return;
                stopArtAudio();
                statusEl.textContent = 'Audio unavailable';
            };
            window.speechSynthesis.speak(utt);
        }

        if (playBtn) {
            playBtn.addEventListener('click', () => {
                if (!('speechSynthesis' in window)) {
                    if (window.psgToast) window.psgToast('Audio reader is not supported in this browser.');
                    return;
                }
                if (playing && !paused) {
                    paused = true;
                    window.speechSynthesis.pause();
                    updateArtAudioUI();
                } else if (paused) {
                    paused = false;
                    window.speechSynthesis.resume();
                    updateArtAudioUI();
                } else {
                    chunks = buildArticleChunks();
                    speakChunk(0);
                }
            });
        }
        if (stopBtn) stopBtn.addEventListener('click', stopArtAudio);
        if (speedBtn) {
            speedBtn.addEventListener('click', () => {
                speedIdx = (speedIdx + 1) % speeds.length;
                speedBtn.textContent = speeds[speedIdx] + 'x';
                if (playing && !paused) speakChunk(chunkIdx);
            });
        }
        window.addEventListener('beforeunload', () => {
            if ('speechSynthesis' in window) window.speechSynthesis.cancel();
        });
    }

    /* ---------- 7. GPU-Composited Reading Progress Bar ---------- */
    const articleBody = document.getElementById('story-body') || document.querySelector('.prose');
    if (articleBody) {
        const progressBar = document.createElement('div');
        progressBar.id = 'reading-progress';
        progressBar.setAttribute('aria-hidden', 'true');
        document.body.appendChild(progressBar);

        let rTick = false;
        const updateProgress = () => {
            const rect = articleBody.getBoundingClientRect();
            const total = articleBody.offsetHeight - window.innerHeight * 0.65;
            const scrolled = -rect.top + window.innerHeight * 0.25;
            const ratio = total > 0 ? Math.max(0, Math.min(1, scrolled / total)) : 0;
            progressBar.style.transform = `scaleX(${ratio})`;
            rTick = false;
        };

        window.addEventListener('scroll', () => {
            if (!rTick) {
                window.requestAnimationFrame(updateProgress);
                rTick = true;
            }
        }, { passive: true });
        updateProgress();
    }

    /* ---------- 8. Editorial Scroll Reveal & Stagger Choreography ---------- */
    const revealEls = document.querySelectorAll('[data-reveal], [data-stagger]');
    if (revealEls.length > 0) {
        if (prefersReducedMotion || !('IntersectionObserver' in window)) {
            revealEls.forEach((el) => el.classList.add('is-visible'));
        } else {
            const io = new IntersectionObserver((entries, observer) => {
                entries.forEach((entry) => {
                    if (entry.isIntersecting) {
                        entry.target.classList.add('is-visible');
                        observer.unobserve(entry.target);
                    }
                });
            }, { threshold: 0.02, rootMargin: '0px 0px 40px 0px' });

            revealEls.forEach((el) => io.observe(el));
        }
    }

    /* ---------- 9. Smooth Anchor Scroll ---------- */
    document.querySelectorAll('a[href^="#"]').forEach((anchor) => {
        anchor.addEventListener('click', function (e) {
            const href = this.getAttribute('href');
            if (!href || href === '#') return;
            const target = document.querySelector(href);
            if (target) {
                e.preventDefault();
                target.scrollIntoView({ behavior: prefersReducedMotion ? 'auto' : 'smooth', block: 'start' });
            }
        });
    });

    /* ---------- 10. Auto-dismiss Flash Messages ---------- */
    const flashMessages = document.querySelectorAll('.flash-message');
    if (flashMessages.length > 0) {
        setTimeout(() => {
            flashMessages.forEach((el) => {
                el.style.opacity = '0';
                el.style.transform = 'translateX(24px)';
                setTimeout(() => el.remove(), 280);
            });
        }, 5000);
    }

    /* ---------- 11. Monochrome Toast & Native Share Helper ---------- */
    window.psgToast = function (message) {
        const toast = document.createElement('div');
        toast.textContent = message;
        toast.style.cssText = [
            'position:fixed',
            'bottom:1.5rem',
            'left:50%',
            'transform:translateX(-50%) translateY(8px)',
            'background:#000000',
            'color:#FFFFFF',
            'padding:0.7rem 1.25rem',
            'border-radius:0',
            'font-size:0.875rem',
            'font-weight:700',
            'box-shadow:0 12px 28px rgba(0,0,0,0.28)',
            'border:1px solid #3A3C3E',
            'z-index:160',
            'opacity:0',
            'transition:transform 200ms cubic-bezier(0.23,1,0.32,1), opacity 200ms ease'
        ].join(';');
        document.body.appendChild(toast);
        requestAnimationFrame(() => {
            toast.style.opacity = '1';
            toast.style.transform = 'translateX(-50%) translateY(0)';
        });
        setTimeout(() => {
            toast.style.opacity = '0';
            toast.style.transform = 'translateX(-50%) translateY(6px)';
            setTimeout(() => toast.remove(), 220);
        }, 2200);
    };

    const shareButton = document.querySelector('[data-share]');
    if (shareButton && navigator.share) {
        shareButton.addEventListener('click', () => {
            navigator.share({ title: document.title, url: window.location.href }).catch(() => {});
        });
    }

    /* ---------- 12. Lightweight BBC Ad Impression Tracker ---------- */
    const adSlides = document.querySelectorAll('.bbc-ad-slide[data-ad-id]');
    if (adSlides.length > 0 && 'IntersectionObserver' in window) {
        const seenAds = new Set();
        const adIo = new IntersectionObserver((entries, obs) => {
            entries.forEach((entry) => {
                if (!entry.isIntersecting || entry.intersectionRatio < .35) return;
                const adId = entry.target.getAttribute('data-ad-id');
                if (adId && !seenAds.has(adId)) {
                    seenAds.add(adId);
                    obs.unobserve(entry.target);
                    if (navigator.sendBeacon) {
                        navigator.sendBeacon(`/api/ads/${encodeURIComponent(adId)}/impression`);
                    } else {
                        fetch(`/api/ads/${encodeURIComponent(adId)}/impression`, { method: 'POST', keepalive: true }).catch(() => {});
                    }
                }
            });
        }, { threshold: 0.35 });
        adSlides.forEach((el) => adIo.observe(el));
    }
});
