/**
 * PSG Global Media — Interactive UI & Motion Controller
 * Handles: mobile drawer, header elevation, GPU reading progress,
 * scroll reveal stagger, hero swipe & arrows, flash toasts.
 */

document.addEventListener('DOMContentLoaded', function () {
    const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    /* ---------- 1. Sticky Header Elevation on Scroll ---------- */
    const siteHeader = document.getElementById('psg-header');
    if (siteHeader) {
        let ticking = false;
        const updateHeader = () => {
            siteHeader.classList.toggle('is-scrolled', window.scrollY > 12);
            ticking = false;
        };
        window.addEventListener('scroll', () => {
            if (!ticking) {
                window.requestAnimationFrame(updateHeader);
                ticking = true;
            }
        }, { passive: true });
        updateHeader();
    }

    /* ---------- 2. Accessible Mobile Slide-Over Drawer ---------- */
    const mobileMenuBtn = document.getElementById('mobile-menu-btn');
    const mobileDrawer = document.getElementById('psg-mobile-drawer');
    const mobileCloseBtn = document.getElementById('mobile-drawer-close');
    const mobileBackdrop = document.getElementById('mobile-drawer-backdrop');

    function setDrawerOpen(open) {
        if (!mobileDrawer) return;
        mobileDrawer.classList.toggle('is-open', open);
        mobileDrawer.setAttribute('aria-hidden', open ? 'false' : 'true');
        if (mobileMenuBtn) {
            mobileMenuBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
        }
        document.body.style.overflow = open ? 'hidden' : '';
    }

    if (mobileMenuBtn && mobileDrawer) {
        mobileMenuBtn.addEventListener('click', () => setDrawerOpen(true));
    }
    if (mobileCloseBtn) {
        mobileCloseBtn.addEventListener('click', () => setDrawerOpen(false));
    }
    if (mobileBackdrop) {
        mobileBackdrop.addEventListener('click', () => setDrawerOpen(false));
    }
    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape' && mobileDrawer && mobileDrawer.classList.contains('is-open')) {
            setDrawerOpen(false);
        }
    });

    /* ---------- 3. GPU-Composited Reading Progress Bar ---------- */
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

    /* ---------- 4. Scroll Reveal & Stagger Observer ---------- */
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
            }, { threshold: 0.08, rootMargin: '0px 0px -30px 0px' });

            revealEls.forEach((el) => io.observe(el));
        }
    }

    /* ---------- 5. Smooth Anchor Scroll ---------- */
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

    /* ---------- 6. Auto-dismiss Flash Messages (Single Clean Handler) ---------- */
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

    /* ---------- 7. Native Share & Toast Helper ---------- */
    window.psgToast = function (message) {
        const toast = document.createElement('div');
        toast.textContent = message;
        toast.style.cssText = [
            'position:fixed',
            'bottom:1.5rem',
            'left:50%',
            'transform:translateX(-50%) translateY(8px)',
            'background:#071944',
            'color:#FFFFFF',
            'padding:0.7rem 1.25rem',
            'border-radius:999px',
            'font-size:0.875rem',
            'font-weight:700',
            'box-shadow:0 12px 28px rgba(3,14,41,0.28)',
            'border:1px solid rgba(251,146,60,0.45)',
            'z-index:140',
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
});
