// Use short utterances to keep device voices responsive on long stories.
function mountVoice(root) {
    const briefing = root.dataset.briefing && JSON.parse(root.dataset.briefing);
    const tracks = briefing || [...document.querySelectorAll(
        '.bbc-article-headline,.bbc-article-standfirst,#story-body :is(.bbc-p,.bbc-h2,.bbc-quote p,.bbc-pullquote p,.bbc-list li)'
    )].map(node => ({ title: node.textContent.trim() })).filter(item => item.title);
    if (!tracks.length) { root.hidden = true; return; }

    const find = selector => root.querySelector(selector);
    const play = find('.voice-play'), speed = find('.voice-speed'), stop = find('.voice-stop');
    const waveform = find('.voice-waveform div'), seek = find('input');
    const count = find('.voice-count'), initial = count.textContent;
    const rows = document.querySelectorAll('[data-track]');
    const rates = [1, 1.25, 1.5, 2, 0.75];
    let track = 0, part = 0, rate = 0, generation = 0, state = 'idle';
    const synth = window.speechSynthesis;
    if (tracks.length === 1) {
        seek.disabled = true;
        root.querySelectorAll('[data-step]').forEach(btn => btn.hidden = true);
    }
    const chunks = tracks.map(item => [item.title, item.summary].filter(Boolean).join('. ')
        .replace(/\s+/g,' ').match(/.{1,165}(?:\s|$)|\S+/g));
    seek.max = tracks.length - 1;
    for (let i = 0; i < 86; i++) {
        const bar = document.createElement('i');
        bar.style.height = (16 + Math.abs(Math.sin(i * .51) * Math.cos(i * .13)) * 82) + '%';
        bar.style.animationDelay = -(i % 13) * .09 + 's';
        waveform.append(bar);
    }
    function draw() {
        const playing = state === 'playing';
        root.classList.toggle('is-playing', playing);
        play.setAttribute('aria-label', playing ? 'Pause audio' : state === 'paused' ? 'Resume audio' : 'Play audio');
        speed.textContent = rates[rate] + '×';
        speed.setAttribute('aria-label', 'Playback speed ' + speed.textContent);
        stop.hidden = state === 'idle';
        seek.value = track;
        const position = (track + 1) + ' / ' + tracks.length;
        seek.setAttribute('aria-valuetext', position);
        count.textContent = !briefing && !track && state === 'idle' ? initial : position;
        if (briefing) {
            find('.voice-title').textContent = tracks[track].title;
            find('.voice-title').href = '/article/' + encodeURIComponent(tracks[track].slug);
        }
        rows.forEach(row => {
            const active = Number(row.dataset.track) === track && playing;
            row.ariaPressed = String(active);
            row.textContent = active ? 'Pause' : 'Play';
        });
        progress(0);
    }
    function progress(fraction) {
        const offset = track + (part + fraction) / chunks[track].length;
        const bars = waveform.children;
        for (let i = 0; i < bars.length; i++) bars[i].classList.toggle('played', i < offset * bars.length / tracks.length);
    }
    function cancel() {
        generation++;
        synth?.cancel();
    }
    function rewind() {
        cancel();
        track = part = 0;
        state = 'idle';
        draw();
    }
    function unavailable() {
        rewind();
        find('.voice-status').textContent = 'Audio is unavailable. Check the reading voice on your device.';
    }
    function speak() {
        cancel();
        if (!synth || !window.SpeechSynthesisUtterance) return unavailable();
        if (synth.paused) synth.resume();
        const id = generation;
        const utterance = new SpeechSynthesisUtterance(chunks[track][part]);
        utterance.lang = 'en-GB';
        utterance.rate = rates[rate];
        utterance.onboundary = e => {
            if (generation === id) progress(e.charIndex / utterance.text.length);
        };
        utterance.onend = () => {
            if (id !== generation) return;
            if (++part === chunks[track].length) {
                part = 0;
                if (++track === tracks.length) return rewind();
            }
            speak();
        };
        utterance.onerror = () => { if (generation === id) unavailable(); };
        state = 'playing';
        find('.voice-status').textContent = '';
        draw();
        synth.speak(utterance);
    }
    function select(index, start = state === 'playing') {
        track = (index + tracks.length) % tracks.length;
        part = 0;
        if (start) speak();
        else {
            cancel();
            state = 'paused';
            draw();
        }
    }
    play.onclick = () => {
        if (state === 'playing') {
            synth.pause();
            state = 'paused';
            draw();
        } else if (state === 'paused' && synth?.speaking && synth.paused) {
            synth.resume();
            state = 'playing';
            draw();
        } else speak();
    };
    stop.onclick = rewind;
    speed.onclick = () => {
        rate = (rate + 1) % rates.length;
        if (state === 'playing') speak();
        else { cancel(); draw(); }
    };
    seek.onchange = () => select(Number(seek.value));
    root.querySelectorAll('[data-step]').forEach(btn => {
        btn.onclick = () => select(track + Number(btn.dataset.step));
    });
    rows.forEach(row => {
        row.onclick = () => Number(row.dataset.track) === track ? play.click() : select(Number(row.dataset.track), true);
    });
    window.addEventListener('pagehide', rewind);
    draw();
}
document.querySelectorAll('.voice').forEach(mountVoice);
