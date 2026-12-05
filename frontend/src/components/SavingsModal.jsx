import { formatRupees } from '../i18n'

export default function SavingsModal({
  open,
  onClose,
  t,
  basketSummary,
  onRemoveItem,
  onClearBasket,
  onOpenKendras,
}) {
  if (!open) return null

  const items = basketSummary?.items || []
  const totalSaving = basketSummary?.total_monthly_saving || 0

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={t.basketTitle}
      className="fixed inset-0 z-50 bg-on-background/50 flex items-end sm:items-center justify-center p-4"
    >
      <div className="w-full max-w-md bg-surface rounded-xl border-2 border-outline-variant p-4 flex flex-col gap-4 max-h-[85vh] overflow-y-auto">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <span className="w-10 h-10 rounded-full bg-emerald-container text-on-emerald-container flex items-center justify-center">
              <span className="material-symbols-outlined text-2xl" aria-hidden="true">
                savings
              </span>
            </span>
            <h2 className="font-headline text-title-lg text-on-surface">{t.basketTitle}</h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label={t.closeLabel}
            className="w-11 h-11 rounded-lg bg-surface-container-low text-on-surface flex items-center justify-center"
          >
            <span className="material-symbols-outlined text-2xl" aria-hidden="true">
              close
            </span>
          </button>
        </div>

        {items.length === 0 ? (
          <p className="font-body text-body-md text-on-surface-variant py-4 text-center">
            {t.basketEmpty}
          </p>
        ) : (
          <>
            <div className="flex flex-col gap-3">
              {items.map((item) => {
                const isUnverified = item.status === 'unverified'
                return (
                  <div
                    key={item.id}
                    className={`rounded-lg border p-3 flex items-center justify-between gap-3 ${
                      isUnverified
                        ? 'bg-amber-container border-amber text-on-amber-container'
                        : 'bg-background border-outline-variant'
                    }`}
                  >
                    <div className="flex flex-col gap-0.5 min-w-0">
                      <span className="font-title text-title-md text-on-surface truncate">
                        {item.brand || `#${item.id}`}
                      </span>
                      {isUnverified ? (
                        <span className="font-body text-label-md text-on-amber-container">
                          {item.message || t.unverifiedMessage}
                        </span>
                      ) : (
                        <span className="font-body text-label-md text-on-surface-variant">
                          {item.salt} {item.strength} • {item.tablets_per_month} {t.tabletsUnit}/
                          {t.perMonthSuffix}
                        </span>
                      )}
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      {!isUnverified ? (
                        <span className="font-headline text-title-md text-emerald tabular-nums">
                          {formatRupees(item.monthly_saving)}
                        </span>
                      ) : null}
                      <button
                        type="button"
                        onClick={() => onRemoveItem(item.id)}
                        aria-label={`${t.removeLabel} ${item.brand || item.id}`}
                        className="w-10 h-10 rounded-md bg-error-container text-on-error-container flex items-center justify-center"
                      >
                        <span className="material-symbols-outlined text-xl" aria-hidden="true">
                          delete
                        </span>
                      </button>
                    </div>
                  </div>
                )
              })}
            </div>

            <div className="rounded-lg bg-emerald text-on-emerald px-4 py-3 flex items-center justify-between gap-2">
              <span className="font-label text-label-md">{t.basketTotalLabel}</span>
              <span className="font-headline text-headline-md tabular-nums">
                {formatRupees(totalSaving)}/{t.perMonthSuffix}
              </span>
            </div>

            <div className="flex gap-2">
              <button
                type="button"
                onClick={onOpenKendras}
                className="flex-1 min-h-12 px-4 py-2 rounded-lg bg-primary text-on-primary font-label text-label-md flex items-center justify-center gap-2"
              >
                <span className="material-symbols-outlined text-xl" aria-hidden="true">
                  near_me
                </span>
                <span>{t.findKendra}</span>
              </button>
              <button
                type="button"
                onClick={onClearBasket}
                className="min-h-12 px-4 py-2 rounded-lg bg-surface text-error border border-error font-label text-label-md"
              >
                {t.basketClear}
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  )
}
