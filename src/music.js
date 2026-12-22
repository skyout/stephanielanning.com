import carolUrl from './assets/silent-night.mp3';

const VOLUME = 0.55;
const STORAGE_KEY = 'xmas-music';

function readPreference() {
  try {
    return localStorage.getItem(STORAGE_KEY) !== 'off';
  } catch {
    return true;
  }
}

function savePreference(on) {
  try {
    localStorage.setItem(STORAGE_KEY, on ? 'on' : 'off');
  } catch {
    // Private browsing can block storage; the choice then lasts for this visit only.
  }
}

/**
 * Background music with a speaker button.
 *
 * Browsers block sound until the visitor interacts with the page, so this tries to play straight away and,
 * if that is refused, starts on the first tap, drag or key press. The button always shows what is really playing.
 */
export function setupMusic(button) {
  const audio = new Audio(carolUrl);
  audio.loop = true;
  audio.volume = 0;

  let wanted = readPreference();
  let fadeTimer = 0;

  function fadeTo(volume, ms) {
    clearInterval(fadeTimer);
    const from = audio.volume;
    const start = performance.now();
    fadeTimer = setInterval(() => {
      const k = Math.min(1, (performance.now() - start) / ms);
      audio.volume = from + (volume - from) * k;
      if (k === 1) {
        clearInterval(fadeTimer);
        if (volume === 0) audio.pause();
      }
    }, 40);
  }

  function showState(playing) {
    button.classList.toggle('muted', !playing);
    button.setAttribute('aria-pressed', String(playing));
    button.setAttribute('aria-label', playing ? 'Turn music off' : 'Play music');
  }

  async function play() {
    try {
      await audio.play();
    } catch {
      return; // blocked until the visitor interacts; the gesture listeners below try again
    }
    stopWaiting();
    if (!wanted) {
      audio.pause(); // turned off again while playback was starting
      return;
    }
    showState(true);
    fadeTo(VOLUME, 2500);
  }

  const gestures = ['pointerdown', 'pointerup', 'keydown'];
  function onGesture(event) {
    if (button.contains(event.target)) return; // the button's own click handler deals with this one
    if (wanted) play();
  }
  function stopWaiting() {
    for (const type of gestures) removeEventListener(type, onGesture, true);
  }

  button.addEventListener('click', () => {
    const turnOn = button.classList.contains('muted');
    wanted = turnOn;
    savePreference(turnOn);
    if (turnOn) {
      play();
    } else {
      showState(false);
      fadeTo(0, 600);
    }
  });

  // Quiet when the tab is in the background, back when it returns.
  let resume = false;
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) {
      resume = !audio.paused && wanted;
      audio.pause();
    } else if (resume) {
      audio.play().catch(() => showState(false));
    }
  });

  if (wanted) {
    for (const type of gestures) addEventListener(type, onGesture, true);
    play();
  }
}
