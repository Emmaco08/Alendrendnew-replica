(() => {
    const page = document.body.dataset.studioPage;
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
    // A fourth value opens the named Inspector or AI Desk pane during that step.
    const editor = [
        ['.ed-type-switch', 'Choose the story format', 'Use News for a factual report. Choose Feature, Analysis or Opinion when the piece calls for a different treatment.'],
        ['.nr-topbar [onclick*=WirePaste]', 'Bring in existing copy', 'Smart Paste can turn text you already have into editable blocks. Check the formatting and verify the source before using it.'],
        ['#story-title', 'Write the headline', 'Lead with the most important development. Name the person or place and explain what changed.'],
        ['#story-subtitle', 'Add context', 'Give readers one detail that explains why the story matters. Avoid repeating the headline.'],
        ['.ed-block-bar', 'Edit a paragraph', 'Use the toolbar to format selected text. The arrows move the entire block up or down.'],
        ['[title="Insert Link"]', 'Link to a source', 'Select the words to link, then choose Link or press Ctrl or Command + K. Paste the source address and check the link text.'],
        ['.ed-add-dock [onclick*=heading]', 'Break up a long report', 'Add a subheading where the focus changes. Place related paragraphs under it.'],
        ['.ed-add-dock [onclick*=image]', 'Add an image in the story', 'Insert a photo beside the reporting it illustrates. Include a caption, a credit and a description for screen readers.'],
        ['.ed-add-dock [onclick*=quote]', 'Quote a speaker', 'Use Quote for exact words and identify the speaker. A pullquote highlights a line already in the story.'],
        ['.ed-mobile-insp-btn', 'Open the inspector', 'The next steps open the Inspector for you. This is where you prepare the story for publication.'],
        ['#suggest-fields', 'Get writing assistance', 'After 25 words, ask the assistant for suggestions. It only fills empty fields. Check the result or undo the suggestions.', 'insp-publish'],
        ['#category_id', 'Assign a news desk', 'Choose the section readers will visit for this story. Check the desk even if the assistant selected it.', 'insp-publish'],
        ['label:has([name=is_featured])', 'Choose homepage placement', 'Featured stories enter the lead pool. Use the editor’s pick option to highlight a story in Spotlight.', 'insp-publish'],
        ['label:has(#is-breaking-toggle)', 'Set an urgent alert', 'Only enable Breaking for urgent developments. Set a duration so the alert expires when the news is no longer fresh.', 'insp-publish'],
        ['#featured-dropzone', 'Set a cover photo', 'Choose the main image for the story and its homepage card. Check that the subject remains visible in a wide crop.', 'insp-publish'],
        ['#featured-image-alt', 'Describe the image', 'Write what a reader needs to know about the scene. Use the separate caption and credit fields for context and ownership.', 'insp-publish'],
        ['#ai_summary', 'Write the short brief', 'In SEO & Brief, summarise the central fact in plain language. Check names, figures and dates against the report.', 'insp-seo'],
        ['#ai_bullets', 'Prepare At a glance', 'Put each key fact on its own line. Choose distinct details that readers can scan quickly.', 'insp-seo'],
        ['#ai_tags', 'Set topic tags', 'Separate topics with commas. Use consistent spellings for names, locations and organisations.', 'insp-seo'],
        ['[data-insp=insp-revisions]', 'Review previous versions', 'Saved edits appear here. Compare the date and editor before restoring an earlier version. A new draft starts with no history.', 'insp-revisions'],
        ['#readiness-list', 'Run a final check', 'Check which items are still missing. The checklist covers structure, so verify the reporting and permissions separately.', 'insp-publish'],
        ['#publish_at', 'Schedule a release', 'Choose a future date and time in UTC. Lagos is one hour ahead. Use Schedule Story only when the copy is ready.', 'insp-publish'],
        ['.nr-topbar [onclick*=Preview]', 'Preview before release', 'Check the order of blocks, the cover, links and image captions. Close the preview to make corrections.'],
        ['.ed-studio-actions [onclick*=save]', 'Save your work', 'A draft stays private. Check the current status first because saving a published story updates the live page.'],
        ['.ed-studio-actions [onclick*=review]', 'Hand off for review', 'Submit the story to the editorial queue when another editor should check it.'],
        ['.ed-studio-actions [onclick*=publish]:last-child', 'Publish when approved', 'This action makes the story public. Check the final headline, desk and image, then open the live story after publishing.']
    ];
    const guides = {
        dashboard: [
            ['#nr-menu-toggle, .nr-nav', 'Find your way around', 'Use the Studio menu to switch between Editorial, Audience and Settings tools.'],
            ['.nr-topbar a[href*="/articles/new"]', 'Start a story', 'Open a blank draft here. You can add photos, cite sources and send the story for review.'],
            ['.desk-totals a:first-child', 'Check the review queue', 'Open this count to find stories waiting for an editor. The other counts take you to drafts and published stories.'],
            ['.desk-filter', 'Pick up where you left off', 'Type a headline or author to filter recent stories, then open a story to edit it.'],
            [".desk-totals a:nth-child(2)", "Resume a draft", "Open the draft queue to continue unfinished work without publishing it."],
            [".desk-mast a", "Curate the homepage", "Go to the placement desk to choose a lead, pin a spotlight or manage a breaking alert."],
            ["#recent-stories tr:first-child a", "Open a recent story", "Select the headline to check the latest copy and its publication status."],
            [".nr-topbar-right [name=search]", "Search beyond this list", "Search the wider story catalog when the article you need is no longer in the recent list."]
        ],
        articles: [
            ['.nr-tabs', 'Choose a queue', 'Switch between drafts, stories in review and published work. Each count shows how many stories are in that queue.'],
            ['.nr-filter-bar input[name=search]', 'Find a story', 'Search by headline and use the desk filter to narrow the results.'],
            ['#bulk-action-select', 'Update several stories', 'Select rows first, then choose an action. Check the selection carefully before applying it.'],
            [".nr-filter-bar [name=category]", "Narrow by desk", "Choose a single section to focus your review on one news desk."],
            [".nr-filter-bar [name=author]", "Find an author’s work", "Combine an author with a desk or status to check assignments for a colleague."],
            [".nr-content a[href$=\"/edit\"]", "Open the editor", "Follow the story link to update the text, review its history or prepare a correction."],
            [".nr-topbar a[href*=\"/articles/new\"]", "Write a new story", "Open a blank article. The editor has its own guide for writing, images, SEO and publishing."]
        ],
        new_article: editor, edit_article: editor,
        frontpage_curator: [
            ['.nr-card-head', 'Choose the lead', 'The hero pool supplies the main stories on the homepage. Review the current selection before adding another lead.'],
            ['form:has([value=spotlight]) button', 'Highlight a story', 'Use Spotlight to feature a story in the spotlight band. Select it again to remove that placement.'],
            ['form:has([value=breaking]) button', 'Send a breaking alert', 'Reserve this for urgent news. A new alert appears in the breaking strip for six hours. You can end it early.'],
            ['.nr-topbar-right a[target]', 'Check the live layout', 'Open the homepage in another tab to verify the lead story, spotlight and alerts.'],
            ["form:has([value=featured]) button", "Manage featured stories", "Use the placement control on a published story to add or remove it from the hero pool."],
            [".nr-content a[href$=\"/edit\"]", "Correct the source story", "Open the original article to change its headline or cover. The new copy follows it across placements."],
            [".nr-topbar a[href*=\"/articles/new\"]", "Fill a gap in coverage", "Create a story here. Once published, it can be placed on the front page."]
        ],
        ai_newsroom: [
            ['#schedule-clock-card', 'Check automation', 'See whether the schedule is running and when the next batch is due. Check this before starting a manual run.'],
            ['#mission-count', 'Choose the batch size', 'Start with one story so you can check the sources and writing before requesting more.'],
            ['#mission-region', 'Choose your coverage', 'Set the balance between Nigerian and international reporting. Use the source filter for a specific publication.'],
            ['#mission-launch-btn', 'Review before publishing', 'Open the batch options and choose draft mode to check facts, links and images before publication.'],
            ["#mission-source", "Limit the source", "Use a specific publication to narrow a batch. Verify its original reporting and check for updates."],
            ["#mission-placement", "Control placement", "Choose how these stories should be placed. Reserve prominent slots for verified, important news."],
            ["#scout-region", "Explore the wires", "Choose a region before scanning. This lets you review possible stories before generating a draft.", "scout"],
            ["#scout-scan-btn", "Scan headlines", "Run a scan and check the source and date of each result. Select only the reports worth developing.", "scout"],
            ["#direct_url", "Work from a link", "Paste the original report URL to start from one source. Verify rights and corroborate important claims.", "scout"],
            ["[data-tab=sources]", "Check source coverage", "Review the source list to see which outlets are available for upcoming runs.", "sources"],
            ["#ai_training_playbook", "Set editorial guidance", "Describe the tone, attribution rules and reporting standards the assistant should follow.", "playbook"],
            ["#ai_interval_minutes, #ai_interval_preset", "Plan the schedule", "Choose a frequency your team can review. Check the batch size before enabling automatic runs.", "playbook"],
            ["#ai_scheduled_publish_mode", "Choose a safety check", "Use draft mode for human review. Automatic publishing can put stories on the live site without another approval.", "playbook"],
            ["[data-tab=logs]", "Review the results", "Check activity for completed stories and errors. Open a draft to verify facts and sources.", "logs"]
        ],
        comments: [
            ['.nr-tabs', 'Open the review queue', 'Check pending comments for context. Clean comments can appear automatically.'],
            ['#filter-comments', 'Narrow the conversation', 'Type a word or name to filter the comments on this page. Clear it to see the list again.'],
            ['.moderation-actions', 'Make a decision', 'Approve a comment to make it visible. Delete only when you are sure it should be removed.'],
            [".nr-tabs a[href*=\"pending\"]", "Check pending replies", "Review a flagged comment in context. A link or sensitive word alone does not mean a comment is abusive."],
            [".nr-tabs a[href*=\"approved\"]", "See public comments", "Use the approved list to revisit published replies when readers report a problem."],
            [".nr-tabs a:first-child", "Return to all comments", "Open the full queue to compare comments across statuses. The text filter works on the current page."]
        ],
        subscribers: [
            ['.evening-panel [name=hour]', 'Schedule the evening edition', 'Pick a Lagos delivery time, enable evening sending and save. The next scheduled check after that time starts the mailing.'],
            ['.delivery-log summary', 'Review email activity', 'Expand this section to check sends and estimated opens. Some email apps block or preload images.'],
            ['#blast-subject', 'Write a briefing', 'Give the email a clear subject and introduce the leading story.'],
            ['#blast-test-email', 'Send yourself a preview', 'Use your own address for a test. Check mobile spacing and links before sending to subscribers.'],
            ["#blast-intro", "Introduce the lead", "Explain the main development in one short paragraph. Readers see this above the selected stories."],
            ["#blast-count", "Set the edition length", "Choose how many stories to include. A shorter list is easier to scan on a phone."],
            ["[name=mode][value=test]", "Test delivery", "Send a preview to the test address only. Confirm the sender name, story links and unsubscribe link."],
            ["[name=mode][value=blast]", "Send to active readers", "This sends the edition to subscribers. Check the scheduled edition first to avoid sending similar stories twice."],
            [".nr-content [name=q]", "Find a subscription", "Look up an address to check its status before changing it. Respect opt-outs."]
        ],
        site_settings: [
            ['#settings-jump', 'Jump to a section', 'Use these shortcuts to reach branding, contact details and service settings. Scroll the row for more options.'],
            ['#site_name', 'Set the publication name', 'Use the public name readers should see on the site.'],
            ['.nr-topbar [form=site-settings-form], .nr-settings-sticky-save button', 'Save your changes', 'This saves the entire form. Review changes in each section before applying them to the live site.'],
            ['[data-tours-reset]', 'See the tours again', 'This restarts your guides across the Studio. Each guide appears once when you visit its page.'],
            ["#custom_domain", "Check your domain", "Use the public site domain. Review the canonical address before changing it because shared links depend on it."],
            ["#breaking_alert_text", "Set a site alert", "Use a short notice for readers and check its destination link. Clear the notice when it expires."],
            ["#brevo_sender_email", "Check the email sender", "Use a verified address for newsletters and account messages. Send a test after a change."],
            ["#subscribe_popup_headline", "Edit the invitation", "Tell readers what they will receive. Keep the headline short enough for a phone."],
            ["#subscribe_popup_delay_sec", "Give readers time", "Choose how long the site waits before inviting a reader to subscribe. Allow time to read the opening paragraphs."]
        ],
        analytics: [
            ['.nr-kpi', 'Check readership', 'Compare the seven-day and thirty-day totals to understand recent traffic.'],
            ['.audience-panel .nr-card-head', 'See how people read', 'Compare phone, tablet and desktop views to decide which layouts to check first.'],
            ['.nr-topbar-right .nr-btn', 'Export the catalog', 'Download the article catalog as a CSV for your own analysis.'],
            [".nr-kpi:nth-child(3)", "Check output", "Compare the number of published stories with readership to see how much coverage drove those views."],
            [".nr-kpi:nth-child(4)", "Look at engagement", "Use reader actions alongside views to identify stories that prompted a response."],
            [".nr-chart-bars", "Compare publishing days", "Compare busy days and gaps with your publishing schedule."],
            [".nr-content a[href*=\"/article/\"]", "Read a leading story", "Open a top performer to review its headline, placement and reporting before planning follow-up coverage."]
        ],
        manage_ads: [
            ['.nr-content [name=title]', 'Name the campaign', 'Use the advertiser and campaign dates so the team can find this placement later.'],
            ['#ad-image-url', 'Add the artwork', 'Upload an image or paste its URL. Check the recommended placement and preview the mobile version.'],
            ['.nr-content [name=position]', 'Choose where it appears', 'Match the placement to the artwork. Check the destination link and campaign dates before activation.'],
            ["#ad-mobile-url", "Check mobile artwork", "Supply a separate mobile version when small text on the desktop banner would be hard to read."],
            ["#preview-mobile", "Preview a narrow screen", "Switch the preview to mobile and check the logo, offer and small print."],
            ["#ad-link-url", "Verify the destination", "Paste the full sponsor URL. Check that it opens the correct offer before you launch."],
            [".nr-content [name=starts_at]", "Set the start time", "Confirm the campaign start in UTC against the booking."],
            [".nr-content [name=ends_at]", "Set the end time", "Stop the placement when the agreement ends. Check that this date follows the start."]
        ],
        media_library: [
            ['#media-dropzone', 'Upload media', 'Choose files or drop them here. Check you have permission to publish each image.'],
            ['.nr-content [name=search]', 'Reuse an image', 'Search the library before uploading another copy. Use the editor to add a credit and description.'],
            [".nr-filter-bar button", "Run a library search", "Search part of a filename. Reset the filter to see all uploaded files again."],
            [".nr-filter-bar span", "Check the results", "This count reflects the current results. Check the spelling or remove the filter if an asset is missing."],
            [".nr-media-meta", "Check resolution", "Review the dimensions and file type before using a photo as a cover."],
            ["[data-url]", "Copy the asset link", "Copy the URL for use in an image field. Add a description and credit in the story."],
            ["[data-delete-url]", "Protect published images", "Check where the file is used before deleting it. Removing it may break a story or advertisement."]
        ],
        users: [
            ['#invite-generator-card [name=email]', 'Invite a colleague', 'Use their own email address. They will verify it and accept their invitation.'],
            ['#invite-generator-card [name=role]', 'Choose their permissions', 'Give each colleague only the access they need. Check the role and address before sending.'],
            ['.nr-filter-bar [name=search]', 'Find a team member', 'Search existing accounts to review a colleague’s access or profile.'],
            ["#invite-generator-card button[type=submit]", "Send an invitation", "The recipient accepts using their own email. Never send passwords or verification codes."],
            [".nr-filter-bar [name=role]", "Audit access", "Filter by role to see who has elevated access. Review it when someone changes jobs."],
            [".nr-staff-avatar-btn", "Check the profile", "Review the staff photo and byline before assigning stories."]
        ],
        manage_categories: [
            ['#cat-name', 'Name a news desk', 'Choose a short label that readers will recognise in navigation.'],
            ['#cat-slug', 'Check the address', 'The slug forms part of the public desk link. Use lowercase words separated by hyphens.'],
            ['#cat-desc', 'Describe the coverage', 'Explain which stories belong in this desk before saving it.'],
            ["#cat-color", "Choose a desk colour", "Pick a consistent colour so the team can distinguish sections at a glance."],
            [".nr-content form button[type=submit]", "Create the desk", "Check the name and address first. After creating the desk, assign a story and check its public page."],
            [".nr-table button", "Maintain existing desks", "Open an existing desk to adjust its details, order or visibility. Check public navigation after saving."]
        ],
        profile: [
            ['#portrait-file', 'Choose a byline photo', 'Upload a clear portrait that will remain recognisable at small sizes.'],
            ['.nr-content [name=name]', 'Check your public name', 'Use the name readers should see on your stories.'],
            ['.nr-content [name=bio]', 'Introduce yourself', 'Mention your reporting beat and experience, then save your profile.'],
            [".nr-content button[type=submit]", "Save your byline", "Save your changes, then open a published story to verify the name and portrait readers see."]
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
        const inspector = document.getElementById('ed-inspector');
        const originalTab = document.querySelector('.ed-insp-tab.is-active,.nr-subtab.is-active');
        const wasOpen = inspector?.classList.contains('is-mobile-open');
        const previousScroll = inspector?.scrollTop;
        const steps = guides[page].filter(([selector,,,pane]) => pane ? document.querySelector(selector) : visible(selector));
        // Use existing tab handlers. Never trigger a form, source scan or publishing action.
        function reveal(pane) {
            if (inspector) {
                const mobile = matchMedia('(max-width:1119px)').matches;
                inspector.classList.toggle('is-mobile-open', Boolean(pane && mobile));
                if (pane) {
                    const tab = inspector.querySelector('[data-insp="' + pane + '"]');
                    if (tab && !tab.classList.contains('is-active')) tab.click();
                }
            } else if (pane && page === 'ai_newsroom') {
                const tab = document.querySelector('.nr-subtab[data-tab="' + pane + '"]');
                if (tab && !tab.classList.contains('is-active')) tab.click();
            }
        }
        if (!steps.length) return;
        const panel = document.createElement('dialog');
        panel.className = 'studio-guide';
        panel.setAttribute('aria-labelledby', 'guide-title');
        panel.setAttribute('aria-describedby', 'guide-copy');
        panel.innerHTML = `
            <div class="tour-light"></div>
            <section class="tour-card">
                <div class="tour-body">
                    <header>
                        <label class="tour-jump">
                            <span>Studio tour</span>
                            <svg width="13" height="13" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="m3 6 5 5 5-5"/></svg>
                            <select aria-label="Jump to a tour step"></select>
                        </label>
                        <button type="button" data-skip>Skip tour</button></header>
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
        const jumpTo = q('.tour-jump select');
        steps.forEach(([,title], i) => jumpTo.add(new Option((i+1) + '. ' + title, String(i))));
        jumpTo.onchange = () => {
            const to = jumpTo.selectedIndex;
            direction = to < index ? -1 : 1;
            index = to;
            display();
            next.focus({preventScroll:true});
        };
        const original = window.scrollY;
        const reduced = matchMedia('(prefers-reduced-motion:reduce)');
        let index = 0, frame, target, direction = 1, previousIndex = -1;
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
            // Responsive controls can disappear when a phone rotates.
            while (steps[index]) {
                reveal(steps[index][3]);
                target = visible(steps[index][0]);
                if (target) break;
                index += direction;
            }
            if (!steps[index]) return panel.close();
            const [, title, text] = steps[index];
            jumpTo.selectedIndex = index;
            q('h2').textContent = title;
            q('p').textContent = text;
            q('.tour-meter span').textContent = (index+1) + ' of ' + steps.length;
            q('.tour-meter i').style.setProperty('--progress', (index+1)/steps.length);
            back.hidden = index === 0;
            next.textContent = index === steps.length - 1 ? 'Finish' : 'Next';
            const box = target.getBoundingClientRect();
            const bar = document.querySelector('.nr-topbar');
            if (inspector?.contains(target)) {
                const bounds = inspector.getBoundingClientRect();
                if (box.top < bounds.top+8 || box.bottom > bounds.bottom-8) {
                    inspector.scrollTop += box.top - bounds.top - (bounds.height - box.height)/2;
                }
            } else {
                const toolbar = document.querySelector('.ed-studio-bar');
                const inset = bar.contains(target) || toolbar?.contains(target) ? 0 :
                    Math.max(bar.getBoundingClientRect().bottom, toolbar?.getBoundingClientRect().bottom || 0);
                if (box.top < inset+6 || box.bottom > panel.clientHeight-12) {
                    target.scrollIntoView({block:'center', inline:'nearest', behavior:'instant'});
                }
            }
            body.scrollTop = 0;
            position();
            if (!reduced.matches && index !== previousIndex) {
                const easing = 'cubic-bezier(.2,.8,.25,1)';
                q('[aria-live]').animate([{opacity:.15,transform:'translateX(' + (direction*12) + 'px)'},{opacity:1,transform:'none'}],{duration:280,easing});
                light.animate([{outlineOffset:'6px',outlineColor:'transparent'},{outlineOffset:'2px',outlineColor:'#fff8'},{outlineOffset:'0px',outlineColor:'transparent'}],{duration:540,easing});
            }
            previousIndex = index;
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
        back.onclick = () => { if (index) { direction = -1; index--; display(); } };
        next.onclick = () => {
            if (index === steps.length - 1) return panel.close();
            direction = 1;
            index++;
            display();
        };
        panel.onkeydown = event => {
            panel.classList.add('tour-keyboard');
            event.stopPropagation();
            if (event.target === jumpTo) return;
            if (event.key === 'ArrowLeft') back.click();
            if (event.key === 'ArrowRight') next.click();
        };
        panel.onpointerdown = () => panel.classList.remove('tour-keyboard');
        panel.onclose = () => {
            window.removeEventListener('resize', resize);
            cancelAnimationFrame(frame);
            observer.disconnect();
            if (originalTab && !originalTab.classList.contains('is-active')) originalTab.click();
            if (inspector) {
                inspector.classList.toggle('is-mobile-open', wasOpen);
                inspector.scrollTop = previousScroll;
            }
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
    const start = document.querySelector('[data-guide-start]');
    if (start && guides[page]) {
        start.hidden = false;
        start.onclick = showGuide;
    }
    if (document.body.dataset.tour === 'yes') {
        const begin = () => {
            const other = document.querySelector('dialog[open]');
            if (other) other.addEventListener('close', begin, {once:true});
            else showGuide();
        };
        requestAnimationFrame(begin);
    }
    document.querySelector('[data-tours-reset]')?.addEventListener('click', async () => {
        try {
            await mark('reset');
            showGuide();
        } catch {
            window.nrToast('Could not reset page tours.');
        }
    });
})();
