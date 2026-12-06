import { useEffect, useState } from 'react'
import {
  API_CONFIG_ERROR,
  calculateMonthlySavingsTotal,
  getMedicineResult,
  scanMedicinePhoto,
  scanPrescriptionPhoto,
  searchMedicines,
} from './api'
import { TRANSLATIONS } from './i18n'
import ConfirmMedicine from './components/ConfirmMedicine'
import HomeScan from './components/HomeScan'
import KendraList from './components/KendraList'
import KendraOwner from './components/KendraOwner'
import MedicineGuide from './components/MedicineGuide'
import NotFound from './components/NotFound'
import OrderTracking from './components/OrderTracking'
import PrescriptionReview from './components/PrescriptionReview'
import SavingsModal from './components/SavingsModal'
import { stopSpeaking } from './utils/speak'

const LANG_KEY = 'dawasetu_lang'
const BASKET_KEY = 'dawasetu_basket_items'

function readInitialLang() {
  try {
    const saved = localStorage.getItem(LANG_KEY)
    return saved === 'kn' ? 'kn' : 'en'
  } catch {
    return 'en'
  }
}

function readInitialBasket() {
  try {
    const raw = localStorage.getItem(BASKET_KEY)
    if (!raw) return []
    const parsed = JSON.parse(raw)
    return Array.isArray(parsed) ? parsed : []
  } catch {
    return []
  }
}

