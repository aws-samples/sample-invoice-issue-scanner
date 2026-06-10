// Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
// SPDX-License-Identifier: MIT-0

import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { AlertTriangle, KeyRound, Copy, BrainCircuit, Filter, Info } from 'lucide-react'

// Placeholder summary data
const summaryCards = [
  { label: 'Total Flagged', count: 17, icon: AlertTriangle, color: 'text-red-600', bg: 'bg-red-50' },
  { label: 'Keyword Matches', count: 5, icon: KeyRound, color: 'text-amber-600', bg: 'bg-amber-50' },
  { label: 'Duplicate Data Match', count: 8, icon: Copy, color: 'text-orange-600', bg: 'bg-orange-50' },
  { label: 'AI Similar Matches', count: 4, icon: BrainCircuit, color: 'text-purple-600', bg: 'bg-purple-50' },
]

// Placeholder flagged invoices — will be replaced by API data
// AP Status tooltip descriptions
const apStatusTooltips: Record<string, string> = {
  PENDING: 'AP System: Invoice received, not yet approved for payment',
  COMPLETE: 'AP System: Invoice approved and processed — payment issued or scheduled',
  PAID: 'AP System: Payment confirmed and cleared',
}

const flaggedInvoices = [
  { id: 'INV-001', siteId: 'GC-682', vendor: 'Octank Equipment Rentals', invoiceNum: '253326865-001', custResp: '1', date: '09/22/2025', status: 'COMPLETE', total: 385.61, errorCondition: 'Keyword: "Issue"', rule: 1, reviewStatus: 'NEW' },
  { id: 'INV-002', siteId: 'POOG-1001', vendor: 'Subtech HVAC', invoiceNum: '6130', custResp: '-', date: '03/03/2025', status: 'PENDING', total: 3921.00, errorCondition: 'Dup Work Order #86341', rule: 2, pairId: 'INV-003', reviewStatus: 'IN REVIEW' },
  { id: 'INV-003', siteId: 'POOG-1001', vendor: 'Subtech HVAC', invoiceNum: '6135', custResp: '-', date: '03/04/2025', status: 'COMPLETE', total: 3821.00, errorCondition: 'Dup Work Order #86341', rule: 2, pairId: 'INV-002', reviewStatus: 'IN REVIEW' },
  { id: 'INV-004', siteId: 'DENNYS-7802', vendor: 'Subtech HVAC', invoiceNum: '7454', custResp: '-', date: '08/05/2025', status: 'PENDING', total: 840.00, errorCondition: 'Keyword: "Revised"', rule: 3, reviewStatus: 'NEW' },
  { id: 'INV-005', siteId: 'DENNYS-7802', vendor: 'Subtech HVAC', invoiceNum: '7455', custResp: '-', date: '08/05/2025', status: 'PENDING', total: 840.00, errorCondition: 'Dup Date + Amount', rule: 4, pairId: 'INV-006', reviewStatus: 'NEW' },
  { id: 'INV-006', siteId: 'DENNYS-7802', vendor: 'Subtech HVAC', invoiceNum: '7456', custResp: '-', date: '08/05/2025', status: 'COMPLETE', total: 840.00, errorCondition: 'Dup Date + Amount', rule: 4, pairId: 'INV-005', reviewStatus: 'NEW' },
  { id: 'INV-007', siteId: 'BRED-1', vendor: 'Subtech HVAC', invoiceNum: '7697', custResp: '-', date: '09/08/2025', status: 'PENDING', total: 1975.00, errorCondition: 'AI Similarity (92%)', rule: 5, pairId: 'INV-008', reviewStatus: 'NEW' },
  { id: 'INV-008', siteId: 'BRED-1', vendor: 'Subtech HVAC', invoiceNum: '7698', custResp: '-', date: '09/12/2025', status: 'PENDING', total: 1245.00, errorCondition: 'AI Similarity (92%)', rule: 5, pairId: 'INV-007', reviewStatus: 'NEW' },
  // INV-013 triggers Rules 3, 4, and 5 — one row per rule
  { id: 'INV-013', siteId: 'LAKE-2200', vendor: 'Pinnacle Mechanical', invoiceNum: 'PM-9281', custResp: '-', date: '10/10/2025', status: 'PENDING', total: 2650.00, errorCondition: 'Keyword: "Revised"', rule: 3, reviewStatus: 'NEW' },
  { id: 'INV-013', siteId: 'LAKE-2200', vendor: 'Pinnacle Mechanical', invoiceNum: 'PM-9281', custResp: '-', date: '10/10/2025', status: 'PENDING', total: 2650.00, errorCondition: 'Dup Date + Amount', rule: 4, pairId: 'INV-014', reviewStatus: 'NEW' },
  { id: 'INV-013', siteId: 'LAKE-2200', vendor: 'Pinnacle Mechanical', invoiceNum: 'PM-9281', custResp: '-', date: '10/10/2025', status: 'PENDING', total: 2650.00, errorCondition: 'AI Similarity (94%)', rule: 5, pairId: 'INV-014', reviewStatus: 'NEW' },
  // INV-014 is the pair invoice — triggers Rules 4 and 5
  { id: 'INV-014', siteId: 'LAKE-2200', vendor: 'Pinnacle Mechanical', invoiceNum: 'PM-9164', custResp: '-', date: '10/10/2025', status: 'COMPLETE', total: 2650.00, errorCondition: 'Dup Date + Amount', rule: 4, pairId: 'INV-013', reviewStatus: 'NEW' },
  { id: 'INV-014', siteId: 'LAKE-2200', vendor: 'Pinnacle Mechanical', invoiceNum: 'PM-9164', custResp: '-', date: '10/10/2025', status: 'COMPLETE', total: 2650.00, errorCondition: 'AI Similarity (94%)', rule: 5, pairId: 'INV-013', reviewStatus: 'NEW' },
]

