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
    <header className="sticky top-0 z-20 bg-surface border-b border-outline-variant px-gutter-md py-3 flex flex-col gap-3">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          {onBack ? (
            <button
              type="button"
              onClick={onBack}
              aria-label={backAriaLabel}
              className="w-14 h-14 -ml-2 rounded-lg text-on-surface flex items-center justify-center hover:bg-surface-container-low shrink-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <span className="material-symbols-outlined text-2xl" aria-hidden="true">
                arrow_back
              </span>
            </button>
          ) : null}

          <button
            type="button"
            onClick={onHome}
            className="flex items-center gap-2 text-left min-w-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded-md"
          >
            <span className="w-10 h-10 rounded-md bg-primary text-on-primary flex items-center justify-center shrink-0">
              <span className="material-symbols-outlined text-2xl" aria-hidden="true">
                medical_services
              </span>
            </span>
            <div className="flex flex-col min-w-0">
              <span className="font-headline text-title-lg text-on-surface leading-tight truncate">
                {title}
              </span>
              {subtitle ? (
                <span className="font-mono text-mono-md text-label-sm text-on-surface-variant truncate">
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
        className="grid grid-cols-2 gap-gutter-sm bg-surface-container-low p-1 rounded-lg"
      >
        <button
          type="button"
          data-lang="en"
          onClick={() => onLangChange('en')}
          className={`min-h-11 px-2 py-2 rounded-md font-label text-label-md flex items-center justify-center transition-colors duration-state-change ${
            lang === 'en'
              ? 'bg-primary text-on-primary'
              : 'bg-transparent text-on-surface-variant hover:text-on-surface'
          }`}
        >
          <span>EN</span>
        </button>
        <button
          type="button"
          data-lang="kn"
          onClick={() => onLangChange('kn')}
          className={`min-h-11 px-2 py-2 rounded-md font-label text-label-md flex items-center justify-center transition-colors duration-state-change ${
            lang === 'kn'
              ? 'bg-primary text-on-primary'
              : 'bg-transparent text-on-surface-variant hover:text-on-surface'
          }`}
        >
          <span>ಕನ್ನಡ</span>
        </button>
      </nav>
    </header>
  )
}
