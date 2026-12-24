// Player (Spotify): album art, track info, progress and playback controls

'use strict';

// Made-up tracks, standing in for what the Mac sends. `cover` draws a stand-in for album art.
const TRACKS = [
  { title: 'Low Tide', artist: 'Marlowe Park', durationMs: 221000,
    cover: { bg: '#27477a', sun: [152, 136, 74, '#f4a259'], band: [196, '#132a4d'], dot: [245, 49, 9, '#f6e7c8'] } },
  { title: 'Paper Lanterns', artist: 'The Night Shift', durationMs: 187000,
    cover: { bg: '#8c2433', sun: [104, 112, 68, '#f7c650'], band: [304, '#8c2433'], dot: [210, 202, 52, '#ef7f45'] } },
  { title: 'Slow Motion Summer', artist: 'Ines Calder', durationMs: 254000,
    cover: { bg: '#2f7a59', sun: [250, 54, 100, '#f6b9c6'], band: [228, '#1d4d38'], dot: [70, 172, 22, '#ffe27a'] } },
];

const RESTART_AFTER_MS = 3000; // "previous" restarts the track once it is this far in
const SWIPE_PX = 30;         // a sideways drag on the art longer than this is a skip, not a tap
const SEEK_PX = 6;           // ignore taps and small wobbles on the bar

const OPEN_MS = 1000;        // about how long Spotify takes to open and start playing

// `track` is null when Spotify is closed or has nothing loaded. With `denied`, that's because macOS
// doesn't let the helper control it.
// `direction` is which way the last track change went: +1 next, -1 previous.
// `liked`: whether the track is in Liked Songs. null means no heart: it's turned off in the settings, there's
// no Spotify account, or the Mac doesn't know yet.
// `artControls`: whether the art can be tapped and swiped. It's off by default, so that a swipe goes to another
// page there too.
const samplePlayer = () => ({
  playing: true, track: 0, positionMs: 84000, direction: 1, denied: false, liked: null, artControls: false,
});

CATALOG.player = {
  title: 'Player',
  states: {
    playing: [{ type: 'player', state: samplePlayer() }],
    seeking: [{ type: 'player', state: { ...samplePlayer(), previewMs: 143000 } }],
    paused: [{ type: 'player', state: { ...samplePlayer(), playing: false } }],
    'controls on the art': [{ type: 'player', state: { ...samplePlayer(), artControls: true } }],
    'not liked': [{ type: 'player', state: { ...samplePlayer(), liked: false } }],
    liked: [{ type: 'player', state: { ...samplePlayer(), track: 2, liked: true } }],
    'nothing loaded': [{ type: 'player', state: { ...samplePlayer(), playing: false, track: null } }],
    'opening Spotify': [{ type: 'player', state: { ...samplePlayer(), track: null } }],
    'no access': [{ type: 'player', state: { ...samplePlayer(), playing: false, track: null, denied: true } }],
  },
};

EDITOR.player = {
  name: 'Player', about: 'Controls Spotify',
  artwork: {
    image: coverUrl(TRACKS[samplePlayer().track].cover),
    label: 'Use blurred artwork',
    details: 'Show the album cover behind the widgets. This applies to all players.',
  },
  settings: [{
    rows: [
      { kind: 'switch', name: 'show_like', label: 'Show like button', offByDefault: true, needs: 'spotify' },
      {
        kind: 'switch', name: 'art_controls', label: 'Swiping on album art', offByDefault: true,
        details: 'Swipe the art to skip tracks, and tap it to play or pause.',
      },
    ],
  }],
  stateOf: ({ show_like, art_controls }) => ({
    ...samplePlayer(), liked: show_like ? false : null, artControls: art_controls,
  }),
};

