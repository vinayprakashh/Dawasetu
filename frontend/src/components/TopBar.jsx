export default function TopBar({
  lang,
  onLangChange,
  onBack,
  backAriaLabel = 'Back',
  onHome,
  title = 'DawaSetu',
  subtitle = null,
  rightBadge = null,
}) {
  return (
    <header className="sticky top-0 z-20 bg-surface border-b-2 border-ink px-gutter-md py-3 flex flex-col gap-3">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          {onBack ? (
            <button
              type="button"
              onClick={onBack}
              aria-label={backAriaLabel}
              className="w-14 h-14 -ml-2 rounded-md text-ink flex items-center justify-center hover:bg-surface-container shrink-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ink"
            >
              <span className="material-symbols-outlined text-2xl" aria-hidden="true">
                arrow_back
              </span>
            </button>
          ) : null}

          <button
            type="button"
            onClick={onHome}
            className="flex items-center gap-2 text-left min-w-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ink rounded-md"
          >
            <span className="w-10 h-10 rounded-md bg-ink text-lime flex items-center justify-center shrink-0">
              <span className="material-symbols-outlined text-2xl" aria-hidden="true">
                medical_services
              </span>
            </span>
            <div className="flex flex-col min-w-0">
              <span className="font-headline text-title-lg text-ink leading-tight truncate">
                {title}
              </span>
              {subtitle ? (
                <span className="font-label text-label-sm text-on-surface-variant truncate">
                  {subtitle}
                </span>
              ) : null}
            </div>
          </button>
        </div>

        {rightBadge}
      </div>

      {/* Bilingual EN / Kannada Selector */}
      <nav
        aria-label="Language selector"
        className="grid grid-cols-2 gap-gutter-sm bg-surface-container p-1 rounded-md border border-ink"
      >
        <button
          type="button"
          data-lang="en"
          onClick={() => onLangChange('en')}
          className={`min-h-11 px-2 py-2 rounded-sm font-label text-label-md flex items-center justify-center transition-colors duration-state-change ${
            lang === 'en'
              ? 'bg-ink text-lime'
              : 'bg-transparent text-ink hover:bg-surface'
          }`}
        >
          <span>EN</span>
        </button>
        <button
          type="button"
          data-lang="kn"
          onClick={() => onLangChange('kn')}
          className={`min-h-11 px-2 py-2 rounded-sm font-label text-label-md flex items-center justify-center transition-colors duration-state-change ${
            lang === 'kn'
              ? 'bg-ink text-lime'
              : 'bg-transparent text-ink hover:bg-surface'
          }`}
        >
          <span>ಕನ್ನಡ</span>
        </button>
      </nav>
    </header>
  )
}
