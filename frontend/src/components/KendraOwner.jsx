import { useEffect, useState } from 'react'
import { getKendraStock, searchKendras, setStock } from '../api'
import TopBar from './TopBar'

const DEMO_GENERICS = [
  'Paracetamol|650mg|Tablet',
  'Paracetamol|500mg|Tablet',
  'Pantoprazole|40mg|Tablet',
  'Telmisartan|40mg|Tablet',
  'Atorvastatin|10mg|Tablet',
  'Metformin Hydrochloride|500mg|Tablet',
  'Amoxycillin + Clavulanic Acid|500mg + 125mg|Tablet',
  'Amlodipine|5mg|Tablet',
  'Azithromycin|500mg|Tablet',
  'Fexofenadine|180mg|Tablet',
]

export default function KendraOwner({ lang, onLangChange, t, onHome }) {
  const [kendras, setKendras] = useState([])
  const [kendraId, setKendraId] = useState('1')
  const [qtys, setQtys] = useState({})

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

  useEffect(() => {
    let cancelled = false
    Promise.all(
      DEMO_GENERICS.map((gid) =>
        getKendraStock(gid)
          .then((list) => {
            const match = Array.isArray(list) ? list.find((x) => x.kendra_id === kendraId) : null
            return [gid, match ? match.qty : 0]
          })
          .catch(() => [gid, 0]),
      ),
    ).then((pairs) => {
      if (!cancelled) setQtys(Object.fromEntries(pairs))
    })
    return () => {
      cancelled = true
    }
  }, [kendraId])

  const adjustQty = async (gid, delta) => {
    const nextQty = Math.max(0, (qtys[gid] ?? 0) + delta)
    setQtys((prev) => ({ ...prev, [gid]: nextQty }))
    try {
      await setStock(kendraId, gid, nextQty)
    } catch {
      // ignore transient error
    }
  }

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

        <div className="flex flex-col gap-2">
          {DEMO_GENERICS.map((gid) => (
            <div
              key={gid}
              className="rounded-lg bg-surface border border-outline-variant p-3 flex items-center justify-between gap-3"
            >
              <span className="font-body text-label-md text-on-surface flex-1 min-w-0 truncate">
                {gid.replace(/\|/g, ' • ')}
              </span>
              <div className="flex items-center gap-2 shrink-0">
                <button
                  type="button"
                  onClick={() => adjustQty(gid, -1)}
                  className="w-10 h-10 rounded-md bg-surface-container-low border border-outline-variant font-headline text-title-md"
                >
                  -
                </button>
                <span className="w-8 text-center font-mono text-mono-md tabular-nums">
                  {qtys[gid] ?? 0}
                </span>
                <button
                  type="button"
                  onClick={() => adjustQty(gid, 1)}
                  className="w-10 h-10 rounded-md bg-primary text-on-primary font-headline text-title-md"
                >
                  +
                </button>
              </div>
            </div>
          ))}
        </div>
      </main>
    </div>
  )
}
