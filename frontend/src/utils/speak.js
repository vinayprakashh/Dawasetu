import { API_BASE_URL } from '../api'

let activeAudio = null
let cachedVoices = []
let voicesLoadedPromise = null

function normalizeLang(code = '') {
  return String(code).trim().replace(/_/g, '-').toLowerCase()
}

function toBcp47(lang = 'en-IN') {
  const norm = normalizeLang(lang)
  if (norm === 'kn' || norm === 'kn-in') return 'kn-IN'
  if (norm === 'hi' || norm === 'hi-in') return 'hi-IN'
  if (norm === 'en' || norm === 'en-in') return 'en-IN'
  return lang || 'en-IN'
}

export function loadVoices() {
  if (typeof window === 'undefined' || !('speechSynthesis' in window)) {
    return Promise.resolve([])
  }

  const immediate = window.speechSynthesis.getVoices ? window.speechSynthesis.getVoices() : []
  if (immediate && immediate.length > 0) {
    cachedVoices = immediate
    return Promise.resolve(immediate)
  }

  if (voicesLoadedPromise) return voicesLoadedPromise

  voicesLoadedPromise = new Promise((resolve) => {
    let settled = false
    const finish = () => {
      if (settled) return
      settled = true
      const voices = window.speechSynthesis.getVoices ? window.speechSynthesis.getVoices() : []
      if (voices && voices.length > 0) {
        cachedVoices = voices
      }
      resolve(cachedVoices)
    }

    if (typeof window.speechSynthesis.addEventListener === 'function') {
      const onVoicesChanged = () => {
        window.speechSynthesis.removeEventListener('voiceschanged', onVoicesChanged)
        finish()
      }
      window.speechSynthesis.addEventListener('voiceschanged', onVoicesChanged)
    } else {
      window.speechSynthesis.onvoiceschanged = finish
    }

    setTimeout(finish, 400)
  })

  return voicesLoadedPromise
}

function findBestVoice(voices, targetLang) {
  if (!Array.isArray(voices) || voices.length === 0) return null
  const targetNorm = normalizeLang(targetLang)
  const prefix = targetNorm.split('-')[0]

  const exact = voices.find((v) => normalizeLang(v.lang) === targetNorm)
  if (exact) return exact

  return voices.find((v) => normalizeLang(v.lang).startsWith(prefix)) || null
}

function speakWithApiTts(text, shortLang, onEnd) {
  try {
    const ttsUrl = `${API_BASE_URL}/tts?lang=${encodeURIComponent(shortLang)}&text=${encodeURIComponent(
      text.slice(0, 750),
    )}`
    const audio = new Audio(ttsUrl)
    activeAudio = audio
    audio.onended = () => {
      if (activeAudio === audio) activeAudio = null
      if (onEnd) onEnd(true)
    }
    audio.onerror = () => {
      if (activeAudio === audio) activeAudio = null
      if (onEnd) onEnd(false)
    }
    audio.play().catch(() => {
      if (activeAudio === audio) activeAudio = null
      if (onEnd) onEnd(false)
    })
    return true
  } catch {
    if (onEnd) onEnd(false)
    return false
  }
}

export function stopSpeaking() {
  if (activeAudio) {
    try {
      activeAudio.pause()
      activeAudio.currentTime = 0
    } catch {
      // ignore audio stop failure
    }
    activeAudio = null
  }
  if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
    try {
      window.speechSynthesis.cancel()
    } catch {
      // ignore speech cancellation failure
    }
  }
}

export function speak(text, lang = 'en-IN', onEnd) {
  if (typeof window === 'undefined' || !text) {
    if (onEnd) onEnd(false)
    return false
  }

  stopSpeaking()

  const bcp47 = toBcp47(lang)
  const shortLang = normalizeLang(bcp47).split('-')[0]
  const hasSpeechApi = 'speechSynthesis' in window && typeof SpeechSynthesisUtterance !== 'undefined'

  const run = (voices) => {
    const match = findBestVoice(voices, bcp47)

    // If Kannada has no local browser voice installed, use the backend edge-tts Kannada neural voice
    if (shortLang === 'kn' && !match) {
      speakWithApiTts(text, 'kn', onEnd)
      return
    }

    if (!hasSpeechApi) {
      speakWithApiTts(text, shortLang, onEnd)
      return
    }

    try {
      window.speechSynthesis.cancel()
      const utterance = new SpeechSynthesisUtterance(text)
      utterance.lang = bcp47
      utterance.rate = 0.9
      if (match) {
        utterance.voice = match
      }
      utterance.onend = () => {
        if (onEnd) onEnd(true)
      }
      utterance.onerror = () => {
        if (shortLang === 'kn') {
          speakWithApiTts(text, 'kn', onEnd)
        } else if (onEnd) {
          onEnd(false)
        }
      }
      window.speechSynthesis.speak(utterance)
    } catch {
      if (shortLang === 'kn') {
        speakWithApiTts(text, 'kn', onEnd)
      } else if (onEnd) {
        onEnd(false)
      }
    }
  }

  if (cachedVoices.length > 0) {
    run(cachedVoices)
  } else {
    loadVoices().then(run)
  }
  return true
}