// Also for the backdrop
function coverUrl({ bg, sun, band, dot }) {
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 304 304"><rect width="304" height="304" fill="${bg}"/>` +
    `<circle cx="${sun[0]}" cy="${sun[1]}" r="${sun[2]}" fill="${sun[3]}"/>` +
    `<rect y="${band[0]}" width="304" height="304" fill="${band[1]}"/>` +
    `<circle cx="${dot[0]}" cy="${dot[1]}" r="${dot[2]}" fill="${dot[3]}"/></svg>`;
  return `url("data:image/svg+xml,${encodeURIComponent(svg)}")`;
}

// direction: +1 next, -1 previous. Also for a track that ends on its own.
function changeTrack(state, direction) {
  const restart = direction < 0 && state.positionMs > RESTART_AFTER_MS;
  state.positionMs = 0;
  if (restart) return;
  state.track = (state.track + direction + TRACKS.length) % TRACKS.length;
  state.direction = direction;
}

WIDGETS.player = (element, { state = samplePlayer(), send, changed }) => {
  element.innerHTML = `
    <button class="art" data-own-drags aria-label="Play or pause. Swipe sideways to skip">
      <span class="art-img"></span>
      <!-- Font Awesome 5 solid at 72px -->
      <svg class="art-note" width="72" height="72" viewBox="0 0 512 512" fill="currentColor" aria-hidden="true"><path d="M470.38 1.51L150.41 96A32 32 0 0 0 128 126.51v261.41A139 139 0 0 0 96 384c-53 0-96 28.66-96 64s43 64 96 64 96-28.66 96-64V214.32l256-75v184.61a138.4 138.4 0 0 0-32-3.93c-53 0-96 28.66-96 64s43 64 96 64 96-28.65 96-64V32a32 32 0 0 0-41.62-30.49z"/></svg>
    </button>
    <div class="track">
      <div class="track-title"></div>
      <div class="track-artist"></div>
    </div>
    <!-- Liked Songs: Font Awesome 5's solid heart, and the same shape as an outline. Both are drawn
         icons: the board's font has the heart only at other sizes, and not as an outline. -->
    <button class="btn like" aria-label="Liked Songs">
      <svg width="32" height="32" viewBox="-36.5 -38.5 585 585" aria-hidden="true">
        <path data-board-image="heart_outline" class="heart-outline" d="M462 63Q509 103 512 165Q515 227 472 270L279 470Q269 480 256 480Q243 480 233 470L40 270Q-3 227 0 165Q3 103 50 63Q91 28 144.5 32.5Q198 37 236 76L256 96L276 76Q314 37 367.5 32.5Q421 28 462 63Z" fill="none" stroke="currentColor" stroke-width="44" stroke-linejoin="round"/>
        <path data-board-image="heart_full" class="heart-full" d="M462 63Q509 103 512 165Q515 227 472 270L279 470Q269 480 256 480Q243 480 233 470L40 270Q-3 227 0 165Q3 103 50 63Q91 28 144.5 32.5Q198 37 236 76L256 96L276 76Q314 37 367.5 32.5Q421 28 462 63Z" fill="currentColor"/>
      </svg>
    </button>
    <div class="seek" aria-hidden="true"><div class="seek-fill"></div></div>
    <div class="times"><span class="position"></span><span class="duration"></span></div>
    <div class="seek-zone" data-own-drags role="slider" aria-label="Seek" tabindex="0" aria-valuemin="0"></div>

    <!-- Transport. Icons are Font Awesome 5 solid at 36px. -->
    <div class="transport">
      <button class="btn skip prev" aria-label="Previous track">
        <svg width="31.5" height="36" viewBox="0 0 448 512" fill="currentColor" aria-hidden="true"><path d="M64 468V44c0-6.6 5.4-12 12-12h48c6.6 0 12 5.4 12 12v176.4l195.5-181C352.1 22.3 384 36.6 384 64v384c0 27.4-31.9 41.7-52.5 24.6L136 292.7V468c0 6.6-5.4 12-12 12H76c-6.6 0-12-5.4-12-12z"/></svg>
      </button>
      <button class="btn play" aria-label="Play or pause">
        <svg class="icon-pause" width="31.5" height="36" viewBox="0 0 448 512" fill="currentColor" aria-hidden="true"><path d="M144 479H48c-26.5 0-48-21.5-48-48V79c0-26.5 21.5-48 48-48h96c26.5 0 48 21.5 48 48v352c0 26.5-21.5 48-48 48zm304-48V79c0-26.5-21.5-48-48-48h-96c-26.5 0-48 21.5-48 48v352c0 26.5 21.5 48 48 48h96c26.5 0 48-21.5 48-48z"/></svg>
        <svg class="icon-play" width="31.5" height="36" viewBox="0 0 448 512" fill="currentColor" aria-hidden="true"><path d="M424.4 214.7L72.4 6.6C43.8-10.3 0 6.1 0 47.9V464c0 37.5 40.7 60.1 72.4 41.3l352-208c31.4-18.5 31.5-64.1 0-82.6z"/></svg>
      </button>
      <button class="btn skip next" aria-label="Next track">
        <svg width="31.5" height="36" viewBox="0 0 448 512" fill="currentColor" aria-hidden="true"><path d="M384 44v424c0 6.6-5.4 12-12 12h-48c-6.6 0-12-5.4-12-12V291.6l-195.5 181C95.9 489.7 64 475.4 64 448V64c0-27.4 31.9-41.7 52.5-24.6L312 219.3V44c0-6.6 5.4-12 12-12h48c6.6 0 12 5.4 12 12z"/></svg>
      </button>
    </div>`;
  const find = (selector) => element.querySelector(selector);
  const art = find('.art');

  /* --- Touch --- */

  let opening = null; // a timer, standing in for Spotify opening

  function togglePlay() {
    state.playing = !state.playing; // flips at once; the Mac's next spotify.state confirms it
    send('spotify.play_pause');
    if (state.track === null) openSpotify();
    changed();
  }

  // With nothing loaded, play opens Spotify, which goes on with the last song. Until that plays, the
  // button is all that changes, and a second tap calls it off.
  function openSpotify() {
    clearTimeout(opening);
    if (!state.playing) return;
    opening = setTimeout(() => {
      state.track = 0;
      changed();
    }, OPEN_MS);
  }

  function skip(direction) {
    if (state.track === null) return;
    send(direction > 0 ? 'spotify.next' : 'spotify.prev');
    changeTrack(state, direction);
    changed();
  }

  const like = find('.like');
  onTap(like, () => {
    state.liked = !state.liked; // flips at once; the Mac's next spotify.state confirms it
    send('spotify.like', { liked: state.liked });
    if (state.liked) replay(find('.like svg'), 'pop');
    changed();
  });

  // The heart is on the artist's line, which is higher under a title with one line
  const title = find('.track-title');
  new ResizeObserver(() => like.classList.toggle('one-line', title.offsetHeight < 60)).observe(title);

  onTap(find('.play'), togglePlay);
  onTap(find('.next'), () => skip(+1));
  onTap(find('.prev'), () => skip(-1));

  // With its controls on, the art is one big button: tap to play or pause, swipe sideways to skip.
  // A swipe may end off the art, a tap may not.
  let startX = null;
  art.addEventListener('pointerdown', (event) => {
    startX = event.clientX;
    art.setPointerCapture(event.pointerId);
  });
  art.addEventListener('pointerup', (event) => {
    if (startX === null) return;
    const moved = event.clientX - startX;
    startX = null;
    if (moved < -SWIPE_PX) skip(+1);
    else if (moved > SWIPE_PX) skip(-1);
    else if (fingerOn(art.getBoundingClientRect(), event)) togglePlay();
  });
  art.addEventListener('pointercancel', () => { startX = null; });

  // The song keeps going underneath the preview. Only lifting the finger moves playback.
  const zone = find('.seek-zone');
  let pointer = null;
  let seekX;
  let previewMs = state.previewMs ?? null;

  function seekTo(positionMs) {
    state.positionMs = positionMs;
    send('spotify.seek', { position_ms: positionMs });
  }

  function drag(event) {
    if (pointer !== event.pointerId) return;
    const box = zone.getBoundingClientRect();
    const moved = Math.abs(event.clientX - seekX) * zone.offsetWidth / box.width;
    if (previewMs === null && moved < SEEK_PX) return;
    const fraction = Math.max(0, Math.min(1, (event.clientX - box.left) / box.width));
    previewMs = Math.round(fraction * TRACKS[state.track].durationMs);
    changed();
  }

  zone.addEventListener('pointerdown', (event) => {
    if (pointer !== null || event.button !== 0) return;
    pointer = event.pointerId;
    seekX = event.clientX;
    previewMs = null;
    zone.setPointerCapture(pointer);
  });
  zone.addEventListener('pointermove', drag);
  zone.addEventListener('pointerup', (event) => {
    if (pointer !== event.pointerId) return;
    drag(event);
    if (previewMs !== null) seekTo(previewMs);
    pointer = previewMs = null;
    changed();
  });
  function cancelSeek(event) {
    if (pointer !== event.pointerId) return;
    pointer = previewMs = null;
    changed();
  }
  zone.addEventListener('pointercancel', cancelSeek);
  zone.addEventListener('lostpointercapture', cancelSeek);
  zone.addEventListener('keydown', (event) => {
    if (pointer !== null || state.track === null) return;
    const end = TRACKS[state.track].durationMs;
    const target = { ArrowLeft: state.positionMs - 5000, ArrowRight: state.positionMs + 5000, Home: 0, End: end };
    if (!Object.hasOwn(target, event.key)) return;
    event.preventDefault();
    previewMs = null;
    seekTo(Math.max(0, Math.min(end, target[event.key])));
    changed();
  });

  /* --- Rendering --- */

  const minutes = (ms) => `${Math.floor(ms / 60000)}:${String(Math.floor(ms / 1000) % 60).padStart(2, '0')}`;
  let shown; // the track on screen, null for none

  function showTrack(track) {
    title.textContent = track.title;
    find('.track-artist').textContent = track.artist;
    find('.duration').textContent = minutes(track.durationMs);
    find('.art-img').style.backgroundImage = coverUrl(track.cover);
    if (shown !== undefined) {
      if (state.direction > 0) replay(find('.track'), 'in-next', 'in-prev');
      else replay(find('.track'), 'in-prev', 'in-next');
      replay(find('.art-img'), 'fade-in');
    }
  }

  function showNoTrack() {
    title.textContent = state.denied ? 'No access to Spotify' : '';
    find('.track-artist').textContent = state.denied ? 'Allow it on the Mac' : '';
    find('.duration').textContent = '';
  }

  return function render() {
    const track = state.track === null ? null : TRACKS[state.track];
    if (track !== shown) {
      if (shown !== undefined) pointer = previewMs = null;
      if (track) showTrack(track);
      else showNoTrack();
      shown = track;
    }
    element.classList.toggle('playing', state.playing);
    element.classList.toggle('idle', !track);
    find('.prev').disabled = find('.next').disabled = !track;
    find('.play').disabled = !track && state.denied;
    art.disabled = find('.play').disabled || !state.artControls;
    like.hidden = !track || state.liked === null;
    find('.track').classList.toggle('likable', !like.hidden);
    like.classList.toggle('on', Boolean(state.liked));
    like.setAttribute('aria-pressed', Boolean(state.liked));
    const position = previewMs ?? state.positionMs;
    element.classList.toggle('seeking', previewMs !== null);
    find('.position').textContent = track ? minutes(position) : '';
    find('.seek-fill').style.width = track ? `${(position / track.durationMs) * 100}%` : 0;
    zone.setAttribute('aria-valuemax', track ? track.durationMs / 1000 : 0);
    zone.setAttribute('aria-valuenow', Math.floor(position / 1000));
    zone.setAttribute('aria-valuetext', minutes(position));
  };
};
