// Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
// SPDX-License-Identifier: MIT-0

import { useParams, Link } from 'react-router-dom'
import { ArrowLeft, AlertTriangle } from 'lucide-react'

const exceptions: Record<string, {
  invoiceNum: string; failureReason: string; failureDetail: string;
  vendorRaw: string; vendorSuggested: string; confidence: number;
  date: string; amount: number | null; siteId: string; workOrder: string;
  glCodes: string; description: string; pdfFile: string;
}> = {
  'EXC-001': {
    invoiceNum: '8821',
    failureReason: 'Unknown Vendor',
    failureDetail: '"SubTech HVAC Refrigeration" does not match any canonical vendor ID. Closest match: SUBTECH_HVAC (85% confidence)',
    vendorRaw: 'SubTech HVAC Refrigeration',
    vendorSuggested: 'SUBTECH_HVAC',
    confidence: 0.72,
    date: '10/14/2025', amount: 2140.00, siteId: 'PORR-1001', workOrder: '92841',
    glCodes: 'COGS Install / Enhancement-Material',
    description: 'Enhancement-Material: Pre and post survey, chemically cleaning condensers\nEnhancement-Labor: Installed two door sweeps, removed and installed two door closers',
    pdfFile: '/invoices/exc-unknown-vendor.pdf',
  },
  'EXC-002': {
    invoiceNum: '8834',
    failureReason: 'OCR Failed',
    failureDetail: 'Tesseract OCR returned confidence below 30% threshold. Document may be a scanned image with low resolution or non-standard formatting.',
    vendorRaw: '(unreadable)',
    vendorSuggested: '',
    confidence: 0.12,
    date: '10/15/2025', amount: null, siteId: '', workOrder: '',
    glCodes: '', description: '(OCR extraction failed — manual entry required)',
    pdfFile: '/invoices/exc-ocr-failed.pdf',
  },
  'EXC-003': {
    invoiceNum: '8839',
    failureReason: 'Missing Work Order',
    failureDetail: 'No Work Order number could be extracted from invoice text. Required for Rule 2 duplicate detection.',
    vendorRaw: 'Subtech HVAC',
    vendorSuggested: 'SUBTECH_HVAC',
    confidence: 0.88,
    date: '10/15/2025', amount: 960.00, siteId: 'BRED-1', workOrder: '',
    glCodes: 'COGS Install / Enhancement-Labor',
    description: 'Enhancement-Labor: Repaired compressor fan motor, tested system operation\nEnhancement-Material: Fan motor, capacitor, electrical connectors',
    pdfFile: '/invoices/exc-missing-wo.pdf',
  },
}

