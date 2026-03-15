/* ═══ MUSIC QUIZ — FRONTEND ═══ */

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => document.querySelectorAll(sel);

// ── State ───────────────────────────────────────────────────────────
let players = [];
let roundCount = 10;
let currentRound = 0;
let scores = {};
let timerInterval = null;
let choicesShown = false;

const EARLY_SHOUT_DELAY_MS = 3000; // 3s before choices appear
const TIMER_SECONDS = 10;

// ── Helpers ─────────────────────────────────────────────────────────
function show(el) { if (typeof el === 'string') el = $(el); el.style.display = ''; }
function hide(el) { if (typeof el === 'string') el = $(el); el.style.display = 'none'; }
function sleep(ms) { return new Promise(r => setTimeout(r, ms)); }
function escapeHtml(str) {
    const div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
}
function sanitizeId(str) { return str.replace(/[^a-zA-Z0-9]/g, '_'); }

// ── Sound effects (tiny base64 encoded) ─────────────────────────────
const SFX = {
    correct: new Audio('data:audio/wav;base64,UklGRiQBAABXQVZFZm10IBAAAAABAAEARKwAAIhYAQACABAAZGF0YQABAAB/f39/f39/f35+gIGDhYeJi42Oj5CRkJCPjo2LiYeEgn98enl4eHh5ent9f4KFiIuOkJOVl5iZmZmYl5WTkI2KhoN/fHl2dHNzc3R2eHuAg4eKjpGUl5mcnp+goJ+enJqXlJGNioaCfnp3dXNycnN0dnh7f4OHi4+SlpmdoKOlp6ino6CdmZWRjYmFgX15dXJwb29wcXN2enyAhImNkZWZnaCkp6qsra2sqaajn5uXk4+LhoJ9eXVycG9ub3BydXl9gYWJjZGWmp6hpainqKakop6alZGMiIOAenVxbm5ub3Fzd3qAhIiMj5OXm56goaGfnZuYlJCMiISBfnp4dXRzc3R2eHt+'),
    wrong: new Audio('data:audio/wav;base64,UklGRiQBAABXQVZFZm10IBAAAAABAAEARKwAAIhYAQACABAAZGF0YQABAAB/f4B+fn2Af3+BgoGBf4CBf36AgYF/gH+AgIB/gYCAgIGAgH9/gIGAf4CAgH+Af4CAgX+AgICBf4B/gICAf4CBgIB/gICAgIB/gICBf4B/gYCAf4CAgIB/gICBgH9/gIGAf4CAgIB/f4GAgIB/gICAf4CBgH+Af4GAgH+AgICAgH+AgIF/gH+BgIB/gICAgH+AgIGAf3+AgYB/gIGAf3+AgIGAf4B/gICAf4CBgIB/f4CAgICAgICAgH+AgICAf4CBgH+Af4GAgH+AgICAgH+AgICAf4CAgICAgH+BgH+Af4CAgICAf4CBf3+AgICAgH+AgYB/f4CAgICAgICAgH+AgICAgH+AgYB/gH+BgIB/gICAgH+A'),
};

// ── Screen management ───────────────────────────────────────────────
function showScreen(id) {
    $$('.screen').forEach(s => s.classList.remove('active'));
    $(`#${id}`).classList.add('active');
}

// ── WELCOME SCREEN ──────────────────────────────────────────────────
$('#btn-load-library').addEventListener('click', async () => {
    showScreen('screen-loading');
    await loadLibrary();
});

async function loadLibrary() {
    const statusEl = $('#loading-status');
    const barEl = $('#loading-bar');
    const detailEl = $('#loading-detail');
    const doneEl = $('#loading-done');
    const resultEl = $('#loading-result');

    statusEl.textContent = 'Connecting to YouTube Music...';
    barEl.style.width = '5%';
    hide(doneEl);

    try {
        const resp = await fetch('/api/library/load', { method: 'POST' });
        const data = await resp.json();

        if (!resp.ok) {
            statusEl.textContent = 'Error loading library';
            detailEl.textContent = data.detail || 'Unknown error';
            return;
        }

        if (data.from_cache) {
            barEl.style.width = '100%';
            statusEl.textContent = 'Library loaded from cache!';
            resultEl.textContent = `${data.matched} songs ready to play`;
            show(doneEl);
            return;
        }

        // Poll progress until done
        statusEl.textContent = 'Matching songs to Deezer...';
        while (true) {
            await sleep(400);
            const progResp = await fetch('/api/library/progress');
            const prog = await progResp.json();

            if (prog.total > 0) {
                const pct = Math.round((prog.matched / prog.total) * 100);
                barEl.style.width = `${Math.max(pct, 5)}%`;
                detailEl.textContent = `${prog.matched} of ${prog.total} songs matched`;
                if (prog.current && !prog.current.startsWith('ERROR')) {
                    statusEl.textContent = `Searching: "${prog.current}"`;
                }
            }

            if (prog.done) {
                if (prog.current && prog.current.startsWith('ERROR')) {
                    statusEl.textContent = prog.current;
                    detailEl.textContent = 'Check the terminal for details.';
                    return;
                }
                break;
            }
        }

        const finalResp = await fetch('/api/library/status');
        const finalData = await finalResp.json();
        barEl.style.width = '100%';
        resultEl.textContent = `${finalData.matched_count} songs ready to play!`;
        statusEl.textContent = 'Done!';
        show(doneEl);

    } catch (err) {
        statusEl.textContent = 'Failed to load library';
        detailEl.textContent = err.message;
    }
}

