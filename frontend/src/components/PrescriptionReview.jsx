import { useState } from 'react'
import TopBar from './TopBar'

export default function PrescriptionReview({
  lang,
  onLangChange,
  t,
  medicines,
  onChangeMedicines,
  onConfirmMedicineSearch,
  isLoading,
  errorMessage,
  onBack,
  onHome,
}) {
  const [rowErrorId, setRowErrorId] = useState(null)

  const handleFieldChange = (rowId, field, value) => {
    setRowErrorId(null)
    onChangeMedicines((prev) =>
      prev.map((item) => (item.localId === rowId ? { ...item, [field]: value } : item)),
    )
  }

  const handleRemoveRow = (rowId) => {
    setRowErrorId(null)
    onChangeMedicines((prev) => prev.filter((item) => item.localId !== rowId))
  }

  const handleAddRow = () => {
    setRowErrorId(null)
    onChangeMedicines((prev) => [
      ...prev,
      {
        localId: `rx-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        name: '',
        strength: '',
        instructions: '',
        unclear: false,
      },
    ])
  }

  const handleConfirmRow = (item) => {
    const cleanName = (item.name || '').trim()
    const cleanStrength = (item.strength || '').trim()
    if (!cleanName) {
      setRowErrorId(item.localId)
      return
    }
    setRowErrorId(null)
    const searchQuery = [cleanName, cleanStrength].filter(Boolean).join(' ')
    onConfirmMedicineSearch(searchQuery)
  }

  return (
    <div className="min-h-screen max-w-md mx-auto flex flex-col bg-background">
      <TopBar
        lang={lang}
        onLangChange={onLangChange}
        onBack={onBack}
        onHome={onHome}
        subtitle={t.safetyStep}
      />

      <main className="flex-1 px-gutter-md py-gutter-md flex flex-col gap-gutter-md">
        <div className="flex flex-col gap-1">
          <h1 className="font-headline text-headline-lg-mobile text-on-background">
            {t.rxReviewTitle}
          </h1>
          <p className="font-body text-body-md text-on-surface-variant">{t.rxReviewSub}</p>
        </div>

        <div
          role="note"
          className="rounded-lg bg-amber-container text-on-amber-container border border-amber p-3.5 flex items-start gap-2.5"
        >
          <span className="material-symbols-outlined text-amber text-xl shrink-0" aria-hidden="true">
            info
          </span>
          <p className="font-body text-label-md">{t.rxNoDosageBanner}</p>
        </div>

        {errorMessage ? (
          <div
            role="alert"
            className="rounded-lg bg-error-container text-on-error-container border-2 border-error p-3.5 font-body text-body-md"
          >
            {errorMessage}
          </div>
        ) : null}

        {medicines.length === 0 ? (
          <div className="rounded-lg bg-surface-container-low border border-outline-variant p-4 flex flex-col gap-2 text-center">
            <p className="font-title text-title-md text-on-surface">{t.rxEmptyTitle}</p>
            <p className="font-body text-body-md text-on-surface-variant">{t.rxEmptyBody}</p>
          </div>
        ) : (
          <div className="flex flex-col gap-gutter-md">
            {medicines.map((item, idx) => (
              <section
                key={item.localId}
                className="rounded-lg bg-surface border-2 border-outline-variant p-4 flex flex-col gap-3"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-label text-label-md text-on-surface-variant">
                    #{idx + 1}
                  </span>
                  <div className="flex items-center gap-2">
                    {item.unclear ? (
                      <span className="px-2.5 py-1 rounded-full bg-amber-container text-on-amber-container border border-amber font-label text-label-sm">
                        {t.rxUnclearBadge}
                      </span>
                    ) : null}
                    <button
                      type="button"
                      onClick={() => handleRemoveRow(item.localId)}
                      className="text-error font-label text-label-sm px-2 py-1 rounded hover:bg-error-container"
                    >
                      {t.rxRemoveRowBtn}
                    </button>
                  </div>
                </div>

                <div className="flex flex-col gap-1">
                  <label
                    htmlFor={`rx-name-${item.localId}`}
                    className="font-label text-label-md text-on-surface"
                  >
                    {t.rxNameLabel}
                  </label>
                  <input
                    id={`rx-name-${item.localId}`}
                    type="text"
                    value={item.name}
                    onChange={(e) => handleFieldChange(item.localId, 'name', e.target.value)}
                    placeholder={t.rxNamePlaceholder}
                    className="min-h-12 px-3 rounded-md border border-outline bg-background text-on-background font-body text-body-md focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary"
                  />
                </div>

                <div className="flex flex-col gap-1">
                  <label
                    htmlFor={`rx-strength-${item.localId}`}
                    className="font-label text-label-md text-on-surface"
                  >
                    {t.rxStrengthLabel}
                  </label>
                  <input
                    id={`rx-strength-${item.localId}`}
                    type="text"
                    value={item.strength}
                    onChange={(e) => handleFieldChange(item.localId, 'strength', e.target.value)}
                    placeholder={t.rxStrengthPlaceholder}
                    className="min-h-12 px-3 rounded-md border border-outline bg-background text-on-background font-body text-body-md focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary"
                  />
                </div>

                <div className="rounded-md bg-surface-container-low p-3 flex flex-col gap-0.5">
                  <span className="font-label text-label-sm text-on-surface-variant">
                    {t.rxInstructionsLabel}
                  </span>
                  <span className="font-body text-body-md text-on-surface">
                    {item.instructions ? item.instructions : t.rxNoInstructions}
                  </span>
                </div>

                {rowErrorId === item.localId ? (
                  <p role="alert" className="font-label text-label-sm text-error">
                    {t.rxSearchNeedsName}
                  </p>
                ) : null}

                <button
                  type="button"
                  disabled={isLoading}
                  onClick={() => handleConfirmRow(item)}
                  className="w-full min-h-12 px-4 py-2.5 rounded-lg bg-primary text-on-primary font-label text-label-lg flex items-center justify-center gap-2 disabled:opacity-70 transition-transform duration-state-change active:scale-[0.98]"
                >
                  <span className="material-symbols-outlined text-xl" aria-hidden="true">
                    search
                  </span>
                  <span>{isLoading ? t.searchingBtn : t.rxConfirmSearchBtn}</span>
                </button>
              </section>
            ))}
          </div>
        )}

        <button
          type="button"
          onClick={handleAddRow}
          className="w-full min-h-12 px-4 py-2.5 rounded-lg bg-surface text-primary border-2 border-primary font-label text-label-md flex items-center justify-center gap-2"
        >
          <span className="material-symbols-outlined text-xl" aria-hidden="true">
            add
          </span>
          <span>{t.rxAddRowBtn}</span>
        </button>
      </main>
    </div>
  )
}
