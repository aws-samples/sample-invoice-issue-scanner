// Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
// SPDX-License-Identifier: MIT-0

import { useParams, Link } from 'react-router-dom'
import { ArrowLeft, AlertTriangle } from 'lucide-react'

// Placeholder paired invoice data — will come from API
const pairData: Record<string, {
  rule: number; matchReason: string;
  invoice1: { id: string; invoiceNum: string; vendor: string; siteId: string; date: string; status: string; total: number; workOrder: string; description: string };
  invoice2: { id: string; invoiceNum: string; vendor: string; siteId: string; date: string; status: string; total: number; workOrder: string; description: string };
}> = {
  'INV-002|INV-003': {
    rule: 2,
    matchReason: 'Both invoices reference Work Order #86341',
    invoice1: {
      id: 'INV-002', invoiceNum: '6130', vendor: 'Subtech HVAC', siteId: 'POOG-1001',
      date: '03/03/2025', status: 'PENDING APPROVAL', total: 3921.00, workOrder: '86341',
      description: `Enhancement-Material: Pre and post survey, chemically cleaning condensers, two door closers, two door sweeps
Enhancement-Labor: Installed two door sweeps, removed and installed two door closers, chemically cleaned condensers`,
    },
    invoice2: {
      id: 'INV-003', invoiceNum: '6135', vendor: 'Subtech HVAC', siteId: 'POOG-1001',
      date: '03/04/2025', status: 'COMPLETE', total: 3821.00, workOrder: '86341',
      description: `Enhancement-Material: Pre and post survey, chemically cleaning condensers, two door closers, two door sweeps
Enhancement-Labor: Installed two door sweeps, removed and installed two door closers, chemically cleaned condensers`,
    },
  },
  'INV-004|HIST-004': {
    rule: 3,
    matchReason: 'Invoice #7454 contains the keyword "Revised" and may be a duplicate of this earlier invoice #7389 from the same vendor and site',
    invoice1: {
      id: 'INV-004', invoiceNum: '7454 (Revised)', vendor: 'Subtech HVAC', siteId: 'DENNYS-7802',
      date: '08/05/2025', status: 'PENDING', total: 840.00, workOrder: '111079',
      description: `Make: CARRIER | Model: 50TC-D08 | Serial: 3918G53588
Revised Invoice — See original invoice #7389 for reference.
Enhancement-Material: Pre and post survey, chemically cleaning condensers
Enhancement-Labor: Installed two door sweeps, removed and installed two door closers`,
    },
    invoice2: {
      id: 'HIST-004', invoiceNum: '7389 (Original)', vendor: 'Subtech HVAC', siteId: 'DENNYS-7802',
      date: '07/22/2025', status: 'PAID', total: 840.00, workOrder: '111079',
      description: `Make: CARRIER | Model: 50TC-D08 | Serial: 3918G53588
Enhancement-Material: Pre and post survey, chemically cleaning condensers
Enhancement-Labor: Installed two door sweeps, removed and installed two door closers`,
    },
  },
  'INV-005|INV-006': {
    rule: 4,
    matchReason: 'Both invoices share the same Invoice Date (08/05/2025) and Amount ($840.00)',
    invoice1: {
      id: 'INV-005', invoiceNum: '7455', vendor: 'Subtech HVAC', siteId: 'DENNYS-7802',
      date: '08/05/2025', status: 'PENDING', total: 840.00, workOrder: '111079',
      description: `Make: CARRIER | Model: 50TC-D08 | Serial: 3918G53588
Enhancement-Material: Chemically cleaning condensers
Enhancement-Labor: Cleaned condenser coils, checked refrigerant levels`,
    },
    invoice2: {
      id: 'INV-006', invoiceNum: '7456', vendor: 'Subtech HVAC', siteId: 'DENNYS-7802',
      date: '08/05/2025', status: 'COMPLETE', total: 840.00, workOrder: '111079',
      description: `Make: CARRIER | Model: 50TC-D08 | Serial: 3918G53588
Enhancement-Material: Chemically cleaning condensers
Enhancement-Labor: Cleaned condenser coils, checked refrigerant levels`,
    },
  },
  'INV-013|INV-014': {
    rule: 4,
    matchReason: 'Both invoices share the same Invoice Date (10/10/2025) and Amount ($2,650.00). This pair also triggers Rule 3 ("Revised" keyword) and Rule 5 (94% AI Similarity) — a triple-rule flag.',
    invoice1: {
      id: 'INV-013', invoiceNum: 'PM-9281 (Revised)', vendor: 'Pinnacle Mechanical Services', siteId: 'LAKE-2200',
      date: '10/10/2025', status: 'PENDING', total: 2650.00, workOrder: 'WO-44210',
      description: `Make: LENNOX | Model: LGH120H4BM | Serial: 6321W08744
Revised Invoice — See original invoice #PM-9164 for reference.
Service Call: RTU #3 not cooling. Found compressor #2 locked rotor, contactor pitted.
Removed and replaced compressor, contactor, and filter drier.
Evacuated, pressure tested, and recharged system with R-410A.
Verified subcooling and superheat within spec. Unit operational.`,
    },
    invoice2: {
      id: 'INV-014', invoiceNum: 'PM-9164 (Original)', vendor: 'Pinnacle Mechanical Services', siteId: 'LAKE-2200',
      date: '10/10/2025', status: 'COMPLETE', total: 2650.00, workOrder: 'WO-44210',
      description: `Make: LENNOX | Model: LGH120H4BM | Serial: 6321W08744
Service Call: RTU #3 not cooling. Found compressor #2 locked rotor, contactor pitted.
Removed and replaced compressor, contactor, and filter drier.
Evacuated, pressure tested, and recharged system with R-410A.
Verified subcooling and superheat within spec. Unit operational.`,
    },
  },
  'INV-014|INV-013': {
    rule: 4,
    matchReason: 'Both invoices share the same Invoice Date (10/10/2025) and Amount ($2,650.00). This pair also triggers Rule 3 ("Revised" keyword) and Rule 5 (94% AI Similarity) — a triple-rule flag.',
    invoice1: {
      id: 'INV-014', invoiceNum: 'PM-9164 (Original)', vendor: 'Pinnacle Mechanical Services', siteId: 'LAKE-2200',
      date: '10/10/2025', status: 'COMPLETE', total: 2650.00, workOrder: 'WO-44210',
      description: `Make: LENNOX | Model: LGH120H4BM | Serial: 6321W08744
Service Call: RTU #3 not cooling. Found compressor #2 locked rotor, contactor pitted.
Removed and replaced compressor, contactor, and filter drier.
Evacuated, pressure tested, and recharged system with R-410A.
Verified subcooling and superheat within spec. Unit operational.`,
    },
    invoice2: {
      id: 'INV-013', invoiceNum: 'PM-9281 (Revised)', vendor: 'Pinnacle Mechanical Services', siteId: 'LAKE-2200',
      date: '10/10/2025', status: 'PENDING', total: 2650.00, workOrder: 'WO-44210',
      description: `Make: LENNOX | Model: LGH120H4BM | Serial: 6321W08744
Revised Invoice — See original invoice #PM-9164 for reference.
Service Call: RTU #3 not cooling. Found compressor #2 locked rotor, contactor pitted.
Removed and replaced compressor, contactor, and filter drier.
Evacuated, pressure tested, and recharged system with R-410A.
Verified subcooling and superheat within spec. Unit operational.`,
    },
  },
}

