// Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
// SPDX-License-Identifier: MIT-0

import { useState } from 'react'
import { useSearchParams, Link, useNavigate } from 'react-router-dom'
import { ArrowLeft, Search } from 'lucide-react'

// Placeholder historical invoices
const historicalInvoices = [
  { id: 'HIST-001', invoiceNum: '7698', date: '09/12/2025', amount: 1245.00, status: 'PENDING APPROVAL', workOrder: '116165', vendor: 'Subtech HVAC', siteId: 'BRED-1', descPreview: 'Excessive water dripping from unit...' },
  { id: 'HIST-002', invoiceNum: '7697', date: '09/08/2025', amount: 1975.00, status: 'COMPLETE', workOrder: '116165', vendor: 'Subtech HVAC', siteId: 'BRED-1', descPreview: 'Excessive water dripping from unit...' },
  { id: 'HIST-003', invoiceNum: '7455', date: '08/05/2025', amount: 840.00, status: 'COMPLETE', workOrder: '111079', vendor: 'Subtech HVAC', siteId: 'DENNYS-7802', descPreview: 'Make: CARRIER condenser cleaning...' },
  { id: 'HIST-004', invoiceNum: '7389', date: '07/22/2025', amount: 840.00, status: 'PAID', workOrder: '111079', vendor: 'Subtech HVAC', siteId: 'DENNYS-7802', descPreview: 'Make: CARRIER Model: 50TC-D08...' },
  { id: 'HIST-005', invoiceNum: '7301', date: '07/10/2025', amount: 1120.00, status: 'PAID', workOrder: '108342', vendor: 'Subtech HVAC', siteId: 'BRED-1', descPreview: 'Condenser cleaning and inspection...' },
  { id: 'HIST-006', invoiceNum: '7198', date: '06/28/2025', amount: 650.00, status: 'PAID', workOrder: '106799', vendor: 'Subtech HVAC', siteId: 'BRED-1', descPreview: 'Thermostat calibration...' },
  { id: 'HIST-007', invoiceNum: '6135', date: '03/04/2025', amount: 3821.00, status: 'COMPLETE', workOrder: '86341', vendor: 'Subtech HVAC', siteId: 'POOG-1001', descPreview: 'Enhancement-Material: Pre and post survey...' },
  { id: 'HIST-008', invoiceNum: '6130', date: '03/03/2025', amount: 3921.00, status: 'PENDING', workOrder: '86341', vendor: 'Subtech HVAC', siteId: 'POOG-1001', descPreview: 'Enhancement-Material: Pre and post survey...' },
  { id: 'HIST-009', invoiceNum: '253326865-001', date: '09/22/2025', amount: 385.61, status: 'COMPLETE', workOrder: '-', vendor: 'Octank Equipment Rentals', siteId: 'GC-682', descPreview: 'ISSUE: CUSTOMER DAMAGE AND CLEANING' },
]

const vendorOptions = ['', 'Subtech HVAC', 'Octank Equipment Rentals']
const siteOptions = ['', 'BRED-1', 'DENNYS-7802', 'POOG-1001', 'GC-682']

