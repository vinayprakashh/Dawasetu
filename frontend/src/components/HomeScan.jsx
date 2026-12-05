import { useEffect, useRef, useState } from 'react'
import { formatRupees } from '../i18n'
import TopBar from './TopBar'

export default function HomeScan({
  lang,
  onLangChange,
  t,
  totalSaved,
  onOpenSavings,
  onScanFile,
  onScanPrescriptionFile,
  onSearchQuery,
  onOpenKendras,
  onOpenKendraAdmin,
  isLoading,
  loadingMode,
  errorMessage,
  onClearError,
  initialManualOpen = false,
}) {
  const [manualOpen, setManualOpen] = useState(initialManualOpen)
  const [query, setQuery] = useState('')
  const [localError, setLocalError] = useState('')
  const [rxConsentOpen, setRxConsentOpen] = useState(false)
  const fileInputRef = useRef(null)
  const rxFileInputRef = useRef(null)
  const searchInputRef = useRef(null)

  useEffect(() => {
    if (initialManualOpen) {
      setManualOpen(true)
    }
  }, [initialManualOpen])

  useEffect(() => {
    if (manualOpen && searchInputRef.current) {
      searchInputRef.current.focus()
    }
  }, [manualOpen])

  const handleFileSelected = (event, handler) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    setLocalError('')
    onClearError?.()
    handler?.(file)
  }

  const handleSearchSubmit = (event) => {
    event.preventDefault()
    const trimmed = query.trim()
    if (!trimmed) {
      setLocalError(t.emptySearchError)
      searchInputRef.current?.focus()
      return
    }
    setLocalError('')
    onClearError?.()
    onSearchQuery(trimmed)
  }

  const combinedError = localError || errorMessage

  const rightBadge = (
    <button
      type="button"
      onClick={onOpenSavings}
      data-component-id="badge-success"
      data-component-type="badge"
      data-component-variant="success"
      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-lime text-on-lime border-2 border-ink font-label text-label-md tabular-nums shrink-0 transition-transform duration-state-change active:scale-95 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ink"
    >
      <span className="material-symbols-outlined text-lg" aria-hidden="true">
        savings
      </span>
      <span>
        {t.savedBadgePrefix}: {formatRupees(totalSaved)}
      </span>
    </button>
  )

  return (
    <div className="min-h-screen max-w-md mx-auto flex flex-col justify-between bg-background">
      <TopBar
        lang={lang}
        onLangChange={onLangChange}
        onHome={() => {}}
        title="DawaSetu"
        subtitle={t.tagline}
        rightBadge={rightBadge}
      />

      <main className="flex-1 px-gutter-md py-gutter-md flex flex-col justify-start gap-gutter-md">
        <div className="flex flex-col gap-gutter-sm">
          <span className="self-start px-2.5 py-1 rounded-sm bg-lime text-on-lime border border-ink font-label text-label-sm inline-flex items-center gap-1.5">
            <span className="material-symbols-outlined text-base" aria-hidden="true">
              health_and_safety
            </span>
            <span>{lang === 'kn' ? 'ಧ್ವನಿ ಮತ್ತು ಜೆನೆರಿಕ್ ಮಾರ್ಗದರ್ಶಿ' : 'Voice & Generic Guide'}</span>
          </span>
          <h1 className="font-display text-display-lg-mobile text-ink text-balance">
            {t.heroTitle}
          </h1>
          <p className="font-body text-body-lg text-on-surface-variant text-pretty">
            {t.heroSubtitle}
          </p>
        </div>

        {combinedError ? (
          <div
            role="alert"
            className="w-full rounded-lg bg-error-container text-on-error-container border-2 border-error p-3.5 flex items-center gap-3"
          >
            <span className="material-symbols-outlined text-2xl shrink-0" aria-hidden="true">
              error
            </span>
            <span className="font-body text-body-md flex-1">{combinedError}</span>
          </div>
        ) : null}

        <section className="flex flex-col gap-gutter-md">
          <input
            ref={fileInputRef}
            type="file"
            accept="image/*"
            onChange={(e) => handleFileSelected(e, onScanFile)}
            className="hidden"
            aria-label={t.scanBtn}
          />
          <input
            ref={rxFileInputRef}
            type="file"
            accept="image/*"
            onChange={(e) => handleFileSelected(e, onScanPrescriptionFile)}
            className="hidden"
            aria-label={t.uploadRxBtn}
          />

          {/* Massive Central Camera Scan Button */}
          <button
            type="button"
            disabled={isLoading}
            onClick={() => fileInputRef.current?.click()}
            data-component-id="card-interactive"
            data-component-type="card"
            data-component-variant="interactive"
            className="w-full min-h-44 rounded-xl bg-lime text-on-lime border-2 border-b-4 border-ink p-gutter-lg flex flex-col items-center justify-center text-center gap-4 transition-transform duration-state-change ease-state-change active:translate-y-0.5 disabled:opacity-75 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-ink"
          >
            <span className="w-20 h-20 rounded-full bg-ink text-lime flex items-center justify-center">
              <span
                className={`material-symbols-outlined text-5xl ${
                  isLoading && loadingMode === 'scan' ? 'animate-pulse' : ''
                }`}
                aria-hidden="true"
              >
                {isLoading && loadingMode === 'scan' ? 'hourglass_top' : 'document_scanner'}
              </span>
            </span>
            <div className="flex flex-col gap-1">
              <span className="font-headline text-headline-lg-mobile text-ink">
                {isLoading && loadingMode === 'scan' ? t.scanningBtn : t.scanBtn}
              </span>
              <span className="font-body text-body-md text-on-surface-variant">
                {isLoading && loadingMode === 'scan' ? t.scanningHint : t.scanHint}
              </span>
            </div>
          </button>

          {/* Separate Upload Prescription Button */}
          <button
            id="upload-prescription-btn"
            type="button"
            disabled={isLoading}
            onClick={() => {
              setLocalError('')
              onClearError?.()
              setRxConsentOpen(true)
            }}
            className="w-full min-h-14 px-5 py-3.5 rounded-lg bg-primary-container text-on-primary-container border-2 border-primary flex items-center justify-center gap-3 transition-transform duration-state-change ease-state-change active:scale-[0.98] disabled:opacity-75 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-primary-container"
          >
            <span
              className={`material-symbols-outlined text-2xl shrink-0 ${
                isLoading && loadingMode === 'prescription' ? 'animate-pulse' : ''
              }`}
              aria-hidden="true"
            >
              {isLoading && loadingMode === 'prescription' ? 'hourglass_top' : 'prescriptions'}
            </span>
            <div className="flex flex-col items-start text-left">
              <span className="font-label text-label-lg leading-tight">
                {isLoading && loadingMode === 'prescription' ? t.scanningRxBtn : t.uploadRxBtn}
              </span>
              <span className="font-body text-label-sm text-on-primary-container/80">
                {isLoading && loadingMode === 'prescription' ? t.scanningRxHint : t.uploadRxHint}
              </span>
            </div>
          </button>

          {/* Secondary Large Button: Type Medicine Name */}
          <button
            id="manual-search-btn"
            type="button"
            disabled={isLoading}
            onClick={() => {
              setLocalError('')
              setManualOpen((prev) => !prev)
            }}
            data-component-id="button-secondary"
            data-component-type="button"
            data-component-variant="secondary"
            className="w-full min-h-14 px-5 py-4 rounded-md bg-surface text-ink border-2 border-b-4 border-ink font-label text-label-lg flex items-center justify-center gap-3 transition-transform duration-state-change ease-state-change active:translate-y-0.5 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-lime"
          >
            <span className="material-symbols-outlined text-2xl" aria-hidden="true">
              keyboard
            </span>
            <span>{t.typeBtn}</span>
          </button>

          {/* Manual Search Input Drawer */}
          {manualOpen ? (
            <form
              id="manual-search-box"
              onSubmit={handleSearchSubmit}
              className="bg-surface-container border-2 border-ink rounded-lg p-4 flex flex-col gap-3"
            >
              <label htmlFor="med-input" className="font-label text-label-md text-ink">
                {t.typePrompt}
              </label>
              <div className="flex gap-2">
                <input
                  id="med-input"
                  ref={searchInputRef}
                  type="text"
                  value={query}
                  onChange={(e) => {
                    setQuery(e.target.value)
                    if (localError) setLocalError('')
                  }}
                  placeholder={t.typePlaceholder}
                  className="flex-1 min-h-14 px-4 rounded-md border-2 border-ink bg-surface text-ink font-body text-body-md focus:border-ink focus:outline-none focus:ring-2 focus:ring-lime"
                />
                <button
                  type="submit"
                  disabled={isLoading}
                  className="min-h-14 px-5 rounded-md bg-ink text-lime font-label text-label-lg inline-flex items-center justify-center disabled:opacity-70"
                >
                  <span>{isLoading && loadingMode === 'search' ? t.searchingBtn : t.searchGo}</span>
                </button>
              </div>
            </form>
          ) : null}

          {/* Quick Kendra Finder Button */}
          <button
            type="button"
            onClick={onOpenKendras}
            className="w-full min-h-12 px-4 py-3 rounded-md bg-surface text-ink border-2 border-b-4 border-ink font-label text-label-md flex items-center justify-center gap-2 transition-transform duration-state-change active:translate-y-0.5"
          >
            <span className="material-symbols-outlined text-xl text-ink" aria-hidden="true">
              storefront
            </span>
            <span>{t.findKendra}</span>
          </button>

          {/* Kendra Admin Button */}
          <button
            type="button"
            onClick={onOpenKendraAdmin}
            className="w-full min-h-12 px-4 py-3 rounded-md bg-surface-container-low text-ink border border-outline-variant font-label text-label-md flex items-center justify-center gap-2 transition-transform duration-state-change active:translate-y-0.5"
          >
            <span className="material-symbols-outlined text-xl text-ink" aria-hidden="true">
              admin_panel_settings
            </span>
            <span>{t.kendraOwnerTitle || 'Kendra Admin'}</span>
          </button>
        </section>
      </main>

      <footer className="px-gutter-md pb-gutter-lg pt-gutter-sm">
        <div
          role="status"
          data-component-id="alert-info"
          data-component-type="alert"
          data-component-variant="info"
          className="w-full rounded-lg bg-surface-container text-ink border-2 border-ink p-4 flex items-center gap-3"
        >
          <span className="w-10 h-10 rounded-full bg-ink text-lime flex items-center justify-center shrink-0">
            <span className="material-symbols-outlined text-xl" aria-hidden="true">
              shield
            </span>
          </span>
          <span className="font-body text-body-md">{t.privacyFooter}</span>
        </div>
      </footer>

      {rxConsentOpen ? (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="rx-consent-title"
          className="fixed inset-0 z-40 bg-black/50 flex items-center justify-center p-gutter-md"
        >
          <div className="w-full max-w-md rounded-xl bg-surface border-2 border-primary p-5 flex flex-col gap-4 shadow-lg">
            <div className="flex items-start gap-3">
              <span className="material-symbols-outlined text-amber text-2xl shrink-0" aria-hidden="true">
                privacy_tip
              </span>
              <div className="flex flex-col gap-1.5">
                <h2 id="rx-consent-title" className="font-headline text-title-lg text-on-surface">
                  {t.rxConsentTitle}
                </h2>
                <p className="font-body text-body-md text-on-surface-variant">{t.rxConsentBody}</p>
              </div>
            </div>
            <div className="flex flex-col sm:flex-row gap-2 justify-end">
              <button
                type="button"
                onClick={() => setRxConsentOpen(false)}
                className="min-h-12 px-4 py-2.5 rounded-lg bg-surface-container-low text-on-surface border border-outline-variant font-label text-label-md"
              >
                {t.rxConsentCancel}
              </button>
              <button
                type="button"
                id="rx-consent-confirm-btn"
                onClick={() => {
                  setRxConsentOpen(false)
                  rxFileInputRef.current?.click()
                }}
                className="min-h-12 px-4 py-2.5 rounded-lg bg-primary text-on-primary font-label text-label-md"
              >
                {t.rxConsentConfirm}
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  )
}