function getComparisonFields(pair: (typeof pairData)[string]) {
  const inv1 = pair.invoice1
  const inv2 = pair.invoice2
  return [
    { field: 'Vendor', val1: inv1.vendor, val2: inv2.vendor, match: inv1.vendor === inv2.vendor },
    { field: 'Site', val1: inv1.siteId, val2: inv2.siteId, match: inv1.siteId === inv2.siteId },
    { field: 'Work Order #', val1: inv1.workOrder, val2: inv2.workOrder, match: inv1.workOrder === inv2.workOrder },
    { field: 'Date', val1: inv1.date, val2: inv2.date, match: inv1.date === inv2.date },
    { field: 'Total', val1: `$${inv1.total.toLocaleString(undefined, { minimumFractionDigits: 2 })}`, val2: `$${inv2.total.toLocaleString(undefined, { minimumFractionDigits: 2 })}`, match: inv1.total === inv2.total },
  ]
}

export default function SideBySide() {
  const { id1, id2 } = useParams<{ id1: string; id2: string }>()
  const key = `${id1}|${id2}`
  const pair = pairData[key]

  if (!pair) {
    return (
      <div className="text-center py-12">
        <p className="text-gray-500">Comparison not found: {id1} vs {id2}</p>
        <Link to="/dashboard" className="text-blue-600 hover:underline mt-2 inline-block">
          Back to Dashboard
        </Link>
      </div>
    )
  }

  const fields = getComparisonFields(pair)

  return (
    <div>
      <Link to="/dashboard" className="inline-flex items-center gap-1 text-sm text-blue-600 hover:underline mb-4">
        <ArrowLeft className="h-4 w-4" /> Back to Dashboard
      </Link>

      <h1 className="text-xl font-bold text-gray-900 mb-4">
        Side-by-Side Comparison — Rule {pair.rule}: {pair.rule === 2 ? 'Duplicate Work Order' : pair.rule === 3 ? 'Revised vs Original' : 'Duplicate Date + Amount'}
      </h1>

      {/* Match Reason Banner */}
      <div className="bg-amber-50 border border-amber-200 rounded-lg p-4 mb-6 flex items-start gap-3">
        <AlertTriangle className="h-5 w-5 text-amber-600 mt-0.5" />
        <div>
          <p className="text-sm font-medium text-amber-800">Match Reason</p>
          <p className="text-sm text-amber-700">{pair.matchReason}</p>
        </div>
      </div>

      {/* Side-by-Side Invoice Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-6">
        {[pair.invoice1, pair.invoice2].map((inv) => (
          <div key={inv.id} className="bg-white rounded-lg border border-gray-200 p-5">
            <h3 className="text-lg font-bold text-gray-900 mb-3">Invoice {inv.invoiceNum}</h3>
            <div className="space-y-2 text-sm mb-4">
              <div><span className="text-gray-500">Vendor:</span> {inv.vendor}</div>
              <div><span className="text-gray-500">Site:</span> {inv.siteId}</div>
              <div><span className="text-gray-500">Date:</span> {inv.date}</div>
              <div>
                <span className="text-gray-500">AP Status:</span>{' '}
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
              </div>
              <div><span className="text-gray-500">Total:</span> <span className="font-bold">${inv.total.toLocaleString(undefined, { minimumFractionDigits: 2 })}</span></div>
              <div><span className="text-gray-500">Work Order #:</span> <span className="font-mono bg-yellow-100 px-1 rounded">{inv.workOrder}</span></div>
            </div>
            <h4 className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-2">Description</h4>
            <pre className="text-sm text-gray-700 whitespace-pre-wrap font-sans leading-relaxed max-h-48 overflow-y-auto">
              {inv.description}
            </pre>
          </div>
        ))}
      </div>

      {/* Field Comparison Summary */}
      <div className="bg-white rounded-lg border border-gray-200 p-5 mb-6">
        <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wider mb-3">Field Comparison Summary</h2>
        <table className="min-w-full text-sm">
          <thead>
            <tr className="border-b border-gray-200">
              <th className="text-left py-2 pr-4 text-gray-500 font-medium">Field</th>
              <th className="text-left py-2 pr-4 text-gray-500 font-medium">Invoice {pair.invoice1.invoiceNum}</th>
              <th className="text-left py-2 pr-4 text-gray-500 font-medium">Invoice {pair.invoice2.invoiceNum}</th>
              <th className="text-left py-2 text-gray-500 font-medium">Match?</th>
            </tr>
          </thead>
          <tbody>
            {fields.map((f) => (
              <tr key={f.field} className="border-b border-gray-100">
                <td className="py-2 pr-4 font-medium text-gray-700">{f.field}</td>
                <td className={`py-2 pr-4 ${f.match ? 'bg-yellow-50' : 'bg-red-50'}`}>{f.val1}</td>
                <td className={`py-2 pr-4 ${f.match ? 'bg-yellow-50' : 'bg-red-50'}`}>{f.val2}</td>
                <td className="py-2">
                  <span className={`inline-flex px-2 py-0.5 text-xs font-medium rounded-full ${f.match ? 'bg-yellow-100 text-yellow-700' : 'bg-red-100 text-red-700'}`}>
                    {f.match ? 'YES' : 'NO'}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Actions */}
      <div className="flex items-center gap-3 flex-wrap">
        {pair.rule === 3 ? (
          <>
            <button className="px-4 py-2 bg-red-600 text-white text-sm font-medium rounded-md hover:bg-red-700 transition-colors">
              Reject Revised Invoice
            </button>
            <button className="px-4 py-2 bg-green-600 text-white text-sm font-medium rounded-md hover:bg-green-700 transition-colors">
              Approve Revised (Replaces Original)
            </button>
          </>
        ) : (
          <>
            <button className="px-4 py-2 bg-red-600 text-white text-sm font-medium rounded-md hover:bg-red-700 transition-colors">
              Reject Invoice {pair.invoice1.invoiceNum}
            </button>
            <button className="px-4 py-2 bg-red-600 text-white text-sm font-medium rounded-md hover:bg-red-700 transition-colors">
              Reject Invoice {pair.invoice2.invoiceNum}
            </button>
            <button className="px-4 py-2 bg-red-800 text-white text-sm font-medium rounded-md hover:bg-red-900 transition-colors">
              Reject Both
            </button>
          </>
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
