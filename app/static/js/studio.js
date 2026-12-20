(() => {
    const page = document.body.dataset.studioPage;
    const sidebar = document.getElementById('studio-filter');
    sidebar.oninput = () => {
        const term = sidebar.value.trim().toLowerCase();
        document.querySelectorAll('.nr-nav-link').forEach(link => {
            link.hidden = !link.textContent.toLowerCase().includes(term);
        });
        document.querySelectorAll('.nr-nav-group').forEach(group => group.hidden = Boolean(term));
    };
    const comments = document.getElementById('filter-comments');
    if (comments) comments.oninput = () => {
        document.querySelectorAll('.moderation-item').forEach(item => {
            item.hidden = !item.textContent.toLowerCase().includes(comments.value.trim().toLowerCase());
        });
    };
    const jump = document.getElementById('settings-jump');
    if (jump) {
        document.querySelectorAll('.nr-settings-section').forEach((section, i) => {
            section.id ||= 'settings-' + i;
            const link = document.createElement('a');
            link.href = '#' + section.id;
            link.textContent = section.querySelector('h2').textContent;
            jump.append(link);
        });
    }
    const banner = document.querySelector('#ad-live-preview-img');
    if (banner) {
        const pick = document.getElementById('recommend-slot');
        banner.onload = () => {
            const ratio = banner.naturalWidth / banner.naturalHeight;
            const [position, hint] = ratio < .85 ? ['popup','portrait popup'] :
                ratio < 1.35 ? ['sidebar','sidebar'] : ratio < 3 ? ['article_inline','in-story slot'] : ['header','leaderboard'];
            pick.hidden = false;
            pick.textContent = banner.naturalWidth + ' × ' + banner.naturalHeight + ' · Use recommended ' + hint;
            pick.onclick = () => {
                pick.closest('form').querySelector('[name=position]').value = position;
                pick.textContent = 'Selected ' + hint;
            };
        };
        banner.onerror = () => pick.hidden = true;
    }

    // Only include tools that are present for this role, screen size and page state.
    const editor = [
        ['#story-title', 'Start with the headline', 'Name the people or place involved and say what changed. The subtitle can add context.'],
        ['.ed-add-dock', 'Build your story', 'Add a paragraph, image or quote. To cite a source, select the words in a paragraph and press Ctrl or Command + K.'],
        ['.ed-mobile-insp-btn, #suggest-fields', 'Use the inspector', 'After 25 words, the AI assistant can suggest a summary, tags and a desk. It fills empty fields only. Check suggestions before saving.'],
        ['.ed-studio-actions', 'Save or send for review', 'Save your work or submit it to an editor. Check the story status first. Saving a published story changes the live page.']
    ];
    const guides = {
        dashboard: [
            ['#nr-menu-toggle, #studio-filter', 'Find your way around', 'Use the Studio menu to switch tools. Type a name in Find a tool to narrow the list.'],
            ['.nr-topbar a[href*="/articles/new"]', 'Start a story', 'Open a blank draft here. You can add photos, cite sources and send the story for review.'],
            ['.desk-totals a:first-child', 'Check the review queue', 'Open this count to find stories waiting for an editor. The other counts take you to drafts and published stories.'],
            ['.desk-filter', 'Pick up where you left off', 'Type a headline or author to filter recent stories, then open a story to edit it.']
        ],
        articles: [
            ['.nr-tabs', 'Choose a queue', 'Switch between drafts, stories in review and published work. Each count shows how many stories are in that queue.'],
            ['.nr-filter-bar input[name=search]', 'Find a story', 'Search by headline and use the desk filter to narrow the results.'],
            ['#bulk-action-select', 'Update several stories', 'Select rows first, then choose an action. Check the selection carefully before applying it.']
        ],
        new_article: editor, edit_article: editor,
        frontpage_curator: [
            ['.nr-card-head', 'Choose the lead', 'The hero pool supplies the main stories on the homepage. Review the current selection before adding another lead.'],
            ['form:has([value=spotlight]) button', 'Highlight a story', 'Use Spotlight to feature a story in the spotlight band. Select it again to remove that placement.'],
            ['form:has([value=breaking]) button', 'Send a breaking alert', 'Reserve this for urgent news. A new alert appears in the breaking strip for six hours. You can end it early.'],
            ['.nr-topbar-right a[target]', 'Check the live layout', 'Open the homepage in another tab to verify the lead story, spotlight and alerts.']
        ],
        ai_newsroom: [
            ['#schedule-clock-card', 'Check automation', 'See whether the schedule is running and when the next batch is due. Check this before starting a manual run.'],
            ['#mission-count', 'Choose the batch size', 'Start with one story so you can check the sources and writing before requesting more.'],
            ['#mission-region', 'Choose your coverage', 'Set the balance between Nigerian and international reporting. Use the source filter for a specific publication.'],
            ['#mission-launch-btn', 'Review before publishing', 'Open the batch options and choose draft mode to check facts, links and images before publication.']
        ],
        comments: [
            ['.nr-tabs', 'Open the review queue', 'Check pending comments for context. Clean comments can appear automatically.'],
            ['#filter-comments', 'Narrow the conversation', 'Type a word or name to filter the comments on this page. Clear it to see the list again.'],
            ['.moderation-actions', 'Make a decision', 'Approve a comment to make it visible. Delete only when you are sure it should be removed.']
        ],
        subscribers: [
            ['.evening-panel [name=hour]', 'Schedule the evening edition', 'Pick a Lagos delivery time, enable evening sending and save. The next scheduled check after that time starts the mailing.'],
            ['.delivery-log summary', 'Review email activity', 'Expand this section to check sends and estimated opens. Some email apps block or preload images.'],
            ['#blast-subject', 'Write a briefing', 'Give the email a clear subject and introduce the leading story.'],
            ['#blast-test-email', 'Send yourself a preview', 'Use your own address for a test. Check mobile spacing and links before sending to subscribers.']
        ],
        site_settings: [
            ['#settings-jump', 'Jump to a section', 'Use these shortcuts to reach branding, contact details and service settings. Scroll the row for more options.'],
            ['#site_name', 'Set the publication name', 'Use the public name readers should see on the site.'],
            ['.nr-topbar [form=site-settings-form], .nr-settings-sticky-save button', 'Save your changes', 'This saves the entire form. Review changes in each section before applying them to the live site.'],
            ['[data-tours-reset]', 'See the tours again', 'This restarts your guides across the Studio. Each guide appears once when you visit its page.']
        ],
        analytics: [
            ['.nr-kpi', 'Check readership', 'Compare the seven-day and thirty-day totals to understand recent traffic.'],
            ['.audience-panel .nr-card-head', 'See how people read', 'Compare phone, tablet and desktop views to decide which layouts to check first.'],
            ['.nr-topbar-right .nr-btn', 'Export the catalog', 'Download the article catalog as a CSV for your own analysis.']
        ],
        manage_ads: [
            ['.nr-content [name=title]', 'Name the campaign', 'Use the advertiser and campaign dates so the team can find this placement later.'],
            ['#ad-image-url', 'Add the artwork', 'Upload an image or paste its URL. Check the recommended placement and preview the mobile version.'],
            ['.nr-content [name=position]', 'Choose where it appears', 'Match the placement to the artwork. Check the destination link and campaign dates before activation.']
        ],
        media_library: [
            ['#media-dropzone', 'Upload media', 'Choose files or drop them here. Check you have permission to publish each image.'],
            ['.nr-content [name=search]', 'Reuse an image', 'Search the library before uploading another copy. Use the editor to add a credit and description.']
        ],
        users: [
            ['#invite-generator-card [name=email]', 'Invite a colleague', 'Use their own email address. They will verify it and accept their invitation.'],
            ['#invite-generator-card [name=role]', 'Choose their permissions', 'Give each colleague only the access they need. Check the role and address before sending.'],
            ['.nr-filter-bar [name=search]', 'Find a team member', 'Search existing accounts to review a colleague’s access or profile.']
        ],
        manage_categories: [
            ['#cat-name', 'Name a news desk', 'Choose a short label that readers will recognise in navigation.'],
            ['#cat-slug', 'Check the address', 'The slug forms part of the public desk link. Use lowercase words separated by hyphens.'],
            ['#cat-desc', 'Describe the coverage', 'Explain which stories belong in this desk before saving it.']
        ],
        profile: [
            ['#portrait-file', 'Choose a byline photo', 'Upload a clear portrait that will remain recognisable at small sizes.'],
            ['.nr-content [name=name]', 'Check your public name', 'Use the name readers should see on your stories.'],
            ['.nr-content [name=bio]', 'Introduce yourself', 'Mention your reporting beat and experience, then save your profile.']
        ]
    };
    async function mark(key) {
        const response = await fetch('/admin/tours/' + key, {
            method:'POST', keepalive:true, headers:{'X-CSRFToken':document.querySelector('meta[name=studio-csrf]').content}
        });
        if (!response.ok || !(await response.json()).ok) throw new Error();
    }
    function showGuide() {
        if (!guides[page] || document.querySelector('dialog[open]')) return;
        const visible = selector => [...document.querySelectorAll(selector)].find(el => {
            const box = el.getBoundingClientRect();
            return box.width && box.height && el.getClientRects().length && box.right > 0 && box.left < innerWidth &&
                !el.closest('[inert]') && getComputedStyle(el).visibility === 'visible';
        });
        const steps = guides[page].filter(([selector]) => visible(selector));
        if (!steps.length) return;
        const panel = document.createElement('dialog');
        panel.className = 'studio-guide';
        panel.setAttribute('aria-labelledby', 'guide-title');
        panel.setAttribute('aria-describedby', 'guide-copy');
        panel.innerHTML = `
            <div class="tour-light"></div>
            <section class="tour-card">
                <div class="tour-body">
                    <header><span>Studio tour</span><button type="button" data-skip>Skip tour</button></header>
                    <div aria-live="polite" aria-atomic="true">
                        <h2 id="guide-title"></h2>
                        <p id="guide-copy"></p>
                    </div>
                    <footer>
                        <div class="tour-meter"><span></span><i></i></div>
                        <button type="button" data-back>Back</button>
                        <button type="button" data-next autofocus>Next</button>
                    </footer>
                </div>
            </section>`;
        const q = selector => panel.querySelector(selector);
        const card = q('.tour-card'), light = q('.tour-light'), body = q('.tour-body');
        const next = q('[data-next]'), back = q('[data-back]');
        const original = window.scrollY;
        const reduced = matchMedia('(prefers-reduced-motion:reduce)');
        let index = 0, frame, target;
        const clamp = (v, min, max) => Math.max(min, Math.min(max, v));
        function position() {
            if (!panel.open) return;
            const width = panel.clientWidth, height = panel.clientHeight;
            const r = target.getBoundingClientRect();
            const x = Math.max(5, r.left - 5), y = Math.max(5, r.top - 5);
            const right = Math.min(width - 5, r.right + 5), bottom = Math.min(height - 5, r.bottom + 5);
            Object.assign(light.style, {left:x+'px', top:y+'px', width:right-x+'px', height:bottom-y+'px'});
            const w = card.offsetWidth;
            const side = width - right > w + 32 ? 'right' : x > w + 32 ? 'left' : '';
            const below = height - bottom >= y;
            body.style.maxHeight = (side ? height - 24 : Math.max(height - bottom, y) - 30) + 'px';
            const h = card.offsetHeight;
            const cx = (x + right) / 2, cy = (y + bottom) / 2;
            const left = side ? (side === 'right' ? right + 17 : x - w - 17) : clamp(cx - w/2, 12, width - w - 12);
            const top = side ? clamp(cy - h/2, 12, height - h - 12) : below ? bottom + 17 : y - h - 17;
            card.dataset.side = side || (below ? 'below' : 'above');
            card.style.left = left + 'px';
            card.style.top = top + 'px';
            card.style.setProperty('--tip', (side ? clamp(cy-top, 20, h-20) : clamp(cx-left, 20, w-20)) + 'px');
        }
        function display() {
            const [selector, title, text] = steps[index];
            target = visible(selector);
            if (!target) return panel.close();
            q('h2').textContent = title;
            q('p').textContent = text;
            q('.tour-meter span').textContent = (index+1) + ' of ' + steps.length;
            q('.tour-meter i').style.setProperty('--progress', (index+1)/steps.length);
            back.hidden = index === 0;
            next.textContent = index === steps.length - 1 ? 'Finish' : 'Next';
            const box = target.getBoundingClientRect();
            const bar = document.querySelector('.nr-topbar');
            const inset = bar.contains(target) ? 0 : bar.getBoundingClientRect().bottom;
            if (box.top < inset+6 || box.bottom > panel.clientHeight-12) {
                target.scrollIntoView({block:'center', inline:'nearest', behavior:'instant'});
            }
            body.scrollTop = 0;
            position();
            if (!reduced.matches) body.animate([{opacity:.4,transform:'translateY(4px)'},{opacity:1,transform:'none'}],{duration:190});
            if (!panel.contains(document.activeElement) || document.activeElement === panel || back.hidden) {
                next.focus({preventScroll:true});
            }
        }
        const resize = () => {
            cancelAnimationFrame(frame);
            frame = requestAnimationFrame(display);
        };
        const observer = new ResizeObserver(position);
        q('[data-skip]').onclick = () => panel.close();
        back.onclick = () => { if (index) { index--; display(); } };
        next.onclick = () => {
            if (index === steps.length - 1) return panel.close();
            index++;
            display();
        };
        panel.onkeydown = event => {
            panel.classList.add('tour-keyboard');
            event.stopPropagation();
            if (event.key === 'ArrowLeft') back.click();
            if (event.key === 'ArrowRight') next.click();
        };
        panel.onpointerdown = () => panel.classList.remove('tour-keyboard');
        panel.onclose = () => {
            window.removeEventListener('resize', resize);
            cancelAnimationFrame(frame);
            observer.disconnect();
            document.documentElement.classList.remove('tour-open');
            panel.remove();
            window.scrollTo({top:original,behavior:'instant'});
            mark(page).catch(() => window.nrToast('Could not save tour progress.'));
        };
        document.body.append(panel);
        document.documentElement.classList.add('tour-open');
        panel.showModal();
        display();
        observer.observe(body);
        observer.observe(document.querySelector('.nr-main'));
        window.addEventListener('resize', resize);
        requestAnimationFrame(() => panel.classList.add('tour-ready'));
    }
    if (document.body.dataset.tour === 'yes') showGuide();
    document.querySelector('[data-tours-reset]')?.addEventListener('click', async () => {
        try {
            await mark('reset');
            showGuide();
        } catch {
            window.nrToast('Could not reset page tours.');
        }
    });
})();