// ── SETUP SCREEN ────────────────────────────────────────────────────
$('#btn-to-setup').addEventListener('click', () => showScreen('screen-setup'));

$('#btn-add-player').addEventListener('click', addPlayer);
$('#player-name-input').addEventListener('keydown', (e) => {
    if (e.key === 'Enter') addPlayer();
});

function addPlayer() {
    const input = $('#player-name-input');
    const name = input.value.trim();
    if (!name || players.includes(name) || players.length >= 6) return;
    players.push(name);
    input.value = '';
    input.focus();
    renderPlayers();
    updateStartButton();
}

function removePlayer(name) {
    players = players.filter(p => p !== name);
    renderPlayers();
    updateStartButton();
}

function renderPlayers() {
    $('#player-list').innerHTML = players.map(p => `
        <div class="player-tag">
            <span>${escapeHtml(p)}</span>
            <span class="remove-player" onclick="removePlayer('${escapeHtml(p)}')">&times;</span>
        </div>
    `).join('');
}

function updateStartButton() {
    const btn = $('#btn-start-game');
    btn.disabled = players.length < 2;
}

$('#btn-rounds-minus').addEventListener('click', () => {
    roundCount = Math.max(3, roundCount - 1);
    $('#round-count').textContent = roundCount;
});
$('#btn-rounds-plus').addEventListener('click', () => {
    roundCount = Math.min(30, roundCount + 1);
    $('#round-count').textContent = roundCount;
});

$('#btn-start-game').addEventListener('click', async () => {
    try {
        const resp = await fetch('/api/game/new', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ players, rounds: roundCount }),
        });
        const data = await resp.json();
        if (!resp.ok) { alert(data.detail || 'Failed to start game'); return; }
        roundCount = data.rounds;
        scores = {};
        players.forEach(p => scores[p] = 0);
        currentRound = 1;
        loadRound(currentRound);
    } catch (err) {
        alert('Failed to start game: ' + err.message);
    }
});

// ── ROUND SCREEN ────────────────────────────────────────────────────
async function loadRound(n) {
    showScreen('screen-round');
    choicesShown = false;

    show('#btn-reveal');
    hide('#btn-next-round');
    hide('#award-area');
    hide('#double-banner');
    $('#choices-container').innerHTML = '';
    $('#timer-bar').style.width = '100%';
    $('#timer-bar').classList.remove('urgent');
    $('#vinyl-disc').classList.add('spinning');

    try {
        const resp = await fetch(`/api/game/round/${n}`);
        const data = await resp.json();
        if (!resp.ok) { alert(data.detail || 'Error loading round'); return; }

        $('#round-counter').textContent = `Round ${data.round_number} of ${data.total_rounds}`;
        updateMiniScores();

        if (data.is_double) { show('#double-banner'); }

        const artEl = $('#album-art');
        const iconEl = $('#vinyl-icon');
        if (data.album_art) {
            artEl.src = data.album_art;
            show(artEl);
            hide(iconEl);
        } else {
            hide(artEl);
            show(iconEl);
        }

        const audio = $('#game-audio');
        audio.src = data.preview_url;
        audio.currentTime = 0;
        audio.play().catch(() => {});

        setTimeout(() => {
            renderChoices(data.choices);
            startTimer();
        }, EARLY_SHOUT_DELAY_MS);

    } catch (err) {
        alert('Error: ' + err.message);
    }
}

function renderChoices(choices) {
    const container = $('#choices-container');
    container.innerHTML = choices.map(c => `
        <button class="choice-btn" data-id="${c.id}">
            <span class="choice-title">${escapeHtml(c.title)}</span>
            <span class="choice-artist">${escapeHtml(c.artist)}</span>
        </button>
    `).join('');
    requestAnimationFrame(() => {
        $$('.choice-btn').forEach(btn => btn.classList.add('visible'));
    });
    choicesShown = true;
}