export default function HistoricalSearch() {
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const isFromRule3 = searchParams.get('from_rule3')

  const [vendor, setVendor] = useState(searchParams.get('vendor') || '')
  const [site, setSite] = useState(searchParams.get('site') || '')
  const [invoiceNum, setInvoiceNum] = useState('')
  const [workOrder, setWorkOrder] = useState('')
  const [hasSearched, setHasSearched] = useState(!!searchParams.get('vendor'))
  const [selected, setSelected] = useState<string[]>([])

  const results = hasSearched
    ? historicalInvoices.filter((inv) => {
        if (vendor && inv.vendor !== vendor) return false
        if (site && inv.siteId !== site) return false
        if (invoiceNum && !inv.invoiceNum.includes(invoiceNum)) return false
        if (workOrder && inv.workOrder !== workOrder) return false
        return true
      })
    : []

  function toggleSelect(id: string) {
    setSelected((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : prev.length < 2 ? [...prev, id] : prev
    )
  }

  return (
    <div>
      <Link to="/dashboard" className="inline-flex items-center gap-1 text-sm text-blue-600 hover:underline mb-4">
        <ArrowLeft className="h-4 w-4" /> Back to Dashboard
      </Link>

      <h1 className="text-2xl font-bold text-gray-900 mb-4">
        {isFromRule3 ? 'Find Original Invoice' : 'Historical Invoice Search'}
      </h1>

      {/* Rule 3 Context Banner */}
      {isFromRule3 && (
        <div className="bg-blue-50 border border-blue-200 rounded-lg p-4 mb-6">
          <p className="text-sm text-blue-800">
            You are looking for the <strong>ORIGINAL</strong> version of a revised invoice
            from <strong>{vendor}</strong> at site <strong>{site}</strong>.
            Look for an earlier invoice with similar amount and scope.
          </p>
        </div>
      )}

      {/* Search Filters */}
      <div className="bg-white rounded-lg border border-gray-200 p-5 mb-6">
        <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wider mb-3">Search Filters</h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <div>
            <label className="block text-xs text-gray-500 mb-1">Vendor</label>
            <select value={vendor} onChange={(e) => setVendor(e.target.value)} className="w-full rounded-md border border-gray-300 px-3 py-1.5 text-sm bg-white">
              <option value="">Any</option>
              {vendorOptions.filter(Boolean).map((v) => <option key={v}>{v}</option>)}
            </select>
          </div>
          <div>
            <label className="block text-xs text-gray-500 mb-1">Site ID</label>
            <select value={site} onChange={(e) => setSite(e.target.value)} className="w-full rounded-md border border-gray-300 px-3 py-1.5 text-sm bg-white">
              <option value="">Any</option>
              {siteOptions.filter(Boolean).map((s) => <option key={s}>{s}</option>)}
            </select>
          </div>
          <div>
            <label className="block text-xs text-gray-500 mb-1">Invoice # (partial)</label>
            <input type="text" value={invoiceNum} onChange={(e) => setInvoiceNum(e.target.value)} placeholder="e.g. 7389" className="w-full rounded-md border border-gray-300 px-3 py-1.5 text-sm" />
          </div>
          <div>
            <label className="block text-xs text-gray-500 mb-1">Work Order #</label>
            <input type="text" value={workOrder} onChange={(e) => setWorkOrder(e.target.value)} placeholder="e.g. 86341" className="w-full rounded-md border border-gray-300 px-3 py-1.5 text-sm" />
          </div>
        </div>
        <div className="flex items-center gap-3 mt-4">
          <button
            onClick={() => setHasSearched(true)}
            className="inline-flex items-center gap-2 px-4 py-2 bg-blue-600 text-white text-sm font-medium rounded-md hover:bg-blue-700 transition-colors"
          >
            <Search className="h-4 w-4" /> Search
          </button>
          <button
            onClick={() => { setVendor(''); setSite(''); setInvoiceNum(''); setWorkOrder(''); setHasSearched(false); setSelected([]) }}
            className="px-4 py-2 bg-gray-100 text-gray-700 text-sm font-medium rounded-md hover:bg-gray-200 transition-colors border border-gray-300"
          >
            Clear Filters
          </button>
        </div>
      </div>

      {/* Results */}
      {hasSearched && (
        <div className="bg-white rounded-lg border border-gray-200 overflow-hidden mb-6">
          <div className="px-5 py-3 border-b border-gray-200">
            <span className="text-sm text-gray-600">Results ({results.length} invoices found)</span>
          </div>
          {results.length === 0 ? (
            <div className="p-8 text-center text-gray-500 text-sm">No invoices match the search criteria.</div>
          ) : (
            <table className="min-w-full divide-y divide-gray-200">
              <thead className="bg-gray-50">
                <tr>
                  <th className="px-4 py-3 w-10"></th>
                  {['Invoice #', 'Date', 'Amount'].map((h) => (
                    <th key={h} className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                      {h}
                    </th>
                  ))}
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                    <span title="Payment status from the AP/ERP system">AP Status</span>
                  </th>
                  {['WO#', 'Description'].map((h) => (
                    <th key={h} className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-200">
                {results.map((inv) => (
                  <tr key={inv.id} className="hover:bg-blue-50 cursor-pointer transition-colors">
                    <td className="px-4 py-3">
                      <input
                        type="checkbox"
                        checked={selected.includes(inv.id)}
                        onChange={() => toggleSelect(inv.id)}
                        className="rounded border-gray-300"
                        title={`Select invoice ${inv.invoiceNum}`}
                      />
                    </td>
                    <td className="px-4 py-3 text-sm font-mono text-gray-900" onClick={() => navigate(`/invoice/${inv.id}`)}>{inv.invoiceNum}</td>
                    <td className="px-4 py-3 text-sm text-gray-600">{inv.date}</td>
                    <td className="px-4 py-3 text-sm font-medium text-gray-900">${inv.amount.toLocaleString(undefined, { minimumFractionDigits: 2 })}</td>
                    <td className="px-4 py-3">
                      <span
                        title={
                          inv.status === 'PAID' ? 'AP System: Payment confirmed and cleared' :
                          inv.status === 'COMPLETE' ? 'AP System: Invoice approved and processed — payment issued or scheduled' :
                          'AP System: Invoice received, not yet approved for payment'
                        }
                        className={`inline-flex px-2 py-0.5 text-xs font-medium rounded-full cursor-help ${
                          inv.status === 'PAID' ? 'bg-blue-100 text-blue-700' :
                          inv.status === 'COMPLETE' ? 'bg-green-100 text-green-700' :
                          'bg-yellow-100 text-yellow-700'
                        }`}
                      >{inv.status}</span>
                    </td>
                    <td className="px-4 py-3 text-sm font-mono text-gray-600">{inv.workOrder}</td>
                    <td className="px-4 py-3 text-sm text-gray-500 truncate max-w-xs">{inv.descPreview}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {/* Actions */}
      {selected.length > 0 && (
        <div className="flex items-center gap-3">
          {selected.length === 1 && isFromRule3 && (
            <button
              onClick={() => navigate(`/compare/${isFromRule3}/${selected[0]}`)}
              className="px-4 py-2 bg-blue-600 text-white text-sm font-medium rounded-md hover:bg-blue-700 transition-colors"
            >
              Compare with Revised Invoice
            </button>
          )}
          {selected.length === 1 && !isFromRule3 && (
            <button
              onClick={() => navigate(`/invoice/${selected[0]}`)}
              className="px-4 py-2 bg-blue-600 text-white text-sm font-medium rounded-md hover:bg-blue-700 transition-colors"
            >
              View Selected
            </button>
          )}
          {selected.length === 2 && (
            <button
              onClick={() => navigate(`/compare/${selected[0]}/${selected[1]}`)}
              className="px-4 py-2 bg-blue-600 text-white text-sm font-medium rounded-md hover:bg-blue-700 transition-colors"
            >
              Compare Selected (2)
            </button>
          )}
        </div>
      )}
    </div>
  )
}
