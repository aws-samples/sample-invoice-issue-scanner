// Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
// SPDX-License-Identifier: MIT-0

import { useParams, Link } from 'react-router-dom'
import { ArrowLeft, AlertTriangle } from 'lucide-react'

// Placeholder invoice data — will come from API
const invoiceData: Record<string, {
  invoiceNum: string; vendor: string; siteId: string; date: string;
  status: string; total: number; custResp: string; rule: number;
  errorCondition: string; keyword: string; description: string;
}> = {
  'INV-001': {
    invoiceNum: '253326865-001', vendor: 'Octank Equipment Rentals (North America), Inc.',
    siteId: 'GC-682', date: '09/22/2025', status: 'COMPLETED', total: 385.61,
    custResp: '1', rule: 1, errorCondition: 'Possible Customer Responsible Based on Description of Issue Found',
    keyword: 'ISSUE',
    description: `PARTS: Crown, Panel Aero, Fill Cap, GFCI...
LABOR: Brandon Welborn, 1.00 hr, Labor-Repair

ISSUE: CUSTOMER DAMAGE AND CLEANING

CAUSE: Crown of machine broken, fill cap missing, GFI covered in grease and prongs missing
CORRECTION: Replace crown, fill cap, and GFI. Cleaning charge for grease.`,
  },
  'INV-004': {
    invoiceNum: '7454', vendor: 'Subtech HVAC', siteId: 'DENNYS-7802',
    date: '08/05/2025', status: 'PENDING', total: 840.00, custResp: '-',
    rule: 3, errorCondition: 'Invoice Description Contains "Revised" — May Be a Duplicate of a Prior Invoice',
    keyword: 'Revised',
    description: `Make: CARRIER | Model: 50TC-D08 | Serial: 3918G53588
Revised Invoice — See original invoice #7389 for reference.
Enhancement-Material: Pre and post survey, chemically cleaning condensers
Enhancement-Labor: Installed two door sweeps, removed and installed two door closers`,
  },
  'INV-013': {
    invoiceNum: 'PM-9281', vendor: 'Pinnacle Mechanical Services', siteId: 'LAKE-2200',
    date: '10/10/2025', status: 'PENDING', total: 2650.00, custResp: '-',
    rule: 3, errorCondition: 'Invoice Description Contains "Revised" — May Be a Duplicate of a Prior Invoice. Also flagged: Dup Date + Amount (Rule 4), AI Similarity 94% (Rule 5)',
    keyword: 'Revised',
    description: `Make: LENNOX | Model: LGH120H4BM | Serial: 6321W08744
Revised Invoice — See original invoice #PM-9164 for reference.
Service Call: RTU #3 not cooling. Found compressor #2 locked rotor, contactor pitted.
Removed and replaced compressor, contactor, and filter drier.
Evacuated, pressure tested, and recharged system with R-410A.
Verified subcooling and superheat within spec. Unit operational.`,
  },
}

function highlightKeyword(text: string, keyword: string) {
  const regex = new RegExp(`(${keyword})`, 'gi')
  const parts = text.split(regex)
  return parts.map((part, i) =>
    regex.test(part) ? (
      <mark key={i} className="bg-yellow-300 font-bold px-0.5 rounded">
        {part}
      </mark>
    ) : (
      <span key={i}>{part}</span>
    )
  )
}

