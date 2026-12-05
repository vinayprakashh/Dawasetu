export { loadVoices, speak, stopSpeaking } from './utils/speak'
import { speak } from './utils/speak'

export function speakText(text, lang = 'en', onEnd) {
  const bcp47 = lang === 'kn' ? 'kn-IN' : lang === 'hi' ? 'hi-IN' : 'en-IN'
  return speak(text, bcp47, onEnd)
}