export default function App() {
  const [lang, setLang] = useState(readInitialLang)
  const [screen, setScreen] = useState(() =>
    typeof window !== 'undefined' && window.location.pathname === '/kendra' ? 'kendra-owner' : 'home',
  )
  const [previousScreenBeforeKendras, setPreviousScreenBeforeKendras] = useState('home')
  const [openManualOnHome, setOpenManualOnHome] = useState(false)

  const [candidates, setCandidates] = useState([])
  const [prescriptionMedicines, setPrescriptionMedicines] = useState([])
  const [confirmBackScreen, setConfirmBackScreen] = useState('home')
  const [scanExpiryInfo, setScanExpiryInfo] = useState(null)
  const [selectedCandidate, setSelectedCandidate] = useState(null)
  const [result, setResult] = useState(null)
  const [tabletsPerMonth, setTabletsPerMonth] = useState(30)

  const [notFoundReason, setNotFoundReason] = useState('not_found')
  const [notFoundExtras, setNotFoundExtras] = useState({ cheaper_brands: [], epharmacy_links: [] })
  const [unverifiedMessage, setUnverifiedMessage] = useState('')
  const [errorMessage, setErrorMessage] = useState('')
  const visibleErrorMessage = API_CONFIG_ERROR || errorMessage
  const [isLoading, setIsLoading] = useState(false)
  const [loadingMode, setLoadingMode] = useState('')
  const [selectingId, setSelectingId] = useState(null)
  const [isUpdatingTablets, setIsUpdatingTablets] = useState(false)

  const [basketItems, setBasketItems] = useState(readInitialBasket)
  const [basketSummary, setBasketSummary] = useState({
    matched_count: 0,
    total_monthly_saving: 0,
    items: [],
  })
  const [savingsModalOpen, setSavingsModalOpen] = useState(false)
  const [activeOrder, setActiveOrder] = useState(null)
  const [activeOrderKendraName, setActiveOrderKendraName] = useState('')

  const t = TRANSLATIONS[lang] || TRANSLATIONS.en

  useEffect(() => {
    window.scrollTo(0, 0)
  }, [screen])

  const handleLangChange = (nextLang) => {
    const normalized = nextLang === 'kn' ? 'kn' : 'en'
    stopSpeaking()
    setLang(normalized)
    try {
      localStorage.setItem(LANG_KEY, normalized)
    } catch {
      // storage optional
    }
  }

  useEffect(() => {
    try {
      localStorage.setItem(BASKET_KEY, JSON.stringify(basketItems))
    } catch {
      // storage optional
    }

    if (basketItems.length === 0) {
      setBasketSummary({ matched_count: 0, total_monthly_saving: 0, items: [] })
      return
    }

    let cancelled = false
    calculateMonthlySavingsTotal(basketItems, lang)
      .then((data) => {
        if (!cancelled) setBasketSummary(data)
      })
      .catch(() => {
        // leave previous summary intact if backend unreachable
      })
    return () => {
      cancelled = true
    }
  }, [basketItems, lang])

  // Refresh share_text/display_text if user switches EN <-> KN while viewing a result
  useEffect(() => {
    if (screen !== 'guide' || !selectedCandidate?.id) return
    let cancelled = false
    getMedicineResult(selectedCandidate.id, { tabletsPerMonth, lang })
      .then((data) => {
        if (cancelled) return
        if (data.status === 'ok') {
          setResult(data)
        } else if (data.status === 'unverified') {
          setResult(null)
          setNotFoundReason('unverified')
          setUnverifiedMessage(data.message || '')
          setScreen('not-found')
        } else {
          setResult(null)
          setNotFoundReason('no_exact_generic')
          setScreen('not-found')
        }
      })
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [lang, screen, selectedCandidate?.id, tabletsPerMonth])

  const goHome = (withManualOpen = false) => {
    setErrorMessage('')
    setOpenManualOnHome(withManualOpen)
    setScreen('home')
  }

  const formatErrorMessage = (err) => {
    if (err?.isNetworkError) return t.networkError
    return err?.message || t.networkError
  }

  const handleScanFile = async (file) => {
    setErrorMessage('')
    setIsLoading(true)
    setLoadingMode('scan')
    setConfirmBackScreen('home')
    try {
      const data = await scanMedicinePhoto(file)
      const expiryInfo = data.detected_expiry
        ? {
            expiry_date: data.detected_expiry,
            detected_expiry: data.detected_expiry,
            expiry_status: data.expiry_status || 'unconfirmed',
          }
        : null
      setScanExpiryInfo(expiryInfo)
      if (data.status === 'not_found' || !data.candidates?.length) {
        setCandidates([])
        setNotFoundReason('not_found')
        setScreen('not-found')
      } else {
        setCandidates(data.candidates.slice(0, 3))
        setScreen('confirm')
      }
    } catch (err) {
      setErrorMessage(formatErrorMessage(err))
    } finally {
      setIsLoading(false)
      setLoadingMode('')
    }
  }

  const handleScanPrescriptionFile = async (file) => {
    setErrorMessage('')
    setIsLoading(true)
    setLoadingMode('prescription')
    try {
      const data = await scanPrescriptionPhoto(file)
      const rows = Array.isArray(data?.medicines) ? data.medicines : []
      setPrescriptionMedicines(
        rows.map((item, idx) => ({
          localId: `rx-${Date.now()}-${idx}`,
          name: item?.name || '',
          strength: item?.strength || '',
          instructions: item?.instructions || '',
          unclear: Boolean(item?.unclear),
        })),
      )
      setScreen('prescription')
    } catch (err) {
      setErrorMessage(formatErrorMessage(err))
    } finally {
      setIsLoading(false)
      setLoadingMode('')
    }
  }

  const handleSearchQuery = async (query, originScreen = 'home') => {
    setErrorMessage('')
    setIsLoading(true)
    setLoadingMode('search')
    setConfirmBackScreen(originScreen)
    setScanExpiryInfo(null)
    try {
      const data = await searchMedicines(query)
      if (data.status === 'not_found' || !data.candidates?.length) {
        setCandidates([])
        setNotFoundReason('not_found')
        setScreen('not-found')
      } else {
        setCandidates(data.candidates.slice(0, 3))
        setScreen('confirm')
      }
    } catch (err) {
      setErrorMessage(formatErrorMessage(err))
    } finally {
      setIsLoading(false)
      setLoadingMode('')
    }
  }

  const handleSelectCandidate = async (candidate) => {
    setErrorMessage('')
    setSelectingId(candidate.id)
    setSelectedCandidate(candidate)
    const defaultQty = 30
    setTabletsPerMonth(defaultQty)
    try {
      const data = await getMedicineResult(candidate.id, {
        tabletsPerMonth: defaultQty,
        lang,
      })
      if (data.status === 'unverified') {
        setResult(null)
        setNotFoundReason('unverified')
        setUnverifiedMessage(data.message || '')
        setScreen('not-found')
      } else if (data.status === 'not_found') {
        setResult(null)
        setNotFoundReason('no_exact_generic')
        setNotFoundExtras({
          cheaper_brands: Array.isArray(data.cheaper_brands) ? data.cheaper_brands : [],
          epharmacy_links: Array.isArray(data.epharmacy_links) ? data.epharmacy_links : [],
        })
        setUnverifiedMessage('')
        setScreen('not-found')
      } else {
        setUnverifiedMessage('')
        setResult(data)
        setScreen('guide')
      }
    } catch (err) {
      setErrorMessage(formatErrorMessage(err))
    } finally {
      setSelectingId(null)
    }
  }

  const handleChangeTablets = async (nextQty) => {
    if (!selectedCandidate?.id) return
    setIsUpdatingTablets(true)
    try {
      const data = await getMedicineResult(selectedCandidate.id, {
        tabletsPerMonth: nextQty,
        lang,
      })
      if (data.status === 'ok') {
        setTabletsPerMonth(nextQty)
        setResult(data)
        setBasketItems((prev) =>
          prev.map((item) =>
            item.id === selectedCandidate.id ? { ...item, tablets_per_month: nextQty } : item,
          ),
        )
      }
    } finally {
      setIsUpdatingTablets(false)
    }
  }

  const isSavedInBasket = Boolean(
    selectedCandidate?.id && basketItems.some((item) => item.id === selectedCandidate.id),
  )

  const handleToggleBasketItem = () => {
    if (!selectedCandidate?.id) return
    setBasketItems((prev) => {
      const exists = prev.some((item) => item.id === selectedCandidate.id)
      if (exists) {
        return prev.filter((item) => item.id !== selectedCandidate.id)
      }
      return [...prev, { id: selectedCandidate.id, tablets_per_month: tabletsPerMonth }]
    })
  }

  const openKendrasFrom = (fromScreen) => {
    setPreviousScreenBeforeKendras(fromScreen)
    setSavingsModalOpen(false)
    setScreen('kendras')
  }

  const handleOrderCreated = (order, kendra) => {
    setActiveOrder(order)
    setActiveOrderKendraName(kendra?.name || '')
    setScreen('order')
  }

  const activeGenericId =
    result?.generic_id ?? result?.generic?.id ?? selectedCandidate?.generic_id ?? selectedCandidate?.id ?? ''

  return (
    <>
      {screen === 'home' ? (
        <HomeScan
          lang={lang}
          onLangChange={handleLangChange}
          t={t}
          totalSaved={basketSummary.total_monthly_saving || 0}
          onOpenSavings={() => setSavingsModalOpen(true)}
          onScanFile={handleScanFile}
          onScanPrescriptionFile={handleScanPrescriptionFile}
          onSearchQuery={(q) => handleSearchQuery(q, 'home')}
          onOpenKendras={() => openKendrasFrom('home')}
          onOpenKendraAdmin={() => {
            window.history.pushState({}, '', '/kendra')
            setScreen('kendra-owner')
          }}
          isLoading={isLoading}
          loadingMode={loadingMode}
          errorMessage={visibleErrorMessage}
          onClearError={() => setErrorMessage('')}
          initialManualOpen={openManualOnHome}
        />
      ) : null}

      {screen === 'prescription' ? (
        <PrescriptionReview
          lang={lang}
          onLangChange={handleLangChange}
          t={t}
          medicines={prescriptionMedicines}
          onChangeMedicines={setPrescriptionMedicines}
          onConfirmMedicineSearch={(q) => handleSearchQuery(q, 'prescription')}
          isLoading={isLoading}
          errorMessage={visibleErrorMessage}
          onBack={() => goHome(false)}
          onHome={() => goHome(false)}
        />
      ) : null}

      {screen === 'confirm' ? (
        <ConfirmMedicine
          lang={lang}
          onLangChange={handleLangChange}
          t={t}
          candidates={candidates}
          onSelectCandidate={handleSelectCandidate}
          onNotFound={() => {
            setNotFoundReason('not_found')
            setScreen('not-found')
          }}
          onBack={() =>
            confirmBackScreen === 'prescription' ? setScreen('prescription') : goHome(false)
          }
          selectingId={selectingId}
          errorMessage={visibleErrorMessage}
        />
      ) : null}

      {screen === 'guide' && result ? (
        <MedicineGuide
          lang={lang}
          onLangChange={handleLangChange}
          t={t}
          selectedCandidate={selectedCandidate}
          result={result}
          tabletsPerMonth={tabletsPerMonth}
          onChangeTablets={handleChangeTablets}
          isUpdatingTablets={isUpdatingTablets}
          scanExpiryInfo={scanExpiryInfo}
          isSavedInBasket={isSavedInBasket}
          onToggleBasketItem={handleToggleBasketItem}
          onOpenKendras={() => openKendrasFrom('guide')}
          onOrderCreated={handleOrderCreated}
          onBack={() => (candidates.length > 0 ? setScreen('confirm') : goHome(false))}
          onHome={() => goHome(false)}
        />
      ) : null}

      {screen === 'order' && activeOrder ? (
        <OrderTracking
          lang={lang}
          onLangChange={handleLangChange}
          t={t}
          initialOrder={activeOrder}
          kendraName={activeOrderKendraName}
          medicineResult={result}
          onBack={() => (result ? setScreen('guide') : goHome(false))}
          onHome={() => goHome(false)}
        />
      ) : null}

      {screen === 'not-found' ? (
        <NotFound
          lang={lang}
          onLangChange={handleLangChange}
          t={t}
          reason={notFoundReason}
          unverifiedBrand={selectedCandidate}
          unverifiedMessage={unverifiedMessage}
          cheaperBrands={notFoundExtras.cheaper_brands}
          epharmacyLinks={notFoundExtras.epharmacy_links}
          errorDetail={errorMessage}
          onScanAgain={() => goHome(false)}
          onTypeManually={() => goHome(true)}
          onHome={() => goHome(false)}
        />
      ) : null}

      {screen === 'kendras' ? (
        <KendraList
          lang={lang}
          onLangChange={handleLangChange}
          t={t}
          activeGenericId={activeGenericId}
          onBack={() => setScreen(previousScreenBeforeKendras)}
          onHome={() => goHome(false)}
        />
      ) : null}

      {screen === 'kendra-owner' ? (
        <KendraOwner
          lang={lang}
          onLangChange={handleLangChange}
          t={t}
          onHome={() => {
            window.history.pushState({}, '', '/')
            goHome(false)
          }}
        />
      ) : null}

      <SavingsModal
        open={savingsModalOpen}
        onClose={() => setSavingsModalOpen(false)}
        t={t}
        basketSummary={basketSummary}
        onRemoveItem={(id) => setBasketItems((prev) => prev.filter((x) => x.id !== id))}
        onClearBasket={() => setBasketItems([])}
        onOpenKendras={() => openKendrasFrom('home')}
      />
    </>
  )
}
