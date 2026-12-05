import { useEffect, useState } from 'react'
import { speakText, stopSpeaking } from '../speech'
import { buildQuickDeliveryLinks, isBlinkitOtcMedicine } from '../utils/quickDelivery'
import TopBar from './TopBar'

export default function NotFound({
  lang,
  onLangChange,
  t,
  reason = 'not_found',
  unverifiedBrand = null,
  unverifiedMessage = '',
  cheaperBrands = [],
  epharmacyLinks = [],
  errorDetail = '',
  onScanAgain,
  onTypeManually,
  onHome,
}) {
  const [speaking, setSpeaking] = useState(false)

  useEffect(() => {
    return () => stopSpeaking()
  }, [])

  const isUnverified = reason === 'unverified'
  const isNoExactGeneric = reason === 'no_exact_generic'
  const displayTitle = isUnverified ? t.unverifiedTitle : t.notFoundTitle
  const displaySubtitle = isUnverified
    ? lang === 'kn'
      ? t.unverifiedMessage
      : unverifiedMessage || t.unverifiedMessage
    : reason === 'no_exact_generic'
      ? t.noExactGenericNote
      : errorDetail || t.notFoundSub

  const handleListen = () => {
    if (speaking) {
      stopSpeaking()
      setSpeaking(false)
      return
    }
    const text = isUnverified
      ? `${unverifiedBrand?.brand ? `${unverifiedBrand.brand}. ` : ''}${displaySubtitle}`
      : `${t.notFoundTitle} ${t.tipLight}. ${t.tipType}. ${t.tipPharmacist}.`
    setSpeaking(true)
    const started = speakText(text, lang, () => setSpeaking(false))
    if (!started) setSpeaking(false)
  }

  return (
    <div className="min-h-screen max-w-md mx-auto flex flex-col justify-between bg-background">
      <TopBar
        lang={lang}
        onLangChange={onLangChange}
        onBack={() => {
          stopSpeaking()
          onHome()
        }}
        onHome={() => {
          stopSpeaking()
          onHome()
        }}
        backAriaLabel="Back to Home"
      />

      <main className="flex-1 px-gutter-md py-gutter-lg flex flex-col gap-gutter-lg">
        <div className="relative rounded-xl bg-surface border border-outline-variant p-4 flex flex-col items-center">
          <img
            src="/images/not-found.png"
            alt="Magnifying glass over a medicine blister strip"
            className="w-full h-48 object-contain rounded-lg"
          />
          <button
            id="not-found-speak-btn"
            type="button"
            onClick={handleListen}
            aria-label="Listen to message aloud"
            className={`mt-3 min-h-14 px-5 py-3 rounded-full bg-primary-container text-on-primary-container font-label text-label-lg inline-flex items-center gap-2 transition-transform duration-state-change active:scale-95 ${
              speaking ? 'ring-4 ring-primary' : ''
            }`}
          >
            <span className="material-symbols-outlined text-2xl" aria-hidden="true">
              volume_up
            </span>
            <span>{t.listenHelp}</span>
          </button>
        </div>

        <div className="text-center flex flex-col gap-2">
          <h1 className="font-headline text-headline-lg-mobile text-on-background text-balance">
            {displayTitle}
          </h1>
          {isUnverified && unverifiedBrand?.brand ? (
            <p className="font-title text-title-md text-on-surface">{unverifiedBrand.brand}</p>
          ) : null}
          <p className="font-body text-body-md text-on-surface-variant text-pretty">
            {displaySubtitle}
          </p>
        </div>

        <section
          aria-label="Helpful next steps"
          className="bg-surface border border-outline-variant rounded-lg p-4 flex flex-col gap-4"
        >
          {!isUnverified ? (
            <>
              <div className="flex items-center gap-3">
                <span className="w-11 h-11 rounded-md bg-amber-container text-on-amber-container flex items-center justify-center shrink-0">
                  <span className="material-symbols-outlined text-2xl" aria-hidden="true">
                    wb_sunny
                  </span>
                </span>
                <span className="font-body text-body-md text-on-surface">{t.tipLight}</span>
              </div>

              <div className="flex items-center gap-3">
                <span className="w-11 h-11 rounded-md bg-primary-soft text-primary flex items-center justify-center shrink-0">
                  <span className="material-symbols-outlined text-2xl" aria-hidden="true">
                    keyboard
                  </span>
                </span>
                <span className="font-body text-body-md text-on-surface">{t.tipType}</span>
              </div>
            </>
          ) : null}

          <div className="flex items-center gap-3">
            <span className="w-11 h-11 rounded-md bg-emerald-soft text-emerald flex items-center justify-center shrink-0">
              <span className="material-symbols-outlined text-2xl" aria-hidden="true">
                local_pharmacy
              </span>
            </span>
            <span className="font-body text-body-md text-on-surface">{t.tipPharmacist}</span>
          </div>
        </section>

        {isNoExactGeneric && cheaperBrands.length > 0 ? (
          <section className="bg-surface border-2 border-primary rounded-lg p-4 flex flex-col gap-3">
            <h2 className="font-title text-title-md text-on-surface">
              Cheaper Same-Salt Brands (from Catalog)
            </h2>
            <div className="flex flex-col gap-2">
              {cheaperBrands.map((item) => (
                <div
                  key={item.id}
                  className="rounded-md bg-surface-container-low border border-outline-variant p-3 flex items-center justify-between gap-2"
                >
                  <div className="flex flex-col min-w-0">
                    <span className="font-label text-label-lg text-on-surface truncate">
                      {item.brand}
                    </span>
                    <span className="font-body text-label-sm text-on-surface-variant">
                      {item.strength} • {item.form}
                    </span>
                  </div>
                  <span className="font-headline text-title-md text-emerald shrink-0 tabular-nums">
                    ₹{Number(item.price_per_tablet).toFixed(2)}/tab
                  </span>
                </div>
              ))}
            </div>
          </section>
        ) : null}

        {isNoExactGeneric && isBlinkitOtcMedicine(unverifiedBrand?.salt) ? (
          <section className="bg-amber-container text-on-amber-container border-2 border-b-4 border-ink rounded-lg p-4 flex flex-col gap-2.5">
            <h2 className="font-title text-title-md">{t.getItFastTitle}</h2>
            <p className="font-body text-label-sm">{t.getItFastPharmacyHint}</p>
            <div className="flex flex-wrap gap-2">
              {buildQuickDeliveryLinks(unverifiedBrand?.brand || unverifiedBrand?.salt || '').map(
                (link) => (
                  <a
                    key={link.name}
                    href={link.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="px-3 py-1.5 rounded-md bg-surface text-ink border border-ink font-label text-label-sm inline-flex items-center gap-1"
                  >
                    <span>{link.name}</span>
                    <span className="material-symbols-outlined text-sm" aria-hidden="true">
                      open_in_new
                    </span>
                  </a>
                ),
              )}
            </div>
          </section>
        ) : null}

        {isNoExactGeneric && epharmacyLinks.length > 0 ? (
          <section className="bg-surface border border-outline-variant rounded-lg p-4 flex flex-col gap-2.5">
            <h2 className="font-title text-title-md text-on-surface">
              Check Live Prices on E-Pharmacies
            </h2>
            <div className="grid grid-cols-2 gap-2">
              {epharmacyLinks.map((link) => (
                <a
                  key={link.name}
                  href={link.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="min-h-12 px-3 py-2.5 rounded-lg bg-primary-container text-on-primary-container border-2 border-primary font-label text-label-md flex items-center justify-center gap-1.5 text-center"
                >
                  <span>{link.name}</span>
                  <span className="material-symbols-outlined text-base" aria-hidden="true">
                    open_in_new
                  </span>
                </a>
              ))}
            </div>
          </section>
        ) : null}

        <section className="flex flex-col gap-3 pb-gutter-md">
          <button
            type="button"
            onClick={() => {
              stopSpeaking()
              onScanAgain()
            }}
            className="w-full min-h-14 px-5 py-4 rounded-lg bg-primary text-on-primary font-label text-label-lg flex items-center justify-center gap-3 transition-transform duration-state-change active:scale-[0.98]"
          >
            <span className="material-symbols-outlined text-2xl" aria-hidden="true">
              document_scanner
            </span>
            <span>{t.scanAgain}</span>
          </button>

          <button
            type="button"
            onClick={() => {
              stopSpeaking()
              onTypeManually()
            }}
            className="w-full min-h-14 px-5 py-4 rounded-lg bg-surface text-primary border-2 border-primary font-label text-label-lg flex items-center justify-center gap-3 transition-transform duration-state-change active:scale-[0.98]"
          >
            <span className="material-symbols-outlined text-2xl" aria-hidden="true">
              keyboard
            </span>
            <span>{t.typeManual}</span>
          </button>
        </section>
      </main>
    </div>
  )
}
