// Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
// SPDX-License-Identifier: MIT-0

import { useMemo, useState, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { AlertTriangle, KeyRound, Copy, BrainCircuit, Filter, Info, Loader2, WifiOff, ArrowUp, ArrowDown } from 'lucide-react'
import { useCandidates } from '../api/client'

// AP Status tooltip descriptions
const apStatusTooltips: Record<string, string> = {
  PENDING: 'AP System: Invoice received, not yet approved for payment',
  COMPLETE: 'AP System: Invoice approved and processed — payment issued or scheduled',
  PAID: 'AP System: Payment confirmed and cleared',
  PENDING_APPROVAL: 'AP System: Invoice awaiting management approval',
}

// Vendor display names
const vendorDisplayNames: Record<string, string> = {
  SUBTECH_HVAC: 'Subtech HVAC',
  PINNACLE_MECHANICAL: 'Pinnacle Mechanical',
  APEX_PLUMBING: 'Apex Plumbing',
  OCTANK_EQUIPMENT: 'Octank Equipment Rentals',
}

// Static rules-based flags (Engines A & B)
const staticFlaggedInvoices = [
  { id: 'INV-001', siteId: 'GC-682', vendor: 'Octank Equipment Rentals', invoiceNum: '253326865-001', date: '09/22/2025', ingestedDate: '2025-09-25', status: 'COMPLETE', total: 385.61, errorCondition: 'Keyword: "Issue"', rule: 1, reviewStatus: 'NEW', vectorScore: null },
  { id: 'INV-002', siteId: 'POOG-1001', vendor: 'Subtech HVAC', invoiceNum: '6130', date: '03/03/2025', ingestedDate: '2025-03-06', status: 'PENDING', total: 3921.00, errorCondition: 'Dup Work Order #86341', rule: 2, pairId: 'INV-003', reviewStatus: 'IN REVIEW', vectorScore: null },
  { id: 'INV-003', siteId: 'POOG-1001', vendor: 'Subtech HVAC', invoiceNum: '6135', date: '03/04/2025', ingestedDate: '2025-03-07', status: 'COMPLETE', total: 3821.00, errorCondition: 'Dup Work Order #86341', rule: 2, pairId: 'INV-002', reviewStatus: 'IN REVIEW', vectorScore: null },
  { id: 'INV-004', siteId: 'DENNYS-7802', vendor: 'Subtech HVAC', invoiceNum: '7454', date: '08/05/2025', ingestedDate: '2025-08-08', status: 'PENDING', total: 840.00, errorCondition: 'Keyword: "Revised"', rule: 3, reviewStatus: 'NEW', vectorScore: null },
  { id: 'INV-005', siteId: 'DENNYS-7802', vendor: 'Subtech HVAC', invoiceNum: '7455', date: '08/05/2025', ingestedDate: '2025-08-08', status: 'PENDING', total: 840.00, errorCondition: 'Dup Date + Amount', rule: 4, pairId: 'INV-006', reviewStatus: 'NEW', vectorScore: null },
  { id: 'INV-006', siteId: 'DENNYS-7802', vendor: 'Subtech HVAC', invoiceNum: '7456', date: '08/05/2025', ingestedDate: '2025-08-09', status: 'COMPLETE', total: 840.00, errorCondition: 'Dup Date + Amount', rule: 4, pairId: 'INV-005', reviewStatus: 'NEW', vectorScore: null },
  { id: 'INV-013', siteId: 'LAKE-2200', vendor: 'Pinnacle Mechanical', invoiceNum: 'PM-9281', date: '10/10/2025', ingestedDate: '2025-10-13', status: 'PENDING', total: 2650.00, errorCondition: 'Keyword: "Revised"', rule: 3, reviewStatus: 'NEW', vectorScore: null },
  { id: 'INV-013', siteId: 'LAKE-2200', vendor: 'Pinnacle Mechanical', invoiceNum: 'PM-9281', date: '10/10/2025', ingestedDate: '2025-10-13', status: 'PENDING', total: 2650.00, errorCondition: 'Dup Date + Amount', rule: 4, pairId: 'INV-014', reviewStatus: 'NEW', vectorScore: null },
  { id: 'INV-014', siteId: 'LAKE-2200', vendor: 'Pinnacle Mechanical', invoiceNum: 'PM-9164', date: '10/10/2025', ingestedDate: '2025-10-14', status: 'COMPLETE', total: 2650.00, errorCondition: 'Dup Date + Amount', rule: 4, pairId: 'INV-013', reviewStatus: 'NEW', vectorScore: null },
]


type FlaggedInvoice = {
  id: string
  siteId: string
  vendor: string
  invoiceNum: string
  date: string
  ingestedDate: string
  status: string
  total: number
  errorCondition: string
  rule: number
  pairId?: string
  reviewStatus: string
  vectorScore: number | null
}

const errorConditionOptions = [
  'All',
  'Keyword: "Issue"',
  'Keyword: "Revised"',
  'Dup Work Order',
  'Dup Date + Amount',
  'AI Similarity',
]

type SortKey = 'siteId' | 'vendor' | 'invoiceNum' | 'date' | 'ingestedDate' | 'status' | 'total' | 'errorCondition' | 'vectorScore' | 'reviewStatus'
type SortDir = 'asc' | 'desc'

export default function Dashboard() {
  const navigate = useNavigate()
  const [filterError, setFilterError] = useState('All')
  const [filterVendor, setFilterVendor] = useState('All')
  const [sortKey, setSortKey] = useState<SortKey>('total')
  const [sortDir, setSortDir] = useState<SortDir>('desc')

  const toggleSort = useCallback((key: SortKey) => {
    if (sortKey === key) {
      setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'))
    } else {
      setSortKey(key)
      setSortDir(key === 'total' ? 'desc' : 'asc')
    }
  }, [sortKey])

  const { data: candidatesData, isLoading: aiLoading, isError: aiFailed } = useCandidates()

  // Build AI similarity rows from live API data
  const aiFlaggedInvoices = useMemo<FlaggedInvoice[]>(() => {
    if (!candidatesData?.pairs) return []

    const rows: FlaggedInvoice[] = []
    for (const pair of candidatesData.pairs) {
      if (!pair.ai_score) continue
      const scorePercent = Math.round(pair.ai_score * 100)
      const cosinePercent = Math.round(pair.cosine_similarity * 100)
      const vendorDisplay = vendorDisplayNames[pair.vendor] || pair.vendor

      rows.push({
        id: pair.invoice_id_1,
        siteId: pair.site,
        vendor: vendorDisplay,
        invoiceNum: pair.inv1.invoiceNum,
        date: pair.inv1.date,
        ingestedDate: pair.inv1.dateIngested,
        status: pair.inv1.status,
        total: pair.inv1.amount,
        errorCondition: `AI Similarity (${scorePercent}%)`,
        rule: 5,
        pairId: pair.invoice_id_2,
        reviewStatus: 'NEW',
        vectorScore: cosinePercent,
      })
      rows.push({
        id: pair.invoice_id_2,
        siteId: pair.site,
        vendor: vendorDisplay,
        invoiceNum: pair.inv2.invoiceNum,
        date: pair.inv2.date,
        ingestedDate: pair.inv2.dateIngested,
        status: pair.inv2.status,
        total: pair.inv2.amount,
        errorCondition: `AI Similarity (${scorePercent}%)`,
        rule: 5,
        pairId: pair.invoice_id_1,
        reviewStatus: 'NEW',
        vectorScore: cosinePercent,
      })
    }
    return rows
  }, [candidatesData])

  const flaggedInvoices = useMemo<FlaggedInvoice[]>(() => {
    return [...staticFlaggedInvoices, ...aiFlaggedInvoices]
  }, [aiFlaggedInvoices])

  const summaryCards = useMemo(() => {
    const keywordCount = flaggedInvoices.filter(i => i.rule === 1 || i.rule === 3).length
    const dupCount = flaggedInvoices.filter(i => i.rule === 2 || i.rule === 4).length
    const aiCount = flaggedInvoices.filter(i => i.rule === 5).length
    return [
      { label: 'Total Flagged', count: flaggedInvoices.length, icon: AlertTriangle, color: 'text-red-600', bg: 'bg-red-50' },
      { label: 'Keyword Matches', count: keywordCount, icon: KeyRound, color: 'text-amber-600', bg: 'bg-amber-50' },
      { label: 'Duplicate Data Match', count: dupCount, icon: Copy, color: 'text-orange-600', bg: 'bg-orange-50' },
      { label: 'AI Similar Matches', count: aiCount, icon: BrainCircuit, color: 'text-purple-600', bg: 'bg-purple-50' },
    ]
  }, [flaggedInvoices])

  const vendors = ['All', ...new Set(flaggedInvoices.map((inv) => inv.vendor))]

  const filtered = useMemo(() => {
    const result = flaggedInvoices.filter((inv) => {
      if (filterError !== 'All') {
        if (!inv.errorCondition.toLowerCase().includes(filterError.toLowerCase().slice(0, 6))) return false
      }
      if (filterVendor !== 'All' && inv.vendor !== filterVendor) return false
      return true
    })

    result.sort((a, b) => {
      let cmp = 0
      switch (sortKey) {
        case 'siteId': cmp = a.siteId.localeCompare(b.siteId); break
        case 'vendor': cmp = a.vendor.localeCompare(b.vendor); break
        case 'invoiceNum': cmp = a.invoiceNum.localeCompare(b.invoiceNum); break
        case 'date': {
          const da = new Date(a.date).getTime() || 0
          const db = new Date(b.date).getTime() || 0
          cmp = da - db
          break
        }
        case 'ingestedDate': {
          const ia = new Date(a.ingestedDate).getTime() || 0
          const ib = new Date(b.ingestedDate).getTime() || 0
          cmp = ia - ib
          break
        }
        case 'status': cmp = a.status.localeCompare(b.status); break
        case 'total': cmp = a.total - b.total; break
        case 'errorCondition': cmp = a.errorCondition.localeCompare(b.errorCondition); break
        case 'vectorScore': cmp = (a.vectorScore ?? -1) - (b.vectorScore ?? -1); break
        case 'reviewStatus': cmp = a.reviewStatus.localeCompare(b.reviewStatus); break
      }
      return sortDir === 'asc' ? cmp : -cmp
    })

    return result
  }, [flaggedInvoices, filterError, filterVendor, sortKey, sortDir])

  function handleRowClick(inv: FlaggedInvoice) {
    if (inv.rule === 5 && inv.pairId) {
      navigate(`/ai-similarity/${inv.id}/${inv.pairId}`)
    } else if ((inv.rule === 2 || inv.rule === 4) && inv.pairId) {
      navigate(`/compare/${inv.id}/${inv.pairId}`)
    } else {
      navigate(`/invoice/${inv.id}`)
    }
  }

  return (
    <div>
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-bold text-gray-900">IRIS Dashboard</h1>
        <span className="text-sm text-gray-500">Last run: Today 6:00 AM</span>
      </div>

      {/* API Connection Error Banner */}
      {aiFailed && (
        <div className="bg-red-50 border border-red-200 rounded-lg p-4 mb-4 flex items-start gap-3">
          <WifiOff className="h-5 w-5 text-red-600 mt-0.5 shrink-0" />
          <div>
            <p className="text-sm font-medium text-red-800">Cannot connect to the API server</p>
            <p className="text-sm text-red-700 mt-1">
              AI Similarity results are unavailable. Ensure the FastAPI backend is running and connected to Aurora.
            </p>
            <p className="text-xs text-red-600 mt-2 font-mono">
              Fix: python app/start_servers.py (requires Aurora — see docs/engineering/QUICKSTART.md, Path B)
            </p>
          </div>
        </div>
      )}

      {/* Summary Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        {summaryCards.map((card) => (
          <div
            key={card.label}
            className={`${card.bg} rounded-lg p-4 border border-gray-200`}
          >
            <div className="flex items-center gap-3">
              <card.icon className={`h-8 w-8 ${card.color}`} />
              <div>
                <p className="text-2xl font-bold text-gray-900">
                  {card.label === 'AI Similar Matches' && aiLoading ? (
                    <Loader2 className="h-5 w-5 animate-spin inline" />
                  ) : card.label === 'AI Similar Matches' && aiFailed ? (
                    <span className="text-red-400">—</span>
                  ) : card.count}
                </p>
                <p className="text-sm text-gray-600">{card.label}</p>
              </div>
            </div>
          </div>
        ))}
      </div>

      {/* Filters */}
      <div className="flex items-center gap-4 mb-4">
        <Filter className="h-4 w-4 text-gray-500" />
        <select
          title="Filter by error condition"
          value={filterError}
          onChange={(e) => setFilterError(e.target.value)}
          className="rounded-md border-gray-300 text-sm px-3 py-1.5 border bg-white"
        >
          {errorConditionOptions.map((opt) => (
            <option key={opt}>{opt}</option>
          ))}
        </select>
        <select
          title="Filter by vendor"
          value={filterVendor}
          onChange={(e) => setFilterVendor(e.target.value)}
          className="rounded-md border-gray-300 text-sm px-3 py-1.5 border bg-white"
        >
          {vendors.map((v) => (
            <option key={v}>{v}</option>
          ))}
        </select>
      </div>

      {/* Error Report Table */}
      <div className="bg-white rounded-lg border border-gray-200 overflow-hidden">
        <table className="min-w-full divide-y divide-gray-200">
          <thead className="bg-gray-50">
            <tr>
              {([
                { key: 'siteId', label: 'Site ID' },
                { key: 'vendor', label: 'Vendor' },
                { key: 'invoiceNum', label: 'Invoice #' },
                { key: 'date', label: 'Invoice Date' },
                { key: 'ingestedDate', label: 'IRIS Ingested' },
              ] as { key: SortKey | null; label: string }[]).map(({ key, label }) => (
                <th
                  key={label}
                  onClick={key ? () => toggleSort(key) : undefined}
                  className={`px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider ${key ? 'cursor-pointer hover:text-gray-700 select-none' : ''}`}
                >
                  <span className="inline-flex items-center gap-1">
                    {label}
                    {key && sortKey === key && (
                      sortDir === 'asc' ? <ArrowUp className="h-3 w-3" /> : <ArrowDown className="h-3 w-3" />
                    )}
                  </span>
                </th>
              ))}
              <th
                onClick={() => toggleSort('status')}
                className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider cursor-pointer hover:text-gray-700 select-none"
              >
                <span className="inline-flex items-center gap-1" title="Payment status from the AP/ERP system — not this review tool">
                  AP Status <Info className="h-3 w-3 text-gray-400" />
                  {sortKey === 'status' && (
                    sortDir === 'asc' ? <ArrowUp className="h-3 w-3" /> : <ArrowDown className="h-3 w-3" />
                  )}
                </span>
              </th>
              <th
                onClick={() => toggleSort('total')}
                className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider cursor-pointer hover:text-gray-700 select-none"
              >
                <span className="inline-flex items-center gap-1">
                  Total
                  {sortKey === 'total' && (
                    sortDir === 'asc' ? <ArrowUp className="h-3 w-3" /> : <ArrowDown className="h-3 w-3" />
                  )}
                </span>
              </th>
              <th
                onClick={() => toggleSort('errorCondition')}
                className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider cursor-pointer hover:text-gray-700 select-none"
              >
                <span className="inline-flex items-center gap-1">
                  Error Condition
                  {sortKey === 'errorCondition' && (
                    sortDir === 'asc' ? <ArrowUp className="h-3 w-3" /> : <ArrowDown className="h-3 w-3" />
                  )}
                </span>
              </th>
              <th
                onClick={() => toggleSort('vectorScore')}
                className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider cursor-pointer hover:text-gray-700 select-none"
              >
                <span className="inline-flex items-center gap-1" title="Cosine similarity score from vector embedding comparison (Pass 1)">
                  Vector Score <Info className="h-3 w-3 text-gray-400" />
                  {sortKey === 'vectorScore' && (
                    sortDir === 'asc' ? <ArrowUp className="h-3 w-3" /> : <ArrowDown className="h-3 w-3" />
                  )}
                </span>
              </th>
              <th
                onClick={() => toggleSort('reviewStatus')}
                className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider cursor-pointer hover:text-gray-700 select-none"
              >
                <span className="inline-flex items-center gap-1" title="Review status within this invoice review tool">
                  Review Status <Info className="h-3 w-3 text-gray-400" />
                  {sortKey === 'reviewStatus' && (
                    sortDir === 'asc' ? <ArrowUp className="h-3 w-3" /> : <ArrowDown className="h-3 w-3" />
                  )}
                </span>
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-200">
            {filtered.map((inv, idx) => (
              <tr
                key={`${inv.id}-rule${inv.rule}-${idx}`}
                onClick={() => handleRowClick(inv)}
                className="hover:bg-blue-50 cursor-pointer transition-colors"
              >
                <td className="px-4 py-3 text-sm text-gray-900">{inv.siteId}</td>
                <td className="px-4 py-3 text-sm text-gray-900">{inv.vendor}</td>
                <td className="px-4 py-3 text-sm font-mono text-gray-700">{inv.invoiceNum}</td>
                <td className="px-4 py-3 text-sm text-gray-600">{inv.date}</td>
                <td className="px-4 py-3 text-sm text-gray-600">
                  {inv.ingestedDate ? new Date(inv.ingestedDate).toLocaleString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }) : '-'}
                </td>
                <td className="px-4 py-3">
                  <span
                    title={apStatusTooltips[inv.status] || inv.status}
                    className={`inline-flex px-2 py-0.5 text-xs font-medium rounded-full cursor-help ${
                      inv.status === 'COMPLETE'
                        ? 'bg-green-100 text-green-700'
                        : inv.status === 'PAID'
                          ? 'bg-blue-100 text-blue-700'
                          : 'bg-yellow-100 text-yellow-700'
                    }`}
                  >
                    {inv.status}
                  </span>
                </td>
                <td className="px-4 py-3 text-sm font-medium text-gray-900">
                  ${inv.total.toLocaleString(undefined, { minimumFractionDigits: 2 })}
                </td>
                <td className="px-4 py-3">
                  <span className="text-sm text-gray-700">{inv.errorCondition}</span>
                </td>
                <td className="px-4 py-3 text-sm">
                  {inv.vectorScore != null ? (
                    <span className={`inline-flex items-center gap-1 font-medium ${
                      inv.vectorScore >= 90 ? 'text-red-600' :
                      inv.vectorScore >= 80 ? 'text-amber-600' :
                      'text-gray-600'
                    }`}>
                      {inv.vectorScore}%
                    </span>
                  ) : (
                    <span className="text-gray-300">—</span>
                  )}
                </td>
                <td className="px-4 py-3">
                  <span
                    title={
                      inv.reviewStatus === 'NEW' ? 'Newly flagged — not yet reviewed by an approver' :
                      inv.reviewStatus === 'IN REVIEW' ? 'Approver is actively reviewing this flag' :
                      'Approver has taken action on this flag'
                    }
                    className={`inline-flex px-2 py-0.5 text-xs font-medium rounded-full cursor-help ${
                      inv.reviewStatus === 'NEW'
                        ? 'bg-blue-100 text-blue-700'
                        : inv.reviewStatus === 'IN REVIEW'
                          ? 'bg-amber-100 text-amber-700'
                          : 'bg-green-100 text-green-700'
                    }`}
                  >
                    {inv.reviewStatus}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="px-4 py-3 bg-gray-50 text-sm text-gray-500">
          Showing {filtered.length} of {flaggedInvoices.length} flagged invoices
        </div>
      </div>
    </div>
  )
}
