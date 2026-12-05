import { API_BASE_URL } from './api'

let activeAudio = null

function speakViaBrowser(text, lang = 'en', onEnd) {
  if (typeof window === 'undefined' || !('speechSynthesis' in window) || !text) {
    if (onEnd) onEnd(false)
    return false
  }
  try {
    window.speechSynthesis.cancel()
    const utterance = new SpeechSynthesisUtterance(text)
    utterance.lang = lang === 'kn' ? 'kn-IN' : lang === 'hi' ? 'hi-IN' : 'en-IN'
    utterance.rate = 0.92

    const voices = window.speechSynthesis.getVoices ? window.speechSynthesis.getVoices() : []
    const prefix = lang === 'kn' ? 'kn' : lang === 'hi' ? 'hi' : 'en'
    const matchingVoice = voices.find((v) => v.lang && v.lang.toLowerCase().startsWith(prefix))
    if (matchingVoice) {
      utterance.voice = matchingVoice
    }

    utterance.onend = () => {
      if (onEnd) onEnd(true)
    }
    utterance.onerror = () => {
      if (onEnd) onEnd(false)
    }
    window.speechSynthesis.speak(utterance)
    return true
  } catch {
    if (onEnd) onEnd(false)
    return false
  }
}

export function speakText(text, lang = 'en', onEnd) {
  if (typeof window === 'undefined' || !text) {
    if (onEnd) onEnd(false)
    return false
  }

  stopSpeaking()

  const voices =
    typeof window !== 'undefined' && 'speechSynthesis' in window && window.speechSynthesis.getVoices
      ? window.speechSynthesis.getVoices()
      : []
  const prefix = lang === 'kn' ? 'kn' : lang === 'hi' ? 'hi' : 'en'
  const hasNativeVoice = voices.some((v) => v.lang && v.lang.toLowerCase().startsWith(prefix))

  // Use the backend neural TTS agent for Kannada (and any language lacking a local browser voice)
  if (lang === 'kn' || !hasNativeVoice) {
    try {
      const ttsUrl = `${API_BASE_URL}/tts?lang=${encodeURIComponent(lang)}&text=${encodeURIComponent(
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
        speakViaBrowser(text, lang, onEnd)
      }
      audio.play().catch(() => {
        if (activeAudio === audio) activeAudio = null
        speakViaBrowser(text, lang, onEnd)
      })
      return true
    } catch {
      return speakViaBrowser(text, lang, onEnd)
    }
  }

  return speakViaBrowser(text, lang, onEnd)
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
