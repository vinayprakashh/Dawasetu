export function speakText(text, lang = 'en', onEnd) {
  if (typeof window === 'undefined' || !('speechSynthesis' in window) || !text) {
    if (onEnd) onEnd(false)
    return false
  }
  try {
    window.speechSynthesis.cancel()
    const utterance = new SpeechSynthesisUtterance(text)
    utterance.lang = lang === 'kn' ? 'kn-IN' : 'en-IN'
    utterance.rate = 0.92

    const voices = window.speechSynthesis.getVoices ? window.speechSynthesis.getVoices() : []
    const prefix = lang === 'kn' ? 'kn' : 'en'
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

export function stopSpeaking() {
  if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
    try {
      window.speechSynthesis.cancel()
    } catch {
      // ignore speech cancellation failure
    }
  }
}
