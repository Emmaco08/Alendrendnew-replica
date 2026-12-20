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

    const guides = {
        dashboard: ['Check the review queue and recently updated stories here.', 'Use New Story to write, or choose an existing headline to continue editing.'],
        articles: ['Use filters to find drafts, scheduled pieces or published stories.', 'Open a story to edit it. Bulk actions apply to the selected rows.'],
        new_article: ['Write your headline and first paragraph. Add blocks for photos, quotes or lists. Select text and use Link to cite a source.', 'Open Inspector to suggest metadata, assign a desk and check readiness. Save a draft or submit it for review.'],
        edit_article: ['Check the story status before editing. Preview your changes and verify every link.', 'Use Inspector to review highlights and earlier revisions. Updating a live story changes what readers see.'],
        frontpage_curator: ['Choose a lead from the hero pool. Spotlight stories appear in the featured section.', 'Use breaking alerts for time-sensitive developments. Check the public front page after changing placements.'],
        ai_newsroom: ['Scout headlines, check the original sources and select stories for a batch.', 'Use Activity to review drafts and verify facts. Check the publishing mode before enabling a schedule.'],
        comments: ['Open Pending Review for comments flagged by automatic screening.', 'Read the story for context. Approve a comment to make it public or delete it to remove it permanently.'],
        subscribers: ['Review active subscriptions and send yourself a test before emailing readers.', 'Choose a Lagos delivery time for the evening edition. Open Newsletter activity to check sending and opens.'],
        site_settings: ['Jump to a section and edit the fields you need. Save changes to apply them to the live site.', 'Use Replay page tours here to see these guides again as you visit each page.'],
        analytics: ['Compare the reading figures across seven and thirty days.', 'Check device shares and the most read stories to see how your reporting reaches readers.'],
        manage_ads: ['Upload artwork and follow the placement suggestion or choose your own slot.', 'Preview the mobile version and confirm the campaign dates in UTC before activation.'],
        media_library: ['Upload photos and search your library before adding a duplicate.', 'Use Media Library in the story editor to insert an image. Include an accurate description and credit.'],
        users: ['Enter a colleague’s email and choose their role to send an invitation.', 'They verify the invited address themselves. Revoke outstanding invitations if access changes.'],
        manage_categories: ['Create and organise desks for your reporting.', 'Check the navigation after changing a desk’s position or visibility.'],
        profile: ['Update your byline, portrait and biography here.', 'Save the changes and review your public byline on a story.']
    };
    async function mark(key) {
        const response = await fetch('/admin/tours/' + key, {
            method:'POST', keepalive:true, headers:{'X-CSRFToken':document.querySelector('meta[name=studio-csrf]').content}
        });
        if (!response.ok) throw new Error();
    }
    function showGuide() {
        const lessons = guides[page];
        if (!lessons) return;
        const panel = document.createElement('dialog');
        panel.className = 'studio-guide';
        panel.setAttribute('aria-labelledby', 'guide-title');
        panel.innerHTML = '<small></small><h2 id="guide-title"></h2><p></p><footer><button class="nr-btn">Skip tour</button><button class="nr-btn nr-btn--primary">Next</button></footer>';
        panel.querySelector('h2').textContent = document.querySelector('.nr-page-title').textContent;
        let i = 0;
        const [skip, next] = panel.querySelectorAll('button');
        function showStep() {
            panel.querySelector('small').textContent = 'Editorial Studio · ' + (i + 1) + ' of ' + lessons.length;
            panel.querySelector('p').textContent = lessons[i];
            next.textContent = i === lessons.length - 1 ? 'Finish' : 'Next';
        }
        skip.onclick = () => panel.close();
        next.onclick = () => ++i === lessons.length ? panel.close() : showStep();
        panel.onclose = () => {
            panel.remove();
            mark(page).catch(() => window.nrToast('Could not save tour progress.'));
        };
        document.body.append(panel);
        showStep();
        panel.showModal();
        next.focus();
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
