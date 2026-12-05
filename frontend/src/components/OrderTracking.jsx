import { useCallback, useEffect, useState } from 'react'
import { getOrder } from '../api'
import TopBar from './TopBar'

const ORDER_STEPS = ['reserved', 'confirmed', 'packing', 'out_for_delivery', 'delivered']

function formatStatusLabel(status) {
  if (!status) return 'Reserved'
  return String(status)
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (c) => c.toUpperCase())
}

export default function OrderTracking({
  lang,
  onLangChange,
  t,
  initialOrder,
  kendraName,
  medicineResult,
  onBack,
  onHome,
}) {
  const [order, setOrder] = useState(initialOrder)
  const [refreshing, setRefreshing] = useState(false)
  const [errorMessage, setErrorMessage] = useState('')

  useEffect(() => {
    setOrder(initialOrder)
  }, [initialOrder])

  const fetchLatestOrder = useCallback(async (manual = false) => {
    if (!initialOrder?.id) return
    if (manual) setRefreshing(true)
    try {
      const data = await getOrder(initialOrder.id)
      setOrder(data)
      setErrorMessage('')
    } catch (err) {
      if (manual) {
        setErrorMessage(err?.isNetworkError ? t.networkError : err.message)
      }
    } finally {
      if (manual) setRefreshing(false)
    }
  }, [initialOrder?.id, t.networkError])

  useEffect(() => {
    if (!initialOrder?.id) return
    const timer = setInterval(() => {
      fetchLatestOrder(false)
    }, 3000)
    return () => clearInterval(timer)
  }, [initialOrder?.id, fetchLatestOrder])

  const currentStatus = String(order?.status || 'reserved').toLowerCase()
  const activeIndex = ORDER_STEPS.indexOf(currentStatus)
  const isCancelled = currentStatus === 'cancelled' || currentStatus === 'failed'

  const statusBadge = (
    <span className="px-3 py-1 rounded-full bg-emerald-soft text-on-emerald-container border border-emerald font-label text-label-sm shrink-0">
      {formatStatusLabel(order?.status)}
    </span>
  )

  return (
    <div className="min-h-screen max-w-md mx-auto flex flex-col bg-background">
      <TopBar
        lang={lang}
        onLangChange={onLangChange}
        onBack={onBack}
        onHome={onHome}
        backAriaLabel="Back to Medicine Guide"
        title={t.orderTitle}
        subtitle={`${t.orderSubPrefix} #${order?.id ?? '—'}`}
        rightBadge={statusBadge}
      />

      <main className="flex-1 px-gutter-md py-gutter-md flex flex-col gap-gutter-md">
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

        {/* OTP & ETA Card */}
        <section
          aria-label="Order OTP and ETA"
          className="bg-ink text-on-ink border-2 border-b-4 border-ink rounded-lg p-4 flex flex-col gap-4"
        >
          <div className="flex items-center justify-between gap-3">
            <div className="flex flex-col gap-0.5">
              <span className="font-label text-label-sm text-lime">{t.orderEtaLabel}</span>
              <span className="font-headline text-headline-lg-mobile text-on-ink tabular-nums">
                {order?.eta_min ? `${order.eta_min} ${t.orderEtaUnit}` : '30-60 min'}
              </span>
            </div>
            <span className="material-symbols-outlined text-4xl text-lime shrink-0" aria-hidden="true">
              local_shipping
            </span>
          </div>

          <div className="rounded-md bg-lime text-on-lime border-2 border-ink p-3 flex items-center justify-between gap-3">
            <div className="flex flex-col">
              <span className="font-label text-label-sm">{t.orderOtpLabel}</span>
              <span className="font-mono text-headline-lg-mobile tracking-widest tabular-nums">
                {order?.otp || '----'}
              </span>
            </div>
            <span className="material-symbols-outlined text-3xl shrink-0" aria-hidden="true">
              pin
            </span>
          </div>
        </section>

        {/* Status Timeline */}
        <section
          aria-label="Order status timeline"
          className="bg-surface text-ink border-2 border-b-4 border-ink rounded-lg p-4 flex flex-col gap-3"
        >
          <div className="flex items-center justify-between gap-2">
            <h2 className="px-2 py-0.5 rounded-sm bg-lime text-on-lime font-title text-title-lg">
              {t.orderStatusLabel}
            </h2>
            <span className="font-label text-label-sm text-on-surface-variant">
              {t.nearbyStockLive}
            </span>
          </div>

          {isCancelled ? (
            <div className="rounded-md bg-error-container text-on-error-container border border-error p-3 font-label text-label-md">
              {formatStatusLabel(order?.status)}
            </div>
          ) : (
            <div className="flex flex-col gap-2">
              {ORDER_STEPS.map((step, idx) => {
                const reached = activeIndex >= 0 ? idx <= activeIndex : idx === 0
                const isCurrent = activeIndex >= 0 ? idx === activeIndex : idx === 0
                return (
                  <div
                    key={step}
                    className={`rounded-md border px-3 py-2 flex items-center gap-3 ${
                      isCurrent
                        ? 'bg-emerald-soft border-emerald text-on-emerald-container'
                        : reached
                          ? 'bg-surface-container border-outline-variant text-ink'
                          : 'bg-background border-outline-variant text-on-surface-variant opacity-70'
                    }`}
                  >
                    <span className="material-symbols-outlined text-xl shrink-0" aria-hidden="true">
                      {reached ? 'check_circle' : 'radio_button_unchecked'}
                    </span>
                    <span className="font-label text-label-md flex-1">
                      {formatStatusLabel(step)}
                    </span>
                  </div>
                )
              })}
            </div>
          )}
        </section>

        {/* Order Details */}
        <section
          aria-label="Order details"
          className="bg-surface-container text-ink border-2 border-b-4 border-ink rounded-lg p-4 flex flex-col gap-3"
        >
          <div className="flex items-center justify-between gap-2">
            <span className="font-label text-label-sm text-on-surface-variant">
              {t.orderKendraLabel}
            </span>
            <span className="font-label text-label-md text-ink text-right">
              {kendraName || `Kendra #${order?.kendra_id ?? '—'}`}
            </span>
          </div>
          {medicineResult ? (
            <div className="flex items-center justify-between gap-2">
              <span className="font-label text-label-sm text-on-surface-variant">
                {t.orderMedicineLabel}
              </span>
              <span className="font-label text-label-md text-ink text-right">
                {medicineResult.salt} {medicineResult.strength}
              </span>
            </div>
          ) : null}
          <div className="flex items-center justify-between gap-2">
            <span className="font-label text-label-sm text-on-surface-variant">
              {t.orderQtyLabel}
            </span>
            <span className="font-mono text-mono-md text-ink tabular-nums">
              {order?.qty ?? 1}
            </span>
          </div>
        </section>

        <section className="flex flex-col gap-3">
          <button
            type="button"
            disabled={refreshing}
            onClick={() => fetchLatestOrder(true)}
            className="w-full min-h-14 px-5 py-4 rounded-lg bg-primary text-on-primary font-label text-label-lg flex items-center justify-center gap-2 transition-transform duration-state-change active:scale-[0.98]"
          >
            <span className="material-symbols-outlined text-2xl" aria-hidden="true">
              refresh
            </span>
            <span>{t.orderRefreshBtn}</span>
          </button>

          <button
            type="button"
            onClick={onBack}
            className="w-full min-h-12 px-4 py-3 rounded-lg bg-surface text-ink border-2 border-ink font-label text-label-md flex items-center justify-center gap-2"
          >
            <span className="material-symbols-outlined text-xl" aria-hidden="true">
              arrow_back
            </span>
            <span>{t.orderBackToGuideBtn}</span>
          </button>
        </section>
      </main>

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
              {medicineResult?.warning || 'Ask a doctor or pharmacist before switching'}
            </p>
            <p className="font-body text-label-md">{t.noDosageNote}</p>
          </div>
        </div>
      </footer>
    </div>
  )
}
