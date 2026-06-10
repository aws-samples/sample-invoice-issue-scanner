// Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
// SPDX-License-Identifier: MIT-0

import { useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { ArrowLeft, BrainCircuit, Send, X, Copy, Check, ChevronDown, ChevronUp, Cpu } from 'lucide-react'

// Placeholder AI similarity data — will come from API / Amazon Bedrock
const similarityData: Record<string, {
  similarityScore: number;
  overview: string;
  similarities: { category: string; description: string }[];
  differences: { field: string; invoice1: string; invoice2: string }[];
  conclusion: string;
  inv1: { invoiceNum: string; date: string; total: number; labor: string; tech: string; pan: string; hardware: string; truck: string; description: string };
  inv2: { invoiceNum: string; date: string; total: number; labor: string; tech: string; pan: string; hardware: string; truck: string; description: string };
}> = {
  'INV-007|INV-008': {
    similarityScore: 0.92,
    overview: 'Both invoices are from Subtech HVAC for site BRED-1 under Work Order #116165. They describe the same drain pan replacement using different wording. The second invoice was submitted 4 days later with fewer labor hours but a higher pan cost.',
    similarities: [
      { category: 'Complaint', description: 'Excessive water dripping from HVAC unit' },
      { category: 'Finding', description: 'Pan not draining fast enough / bulging' },
      { category: 'Fix Applied', description: 'New 70x30 metal secondary drain pan installed' },
      { category: 'Materials', description: '3/4" PVC pipe, 90/45 elbows, insulation' },
      { category: 'Result', description: 'Pan watertight, no active leaks' },
    ],
    differences: [
      { field: 'Service Date', invoice1: '09/08/2025', invoice2: '09/12/2025' },
      { field: 'Labor Hours', invoice1: '7 hrs', invoice2: '4 hrs' },
      { field: 'Total', invoice1: '$1,975.00', invoice2: '$1,245.00' },
      { field: 'Pan Cost', invoice1: '$150.00', invoice2: '$225.00' },
    ],
    conclusion: 'Both invoices address the same drain pan issue with the same solution. The differences in labor hours and pan cost suggest either a correction or a second billing for the same job. Recommend vendor clarification.',
    inv1: {
      invoiceNum: '7697', date: '09/08/2025', total: 1975.00,
      labor: '7 hrs @ $140', tech: '7 hrs @ $80', pan: '$150.00', hardware: '$145.00', truck: '$140.00',
      description: `[Reason for Call]
Excessive water dripping from the unit. Owner noticed bulging of pan previously installed. Water damage visible on ceiling tiles below unit.

[Corrective Actions]
Removed old secondary drain pan (corroded, bulging at seams). Fabricated and installed new 70x30 metal secondary drain pan. Ran new 3/4" PVC primary drain line with 90-degree and 45-degree elbows to nearest floor drain. Insulated all exposed piping to prevent condensation. Tested with 2 gallons water -- pan is watertight, draining properly, no active leaks. Replaced damaged ceiling tile.`,
    },
    inv2: {
      invoiceNum: '7698', date: '09/12/2025', total: 1245.00,
      labor: '4 hrs @ $140', tech: '4 hrs @ $80', pan: '$225.00', hardware: '--', truck: '$140.00',
      description: `[Service Notes]
Return visit for BRED-1 water drip issue. Previous pan install showed signs of not draining fast enough -- standing water in corners.

[Work Done]
Took out drain pan from last week (wasn't pitched right). Put in upgraded 70x30 stainless pan with better slope. Re-ran the 3/4" PVC drain -- added extra 45 elbow for better flow. Wrapped all pipe with insulation. Poured water test, drains clean now. No leaks.`,
    },
  },
  'INV-013|INV-014': {
    similarityScore: 0.94,
    overview: 'Both invoices are from Pinnacle Mechanical Services for site LAKE-2200 under Work Order #WO-44210. They describe the same RTU #3 compressor replacement using different wording but identical meaning. PM-9281 is marked as a "Revised" version of PM-9164. This pair also triggers Rule 3 (keyword "Revised") and Rule 4 (same date and amount).',
    similarities: [
      { category: 'Complaint', description: 'RTU #3 not cooling' },
      { category: 'Finding', description: 'Compressor #2 locked rotor, contactor pitted' },
      { category: 'Fix Applied', description: 'Replaced compressor, contactor, and filter drier' },
      { category: 'Materials', description: 'R-410A refrigerant, filter drier, contactor' },
      { category: 'Result', description: 'System evacuated, pressure tested, recharged' },
    ],
    differences: [
      { field: 'Invoice Label', invoice1: 'PM-9281 (Revised)', invoice2: 'PM-9164 (Original)' },
      { field: 'AP Status', invoice1: 'PENDING', invoice2: 'COMPLETE' },
      { field: 'Total', invoice1: '$2,650.00', invoice2: '$2,650.00' },
      { field: 'Wording', invoice1: 'Technician-style notes', invoice2: 'Formal service report' },
    ],
    conclusion: 'PM-9281 is a revised resubmission of PM-9164 with identical work scope and amount. The original (PM-9164) is already COMPLETE. If both are paid, AnyCompany pays $5,300 for $2,650 of work. Reject the duplicate or confirm the revised invoice replaces the original.',
    inv1: {
      invoiceNum: 'PM-9281', date: '10/10/2025', total: 2650.00,
      labor: '5 hrs @ $185', tech: '5 hrs @ $95', pan: '--', hardware: '$250.00', truck: '$150.00',
      description: `[Service Call]
Dispatched for RTU #3 no-cool complaint at LAKE-2200. Compressor #2 drawing locked rotor amps, contactor contacts worn/pitted.

[Work Performed]
Pulled old compressor and contactor. Installed new Copeland scroll compressor, new DP contactor, and replaced liquid line filter drier. Triple-evacuated to 500 microns, charged with 12 lbs R-410A. Superheat 11F, subcooling 9F -- within mfg spec. Unit running normal at departure.

[Revised Invoice -- see PM-9164]`,
    },
    inv2: {
      invoiceNum: 'PM-9164', date: '10/10/2025', total: 2650.00,
      labor: '5 hrs @ $185', tech: '5 hrs @ $95', pan: '--', hardware: '$250.00', truck: '$150.00',
      description: `[Reason for Call]
Rooftop unit #3 is not providing cooling to the space. Site manager reports issue started 2 days ago.

[Diagnosis]
Found compressor #2 in locked rotor condition. Measured 68A on common terminal vs. rated 22A RLA. Contactor contacts severely pitted with visible arcing damage.

[Corrective Actions]
Removed and replaced: compressor (Copeland ZP54), contactor (40A DP), and filter drier. Performed system evacuation, nitrogen pressure test at 400 PSI, and recharged with R-410A refrigerant. Final readings: subcooling 9F, superheat 11F. System operational.`,
    },
  },
  'INV-014|INV-013': {
    similarityScore: 0.94,
    overview: 'Both invoices are from Pinnacle Mechanical Services for site LAKE-2200 under Work Order #WO-44210. They describe the same RTU #3 compressor replacement using different wording but identical meaning. PM-9281 is marked as a "Revised" version of PM-9164. This pair also triggers Rule 3 (keyword "Revised") and Rule 4 (same date and amount).',
    similarities: [
      { category: 'Complaint', description: 'RTU #3 not cooling' },
      { category: 'Finding', description: 'Compressor #2 locked rotor, contactor pitted' },
      { category: 'Fix Applied', description: 'Replaced compressor, contactor, and filter drier' },
      { category: 'Materials', description: 'R-410A refrigerant, filter drier, contactor' },
      { category: 'Result', description: 'System evacuated, pressure tested, recharged' },
    ],
    differences: [
      { field: 'Invoice Label', invoice1: 'PM-9164 (Original)', invoice2: 'PM-9281 (Revised)' },
      { field: 'AP Status', invoice1: 'COMPLETE', invoice2: 'PENDING' },
      { field: 'Total', invoice1: '$2,650.00', invoice2: '$2,650.00' },
      { field: 'Wording', invoice1: 'Formal service report', invoice2: 'Technician-style notes' },
    ],
    conclusion: 'PM-9281 is a revised resubmission of PM-9164 with identical work scope and amount. The original (PM-9164) is already COMPLETE. If both are paid, AnyCompany pays $5,300 for $2,650 of work. Reject the duplicate or confirm the revised invoice replaces the original.',
    inv1: {
      invoiceNum: 'PM-9164', date: '10/10/2025', total: 2650.00,
      labor: '5 hrs @ $185', tech: '5 hrs @ $95', pan: '--', hardware: '$250.00', truck: '$150.00',
      description: `[Reason for Call]
Rooftop unit #3 is not providing cooling to the space. Site manager reports issue started 2 days ago.

[Diagnosis]
Found compressor #2 in locked rotor condition. Measured 68A on common terminal vs. rated 22A RLA. Contactor contacts severely pitted with visible arcing damage.

[Corrective Actions]
Removed and replaced: compressor (Copeland ZP54), contactor (40A DP), and filter drier. Performed system evacuation, nitrogen pressure test at 400 PSI, and recharged with R-410A refrigerant. Final readings: subcooling 9F, superheat 11F. System operational.`,
    },
    inv2: {
      invoiceNum: 'PM-9281', date: '10/10/2025', total: 2650.00,
      labor: '5 hrs @ $185', tech: '5 hrs @ $95', pan: '--', hardware: '$250.00', truck: '$150.00',
      description: `[Service Call]
Dispatched for RTU #3 no-cool complaint at LAKE-2200. Compressor #2 drawing locked rotor amps, contactor contacts worn/pitted.

[Work Performed]
Pulled old compressor and contactor. Installed new Copeland scroll compressor, new DP contactor, and replaced liquid line filter drier. Triple-evacuated to 500 microns, charged with 12 lbs R-410A. Superheat 11F, subcooling 9F -- within mfg spec. Unit running normal at departure.

[Revised Invoice -- see PM-9164]`,
    },
  },
}

function scoreColor(score: number) {
  if (score >= 0.85) return 'text-red-600 bg-red-50 border-red-200'
  if (score >= 0.70) return 'text-amber-600 bg-amber-50 border-amber-200'
  return 'text-green-600 bg-green-50 border-green-200'
}

function scoreLabel(score: number) {
  if (score >= 0.85) return 'HIGH SIMILARITY'
  if (score >= 0.70) return 'MODERATE SIMILARITY'
  return 'LOW SIMILARITY'
}

function buildClarificationMessage(data: (typeof similarityData)[string]) {
  const simList = data.similarities
    .map((s) => `  - Same ${s.category.toLowerCase()}: ${s.description}`)
    .join('\n')
  const diffList = data.differences
    .map((d) => `  - ${d.field}: ${d.invoice1} vs ${d.invoice2}`)
    .join('\n')

  return `Subject: Clarification Requested — Invoice #${data.inv1.invoiceNum} and #${data.inv2.invoiceNum}

Dear Vendor,

During our routine invoice review, our system flagged the following two invoices as potentially describing the same work:

  Invoice #${data.inv1.invoiceNum}  —  ${data.inv1.date}  —  $${data.inv1.total.toLocaleString(undefined, { minimumFractionDigits: 2 })}
  Invoice #${data.inv2.invoiceNum}  —  ${data.inv2.date}  —  $${data.inv2.total.toLocaleString(undefined, { minimumFractionDigits: 2 })}

Both invoices were submitted for site BRED-1 under Work Order #116165.

Our analysis found a ${Math.round(data.similarityScore * 100)}% similarity between the two invoice descriptions. Specifically:

Similarities:
${simList}

Differences:
${diffList}

Our system's assessment: "${data.conclusion}"

Could you please clarify:
  1. Were these two separate service visits, or does one replace the other?
  2. If separate visits, what additional work was performed on the second visit that was not covered by the first?
  3. Can you provide service logs or technician notes for each visit date?

We would appreciate a response within 5 business days so we can complete our review.

Thank you,
[Your Name]
Invoice Review Team`
}

export default function AISimilarity() {
  const { id1, id2 } = useParams<{ id1: string; id2: string }>()
  const key = `${id1}|${id2}`
  const data = similarityData[key]
  const [showClarification, setShowClarification] = useState(false)
  const [showHowItWorks, setShowHowItWorks] = useState(false)
  const [copied, setCopied] = useState(false)

  if (!data) {
    return (
      <div className="text-center py-12">
        <p className="text-gray-500">AI Similarity data not found: {id1} vs {id2}</p>
        <Link to="/dashboard" className="text-blue-600 hover:underline mt-2 inline-block">
          Back to Dashboard
        </Link>
      </div>
    )
  }

  const pct = Math.round(data.similarityScore * 100)

  return (
    <div>
      <Link to="/dashboard" className="inline-flex items-center gap-1 text-sm text-blue-600 hover:underline mb-4">
        <ArrowLeft className="h-4 w-4" /> Back to Dashboard
      </Link>

      <h1 className="text-xl font-bold text-gray-900 mb-4">AI Similarity Analysis — Rule 5</h1>

      {/* Similarity Score Banner */}
      <div className={`rounded-lg border p-5 mb-6 ${scoreColor(data.similarityScore)}`}>
        <div className="flex items-center gap-4">
          <div className="text-4xl font-bold">{pct}%</div>
          <div>
            <p className="font-semibold">{scoreLabel(data.similarityScore)}</p>
            <p className="text-sm opacity-80">These invoices describe nearly identical work and may represent duplicate billing.</p>
          </div>
          <BrainCircuit className="h-10 w-10 ml-auto opacity-40" />
        </div>
      </div>

      {/* How It Works — collapsible explainer */}
      <div className="bg-white rounded-lg border border-gray-200 mb-6 overflow-hidden">
        <button
          onClick={() => setShowHowItWorks(!showHowItWorks)}
          className="w-full flex items-center justify-between px-5 py-3 hover:bg-gray-50 transition-colors text-left"
        >
          <div className="flex items-center gap-2">
            <Cpu className="h-4 w-4 text-purple-600" />
            <span className="text-sm font-semibold text-gray-700">How It Works — AI Semantic Detection Pipeline</span>
          </div>
          {showHowItWorks ? <ChevronUp className="h-4 w-4 text-gray-400" /> : <ChevronDown className="h-4 w-4 text-gray-400" />}
        </button>

        {showHowItWorks && (
          <div className="px-5 pb-5 border-t border-gray-100">
            {/* Pipeline Steps — compact horizontal strip */}
            <div className="mt-4 flex flex-col md:flex-row items-stretch gap-0">
              <div className="flex items-center flex-1 min-w-0">
                <div className="flex-1 rounded-md border px-3 py-2.5 bg-purple-50 border-purple-200">
                  <div className="flex items-center gap-2">
                    <div className="w-5 h-5 rounded-full bg-purple-600 text-white text-[10px] font-bold flex items-center justify-center shrink-0">1</div>
                    <span className="text-xs font-semibold text-purple-900 uppercase">Filter</span>
                  </div>
                  <p className="text-[11px] text-purple-700 mt-1 leading-tight">GL code filter narrows to target accounts</p>
                </div>
                <span className="hidden md:block text-gray-300 px-1 text-xs">&rsaquo;</span>
              </div>
              <div className="flex items-center flex-1 min-w-0">
                <div className="flex-1 rounded-md border px-3 py-2.5 bg-blue-50 border-blue-200">
                  <div className="flex items-center gap-2">
                    <div className="w-5 h-5 rounded-full bg-blue-600 text-white text-[10px] font-bold flex items-center justify-center shrink-0">2</div>
                    <span className="text-xs font-semibold text-blue-900 uppercase">Group</span>
                  </div>
                  <p className="text-[11px] text-blue-700 mt-1 leading-tight">Partition by Vendor + Site ID</p>
                </div>
                <span className="hidden md:block text-gray-300 px-1 text-xs">&rsaquo;</span>
              </div>
              <div className="flex items-center flex-1 min-w-0">
                <div className="flex-1 rounded-md border px-3 py-2.5 bg-amber-50 border-amber-200">
                  <div className="flex items-center gap-2">
                    <div className="w-5 h-5 rounded-full bg-amber-600 text-white text-[10px] font-bold flex items-center justify-center shrink-0">3</div>
                    <span className="text-xs font-semibold text-amber-900 uppercase">Embed</span>
                  </div>
                  <p className="text-[11px] text-amber-700 mt-1 leading-tight">Cosine similarity &ge; 0.70 (eliminates ~85%)</p>
                </div>
                <span className="hidden md:block text-gray-300 px-1 text-xs">&rsaquo;</span>
              </div>
              <div className="flex items-center flex-1 min-w-0">
                <div className="flex-1 rounded-md border px-3 py-2.5 bg-red-50 border-red-200">
                  <div className="flex items-center gap-2">
                    <div className="w-5 h-5 rounded-full bg-red-600 text-white text-[10px] font-bold flex items-center justify-center shrink-0">4</div>
                    <span className="text-xs font-semibold text-red-900 uppercase">LLM</span>
                  </div>
                  <p className="text-[11px] text-red-700 mt-1 leading-tight">Claude analyzes surviving pairs (score &ge; 0.85)</p>
                </div>
                <span className="hidden md:block text-gray-300 px-1 text-xs">&rsaquo;</span>
              </div>
              <div className="flex items-center flex-1 min-w-0">
                <div className="flex-1 rounded-md border px-3 py-2.5 bg-green-50 border-green-200">
                  <div className="flex items-center gap-2">
                    <div className="w-5 h-5 rounded-full bg-green-600 text-white text-[10px] font-bold flex items-center justify-center shrink-0">5</div>
                    <span className="text-xs font-semibold text-green-900 uppercase">Review</span>
                  </div>
                  <p className="text-[11px] text-green-700 mt-1 leading-tight">Human approver makes the final call</p>
                </div>
              </div>
            </div>

            {/* Key metrics + design rationale — single compact table */}
            <div className="mt-4 overflow-hidden rounded-md border border-gray-200">
              <table className="w-full text-xs">
                <tbody className="divide-y divide-gray-100">
                  <tr className="bg-gray-50">
                    <td className="px-3 py-2 font-semibold text-gray-600 w-36">Cost reduction</td>
                    <td className="px-3 py-2 text-gray-700">~85% of pairs eliminated before the LLM call (~15 pairs/day reach Claude vs. ~100 raw)</td>
                  </tr>
                  <tr>
                    <td className="px-3 py-2 font-semibold text-gray-600">Lookback window</td>
                    <td className="px-3 py-2 text-gray-700">60 days (shorter than structured rules; longer windows add noise as descriptions converge)</td>
                  </tr>
                  <tr className="bg-gray-50">
                    <td className="px-3 py-2 font-semibold text-gray-600">Two-pass design</td>
                    <td className="px-3 py-2 text-gray-700">Embeddings are fast + cheap (ms); Claude is slow + deep — combine for speed and meaning</td>
                  </tr>
                  <tr>
                    <td className="px-3 py-2 font-semibold text-gray-600">Embeddings</td>
                    <td className="px-3 py-2 text-gray-700">Computed once at ingestion (Stage 0) — Pass 1 is pure vector math, no model calls</td>
                  </tr>
                  <tr className="bg-gray-50">
                    <td className="px-3 py-2 font-semibold text-gray-600">LLM output</td>
                    <td className="px-3 py-2 text-gray-700">Structured explanation (overview, similarities, differences, conclusion) — not just a score</td>
                  </tr>
                  <tr>
                    <td className="px-3 py-2 font-semibold text-gray-600">Human-in-the-loop</td>
                    <td className="px-3 py-2 text-gray-700">AI flags and explains; never auto-rejects. The approver decides.</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>

      {/* AI Analysis */}
      <div className="bg-white rounded-lg border border-gray-200 p-5 mb-6">
        <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wider mb-3">AI Analysis</h2>

        <div className="space-y-4 text-sm text-gray-700">
          <div>
            <h3 className="font-semibold text-gray-900 mb-1">OVERVIEW</h3>
            <p>{data.overview}</p>
          </div>

          <div>
            <h3 className="font-semibold text-gray-900 mb-1">SIMILARITIES FOUND</h3>
            <ul className="list-disc list-inside space-y-1">
              {data.similarities.map((s) => (
                <li key={s.category}>
                  <span className="font-medium">Same {s.category.toLowerCase()}:</span> {s.description}
                </li>
              ))}
            </ul>
          </div>

          <div>
            <h3 className="font-semibold text-gray-900 mb-1">KEY DIFFERENCES</h3>
            <ul className="list-disc list-inside space-y-1">
              {data.differences.map((d) => (
                <li key={d.field}>
                  <span className="font-medium">{d.field}:</span> {d.invoice1} vs {d.invoice2}
                </li>
              ))}
            </ul>
          </div>

          <div>
            <h3 className="font-semibold text-gray-900 mb-1">CONCLUSION</h3>
            <p>{data.conclusion}</p>
          </div>
        </div>
      </div>

      {/* Invoice Comparison Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-6">
        {[data.inv1, data.inv2].map((inv) => (
          <div key={inv.invoiceNum} className="bg-white rounded-lg border border-gray-200 p-5">
            <h3 className="text-lg font-bold text-gray-900 mb-3">Invoice {inv.invoiceNum}</h3>
            <div className="space-y-1 text-sm mb-4">
              <div><span className="text-gray-500">Date:</span> {inv.date}</div>
              <div><span className="text-gray-500">Total:</span> <span className="font-bold">${inv.total.toLocaleString(undefined, { minimumFractionDigits: 2 })}</span></div>
              <div><span className="text-gray-500">Labor:</span> {inv.labor}</div>
              <div><span className="text-gray-500">Tech:</span> {inv.tech}</div>
              <div><span className="text-gray-500">Pan:</span> {inv.pan}</div>
              <div><span className="text-gray-500">Hardware:</span> {inv.hardware}</div>
              <div><span className="text-gray-500">Truck:</span> {inv.truck}</div>
            </div>
            <h4 className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-2">Description</h4>
            <pre className="text-sm text-gray-700 whitespace-pre-wrap font-sans leading-relaxed max-h-48 overflow-y-auto">
              {inv.description}
            </pre>
          </div>
        ))}
      </div>

      {/* Actions */}
      <div className="flex items-center gap-3 flex-wrap">
        <button className="px-4 py-2 bg-red-600 text-white text-sm font-medium rounded-md hover:bg-red-700 transition-colors">
          Reject Invoice {data.inv1.invoiceNum}
        </button>
        <button className="px-4 py-2 bg-red-600 text-white text-sm font-medium rounded-md hover:bg-red-700 transition-colors">
          Reject Invoice {data.inv2.invoiceNum}
        </button>
        <button className="px-4 py-2 bg-red-800 text-white text-sm font-medium rounded-md hover:bg-red-900 transition-colors">
          Reject Both
        </button>
        <button
          onClick={() => { setShowClarification(true); setCopied(false) }}
          className={`inline-flex items-center gap-2 px-4 py-2 text-sm font-medium rounded-md transition-colors ${
            showClarification
              ? 'bg-blue-100 text-blue-800 border border-blue-300'
              : 'bg-blue-600 text-white hover:bg-blue-700'
          }`}
        >
          <Send className="h-4 w-4" />
          Request Vendor Clarification
        </button>
        <button className="px-4 py-2 bg-gray-100 text-gray-700 text-sm font-medium rounded-md hover:bg-gray-200 transition-colors border border-gray-300">
          Dismiss Flag
        </button>
        <button className="px-4 py-2 bg-gray-100 text-gray-700 text-sm font-medium rounded-md hover:bg-gray-200 transition-colors border border-gray-300">
          Add Note
        </button>
      </div>

      {/* Vendor Clarification Panel */}
      {showClarification && (
        <div className="mt-6 bg-white rounded-lg border border-blue-200 shadow-sm overflow-hidden">
          <div className="flex items-center justify-between px-5 py-3 bg-blue-50 border-b border-blue-200">
            <div className="flex items-center gap-2">
              <Send className="h-4 w-4 text-blue-600" />
              <h2 className="text-sm font-semibold text-blue-900">Vendor Clarification Message</h2>
            </div>
            <div className="flex items-center gap-2">
              <button
                onClick={() => {
                  navigator.clipboard.writeText(buildClarificationMessage(data))
                  setCopied(true)
                  setTimeout(() => setCopied(false), 2000)
                }}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-md transition-colors ${
                  copied
                    ? 'bg-green-100 text-green-700 border border-green-300'
                    : 'bg-white text-blue-700 border border-blue-300 hover:bg-blue-50'
                }`}
              >
                {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                {copied ? 'Copied!' : 'Copy to Clipboard'}
              </button>
              <button
                onClick={() => setShowClarification(false)}
                className="p-1 text-gray-400 hover:text-gray-600 transition-colors"
                title="Close clarification panel"
                aria-label="Close clarification panel"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          </div>
          <div className="p-5">
            <p className="text-xs text-gray-500 mb-3">
              Pre-populated from AI analysis. Edit as needed before sending to the vendor.
            </p>
            <label htmlFor="clarification-message" className="sr-only">Clarification message</label>
            <textarea
              id="clarification-message"
              defaultValue={buildClarificationMessage(data)}
              rows={28}
              className="w-full rounded-md border border-gray-300 px-4 py-3 text-sm font-mono leading-relaxed focus:border-blue-400 focus:ring-1 focus:ring-blue-400 focus:outline-none"
            />
            <div className="flex items-center gap-3 mt-4">
              <button className="inline-flex items-center gap-2 px-4 py-2 bg-blue-600 text-white text-sm font-medium rounded-md hover:bg-blue-700 transition-colors">
                <Send className="h-4 w-4" />
                Send Email
              </button>
              <button
                onClick={() => setShowClarification(false)}
                className="px-4 py-2 bg-gray-100 text-gray-700 text-sm font-medium rounded-md hover:bg-gray-200 transition-colors border border-gray-300"
              >
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