const errorConditionOptions = [
  'All',
  'Keyword: "Issue"',
  'Keyword: "Revised"',
  'Dup Work Order',
  'Dup Date + Amount',
  'AI Similarity',
]

export default function Dashboard() {
  const navigate = useNavigate()
  const [filterError, setFilterError] = useState('All')
  const [filterVendor, setFilterVendor] = useState('All')

  const vendors = ['All', ...new Set(flaggedInvoices.map((inv) => inv.vendor))]

  const filtered = flaggedInvoices.filter((inv) => {
    if (filterError !== 'All' && !inv.errorCondition.startsWith(filterError.replace('Dup Work Order', 'Dup Work Order').split(':')[0])) {
      // Simple substring match for demo
      if (!inv.errorCondition.toLowerCase().includes(filterError.toLowerCase().slice(0, 6))) return false
    }
    if (filterVendor !== 'All' && inv.vendor !== filterVendor) return false
    return true
  })

  function handleRowClick(inv: (typeof flaggedInvoices)[0]) {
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
                <p className="text-2xl font-bold text-gray-900">{card.count}</p>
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
          value={filterError}
          onChange={(e) => setFilterError(e.target.value)}
          className="rounded-md border-gray-300 text-sm px-3 py-1.5 border bg-white"
        >
          {errorConditionOptions.map((opt) => (
            <option key={opt}>{opt}</option>
          ))}
        </select>
        <select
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
              {['Site ID', 'Vendor', 'Invoice #', 'Cust Resp', 'Date'].map((h) => (
                <th
                  key={h}
                  className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider"
                >
                  {h}
                </th>
              ))}
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                <span className="inline-flex items-center gap-1" title="Payment status from the AP/ERP system — not this review tool">
                  AP Status <Info className="h-3 w-3 text-gray-400" />
                </span>
              </th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                Total
              </th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                Error Condition
              </th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                <span className="inline-flex items-center gap-1" title="Review status within this invoice review tool">
                  Review Status <Info className="h-3 w-3 text-gray-400" />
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
                <td className="px-4 py-3 text-sm text-gray-600">{inv.custResp}</td>
                <td className="px-4 py-3 text-sm text-gray-600">{inv.date}</td>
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
