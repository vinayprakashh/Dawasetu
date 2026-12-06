import { useEffect, useState } from 'react'
import {
  addAllKendraStock,
  decideKendraOrder,
  getGenericsStockForKendra,
  getKendraOrders,
  searchKendras,
  searchMedicines,
  setStock,
  verifyKendraAdminPin,
} from '../api'
import TopBar from './TopBar'

export default function KendraOwner({ lang, onLangChange, t, onHome }) {
  const [kendras, setKendras] = useState([])
  const [kendraId, setKendraId] = useState('1')
  const [items, setItems] = useState([])
  const [orders, setOrders] = useState([])
  const [totalMedicines, setTotalMedicines] = useState(0)
  const [matchedMedicines, setMatchedMedicines] = useState(0)
  const [searchTerm, setSearchTerm] = useState('')
  const [catalogHits, setCatalogHits] = useState([])
  const [searchingCatalog, setSearchingCatalog] = useState(false)
  const [bulkBusy, setBulkBusy] = useState(false)
  const [bulkNote, setBulkNote] = useState('')

  const [pinInput, setPinInput] = useState('')
  const [adminPin, setAdminPin] = useState('')
  const [authError, setAuthError] = useState('')
  const [verifying, setVerifying] = useState(false)

  useEffect(() => {
    searchKendras('')
      .then((data) => {
        if (Array.isArray(data?.kendras) && data.kendras.length > 0) {
          setKendras(data.kendras)
          setKendraId(data.kendras[0].id)
        }
      })
      .catch(() => {})
  }, [])

  const loadKendraStock = (query = searchTerm) => {
    if (!kendraId) return
    getGenericsStockForKendra(kendraId, query, 100)
      .then((resp) => {
        if (Array.isArray(resp)) {
          setItems(resp)
          setTotalMedicines(resp.length)
          setMatchedMedicines(resp.length)
        } else if (resp && Array.isArray(resp.items)) {
          setItems(resp.items)
          setTotalMedicines(Number(resp.total ?? resp.items.length))
          setMatchedMedicines(Number(resp.matched ?? resp.items.length))
        }
      })
      .catch(() => {})
  }

  useEffect(() => {
    if (!adminPin) return
    const timer = setTimeout(() => {
      loadKendraStock(searchTerm)
    }, 150)
    return () => clearTimeout(timer)
  }, [kendraId, adminPin, searchTerm])

  useEffect(() => {
    if (!adminPin || !kendraId) return
    const pollOrders = () => {
      getKendraOrders(kendraId, adminPin)
        .then((list) => {
          if (Array.isArray(list)) setOrders(list)
        })
        .catch(() => {})
    }
    pollOrders()
    const timer = setInterval(pollOrders, 3000)
    return () => clearInterval(timer)
  }, [kendraId, adminPin])

  const handleOrderDecision = async (orderId, action) => {
    try {
      const resp = await decideKendraOrder(orderId, action, adminPin)
      setOrders((prev) =>
        prev.map((o) => (o.id === orderId ? { ...o, status: resp.status } : o)),
      )
      if (action === 'reject') {
        loadKendraStock(searchTerm)
      }
    } catch {
      // ignore
    }
  }

  const adjustQty = async (gid, nextQtyRaw) => {
    const nextQty = Math.max(0, Number(nextQtyRaw) || 0)
    setItems((prev) =>
      prev.map((item) => (item.generic_id === gid ? { ...item, qty: nextQty } : item)),
    )
    try {
      await setStock(kendraId, gid, nextQty, adminPin)
    } catch {
      // ignore transient error
    }
  }

  const handleAddAllMedicines = async () => {
    setBulkBusy(true)
    setBulkNote('')
    try {
      const resp = await addAllKendraStock(kendraId, 10, adminPin)
      loadKendraStock(searchTerm)
      const count = resp?.updated_count ?? totalMedicines
      setBulkNote(`Added +10 stock across all ${count} dataset medicines (synced live with Patient Portal).`)
      setTimeout(() => setBulkNote(''), 4000)
    } catch {
      // ignore
    } finally {
      setBulkBusy(false)
    }
  }

  const handleSearchCatalog = async (e) => {
    e.preventDefault()
    const q = searchTerm.trim()
    if (!q) {
      setCatalogHits([])
      return
    }
    setSearchingCatalog(true)
    try {
      const resp = await searchMedicines(q)
      setCatalogHits(Array.isArray(resp?.candidates) ? resp.candidates : [])
    } catch {
      setCatalogHits([])
    } finally {
      setSearchingCatalog(false)
    }
  }

  const handleAddCatalogMedicine = async (candidate) => {
    const gid = `${candidate.salt}|${candidate.strength}|${candidate.form}`
    const existing = items.find((i) => i.generic_id === gid)
    const nextQty = existing ? existing.qty + 10 : 10
    await setStock(kendraId, gid, nextQty, adminPin)
    loadKendraStock()
  }

  const handleUnlock = async (e) => {
    e.preventDefault()
    setAuthError('')
    setVerifying(true)
    try {
      await verifyKendraAdminPin(pinInput.trim())
      setAdminPin(pinInput.trim())
    } catch (err) {
      setAuthError(err?.message || 'Invalid PIN')
    } finally {
      setVerifying(false)
    }
  }

  if (!adminPin) {
    return (
      <div className="min-h-screen max-w-md mx-auto flex flex-col bg-background">
        <TopBar
          lang={lang}
          onLangChange={onLangChange}
          onHome={onHome}
          subtitle={t.kendraOwnerTitle}
        />
        <main className="flex-1 px-gutter-md py-gutter-lg flex flex-col justify-center gap-4">
          <form
            onSubmit={handleUnlock}
            className="bg-surface border-2 border-primary rounded-lg p-5 flex flex-col gap-3"
          >
            <h1 className="font-headline text-title-lg text-on-surface">
              Kendra Stock Admin Login
            </h1>
            <p className="font-body text-label-md text-on-surface-variant">
              Only authorized Kendra admins can update stock. (Demo PIN: 1234)
            </p>
            <input
              type="password"
              value={pinInput}
              onChange={(e) => setPinInput(e.target.value)}
              placeholder="Enter Admin PIN"
              className="min-h-12 px-3 rounded-md border border-outline bg-background text-on-background font-mono text-mono-md"
            />
            {authError ? (
              <p role="alert" className="font-label text-label-sm text-error">
                {authError}
              </p>
            ) : null}
            <button
              type="submit"
              disabled={verifying || !pinInput.trim()}
              className="min-h-12 px-4 rounded-md bg-primary text-on-primary font-label text-label-lg disabled:opacity-60"
            >
              {verifying ? 'Verifying...' : 'Unlock Stock Admin'}
            </button>
          </form>
        </main>
      </div>
    )
  }

  const qLow = searchTerm.trim().toLowerCase()
  const filteredItems = qLow
    ? items.filter((item) => item.generic_id.toLowerCase().includes(qLow))
    : items

  return (
    <div className="min-h-screen max-w-md mx-auto flex flex-col bg-background">
      <TopBar
        lang={lang}
        onLangChange={onLangChange}
        onHome={onHome}
        subtitle={t.kendraOwnerTitle}
      />

      <main className="flex-1 px-gutter-md py-gutter-md flex flex-col gap-gutter-md">
        <span className="self-start px-2.5 py-1 rounded-full bg-amber-container text-on-amber-container border border-amber font-label text-label-sm">
          {t.pilotTag}
        </span>

        <div className="flex flex-col gap-1">
          <label htmlFor="kendra-select" className="font-label text-label-md text-on-surface">
            {t.selectKendraLabel}
          </label>
          <select
            id="kendra-select"
            value={kendraId}
            onChange={(e) => setKendraId(e.target.value)}
            className="min-h-12 px-3 rounded-md border border-outline bg-surface text-on-surface font-body text-body-md"
          >
            {kendras.map((k) => (
              <option key={k.id} value={k.id}>
                {k.name}
              </option>
            ))}
          </select>
        </div>

        {/* Incoming Order Requests (Live • 3s) */}
        <section className="rounded-lg bg-surface border-2 border-primary p-4 flex flex-col gap-2.5">
          <div className="flex items-center justify-between gap-2">
            <h2 className="font-title text-title-md text-on-surface">Incoming Order Requests</h2>
            <span className="px-2 py-0.5 rounded-full bg-emerald-container text-on-emerald-container font-label text-label-sm">
              Live • 3s
            </span>
          </div>
          {orders.length === 0 ? (
            <p className="font-body text-label-md text-on-surface-variant">
              No order requests yet for this Kendra.
            </p>
          ) : (
            <div className="flex flex-col gap-2">
              {orders.map((o) => (
                <div
                  key={o.id}
                  className="rounded-md bg-surface-container-low border border-outline-variant p-3 flex flex-col gap-2"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="font-label text-label-md text-on-surface truncate">
                        Order #{o.id} • Qty {o.qty}
                      </p>
                      <p className="font-body text-label-sm text-on-surface-variant truncate">
                        {o.generic_id.replace(/\|/g, ' • ')}
                      </p>
                      <p className="font-mono text-label-sm text-on-surface">
                        OTP: {o.otp} • Status: {o.status}
                      </p>
                    </div>
                  </div>
                  {o.status !== 'rejected' && o.status !== 'delivered' ? (
                    <div className="grid grid-cols-2 gap-2">
                      <button
                        type="button"
                        onClick={() => handleOrderDecision(o.id, 'accept')}
                        className="min-h-10 px-3 py-1.5 rounded-md bg-emerald-container text-on-emerald-container border border-primary font-label text-label-sm"
                      >
                        Accept
                      </button>
                      <button
                        type="button"
                        onClick={() => handleOrderDecision(o.id, 'reject')}
                        className="min-h-10 px-3 py-1.5 rounded-md bg-error-container text-on-error-container border border-error font-label text-label-sm"
                      >
                        Reject
                      </button>
                    </div>
                  ) : null}
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Search Bar (filters local generics + searches catalog to add any medicine) */}
        <form onSubmit={handleSearchCatalog} className="flex gap-2">
          <input
            type="text"
            value={searchTerm}
            onChange={(e) => {
              setSearchTerm(e.target.value)
              if (!e.target.value.trim()) setCatalogHits([])
            }}
            placeholder="Search medicine (e.g., Dolo, Telmisartan, Paracetamol)"
            aria-label="Search medicines"
            className="flex-1 min-h-12 px-3 rounded-md border border-outline bg-surface text-on-surface font-body text-body-md"
          />
          <button
            type="submit"
            disabled={searchingCatalog}
            className="min-h-12 px-4 rounded-md bg-primary text-on-primary font-label text-label-md shrink-0"
          >
            {searchingCatalog ? '...' : 'Find'}
          </button>
        </form>

        {/* Catalog hits from brands.csv so admin can add ANY medicine */}
        {catalogHits.length > 0 ? (
          <div className="rounded-lg bg-primary-soft border border-primary p-3 flex flex-col gap-2">
            <span className="font-label text-label-sm text-primary">
              Add from Medicine Catalog:
            </span>
            {catalogHits.map((c) => (
              <div
                key={c.id}
                className="flex items-center justify-between gap-2 bg-surface rounded-md border border-outline-variant p-2.5"
              >
                <div className="min-w-0">
                  <p className="font-label text-label-md text-on-surface truncate">{c.brand}</p>
                  <p className="font-body text-label-sm text-on-surface-variant truncate">
                    {c.salt} • {c.strength} • {c.form}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => handleAddCatalogMedicine(c)}
                  className="px-3 py-1.5 rounded-md bg-emerald-container text-on-emerald-container border border-primary font-label text-label-sm shrink-0"
                >
                  + Add 10
                </button>
              </div>
            ))}
          </div>
        ) : null}

        {/* Add All Medicines across Full Dataset */}
        <button
          type="button"
          disabled={bulkBusy}
          onClick={handleAddAllMedicines}
          className="w-full min-h-12 px-4 py-2.5 rounded-lg bg-emerald-container text-on-emerald-container border-2 border-primary font-label text-label-md flex items-center justify-center gap-2 disabled:opacity-60"
        >
          <span className="material-symbols-outlined text-xl" aria-hidden="true">
            library_add
          </span>
          <span>
            {bulkBusy
              ? 'Adding all medicines...'
              : `Add All ${totalMedicines || ''} Medicines (+10 Stock Each)`}
          </span>
        </button>

        {totalMedicines > 0 ? (
          <p className="font-body text-label-sm text-on-surface-variant text-center">
            Showing {filteredItems.length} of {matchedMedicines} matching ({totalMedicines} total generic compositions synced live with Patient Portal)
          </p>
        ) : null}

        {bulkNote ? (
          <p className="font-label text-label-sm text-emerald text-center">{bulkNote}</p>
        ) : null}

        <div className="flex flex-col gap-2">
          {filteredItems.map((item) => (
            <div
              key={item.generic_id}
              className="rounded-lg bg-surface border border-outline-variant p-3 flex items-center justify-between gap-3"
            >
              <div className="flex-1 min-w-0">
                <p className="font-label text-label-md text-on-surface truncate">{item.salt}</p>
                <p className="font-body text-label-sm text-on-surface-variant truncate">
                  {item.strength} • {item.form}
                </p>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <button
                  type="button"
                  onClick={() => adjustQty(item.generic_id, item.qty - 1)}
                  className="w-10 h-10 rounded-md bg-surface-container-low border border-outline-variant font-headline text-title-md"
                >
                  -
                </button>
                <span className="w-8 text-center font-mono text-mono-md tabular-nums">
                  {item.qty}
                </span>
                <button
                  type="button"
                  onClick={() => adjustQty(item.generic_id, item.qty + 1)}
                  className="w-10 h-10 rounded-md bg-primary text-on-primary font-headline text-title-md"
                >
                  +
                </button>
              </div>
            </div>
          ))}
        </div>

        <button
          type="button"
          onClick={onHome}
          className="w-full min-h-14 px-5 py-3.5 rounded-lg bg-primary text-on-primary font-label text-label-lg"
        >
          Done
        </button>
      </main>
    </div>
  )
}
