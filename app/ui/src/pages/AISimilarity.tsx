// Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
// SPDX-License-Identifier: MIT-0

import { useState, useRef } from 'react'
import { useParams, Link } from 'react-router-dom'
import {
  ArrowLeft, BrainCircuit, Send, X, Copy, Check,
  ChevronDown, ChevronUp, Cpu, Loader2, Eye, Pencil
} from 'lucide-react'
import { useAISimilarity, useGenerateClarification, type SimilarityAnalysis } from '../api/client'

function renderMarkdownToHtml(md: string): string {
  return md
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/\*(.+?)\*/g, '<em>$1</em>')
    .replace(/^### (.+)$/gm, '<h3 class="font-bold text-base mt-4 mb-1">$1</h3>')
    .replace(/^## (.+)$/gm, '<h2 class="font-bold text-lg mt-4 mb-1">$1</h2>')
    .replace(/^# (.+)$/gm, '<h1 class="font-bold text-xl mt-4 mb-2">$1</h1>')
    .replace(/^- (.+)$/gm, '<div class="ml-4 py-0.5">&bull; $1</div>')
    .replace(/^(\d+)\. (.+)$/gm, '<div class="ml-4 py-0.5"><span class="font-medium">$1.</span> $2</div>')
    .replace(/\n{2,}/g, '<br/><br/>')
    .replace(/\n/g, '<br/>')
}

function stripMarkdown(md: string): string {
  return md
    .replace(/\*\*(.+?)\*\*/g, '$1')
    .replace(/\*(.+?)\*/g, '$1')
    .replace(/^#{1,3} /gm, '')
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

function buildFallbackMessage(data: SimilarityAnalysis) {
  return `Subject: Clarification Requested — Invoice #${data.inv1.invoiceNum} and #${data.inv2.invoiceNum}

Dear Vendor,

During our routine invoice review, two invoices were flagged as potentially describing the same work.

  Invoice #${data.inv1.invoiceNum}  —  ${data.inv1.date}  —  $${data.inv1.amount.toLocaleString(undefined, { minimumFractionDigits: 2 })}
  Invoice #${data.inv2.invoiceNum}  —  ${data.inv2.date}  —  $${data.inv2.amount.toLocaleString(undefined, { minimumFractionDigits: 2 })}

Could you please clarify whether these were two separate service visits?

Thank you,
Invoice Review Team`
}

export default function AISimilarity() {
  const { id1, id2 } = useParams<{ id1: string; id2: string }>()
  const [forceRerun, setForceRerun] = useState(false)
  const { data, isLoading, error } = useAISimilarity(id1!, id2!, forceRerun)
  const clarificationMutation = useGenerateClarification()
  const [showClarification, setShowClarification] = useState(false)
  const [showHowItWorks, setShowHowItWorks] = useState(false)
  const [copied, setCopied] = useState(false)
  const [clarificationEmail, setClarificationEmail] = useState('')
  const [emailPreviewMode, setEmailPreviewMode] = useState(false)
  const previewRef = useRef<HTMLDivElement>(null)

  if (isLoading) {
    return (
      <div className="flex flex-col items-center justify-center py-20">
        <Loader2 className="h-8 w-8 animate-spin text-purple-600 mb-4" />
        <p className="text-gray-600 text-sm">Running AI similarity analysis...</p>
        <p className="text-gray-400 text-xs mt-1">
          Pass 1 (pgvector) then Pass 2 (Claude on Amazon Bedrock)
        </p>
      </div>
    )
  }

  if (error || !data) {
    return (
      <div className="text-center py-12">
        <p className="text-gray-500">
          {error ? `Error: ${(error as Error).message}` : `No data for ${id1} vs ${id2}`}
        </p>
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

      {/* Source indicator */}
      {data.cached && !forceRerun && (
        <div className="text-xs text-gray-400 mb-2">
          Cached result — <button
            onClick={() => setForceRerun(true)}
            className="underline hover:text-blue-500"
          >re-run analysis</button>
        </div>
      )}

      {/* Similarity Score Banner */}
      <div className={`rounded-lg border p-5 mb-6 ${scoreColor(data.similarityScore)}`}>
        <div className="flex items-center gap-4">
          <div className="text-4xl font-bold">{pct}%</div>
          <div>
            <p className="font-semibold">{scoreLabel(data.similarityScore)}</p>
            <p className="text-sm opacity-80">
              These invoices describe nearly identical work and may represent duplicate billing.
            </p>
            {data.pass1Score && (
              <p className="text-xs opacity-60 mt-1">
                Pass 1 (embedding): {Math.round(data.pass1Score * 100)}% | Pass 2 (Claude): {pct}%
              </p>
            )}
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
          {showHowItWorks
            ? <ChevronUp className="h-4 w-4 text-gray-400" />
            : <ChevronDown className="h-4 w-4 text-gray-400" />
          }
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

      {/* Invoice Comparison Cards — differences highlighted */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-6">
        {[data.inv1, data.inv2].map((inv) => {
          const other = inv === data.inv1 ? data.inv2 : data.inv1
          const diff = (field: 'vendor' | 'siteId' | 'serviceDate' | 'date' | 'amount' | 'status' | 'workOrders' | 'description') => {
            if (field === 'workOrders') return JSON.stringify(inv.workOrders) !== JSON.stringify(other.workOrders)
            return inv[field] !== other[field]
          }
          const hl = 'bg-amber-50 border-l-2 border-amber-400 pl-2 -ml-2 rounded-sm'

          return (
            <div key={inv.invoiceNum} className="bg-white rounded-lg border border-gray-200 p-5">
              <h3 className="text-lg font-bold text-gray-900 mb-3">
                Invoice {inv.invoiceNum}
              </h3>
              <div className="space-y-1 text-sm mb-4">
                <div className={diff('vendor') ? hl : ''}><span className="text-gray-500">Vendor:</span> {inv.vendor}</div>
                <div className={diff('siteId') ? hl : ''}><span className="text-gray-500">Site:</span> {inv.siteId}</div>
                <div className={diff('serviceDate') ? hl : ''}><span className="text-gray-500">Service Date:</span> {inv.serviceDate}</div>
                <div className={diff('date') ? hl : ''}><span className="text-gray-500">Invoice Date:</span> {inv.date}</div>
                <div className={diff('amount') ? hl : ''}>
                  <span className="text-gray-500">Total:</span>{' '}
                  <span className="font-bold">
                    ${inv.amount.toLocaleString(undefined, { minimumFractionDigits: 2 })}
                  </span>
                </div>
                <div className={diff('status') ? hl : ''}><span className="text-gray-500">Status:</span> {inv.status}</div>
                {inv.workOrders?.length > 0 && (
                  <div className={diff('workOrders') ? hl : ''}><span className="text-gray-500">Work Orders:</span> {inv.workOrders.join(', ')}</div>
                )}
              </div>
              <h4 className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-2">
                Description
              </h4>
              <pre className={`text-sm text-gray-700 whitespace-pre-wrap font-sans leading-relaxed max-h-48 overflow-y-auto ${diff('description') ? 'bg-amber-50 border-l-2 border-amber-400 pl-3 py-2 rounded-sm' : ''}`}>
                {inv.description}
              </pre>
            </div>
          )
        })}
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
          onClick={() => {
            setShowClarification(true)
            setCopied(false)
            if (!clarificationEmail && data) {
              clarificationMutation.mutate(data, {
                onSuccess: (result) => setClarificationEmail(result.email),
                onError: () => setClarificationEmail(buildFallbackMessage(data)),
              })
            }
          }}
          disabled={clarificationMutation.isPending}
          className={`inline-flex items-center gap-2 px-4 py-2 text-sm font-medium rounded-md transition-colors ${
            showClarification
              ? 'bg-blue-100 text-blue-800 border border-blue-300'
              : 'bg-blue-600 text-white hover:bg-blue-700'
          }`}
        >
          {clarificationMutation.isPending
            ? <Loader2 className="h-4 w-4 animate-spin" />
            : <Send className="h-4 w-4" />
          }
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
              <div className="inline-flex rounded-md border border-blue-300 overflow-hidden">
                <button
                  onClick={() => setEmailPreviewMode(false)}
                  className={`inline-flex items-center gap-1 px-3 py-1.5 text-xs font-medium transition-colors ${
                    !emailPreviewMode ? 'bg-blue-600 text-white' : 'bg-white text-blue-700 hover:bg-blue-50'
                  }`}
                >
                  <Pencil className="h-3 w-3" /> Edit
                </button>
                <button
                  onClick={() => setEmailPreviewMode(true)}
                  className={`inline-flex items-center gap-1 px-3 py-1.5 text-xs font-medium transition-colors ${
                    emailPreviewMode ? 'bg-blue-600 text-white' : 'bg-white text-blue-700 hover:bg-blue-50'
                  }`}
                >
                  <Eye className="h-3 w-3" /> Preview
                </button>
              </div>
              <button
                onClick={() => {
                  const text = emailPreviewMode ? stripMarkdown(clarificationEmail) : clarificationEmail
                  navigator.clipboard.writeText(text)
                  setCopied(true)
                  setTimeout(() => setCopied(false), 2000)
                }}
                disabled={!clarificationEmail}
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
                title="Close"
                aria-label="Close clarification panel"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          </div>
          <div className="p-5">
            {clarificationMutation.isPending ? (
              <div className="flex flex-col items-center justify-center py-8">
                <Loader2 className="h-6 w-6 animate-spin text-blue-600 mb-3" />
                <p className="text-sm text-gray-600">Generating clarification email with AI...</p>
                <p className="text-xs text-gray-400 mt-1">Claude is drafting a professional message based on the analysis</p>
              </div>
            ) : (
              <>
                <p className="text-xs text-gray-500 mb-3">
                  {emailPreviewMode
                    ? 'Preview — this is how the email will appear to the vendor.'
                    : 'Generated by AI from the similarity analysis. Edit as needed before sending.'}
                </p>
                {emailPreviewMode ? (
                  <div
                    ref={previewRef}
                    className="w-full rounded-md border border-gray-200 bg-gray-50 px-5 py-4 text-sm leading-relaxed min-h-[24rem] max-h-[36rem] overflow-y-auto prose prose-sm"
                    dangerouslySetInnerHTML={{ __html: renderMarkdownToHtml(clarificationEmail) }}
                  />
                ) : (
                  <>
                    <label htmlFor="clarification-message" className="sr-only">Clarification message</label>
                    <textarea
                      id="clarification-message"
                      value={clarificationEmail}
                      onChange={(e) => setClarificationEmail(e.target.value)}
                      rows={24}
                      className="w-full rounded-md border border-gray-300 px-4 py-3 text-sm font-mono leading-relaxed focus:border-blue-400 focus:ring-1 focus:ring-blue-400 focus:outline-none"
                    />
                  </>
                )}
                <div className="flex items-center gap-3 mt-4">
                  <button className="inline-flex items-center gap-2 px-4 py-2 bg-blue-600 text-white text-sm font-medium rounded-md hover:bg-blue-700 transition-colors">
                    <Send className="h-4 w-4" />
                    Send Email
                  </button>
                  <button
                    onClick={() => {
                      setClarificationEmail('')
                      clarificationMutation.reset()
                      clarificationMutation.mutate(data!, {
                        onSuccess: (result) => setClarificationEmail(result.email),
                        onError: (err) => setClarificationEmail(`[ERROR: LLM call failed — ${err.message}]\n\n${buildFallbackMessage(data!)}`),
                      })
                    }}
                    disabled={clarificationMutation.isPending}
                    className="px-4 py-2 bg-purple-50 text-purple-700 text-sm font-medium rounded-md hover:bg-purple-100 transition-colors border border-purple-200"
                  >
                    Regenerate
                  </button>
                  <button
                    onClick={() => setShowClarification(false)}
                    className="px-4 py-2 bg-gray-100 text-gray-700 text-sm font-medium rounded-md hover:bg-gray-200 transition-colors border border-gray-300"
                  >
                    Cancel
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
