// Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
// SPDX-License-Identifier: MIT-0

import { Link } from 'react-router-dom'
import { Activity, CheckCircle, XCircle, Clock, FileText } from 'lucide-react'

const summaryCards = [
  { label: 'Total Processed', count: 142, icon: Activity, color: 'text-blue-600', bg: 'bg-blue-50' },
  { label: 'Passed Quality Gate', count: 134, icon: CheckCircle, color: 'text-green-600', bg: 'bg-green-50' },
  { label: 'Failed Quality Gate', count: 8, icon: XCircle, color: 'text-red-600', bg: 'bg-red-50' },
  { label: 'In Manual Review', count: 3, icon: Clock, color: 'text-amber-600', bg: 'bg-amber-50' },
]

const runHistory = [
  { date: '10/15/2025', batch: 142, passed: 134, failed: 8, flagged: 12, status: 'Complete' },
  { date: '10/14/2025', batch: 128, passed: 126, failed: 2, flagged: 9, status: 'Complete' },
  { date: '10/13/2025', batch: 135, passed: 135, failed: 0, flagged: 7, status: 'Complete' },
  { date: '10/12/2025', batch: 119, passed: 117, failed: 2, flagged: 5, status: 'Complete' },
  { date: '10/11/2025', batch: 141, passed: 138, failed: 3, flagged: 11, status: 'Complete' },
]

export default function PipelineAdmin() {
  return (
    <div>
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-bold text-gray-900">Pipeline Admin</h1>
        <div className="flex items-center gap-2 text-sm text-gray-500">
          <span>Today's Run: 2025-10-15 06:00 AM</span>
          <span className="inline-flex px-2 py-0.5 text-xs font-medium rounded-full bg-green-100 text-green-700">
            OK
          </span>
        </div>
      </div>

      {/* Summary Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        {summaryCards.map((card) => (
          <div key={card.label} className={`${card.bg} rounded-lg p-4 border border-gray-200`}>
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

      {/* Run History */}
      <div className="bg-white rounded-lg border border-gray-200 overflow-hidden mb-6">
        <div className="px-5 py-3 border-b border-gray-200">
          <h2 className="text-sm font-semibold text-gray-700 uppercase tracking-wider">Run History</h2>
        </div>
        <table className="min-w-full divide-y divide-gray-200">
          <thead className="bg-gray-50">
            <tr>
              {['Date', 'Batch Size', 'Passed', 'Failed', 'Flagged', 'Status'].map((h) => (
                <th key={h} className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-200">
            {runHistory.map((run) => (
              <tr key={run.date} className="hover:bg-gray-50">
                <td className="px-4 py-3 text-sm text-gray-900">{run.date}</td>
                <td className="px-4 py-3 text-sm text-gray-700">{run.batch}</td>
                <td className="px-4 py-3 text-sm text-green-700 font-medium">{run.passed}</td>
                <td className="px-4 py-3 text-sm text-red-700 font-medium">{run.failed}</td>
                <td className="px-4 py-3 text-sm text-amber-700 font-medium">{run.flagged}</td>
                <td className="px-4 py-3">
                  <span className="inline-flex px-2 py-0.5 text-xs font-medium rounded-full bg-green-100 text-green-700">
                    {run.status}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Manual Review Queue Link */}
      <Link
        to="/admin/review"
        className="inline-flex items-center gap-2 px-4 py-3 bg-amber-50 border border-amber-200 rounded-lg text-amber-800 hover:bg-amber-100 transition-colors"
      >
        <FileText className="h-5 w-5" />
        <span className="font-medium">View Manual Review Queue</span>
        <span className="inline-flex px-2 py-0.5 text-xs font-bold rounded-full bg-amber-200 text-amber-900">
          3 pending
        </span>
      </Link>
    </div>
  )
}
