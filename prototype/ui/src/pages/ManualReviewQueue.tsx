// Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
// SPDX-License-Identifier: MIT-0

import { useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { ArrowLeft, Filter } from 'lucide-react'

const queueItems = [
  { id: 'EXC-001', invoiceNum: '8821', vendorRaw: 'SubTech HVAC Refrigeration', date: '10/14/2025', amount: 2140.00, failureReason: 'Unknown Vendor' },
  { id: 'EXC-002', invoiceNum: '8834', vendorRaw: '(unreadable)', date: '10/15/2025', amount: null, failureReason: 'OCR Failed' },
  { id: 'EXC-003', invoiceNum: '8839', vendorRaw: 'Subtech HVAC', date: '10/15/2025', amount: 960.00, failureReason: 'Missing Work Order' },
]

const failureReasonOptions = ['All', 'Unknown Vendor', 'OCR Failed', 'Missing Work Order', 'Low Confidence']

export default function ManualReviewQueue() {
  const navigate = useNavigate()
  const [filterReason, setFilterReason] = useState('All')

  const filtered = queueItems.filter((item) => {
    if (filterReason !== 'All' && item.failureReason !== filterReason) return false
    return true
  })

  return (
    <div>
      <Link to="/admin" className="inline-flex items-center gap-1 text-sm text-blue-600 hover:underline mb-4">
        <ArrowLeft className="h-4 w-4" /> Back to Pipeline Admin
      </Link>

      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-bold text-gray-900">Manual Review Queue</h1>
        <span className="inline-flex px-3 py-1 text-sm font-medium rounded-full bg-amber-100 text-amber-800">
          {queueItems.length} pending
        </span>
      </div>

      {/* Filters */}
      <div className="flex items-center gap-4 mb-4">
        <Filter className="h-4 w-4 text-gray-500" />
        <select
          value={filterReason}
          onChange={(e) => setFilterReason(e.target.value)}
          className="rounded-md border-gray-300 text-sm px-3 py-1.5 border bg-white"
        >
          {failureReasonOptions.map((opt) => (
            <option key={opt}>{opt}</option>
          ))}
        </select>
      </div>

      {/* Queue Table */}
      <div className="bg-white rounded-lg border border-gray-200 overflow-hidden">
        <table className="min-w-full divide-y divide-gray-200">
          <thead className="bg-gray-50">
            <tr>
              {['Invoice #', 'Vendor (raw)', 'Date', 'Amount', 'Failure Reason'].map((h) => (
                <th key={h} className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-200">
            {filtered.map((item) => (
              <tr
                key={item.id}
                onClick={() => navigate(`/admin/review/${item.id}`)}
                className="hover:bg-blue-50 cursor-pointer transition-colors"
              >
                <td className="px-4 py-3 text-sm font-mono text-gray-900">{item.invoiceNum}</td>
                <td className="px-4 py-3 text-sm text-gray-700">{item.vendorRaw}</td>
                <td className="px-4 py-3 text-sm text-gray-600">{item.date}</td>
                <td className="px-4 py-3 text-sm text-gray-900 font-medium">
                  {item.amount ? `$${item.amount.toLocaleString(undefined, { minimumFractionDigits: 2 })}` : '—'}
                </td>
                <td className="px-4 py-3">
                  <span className={`inline-flex px-2 py-0.5 text-xs font-medium rounded-full ${
                    item.failureReason === 'OCR Failed' ? 'bg-red-100 text-red-700' :
                    item.failureReason === 'Unknown Vendor' ? 'bg-orange-100 text-orange-700' :
                    'bg-yellow-100 text-yellow-700'
                  }`}>
                    {item.failureReason}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