export default function InvoiceDetail() {
  const { id } = useParams<{ id: string }>()
  const invoice = id ? invoiceData[id] : null

  if (!invoice) {
    return (
      <div className="text-center py-12">
        <p className="text-gray-500">Invoice not found: {id}</p>
        <Link to="/dashboard" className="text-blue-600 hover:underline mt-2 inline-block">
          Back to Dashboard
        </Link>
      </div>
    )
  }

  return (
    <div>
      <Link to="/dashboard" className="inline-flex items-center gap-1 text-sm text-blue-600 hover:underline mb-4">
        <ArrowLeft className="h-4 w-4" /> Back to Dashboard
      </Link>

      <h1 className="text-xl font-bold text-gray-900 mb-4">
        Invoice Detail — Rule {invoice.rule}: Keyword Match ("{invoice.keyword}")
      </h1>

      {/* Error Condition Banner */}
      <div className="bg-amber-50 border border-amber-200 rounded-lg p-4 mb-6 flex items-start gap-3">
        <AlertTriangle className="h-5 w-5 text-amber-600 mt-0.5" />
        <div>
          <p className="text-sm font-medium text-amber-800">Error Condition</p>
          <p className="text-sm text-amber-700">{invoice.errorCondition}</p>
        </div>
      </div>

      {/* Invoice Header */}
      <div className="bg-white rounded-lg border border-gray-200 p-5 mb-6">
        <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wider mb-3">Invoice Header</h2>
        <div className="grid grid-cols-2 md:grid-cols-3 gap-4 text-sm">
          <div><span className="text-gray-500">Vendor:</span> <span className="font-medium">{invoice.vendor}</span></div>
          <div><span className="text-gray-500">Invoice #:</span> <span className="font-mono">{invoice.invoiceNum}</span></div>
          <div><span className="text-gray-500">Site ID:</span> <span className="font-medium">{invoice.siteId}</span></div>
          <div><span className="text-gray-500">Date:</span> {invoice.date}</div>
          <div>
            <span className="text-gray-500">AP Status:</span>{' '}
            <span
              title={
                invoice.status === 'PAID' ? 'AP System: Payment confirmed and cleared' :
                invoice.status === 'COMPLETED' || invoice.status === 'COMPLETE' ? 'AP System: Invoice approved and processed — payment issued or scheduled' :
                'AP System: Invoice received, not yet approved for payment'
              }
              className={`inline-flex px-2 py-0.5 text-xs font-medium rounded-full cursor-help ${
                invoice.status === 'PAID' ? 'bg-blue-100 text-blue-700' :
                invoice.status === 'COMPLETED' || invoice.status === 'COMPLETE' ? 'bg-green-100 text-green-700' :
                'bg-yellow-100 text-yellow-700'
              }`}
            >{invoice.status}</span>
          </div>
          <div><span className="text-gray-500">Total:</span> <span className="font-bold">${invoice.total.toLocaleString(undefined, { minimumFractionDigits: 2 })}</span></div>
          <div><span className="text-gray-500">Customer Responsible:</span> {invoice.custResp}</div>
        </div>
      </div>

      {/* Invoice Description */}
      <div className="bg-white rounded-lg border border-gray-200 p-5 mb-6">
        <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wider mb-3">Invoice Description</h2>
        <pre className="text-sm text-gray-800 whitespace-pre-wrap font-sans leading-relaxed">
          {highlightKeyword(invoice.description, invoice.keyword)}
        </pre>
      </div>

      {/* Actions */}
      <div className="flex items-center gap-3">
        {invoice.rule === 1 && (
          <button className="px-4 py-2 bg-red-600 text-white text-sm font-medium rounded-md hover:bg-red-700 transition-colors">
            Mark Customer Responsible
          </button>
        )}
        {invoice.rule === 3 && (
          <Link
            to={`/search?vendor=${encodeURIComponent(invoice.vendor)}&site=${encodeURIComponent(invoice.siteId)}&from_rule3=${id}`}
            className="px-4 py-2 bg-blue-600 text-white text-sm font-medium rounded-md hover:bg-blue-700 transition-colors"
          >
            Search for Original Invoice
          </Link>
        )}
        <button className="px-4 py-2 bg-gray-100 text-gray-700 text-sm font-medium rounded-md hover:bg-gray-200 transition-colors border border-gray-300">
          Dismiss Flag
        </button>
        <button className="px-4 py-2 bg-gray-100 text-gray-700 text-sm font-medium rounded-md hover:bg-gray-200 transition-colors border border-gray-300">
          Add Note
        </button>
      </div>
    </div>
  )
}
