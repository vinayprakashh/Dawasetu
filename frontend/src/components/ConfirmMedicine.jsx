import { useEffect, useState } from 'react'
import { speak, stopSpeaking } from '../utils/speak'
import { buildMedicineSpeechText } from '../utils/kannadaSpeech'
import TopBar from './TopBar'

function formIcon(form, index) {
  const lower = (form || '').toLowerCase()
  if (lower.includes('syrup') || lower.includes('liquid')) return 'medication_liquid'
  return index === 0 ? 'pill' : 'medication'
}

export default function ConfirmMedicine({
  lang,
  onLangChange,
  t,
  candidates,
  onSelectCandidate,
  onNotFound,
  onBack,
  selectingId,
  errorMessage,
}) {
  const [speakingKey, setSpeakingKey] = useState(null)

  useEffect(() => {
    stopSpeaking()
    setSpeakingKey(null)
  }, [lang])

  useEffect(() => {
    return () => {
      stopSpeaking()
    }
  }, [])

  const speechLang = lang === 'kn' ? 'kn-IN' : 'en-IN'

  const handleSpeakCandidate = (candidate) => {
    const key = candidate.id
    if (speakingKey === key) {
      stopSpeaking()
      setSpeakingKey(null)
      return
    }
    const text = buildMedicineSpeechText(candidate, lang)
    setSpeakingKey(key)
    speak(text, speechLang, () => setSpeakingKey(null))
  }

  const handleSpeakAll = () => {
    if (speakingKey === 'all') {
      stopSpeaking()
      setSpeakingKey(null)
      return
    }
    const parts = candidates.map((c, idx) => {
      const desc = buildMedicineSpeechText(c, lang)
      return lang === 'kn' ? `ಆಯ್ಕೆ ${idx + 1}: ${desc}` : `Option ${idx + 1}: ${desc}`
    })
    const fullText = `${t.confirmTitle} ${parts.join(' ')}`
    setSpeakingKey('all')
    speak(fullText, speechLang, () => setSpeakingKey(null))
  }

  const safetyBadge = (
    <span className="inline-flex items-center gap-1 px-3 py-1.5 rounded-full bg-lime text-on-lime border border-ink font-label text-label-sm shrink-0">
      <span className="material-symbols-outlined text-base" aria-hidden="true">
        verified_user
      </span>
      <span>{t.safetyStep}</span>
    </span>
  )

  return (
    <div className="min-h-screen max-w-md mx-auto flex flex-col bg-background">
      <TopBar
        lang={lang}
        onLangChange={onLangChange}
        onBack={() => {
          stopSpeaking()
          onBack()
        }}
        onHome={() => {
          stopSpeaking()
          onBack()
        }}
        backAriaLabel="Back to Home"
        rightBadge={safetyBadge}
      />

      <main className="flex-1 px-gutter-md py-gutter-lg flex flex-col gap-gutter-md">
        <div className="flex items-center justify-between gap-3">
          <div className="flex flex-col gap-1">
            <h1 className="font-headline text-headline-lg-mobile text-on-background text-balance">
              {t.confirmTitle}
            </h1>
            <p className="font-body text-body-md text-on-surface-variant">{t.confirmSub}</p>
          </div>
          <button
            id="speak-all-btn"
            type="button"
            onClick={handleSpeakAll}
            aria-label={t.speakAllAria}
            className={`w-14 h-14 rounded-full bg-lime text-on-lime border-2 border-ink inline-flex items-center justify-center shrink-0 transition-transform duration-state-change active:scale-95 ${
              speakingKey === 'all' ? 'ring-4 ring-ink' : ''
            }`}
          >
            <span className="material-symbols-outlined text-3xl" aria-hidden="true">
              volume_up
            </span>
          </button>
        </div>

        {errorMessage ? (
          <div
            role="alert"
            className="w-full rounded-lg bg-error-container text-on-error-container border-2 border-error p-3.5 flex items-center gap-3"
          >
            <span className="material-symbols-outlined text-2xl shrink-0" aria-hidden="true">
              error
            </span>
            <span className="font-body text-body-md flex-1">{errorMessage}</span>
          </div>
        ) : null}

        <section aria-label="Medicine candidates" className="flex flex-col gap-gutter-md">
          {candidates.slice(0, 3).map((candidate, index) => {
            const isSelecting = selectingId === candidate.id
            const cardThemes = [
              {
                card: 'bg-surface-container text-ink',
                icon: 'bg-lime text-on-lime border-2 border-ink',
                subtext: 'text-on-surface-variant',
                strengthPill: 'bg-surface text-ink border border-ink',
                formPill: 'bg-lime text-on-lime border border-ink',
                speakBtn: 'bg-surface text-ink border-2 border-ink',
                selectBtn: 'bg-ink text-lime',
              },
              {
                card: 'bg-lime text-on-lime',
                icon: 'bg-ink text-lime',
                subtext: 'text-ink',
                strengthPill: 'bg-surface text-ink border border-ink',
                formPill: 'bg-surface text-ink border border-ink',
                speakBtn: 'bg-surface text-ink border-2 border-ink',
                selectBtn: 'bg-ink text-on-ink',
              },
              {
                card: 'bg-surface text-ink',
                icon: 'bg-surface-container text-ink border-2 border-ink',
                subtext: 'text-on-surface-variant',
                strengthPill: 'bg-surface-container text-ink border border-ink',
                formPill: 'bg-lime text-on-lime border border-ink',
                speakBtn: 'bg-lime text-on-lime border-2 border-ink',
                selectBtn: 'bg-ink text-lime',
              },
            ]
            const theme = cardThemes[index % cardThemes.length]
            return (
              <article
                key={candidate.id}
                data-component-id="card-action"
                data-component-type="card"
                data-component-variant="action"
                className={`${theme.card} border-2 border-b-4 border-ink rounded-lg p-4 flex flex-col gap-4`}
              >
                <header className="flex items-start justify-between gap-3">
                  <div className="flex items-start gap-3 min-w-0">
                    <div className={`w-14 h-14 rounded-md ${theme.icon} flex items-center justify-center shrink-0`}>
                      <span className="material-symbols-outlined text-3xl" aria-hidden="true">
                        {formIcon(candidate.form, index)}
                      </span>
                    </div>
                    <div className="flex flex-col gap-1 min-w-0">
                      <h2 className="font-title text-title-lg text-ink">{candidate.brand}</h2>
                      <p className={`font-body text-body-md ${theme.subtext} break-words`}>
                        {t.saltPrefix}: {candidate.salt}
                      </p>
                      <div className="flex flex-wrap items-center gap-2 pt-1">
                        <span className={`px-2.5 py-1 rounded-sm ${theme.strengthPill} font-mono text-mono-md tabular-nums`}>
                          {candidate.strength}
                        </span>
                        <span className={`px-2.5 py-1 rounded-sm ${theme.formPill} font-label text-label-sm`}>
                          {candidate.form}
                        </span>
                      </div>
                      {Array.isArray(candidate.conditions) && candidate.conditions.length > 0 ? (
                        <div className="flex flex-wrap items-center gap-1.5 pt-1.5">
                          <span className={`font-label text-label-sm ${theme.subtext}`}>
                            {lang === 'kn' ? 'ಬಳಕೆ:' : 'For:'}
                          </span>
                          {candidate.conditions.map((cond) => (
                            <span
                              key={cond}
                              className="px-2 py-0.5 rounded-full bg-surface text-ink border border-ink font-label text-label-sm"
                            >
                              {cond}
                            </span>
                          ))}
                        </div>
                      ) : null}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleSpeakCandidate(candidate)}
                    aria-label={`Listen to ${candidate.brand}`}
                    className={`speak-card-btn w-14 h-14 rounded-full ${theme.speakBtn} flex items-center justify-center shrink-0 transition-transform duration-state-change active:scale-95 ${
                      speakingKey === candidate.id ? 'ring-4 ring-ink' : ''
                    }`}
                  >
                    <span className="material-symbols-outlined text-2xl" aria-hidden="true">
                      volume_up
                    </span>
                  </button>
                </header>
                <footer>
                  <button
                    type="button"
                    disabled={Boolean(selectingId)}
                    onClick={() => {
                      stopSpeaking()
                      onSelectCandidate(candidate)
                    }}
                    className={`w-full min-h-14 px-5 py-3 rounded-md ${theme.selectBtn} font-label text-label-lg flex items-center justify-center gap-2 transition-transform duration-state-change active:translate-y-0.5 disabled:opacity-70`}
                  >
                    <span className="material-symbols-outlined text-2xl" aria-hidden="true">
                      {isSelecting ? 'hourglass_top' : 'check_circle'}
                    </span>
                    <span>{isSelecting ? t.selectingBtn : t.selectBtn}</span>
                  </button>
                </footer>
              </article>
            )
          })}
        </section>

        <div className="pt-gutter-sm pb-gutter-md">
          <button
            type="button"
            onClick={() => {
              stopSpeaking()
              onNotFound()
            }}
            className="w-full min-h-14 px-5 py-4 rounded-md bg-amber-container text-on-amber-container border-2 border-b-4 border-ink font-label text-label-lg flex items-center justify-center gap-3 transition-transform duration-state-change active:translate-y-0.5"
          >
            <span className="material-symbols-outlined text-2xl" aria-hidden="true">
              help
            </span>
            <span>{t.notFoundBtn}</span>
          </button>
        </div>
      </main>
    </div>
  )
}