export default function ExceptionDetail() {
  const { id } = useParams<{ id: string }>()
  const exc = id ? exceptions[id] : null

  if (!exc) {
    return (
      <div className="text-center py-12">
        <p className="text-gray-500">Exception not found: {id}</p>
        <Link to="/admin/review" className="text-blue-600 hover:underline mt-2 inline-block">
          Back to Review Queue
        </Link>
      </div>
    )
  }

  return (
    <div>
      <Link to="/admin/review" className="inline-flex items-center gap-1 text-sm text-blue-600 hover:underline mb-4">
        <ArrowLeft className="h-4 w-4" /> Back to Manual Review Queue
      </Link>

      <h1 className="text-xl font-bold text-gray-900 mb-4">
        Invoice Exception — #{exc.invoiceNum}
      </h1>

      {/* Failure Reason Banner */}
      <div className="bg-red-50 border border-red-200 rounded-lg p-4 mb-6 flex items-start gap-3">
        <AlertTriangle className="h-5 w-5 text-red-600 mt-0.5" />
        <div>
          <p className="text-sm font-medium text-red-800">Failure Reason: {exc.failureReason}</p>
          <p className="text-sm text-red-700">{exc.failureDetail}</p>
        </div>
      </div>

      {/* Two-Column Layout: PDF Preview + Extracted Fields */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6 mb-6">
        {/* Left: PDF Preview */}
        <div className="rounded-lg border border-gray-300 overflow-hidden min-h-[600px] flex flex-col">
          <div className="bg-gray-50 px-4 py-2 border-b border-gray-200 flex items-center justify-between">
            <span className="text-xs font-medium text-gray-500 uppercase tracking-wider">Original PDF</span>
            <a
              href={exc.pdfFile}
              target="_blank"
              rel="noopener noreferrer"
              className="text-xs text-blue-600 hover:underline"
            >
              Open in new tab
            </a>
          </div>
          <iframe
            src={`${exc.pdfFile}#navpanes=0&view=FitH`}
            title={`Invoice ${exc.invoiceNum} PDF`}
            className="flex-1 w-full min-h-[560px]"
          />
        </div>

        {/* Right: Editable Extracted Fields */}
        <div className="bg-white rounded-lg border border-gray-200 p-5">
          <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wider mb-4">Extracted Fields</h2>
          <div className="space-y-3">
            <div>
              <label className="block text-xs text-gray-500 mb-1">Vendor (raw)</label>
              <input type="text" defaultValue={exc.vendorRaw} className="w-full rounded-md border border-gray-300 px-3 py-1.5 text-sm" readOnly />
            </div>
            <div>
              <label className="block text-xs text-gray-500 mb-1">Vendor (normalized)</label>
              <select defaultValue={exc.vendorSuggested} className="w-full rounded-md border border-gray-300 px-3 py-1.5 text-sm bg-white">
                <option value="">— Select —</option>
                <option value="SUBTECH_HVAC">SUBTECH_HVAC</option>
                <option value="OCTANK_EQUIPMENT">OCTANK_EQUIPMENT</option>
                <option value="OTHER">OTHER</option>
              </select>
            </div>
            <div>
              <label className="block text-xs text-gray-500 mb-1">Invoice #</label>
              <input type="text" defaultValue={exc.invoiceNum} className="w-full rounded-md border border-gray-300 px-3 py-1.5 text-sm" />
            </div>
            <div>
              <label className="block text-xs text-gray-500 mb-1">Date</label>
              <input type="text" defaultValue={exc.date} className="w-full rounded-md border border-gray-300 px-3 py-1.5 text-sm" />
            </div>
            <div>
              <label className="block text-xs text-gray-500 mb-1">Amount</label>
              <input type="text" defaultValue={exc.amount ? `$${exc.amount.toFixed(2)}` : ''} className="w-full rounded-md border border-gray-300 px-3 py-1.5 text-sm" />
            </div>
            <div>
              <label className="block text-xs text-gray-500 mb-1">Site ID</label>
              <input type="text" defaultValue={exc.siteId} className="w-full rounded-md border border-gray-300 px-3 py-1.5 text-sm" />
            </div>
            <div>
              <label className="block text-xs text-gray-500 mb-1">Work Order #</label>
              <input type="text" defaultValue={exc.workOrder} className="w-full rounded-md border border-gray-300 px-3 py-1.5 text-sm" placeholder="Enter work order number" />
            </div>
            <div>
              <label className="block text-xs text-gray-500 mb-1">GL Codes</label>
              <input type="text" defaultValue={exc.glCodes} className="w-full rounded-md border border-gray-300 px-3 py-1.5 text-sm" />
            </div>
            <div>
              <label className="block text-xs text-gray-500 mb-1">Description</label>
              <textarea defaultValue={exc.description} rows={4} className="w-full rounded-md border border-gray-300 px-3 py-1.5 text-sm" />
            </div>
            <div>
              <label className="block text-xs text-gray-500 mb-1">Confidence</label>
              <div className="flex items-center gap-2">
                <div className="flex-1 bg-gray-200 rounded-full h-2">
                  <div
                    className={`h-2 rounded-full ${exc.confidence >= 0.7 ? 'bg-green-500' : exc.confidence >= 0.5 ? 'bg-yellow-500' : 'bg-red-500'}`}
                    style={{ width: `${exc.confidence * 100}%` }}
                  />
                </div>
                <span className="text-sm text-gray-600">{(exc.confidence * 100).toFixed(0)}%</span>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Actions */}
      <div className="flex items-center gap-3">
        <button className="px-4 py-2 bg-green-600 text-white text-sm font-medium rounded-md hover:bg-green-700 transition-colors">
          Accept & Re-submit
        </button>
        <button className="px-4 py-2 bg-red-600 text-white text-sm font-medium rounded-md hover:bg-red-700 transition-colors">
          Mark Unfixable
        </button>
        <button className="px-4 py-2 bg-gray-100 text-gray-700 text-sm font-medium rounded-md hover:bg-gray-200 transition-colors border border-gray-300">
          Add Note
        </button>
      </div>
    </div>
  )
}
