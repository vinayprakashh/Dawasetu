import { useEffect, useState } from 'react'
import { searchKendras, setStock } from '../api'
import TopBar from './TopBar'

export default function KendraList({
  lang,
  onLangChange,
  t,
  activeGenericId = '',
  onBack,
  onHome,
}) {
  const [area, setArea] = useState('')
  const [kendras, setKendras] = useState([])
  const [loading, setLoading] = useState(true)
  const [errorMessage, setErrorMessage] = useState('')
  const [genericIdInput, setGenericIdInput] = useState(
    activeGenericId !== undefined && activeGenericId !== null && activeGenericId !== ''
      ? String(activeGenericId)
      : '1',
  )
  const [qtyDrafts, setQtyDrafts] = useState({})
  const [savingId, setSavingId] = useState(null)
  const [savedNoticeId, setSavedNoticeId] = useState(null)
  const [stockUpdateError, setStockUpdateError] = useState('')

  useEffect(() => {
    if (activeGenericId !== undefined && activeGenericId !== null && activeGenericId !== '') {
      setGenericIdInput(String(activeGenericId))
    }
  }, [activeGenericId])

  const loadKendras = async (filterArea = '') => {
    setLoading(true)
    setErrorMessage('')
    try {
      const data = await searchKendras(filterArea)
      setKendras(data.kendras || [])
    } catch (err) {
      setErrorMessage(err?.isNetworkError ? t.networkError : err.message)
      setKendras([])
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadKendras('')
  }, [])

  const handleFilterSubmit = (event) => {
    event.preventDefault()
    loadKendras(area)
  }

  const handleSaveStock = async (kendraId, nextQty) => {
    const parsedQty = Math.max(0, Number.parseInt(nextQty, 10) || 0)
    const parsedGeneric = Number.isNaN(Number(genericIdInput))
      ? genericIdInput.trim()
      : Number(genericIdInput)
    setStockUpdateError('')
    setSavingId(kendraId)
    setSavedNoticeId(null)
    try {
      await setStock(kendraId, { generic_id: parsedGeneric, qty: parsedQty })
      setQtyDrafts((prev) => ({ ...prev, [kendraId]: String(parsedQty) }))
      setSavedNoticeId(kendraId)
    } catch (err) {
      setStockUpdateError(err?.isNetworkError ? t.networkError : err.message)
    } finally {
      setSavingId(null)
    }
  }

  const pmbjpBadge = (
    <span className="inline-flex items-center gap-1 px-3 py-1.5 rounded-full bg-emerald-container text-on-emerald-container font-label text-label-sm shrink-0">
      <span className="material-symbols-outlined text-base" aria-hidden="true">
        storefront
      </span>
      <span>PMBJP</span>
    </span>
  )

  return (
    <div className="min-h-screen max-w-md mx-auto flex flex-col bg-background">
      <TopBar
        lang={lang}
        onLangChange={onLangChange}
        onBack={onBack}
        onHome={onHome}
        backAriaLabel="Back"
        rightBadge={pmbjpBadge}
      />

      <main className="flex-1 px-gutter-md py-gutter-lg flex flex-col gap-gutter-md">
        <div className="flex flex-col gap-1">
          <h1 className="font-headline text-headline-lg-mobile text-on-background text-balance">
            {t.kendraTitle}
          </h1>
          <p className="font-body text-body-md text-on-surface-variant">{t.kendraSub}</p>
        </div>

        <form onSubmit={handleFilterSubmit} className="flex gap-2">
          <input
            type="text"
            value={area}
            onChange={(e) => setArea(e.target.value)}
            placeholder={t.kendraSearchPlaceholder}
            aria-label={t.kendraTitle}
            className="flex-1 min-h-12 px-3 rounded-lg border border-outline bg-surface text-on-background font-body text-body-md focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary"
          />
          <button
            type="submit"
            className="min-h-12 px-4 rounded-lg bg-primary text-on-primary font-label text-label-md"
          >
            {t.kendraSearchBtn}
          </button>
          {area ? (
            <button
              type="button"
              onClick={() => {
                setArea('')
                loadKendras('')
              }}
              className="min-h-12 px-3 rounded-lg bg-surface-container-low text-on-surface font-label text-label-md"
            >
              {t.kendraClearBtn}
            </button>
          ) : null}
        </form>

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

        {stockUpdateError ? (
          <div
            role="alert"
            className="w-full rounded-lg bg-error-container text-on-error-container border-2 border-error p-3.5 flex items-center gap-3"
          >
            <span className="material-symbols-outlined text-2xl shrink-0" aria-hidden="true">
              error
            </span>
            <span className="font-body text-body-md flex-1">{stockUpdateError}</span>
          </div>
        ) : null}

        {loading ? (
          <div className="py-8 flex items-center justify-center gap-2 text-on-surface-variant">
            <span className="material-symbols-outlined animate-pulse text-2xl" aria-hidden="true">
              hourglass_top
            </span>
            <span className="font-body text-body-md">{t.searchingBtn}</span>
          </div>
        ) : kendras.length === 0 ? (
          <div className="rounded-lg bg-surface border border-outline-variant p-6 text-center text-on-surface-variant font-body text-body-md">
            {t.kendraEmpty}
          </div>
        ) : (
          <section aria-label="Nearby Jan Aushadhi stores" className="flex flex-col gap-gutter-md pb-gutter-lg">
            {kendras.map((kendra) => {
              const mapsQuery = encodeURIComponent(
                `${kendra.name}, ${kendra.address}, ${kendra.city} ${kendra.pincode}`,
              )
              return (
                <article
                  key={kendra.id}
                  data-component-id="card-action"
                  data-component-type="card"
                  data-component-variant="action"
                  className="bg-surface text-on-surface border-2 border-outline-variant rounded-lg p-4 flex flex-col gap-4"
                >
                  <header className="flex items-start justify-between gap-3">
                    <div className="flex flex-col gap-1 min-w-0">
                      <h2 className="font-title text-title-lg text-on-surface">{kendra.name}</h2>
                      <div className="flex items-start gap-2 text-on-surface-variant">
                        <span
                          className="material-symbols-outlined text-lg text-primary shrink-0 pt-0.5"
                          aria-hidden="true"
                        >
                          location_on
                        </span>
                        <span className="font-body text-body-md">
                          {kendra.address}, {kendra.area}, {kendra.city} —{' '}
                          <span className="font-mono text-mono-md">{kendra.pincode}</span>
                        </span>
                      </div>
                    </div>
                    <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-emerald-container text-on-emerald-container font-label text-label-sm shrink-0">
                      <span className="w-2 h-2 rounded-full bg-emerald" aria-hidden="true" />
                      <span>{t.kendraTag}</span>
                    </span>
                  </header>
                  <div className="rounded-md bg-surface-container border border-outline-variant p-3 flex flex-col gap-2">
                    <div className="flex items-center justify-between gap-2 flex-wrap">
                      <span className="font-label text-label-sm text-on-surface-variant">
                        {t.stockUpdateTitle}
                      </span>
                      {savedNoticeId === kendra.id ? (
                        <span className="px-2 py-0.5 rounded-full bg-emerald-soft text-on-emerald-container border border-emerald font-label text-label-sm">
                          {t.stockSavedBadge}
                        </span>
                      ) : null}
                    </div>
                    <div className="flex items-center gap-2 flex-wrap">
                      <label className="flex items-center gap-1 font-label text-label-sm text-on-surface-variant">
                        <span>{t.stockGenericIdLabel}</span>
                        <input
                          type="text"
                          value={genericIdInput}
                          onChange={(e) => setGenericIdInput(e.target.value)}
                          className="w-16 min-h-9 px-2 rounded-md border border-outline bg-surface text-on-surface font-mono text-mono-md"
                        />
                      </label>
                      <label className="flex items-center gap-1 font-label text-label-sm text-on-surface-variant">
                        <span>{t.stockQtyLabel}</span>
                        <input
                          type="number"
                          min="0"
                          value={qtyDrafts[kendra.id] ?? '10'}
                          onChange={(e) =>
                            setQtyDrafts((prev) => ({ ...prev, [kendra.id]: e.target.value }))
                          }
                          className="w-16 min-h-9 px-2 rounded-md border border-outline bg-surface text-on-surface font-mono text-mono-md"
                        />
                      </label>
                      <button
                        type="button"
                        disabled={savingId === kendra.id}
                        onClick={() => handleSaveStock(kendra.id, qtyDrafts[kendra.id] ?? '10')}
                        className="min-h-9 px-3 rounded-md bg-ink text-lime font-label text-label-sm"
                      >
                        {t.stockSaveBtn}
                      </button>
                    </div>
                    <div className="flex items-center gap-1.5">
                      {[0, 3, 12].map((preset) => (
                        <button
                          key={preset}
                          type="button"
                          disabled={savingId === kendra.id}
                          onClick={() => handleSaveStock(kendra.id, preset)}
                          className="px-2.5 py-1 rounded-md bg-surface border border-outline-variant font-mono text-label-sm text-on-surface"
                        >
                          {preset}
                        </button>
                      ))}
                    </div>
                  </div>
                  <footer>
                    <a
                      href={`https://maps.google.com/?q=${mapsQuery}`}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="w-full min-h-14 px-5 py-3 rounded-lg bg-primary text-on-primary font-label text-label-lg flex items-center justify-center gap-2 transition-transform duration-state-change active:scale-[0.98]"
                    >
                      <span className="material-symbols-outlined text-2xl" aria-hidden="true">
                        directions
                      </span>
                      <span>{t.openMaps}</span>
                    </a>
                  </footer>
                </article>
              )
            })}
          </section>
        )}
      </main>
    </div>
  )
}
