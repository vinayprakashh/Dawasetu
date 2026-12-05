import { useEffect, useRef, useState } from 'react'
import { API_BASE_URL, checkExpiryDate } from '../api'
import { formatRupees } from '../i18n'
import { speakText, stopSpeaking } from '../speech'
import TopBar from './TopBar'

const TABLET_PRESETS = [10, 15, 30, 60]

export default function MedicineGuide({
  lang,
  onLangChange,
  t,
  selectedCandidate,
  result,
  tabletsPerMonth,
  onChangeTablets,
  isUpdatingTablets,
  scanExpiryInfo,
  isSavedInBasket,
  onToggleBasketItem,
  onOpenKendras,
  onBack,
  onHome,
}) {
  const [playing, setPlaying] = useState(false)
  const [feedback, setFeedback] = useState(null)
  const [shareNote, setShareNote] = useState('')
  const [expiryInput, setExpiryInput] = useState(scanExpiryInfo?.detected_expiry || '')
  const [expiryState, setExpiryState] = useState(scanExpiryInfo || null)
  const [expiryLoading, setExpiryLoading] = useState(false)
  const [expiryError, setExpiryError] = useState('')
  const audioRef = useRef(null)

  useEffect(() => {
    setExpiryInput(scanExpiryInfo?.detected_expiry || '')
    setExpiryState(scanExpiryInfo || null)
    setExpiryError('')
  }, [selectedCandidate?.id, scanExpiryInfo])

  useEffect(() => {
    return () => {
      stopSpeaking()
      if (audioRef.current) {
        audioRef.current.pause()
      }
    }
  }, [])

  const localizedSummary =
    result.display_text?.[lang] ||
    result.display_text?.kn ||
    result.display_text?.en ||
    `${result.brand} (${result.salt} ${result.strength})`

  const handleTogglePlay = () => {
    if (playing) {
      if (audioRef.current) {
        audioRef.current.pause()
        audioRef.current.currentTime = 0
      }
      stopSpeaking()
      setPlaying(false)
      return
    }

    if (result.audio_url) {
      const fullAudioUrl = result.audio_url.startsWith('http')
        ? result.audio_url
        : `${API_BASE_URL}${result.audio_url}`
      if (!audioRef.current) {
        audioRef.current = new Audio(fullAudioUrl)
      } else if (audioRef.current.src !== fullAudioUrl) {
        audioRef.current.src = fullAudioUrl
      }
      audioRef.current.onended = () => setPlaying(false)
      audioRef.current.onerror = () => {
        setPlaying(true)
        speakText(localizedSummary, lang, () => setPlaying(false))
      }
      setPlaying(true)
      audioRef.current.play().catch(() => {
        speakText(localizedSummary, lang, () => setPlaying(false))
      })
      return
    }

    setPlaying(true)
    const started = speakText(localizedSummary, lang, () => setPlaying(false))
    if (!started) {
      setPlaying(false)
    }
  }

  const handleVerifyExpiry = async (event) => {
    if (event) event.preventDefault()
    setExpiryError('')
    setExpiryLoading(true)
    try {
      const resp = await checkExpiryDate(expiryInput.trim())
      setExpiryState(resp)
    } catch (err) {
      setExpiryError(err?.isNetworkError ? t.networkError : err.message)
    } finally {
      setExpiryLoading(false)
    }
  }

  const handleWhatsappShare = async () => {
    const shareMsg =
      result.share_text ||
      `${result.brand} (${result.salt} ${result.strength}) - ${result.warning}`
    if (navigator.clipboard && navigator.clipboard.writeText) {
      try {
        await navigator.clipboard.writeText(shareMsg)
        setShareNote(t.shareCopied)
        setTimeout(() => setShareNote(''), 3000)
      } catch {
        // clipboard optional
      }
    }
    const url = `https://wa.me/?text=${encodeURIComponent(shareMsg)}`
    window.open(url, '_blank', 'noopener,noreferrer')
  }

  const expiryStatus = expiryState?.expiry_status || 'unconfirmed'
  let expiryBoxClasses = 'bg-amber-container text-on-amber-container border-amber'
  let expiryIcon = 'event_busy'
  if (expiryStatus === 'expired') {
    expiryBoxClasses = 'bg-error-container text-on-error-container border-error'
    expiryIcon = 'dangerous'
  } else if (expiryStatus === 'valid') {
    expiryBoxClasses = 'bg-emerald-soft text-on-emerald-container border-emerald'
    expiryIcon = 'event_available'
  }

  const formBadge = (
    <span className="px-3 py-1.5 rounded-full bg-surface-container-low text-on-primary-container font-label text-label-sm shrink-0">
      {result.form}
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
          onHome()
        }}
        backAriaLabel="Back to Confirm Medicine"
        title={result.brand}
        subtitle={`${result.salt} ${result.strength}`}
        rightBadge={formBadge}
      />

      <main className="flex-1 px-gutter-md py-gutter-md flex flex-col gap-gutter-md">
        {/* 1. Audio Player Card (Top) */}
        <section aria-label="Voice guide player" className="flex flex-col gap-2">
          <div className="rounded-xl bg-primary text-on-primary p-4 flex items-center justify-between gap-3">
            <button
              id="audio-play-btn"
              type="button"
              onClick={handleTogglePlay}
              aria-label={playing ? t.listenPause : t.listenLabel}
              className="w-14 h-14 rounded-full bg-primary-container text-on-primary-container flex items-center justify-center shrink-0 transition-transform duration-state-change active:scale-95 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-on-primary"
            >
              <span id="play-icon" className="material-symbols-outlined text-3xl" aria-hidden="true">
                {playing ? 'pause' : 'play_arrow'}
              </span>
            </button>
            <div className="flex-1 flex flex-col gap-1 min-w-0">
              <span className="font-title text-title-md text-on-primary">
                {playing ? t.listenPause : t.listenLabel}
              </span>
              <span className="font-body text-label-sm text-primary-container">
                {result.audio_url ? t.audioReadyHint : t.audioFallbackHint}
              </span>
              <div className="flex items-center gap-1 h-4 pt-0.5" aria-hidden="true">
                {[2, 4, 3, 5, 3, 4, 2, 4, 3].map((h, i) => (
                  <span
                    key={i}
                    className={`w-1 rounded-full bg-primary-container ${
                      playing ? 'animate-pulse' : ''
                    }`}
                    style={{ height: `${h * 3}px` }}
                  />
                ))}
              </div>
            </div>
            <span
              className="material-symbols-outlined text-3xl text-primary-container shrink-0"
              aria-hidden="true"
            >
              graphic_eq
            </span>
          </div>

          <div className="rounded-lg bg-primary-soft border border-outline-variant p-3 text-on-primary-container font-body text-body-md">
            {localizedSummary}
          </div>
          {Array.isArray(result.conditions) && result.conditions.length > 0 ? (
            <div className="flex flex-wrap items-center gap-1.5 px-1">
              <span className="font-label text-label-sm text-on-surface-variant">
                {lang === 'kn' ? 'ಬಳಕೆ:' : 'For:'}
              </span>
              {result.conditions.map((cond) => (
                <span
                  key={cond}
                  className="px-2.5 py-0.5 rounded-full bg-emerald-soft text-on-emerald-container font-label text-label-sm"
                >
                  {cond}
                </span>
              ))}
            </div>
          ) : null}
        </section>

        {/* 2. Price & Savings Comparison Card */}
        <section
          aria-label="Price and generic savings comparison"
          data-component-id="card-elevated"
          data-component-type="card"
          data-component-variant="elevated"
          className="bg-surface text-on-surface border-2 border-emerald rounded-lg p-4 flex flex-col gap-4"
        >
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <h2 className="font-title text-title-lg text-on-surface">{t.priceTitle}</h2>
            <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-surface-container-low text-on-primary-container font-label text-label-sm">
              <span className="material-symbols-outlined text-sm" aria-hidden="true">
                verified
              </span>
              <span>{t.officialTag}</span>
            </span>
          </div>

          <p className="font-body text-body-md text-on-surface-variant">
            {t.exactSameSalt}: {result.salt} {result.strength} • {result.form}
          </p>

          <div className="grid grid-cols-2 gap-3">
            <div className="rounded-md bg-background border border-outline-variant p-3 flex flex-col gap-1">
              <span className="font-label text-label-sm text-on-surface-variant">
                {t.brandedLabel}
              </span>
              <span className="font-headline text-headline-lg-mobile text-on-surface line-through tabular-nums">
                {formatRupees(result.brand_price_per_tablet)}
              </span>
              <span className="font-label text-label-sm text-outline">{result.brand}</span>
            </div>
            <div className="rounded-md bg-emerald-soft border-2 border-emerald p-3 flex flex-col gap-1">
              <span className="font-label text-label-sm text-on-emerald-container">
                {t.genericLabel}
              </span>
              <span className="font-headline text-headline-lg-mobile text-emerald tabular-nums">
                {formatRupees(result.generic_price_per_tablet)}
              </span>
              <span className="font-label text-label-sm text-on-emerald-container">
                {t.genericProviderTag}
              </span>
            </div>
          </div>

          <div className="rounded-lg bg-emerald text-on-emerald px-4 py-3 flex items-center justify-center gap-2 text-center">
            <span className="material-symbols-outlined text-2xl shrink-0" aria-hidden="true">
              savings
            </span>
            <span className="font-label text-label-lg tabular-nums">
              {t.savePerTabletPrefix} {formatRupees(result.saving_per_tablet)}/{t.perTabletHint} •{' '}
              {formatRupees(result.monthly_saving)}/{t.perMonthSuffix}
            </span>
          </div>
        </section>

        {/* 3. Verified Salt Details & Monthly Savings Calculator (No Dosage Advice) */}
        <section
          aria-label="Salt details and monthly savings calculator"
          className="bg-surface text-on-surface border border-outline-variant rounded-lg p-4 flex flex-col gap-4"
        >
          <h2 className="font-title text-title-lg text-on-surface">{t.detailsTitle}</h2>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="rounded-md bg-surface-container-low p-3 flex items-center gap-3">
              <span
                className="material-symbols-outlined text-primary text-3xl shrink-0"
                aria-hidden="true"
              >
                science
              </span>
              <div className="flex flex-col min-w-0">
                <span className="font-label text-label-sm text-on-surface-variant">
                  {t.activeSaltLabel}
                </span>
                <span className="font-label text-label-lg text-on-primary-container break-words">
                  {result.salt}
                </span>
              </div>
            </div>
            <div className="rounded-md bg-surface-container-low p-3 flex items-center gap-3">
              <span
                className="material-symbols-outlined text-primary text-3xl shrink-0"
                aria-hidden="true"
              >
                medication
              </span>
              <div className="flex flex-col min-w-0">
                <span className="font-label text-label-sm text-on-surface-variant">
                  {t.strengthFormLabel}
                </span>
                <span className="font-label text-label-lg text-on-primary-container break-words">
                  {result.strength} • {result.form}
                </span>
              </div>
            </div>
          </div>

          <div className="flex flex-col gap-2">
            <span className="font-label text-label-md text-on-surface-variant">
              {t.monthlyQtyLabel}
            </span>
            <div className="grid grid-cols-4 gap-2 text-center">
              {TABLET_PRESETS.map((qty) => {
                const active = tabletsPerMonth === qty
                return (
                  <button
                    key={qty}
                    type="button"
                    disabled={isUpdatingTablets}
                    onClick={() => onChangeTablets(qty)}
                    className={`rounded-md p-2.5 flex flex-col items-center gap-1 border transition-colors duration-state-change ${
                      active
                        ? 'bg-emerald-soft border-2 border-emerald text-on-emerald-container'
                        : 'bg-background border-outline-variant text-on-surface hover:bg-surface-container-low'
                    }`}
                  >
                    <span className="font-headline text-title-md tabular-nums">{qty}</span>
                    <span className="font-label text-label-sm">{t.tabletsUnit}</span>
                  </button>
                )
              })}
            </div>
          </div>

          <button
            type="button"
            onClick={onToggleBasketItem}
            className={`w-full min-h-12 px-4 py-3 rounded-lg font-label text-label-lg flex items-center justify-center gap-2 transition-transform duration-state-change active:scale-[0.98] ${
              isSavedInBasket
                ? 'bg-emerald-container text-on-emerald-container border-2 border-emerald'
                : 'bg-surface text-primary border-2 border-primary'
            }`}
          >
            <span className="material-symbols-outlined text-2xl" aria-hidden="true">
              {isSavedInBasket ? 'check_circle' : 'add_circle'}
            </span>
            <span>{isSavedInBasket ? t.addedToSavingsBtn : t.addToSavingsBtn}</span>
          </button>

          <p className="font-body text-label-md text-on-surface-variant">{t.noDosageNote}</p>
        </section>

        {/* 4. Expiry Check Banner */}
        <section
          aria-label="Expiry verification"
          className={`w-full rounded-lg border-2 p-4 flex flex-col gap-3 ${expiryBoxClasses}`}
        >
          <div className="flex items-start gap-3">
            <span className="material-symbols-outlined text-3xl shrink-0" aria-hidden="true">
              {expiryIcon}
            </span>
            <div className="flex flex-col gap-0.5 min-w-0 flex-1">
              <span className="font-label text-label-lg">{t.expiryTitle}</span>
              <span className="font-body text-body-md">
                {expiryState
                  ? lang === 'kn'
                    ? t.expiryStatusMessages?.[expiryStatus] || expiryState.message
                    : expiryState.message || t.expiryStatusMessages?.[expiryStatus]
                  : t.expiryUnconfirmedPrompt}
              </span>
              {expiryState?.expiry_date ? (
                <span className="font-mono text-mono-md pt-0.5">
                  {t.expiryDetectedPrefix}: {expiryState.expiry_date}
                </span>
              ) : null}
            </div>
          </div>

          <form onSubmit={handleVerifyExpiry} className="flex gap-2">
            <input
              type="text"
              value={expiryInput}
              onChange={(e) => setExpiryInput(e.target.value)}
              placeholder={t.expiryInputPlaceholder}
              aria-label={t.expiryTitle}
              className="flex-1 min-h-12 px-3 rounded-md border border-outline bg-surface text-on-surface font-mono text-mono-md focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary"
            />
            <button
              type="submit"
              disabled={expiryLoading}
              className="min-h-12 px-4 rounded-md bg-amber text-on-amber font-label text-label-md inline-flex items-center justify-center gap-1 shrink-0"
            >
              <span className="material-symbols-outlined text-xl" aria-hidden="true">
                check
              </span>
              <span>{t.expiryVerifyBtn}</span>
            </button>
          </form>

          {expiryError ? <span className="font-body text-label-md">{expiryError}</span> : null}
        </section>

        {/* 5. Action Buttons */}
        <section className="flex flex-col gap-3">
          <button
            type="button"
            onClick={() => {
              stopSpeaking()
              onOpenKendras()
            }}
            className="w-full min-h-14 px-5 py-4 rounded-lg bg-primary text-on-primary font-label text-label-lg flex items-center justify-center gap-3 transition-transform duration-state-change active:scale-[0.98]"
          >
            <span className="material-symbols-outlined text-2xl" aria-hidden="true">
              near_me
            </span>
            <span>{t.findKendra}</span>
          </button>

          <button
            id="whatsapp-share-btn"
            type="button"
            onClick={handleWhatsappShare}
            className="w-full min-h-14 px-5 py-4 rounded-lg bg-emerald text-on-emerald font-label text-label-lg flex items-center justify-center gap-3 transition-transform duration-state-change active:scale-[0.98]"
          >
            <span className="material-symbols-outlined text-2xl" aria-hidden="true">
              share
            </span>
            <span>{t.shareWhatsapp}</span>
          </button>

          {shareNote ? (
            <p className="font-label text-label-md text-emerald text-center">{shareNote}</p>
          ) : null}

          <div className="bg-surface border border-outline-variant rounded-lg p-3 flex items-center justify-between gap-3">
            <div className="flex flex-col">
              <span className="font-label text-label-lg text-on-surface">{t.feedbackPrompt}</span>
              {feedback ? (
                <span className="font-body text-label-sm text-emerald">{t.feedbackThanks}</span>
              ) : null}
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                aria-label={t.feedbackYesAria}
                onClick={() => setFeedback('yes')}
                className={`feedback-btn w-14 h-14 rounded-lg bg-emerald-soft text-emerald border border-emerald flex items-center justify-center ${
                  feedback === 'yes' ? 'ring-4 ring-primary' : ''
                }`}
              >
                <span className="material-symbols-outlined text-2xl" aria-hidden="true">
                  thumb_up
                </span>
              </button>
              <button
                type="button"
                aria-label={t.feedbackNoAria}
                onClick={() => setFeedback('no')}
                className={`feedback-btn w-14 h-14 rounded-lg bg-amber-container text-on-amber-container border border-amber flex items-center justify-center ${
                  feedback === 'no' ? 'ring-4 ring-primary' : ''
                }`}
              >
                <span className="material-symbols-outlined text-2xl" aria-hidden="true">
                  thumb_down
                </span>
              </button>
            </div>
          </div>
        </section>
      </main>

      {/* 6. Mandatory Safety Footer */}
      <footer className="px-gutter-md pb-gutter-lg pt-2">
        <div className="rounded-lg bg-amber-container text-on-amber-container border-2 border-amber p-4 flex items-start gap-3">
          <span
            className="material-symbols-outlined text-on-amber-container text-2xl shrink-0"
            aria-hidden="true"
          >
            warning
          </span>
          <div className="flex flex-col gap-1">
            <p className="font-label text-label-md">
              {result.warning || 'Ask a doctor or pharmacist before switching'}
            </p>
            {lang === 'kn' ? (
              <p className="font-body text-label-md">{t.safetyDisclaimer}</p>
            ) : null}
          </div>
        </div>
      </footer>
    </div>
  )
}
