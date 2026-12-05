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
  onSearchQuery,
  onOpenKendras,
  isLoading,
  loadingMode,
  errorMessage,
  onClearError,
  initialManualOpen = false,
}) {
  const [manualOpen, setManualOpen] = useState(initialManualOpen)
  const [query, setQuery] = useState('')
  const [localError, setLocalError] = useState('')
  const fileInputRef = useRef(null)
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

  const handleFileChange = (event) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    setLocalError('')
    onClearError?.()
    onScanFile(file)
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
      className="inline-flex items-center gap-1.5 px-3 py-2 rounded-full bg-emerald-container text-on-emerald-container font-label text-label-md tabular-nums shrink-0 transition-transform duration-state-change active:scale-95 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald"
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

      <main className="flex-1 px-gutter-md py-gutter-lg flex flex-col justify-center gap-gutter-lg">
        <div className="text-center flex flex-col gap-gutter-sm">
          <h1 className="font-display text-display-lg-mobile text-on-background text-balance">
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
            capture="environment"
            onChange={handleFileChange}
            className="hidden"
            aria-label={t.scanBtn}
          />

          {/* Massive Central Camera Scan Button */}
          <button
            type="button"
            disabled={isLoading}
            onClick={() => fileInputRef.current?.click()}
            data-component-id="card-interactive"
            data-component-type="card"
            data-component-variant="interactive"
            className="w-full min-h-44 rounded-xl bg-primary text-on-primary p-gutter-lg flex flex-col items-center justify-center text-center gap-4 border-2 border-primary transition-transform duration-state-change ease-state-change active:scale-[0.98] disabled:opacity-75 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-primary-container"
          >
            <span className="w-20 h-20 rounded-full bg-primary-container text-on-primary-container flex items-center justify-center">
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
              <span className="font-headline text-headline-lg-mobile text-on-primary">
                {isLoading && loadingMode === 'scan' ? t.scanningBtn : t.scanBtn}
              </span>
              <span className="font-body text-body-md text-primary-container">
                {isLoading && loadingMode === 'scan' ? t.scanningHint : t.scanHint}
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
            className="w-full min-h-14 px-5 py-4 rounded-lg bg-surface text-primary border-2 border-primary font-label text-label-lg flex items-center justify-center gap-3 transition-transform duration-state-change ease-state-change active:scale-[0.98] focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-primary-container"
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
              className="bg-surface border-2 border-outline-variant rounded-lg p-4 flex flex-col gap-3"
            >
              <label htmlFor="med-input" className="font-label text-label-md text-on-surface">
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
                  className="flex-1 min-h-14 px-4 rounded-md border border-outline bg-background text-on-background font-body text-body-md focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary"
                />
                <button
                  type="submit"
                  disabled={isLoading}
                  className="min-h-14 px-5 rounded-md bg-primary text-on-primary font-label text-label-lg inline-flex items-center justify-center disabled:opacity-70"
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
            className="w-full min-h-12 px-4 py-3 rounded-lg bg-surface-container-low text-on-primary-container border border-outline-variant font-label text-label-md flex items-center justify-center gap-2 transition-transform duration-state-change active:scale-[0.98]"
          >
            <span className="material-symbols-outlined text-xl text-primary" aria-hidden="true">
              storefront
            </span>
            <span>{t.findKendra}</span>
          </button>
        </section>
      </main>

      <footer className="px-gutter-md pb-gutter-lg pt-gutter-sm">
        <div
          role="status"
          data-component-id="alert-info"
          data-component-type="alert"
          data-component-variant="info"
          className="w-full rounded-lg bg-surface-container-low text-on-primary-container border border-outline-variant p-4 flex items-center gap-3"
        >
          <span className="material-symbols-outlined text-primary text-2xl shrink-0" aria-hidden="true">
            shield
          </span>
          <span className="font-body text-body-md">{t.privacyFooter}</span>
        </div>
      </footer>
    </div>
  )
}