function startTimer() {
    const bar = $('#timer-bar');
    let remaining = TIMER_SECONDS * 10;
    const total = remaining;
    clearInterval(timerInterval);
    timerInterval = setInterval(() => {
        remaining--;
        const pct = (remaining / total) * 100;
        bar.style.width = `${pct}%`;
        if (pct < 30) bar.classList.add('urgent');
        if (remaining <= 0) clearInterval(timerInterval);
    }, 100);
}

$('#btn-reveal').addEventListener('click', async () => {
    clearInterval(timerInterval);
    try {
        const resp = await fetch(`/api/game/round/${currentRound}/reveal`, { method: 'POST' });
        const data = await resp.json();
        if (!resp.ok) return;

        $('#vinyl-disc').classList.remove('spinning');

        $$('.choice-btn').forEach(btn => {
            btn.classList.add('revealed');
            if (parseInt(btn.dataset.id) === data.correct_id) {
                btn.classList.add('correct');
                try { SFX.correct.currentTime = 0; SFX.correct.play(); } catch(e) {}
            } else {
                btn.classList.add('wrong');
            }
        });

        hide('#btn-reveal');
        show('#btn-next-round');
        showAwardButtons(data.is_double);

        $('#btn-next-round').textContent = currentRound >= roundCount ? 'See Results →' : 'Next Round →';
    } catch (err) {
        console.error('Reveal failed:', err);
    }
});

function showAwardButtons(isDouble) {
    const pointLabel = isDouble ? '+2' : '+1';
    $('#award-buttons').innerHTML = players.map(p => `
        <button class="award-btn" data-player="${escapeHtml(p)}" onclick="toggleAward('${escapeHtml(p)}')">
            ${escapeHtml(p)} <span style="font-size:0.85rem;color:#999;">(${pointLabel})</span>
        </button>
    `).join('');
    show('#award-area');
}

async function toggleAward(player) {
    try {
        const resp = await fetch('/api/game/score', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ player, round: currentRound }),
        });
        const data = await resp.json();
        if (data.scores) scores = data.scores;
        const btn = $(`.award-btn[data-player="${player}"]`);
        if (btn) btn.classList.toggle('awarded');
        updateMiniScores();
    } catch (err) {
        console.error('Score failed:', err);
    }
}

window.toggleAward = toggleAward;
window.removePlayer = removePlayer;

function updateMiniScores() {
    $('#mini-scores').innerHTML = players.map(p => `
        <div class="mini-score">
            <span>${escapeHtml(p)}: </span>
            <span class="score-val">${scores[p] || 0}</span>
        </div>
    `).join('');
}

$('#btn-next-round').addEventListener('click', () => {
    const audio = $('#game-audio');
    audio.pause();
    audio.src = '';
    if (currentRound >= roundCount) {
        showFinalScores();
    } else {
        currentRound++;
        loadRound(currentRound);
    }
});

// ── FINAL SCOREBOARD ────────────────────────────────────────────────
async function showFinalScores() {
    showScreen('screen-final');
    try {
        const resp = await fetch('/api/game/scores');
        const data = await resp.json();
        const sortedScores = data.scores;
        const winner = sortedScores[0];
        $('#winner-name').textContent = winner.player;
        $('#final-scores').innerHTML = sortedScores.map((s, i) => `
            <div class="final-score-row ${i === 0 ? 'winner' : ''}">
                <div>
                    <span class="rank">#${i + 1}</span>
                    <span>${escapeHtml(s.player)}</span>
                </div>
                <span class="score">${s.score}</span>
            </div>
        `).join('');
        launchConfetti();
    } catch (err) {
        console.error('Failed to load final scores:', err);
    }
}

function launchConfetti() {
    const end = Date.now() + 3000;
    (function frame() {
        confetti({ particleCount: 5, angle: 60, spread: 55, origin: { x: 0 },
            colors: ['#a855f7', '#ec4899', '#06b6d4', '#22c55e', '#f59e0b'] });
        confetti({ particleCount: 5, angle: 120, spread: 55, origin: { x: 1 },
            colors: ['#a855f7', '#ec4899', '#06b6d4', '#22c55e', '#f59e0b'] });
        if (Date.now() < end) requestAnimationFrame(frame);
    })();
}

$('#btn-play-again').addEventListener('click', () => {
    players = [];
    scores = {};
    currentRound = 0;
    renderPlayers();
    updateStartButton();
    showScreen('screen-setup');
});
