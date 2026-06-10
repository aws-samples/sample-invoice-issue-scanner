// Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
// SPDX-License-Identifier: MIT-0

import { useState, useCallback, useRef } from 'react'
import { Link } from 'react-router-dom'
import {
  Upload as UploadIcon,
  FileJson,
  CheckCircle,
  XCircle,
  Loader2,
  FolderOutput,
  AlertTriangle,
  ArrowRight,
  Trash2,
  CloudUpload,
  Brain,
  Database,
  Filter,
  Scale,
  CircleCheckBig,
  ChevronDown,
  ChevronRight,
  Info,
} from 'lucide-react'
import {
  requestPresignedUrls,
  uploadFileToS3,
  startBatch,
  subscribeToBatchStream,
  useRecentBatches,
  type BatchStatus,
  type PresignResponse,
} from '../api/client'

type UploadPhase = 'idle' | 'validating' | 'uploading' | 'processing' | 'complete' | 'error'

interface FileEntry {
  file: File
  name: string
  size: number
  valid: boolean
  error?: string
}

const STEPS = [
  { label: 'Upload', icon: CloudUpload },
  { label: 'Embedding', icon: Brain },
  { label: 'Inserted', icon: Database },
  { label: 'Filter', icon: Filter },
  { label: 'Judge', icon: Scale },
  { label: 'Complete', icon: CircleCheckBig },
] as const

function stepLabel(status: string): string {
  switch (status) {
    case 'uploading': case 'processing': return 'Upload'
    case 'embedded': return 'Embedding'
    case 'inserted': return 'Inserted'
    case 'pass1': return 'Filter'
    case 'pass2': return 'Judge'
    case 'complete': return 'Complete'
    default: return status
  }
}

export default function UploadPage() {
  const [phase, setPhase] = useState<UploadPhase>('idle')
  const [files, setFiles] = useState<FileEntry[]>([])
  const [batchStatus, setBatchStatus] = useState<BatchStatus | null>(null)
  const [uploadProgress, setUploadProgress] = useState({ done: 0, total: 0 })
  const [errorMessage, setErrorMessage] = useState('')
  const [explainerOpen, setExplainerOpen] = useState(false)
  const unsubRef = useRef<(() => void) | null>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)

  const { data: recentBatches } = useRecentBatches()

  const handleFileDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    const dropped = Array.from(e.dataTransfer.files)
    addFiles(dropped)
  }, [])

  const handleFileSelect = useCallback((e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files) {
      addFiles(Array.from(e.target.files))
    }
  }, [])

  function addFiles(incoming: File[]) {
    const entries: FileEntry[] = incoming.map((file) => {
      const valid = file.name.endsWith('.json') && file.size > 0
      return {
        file,
        name: file.name,
        size: file.size,
        valid,
        error: !valid ? (file.size === 0 ? 'Empty file' : 'Must be .json') : undefined,
      }
    })
    setFiles((prev) => {
      const combined = [...prev, ...entries]
      if (combined.length > 1000) {
        return combined.slice(0, 1000)
      }
      return combined
    })
  }

  function removeFile(index: number) {
    setFiles((prev) => prev.filter((_, i) => i !== index))
  }

  function clearFiles() {
    setFiles([])
    setPhase('idle')
    setBatchStatus(null)
    setErrorMessage('')
    setUploadProgress({ done: 0, total: 0 })
  }

  async function startUpload() {
    const validFiles = files.filter((f) => f.valid)
    if (validFiles.length === 0) return

    setPhase('uploading')
    setErrorMessage('')
    setUploadProgress({ done: 0, total: validFiles.length })

    try {
      // 1. Get presigned URLs
      const presign: PresignResponse = await requestPresignedUrls(
        validFiles.map((f) => f.name)
      )

      // 2. Upload each file to S3 via presigned URL
      for (let i = 0; i < validFiles.length; i++) {
        const entry = validFiles[i]
        const urlInfo = presign.urls.find((u) => u.filename === entry.name)
        if (!urlInfo) continue
        await uploadFileToS3(urlInfo.url, entry.file)
        setUploadProgress({ done: i + 1, total: validFiles.length })
      }

      // 3. Notify API that upload is complete
      await startBatch(presign.batch_id, validFiles.length)

      // 4. Subscribe to SSE for processing status
      setPhase('processing')
      const unsub = subscribeToBatchStream(
        presign.batch_id,
        (status) => setBatchStatus(status),
        (error) => {
          setErrorMessage(error)
          setPhase('error')
        },
        () => setPhase('complete'),
      )
      unsubRef.current = unsub
    } catch (err: any) {
      setErrorMessage(err?.response?.data?.detail || err?.message || 'Upload failed')
      setPhase('error')
    }
  }

  const validCount = files.filter((f) => f.valid).length
  const invalidCount = files.filter((f) => !f.valid).length

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-bold text-gray-900 dark:text-gray-100">Upload Invoices</h1>
        {phase !== 'idle' && (
          <button
            onClick={clearFiles}
            className="text-sm text-gray-500 hover:text-gray-700 dark:text-gray-400 dark:hover:text-gray-200 flex items-center gap-1"
          >
            <Trash2 className="h-4 w-4" /> Reset
          </button>
        )}
      </div>

      {/* Drop Zone */}
      {phase === 'idle' && (
        <div
          onDragOver={(e) => e.preventDefault()}
          onDrop={handleFileDrop}
          className="border-2 border-dashed border-gray-300 dark:border-gray-600 rounded-xl p-12 text-center hover:border-blue-400 dark:hover:border-blue-500 transition-colors cursor-pointer"
          onClick={() => fileInputRef.current?.click()}
        >
          <UploadIcon className="h-12 w-12 mx-auto text-gray-400 dark:text-gray-500 mb-4" />
          <p className="text-lg font-medium text-gray-700 dark:text-gray-300">
            Drop invoice JSON files here
          </p>
          <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
            or click to browse — up to 1,000 files per batch
          </p>
          <input
            ref={fileInputRef}
            type="file"
            accept=".json"
            multiple
            aria-label="Select JSON invoice files to upload"
            className="hidden"
            onChange={handleFileSelect}
          />
        </div>
      )}

      {/* File List & Validation */}
      {files.length > 0 && phase === 'idle' && (
        <div className="mt-6">
          <div className="flex items-center justify-between mb-3">
            <p className="text-sm font-medium text-gray-700 dark:text-gray-300">
              {validCount} file{validCount !== 1 ? 's' : ''} ready
              {invalidCount > 0 && (
                <span className="text-amber-600 dark:text-amber-400 ml-2">
                  ({invalidCount} invalid — will be skipped)
                </span>
              )}
            </p>
            <button
              onClick={() => fileInputRef.current?.click()}
              className="text-sm text-blue-600 dark:text-blue-400 hover:underline"
            >
              + Add more
            </button>
          </div>

          <div className="border border-gray-200 dark:border-gray-700 rounded-lg divide-y divide-gray-100 dark:divide-gray-700 max-h-64 overflow-y-auto">
            {files.map((entry, i) => (
              <div
                key={`${entry.name}-${i}`}
                className={`flex items-center justify-between px-4 py-2 ${
                  !entry.valid ? 'bg-red-50 dark:bg-red-900/20' : ''
                }`}
              >
                <div className="flex items-center gap-2 min-w-0">
                  <FileJson className={`h-4 w-4 flex-shrink-0 ${entry.valid ? 'text-blue-500' : 'text-red-400'}`} />
                  <span className="text-sm text-gray-800 dark:text-gray-200 truncate">{entry.name}</span>
                  <span className="text-xs text-gray-400">({(entry.size / 1024).toFixed(1)} KB)</span>
                  {entry.error && (
                    <span className="text-xs text-red-500">{entry.error}</span>
                  )}
                </div>
                <button
                  onClick={() => removeFile(i)}
                  title="Remove file"
                  aria-label="Remove file"
                  className="text-gray-400 hover:text-red-500 p-1"
                >
                  <XCircle className="h-4 w-4" />
                </button>
              </div>
            ))}
          </div>

          <div className="mt-4 flex items-center gap-3">
            <button
              onClick={startUpload}
              disabled={validCount === 0}
              className="px-6 py-2.5 bg-blue-600 text-white font-medium rounded-lg hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed flex items-center gap-2 transition-colors"
            >
              <UploadIcon className="h-4 w-4" />
              Upload & Process {validCount} file{validCount !== 1 ? 's' : ''}
            </button>
            <button onClick={clearFiles} className="text-sm text-gray-500 hover:text-gray-700 dark:text-gray-400">
              Clear all
            </button>
          </div>
        </div>
      )}

      {/* Upload Progress */}
      {phase === 'uploading' && (
        <div className="mt-6 bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-lg p-6">
          <div className="flex items-center gap-3 mb-4">
            <Loader2 className="h-5 w-5 text-blue-600 animate-spin" />
            <span className="font-medium text-gray-800 dark:text-gray-200">
              Uploading to S3...
            </span>
            <span className="text-sm text-gray-500">
              {uploadProgress.done}/{uploadProgress.total}
            </span>
          </div>
          <div className="w-full bg-gray-200 dark:bg-gray-700 rounded-full h-2">
            <div
              className="bg-blue-600 h-2 rounded-full transition-all duration-300"
              style={{ width: `${(uploadProgress.done / uploadProgress.total) * 100}%` }}
            />
          </div>
        </div>
      )}

      {/* Processing Progress (SSE-driven) */}
      {(phase === 'processing' || phase === 'complete') && batchStatus && (
        <div className="mt-6 space-y-4">
          {/* Summary Bar */}
          <div className="bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-lg p-6">
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-3">
                {phase === 'processing' ? (
                  <Loader2 className="h-5 w-5 text-blue-600 animate-spin" />
                ) : (
                  <CheckCircle className="h-5 w-5 text-green-600" />
                )}
                <span className="font-medium text-gray-800 dark:text-gray-200">
                  {phase === 'processing' ? 'Processing invoices...' : 'Batch complete'}
                </span>
              </div>
              {batchStatus.pairs_flagged > 0 && (
                <span className="text-sm font-medium text-amber-600 dark:text-amber-400 bg-amber-50 dark:bg-amber-900/30 px-3 py-1 rounded-full">
                  {batchStatus.pairs_flagged} pair{batchStatus.pairs_flagged !== 1 ? 's' : ''} flagged
                </span>
              )}
            </div>

            {/* Pipeline Step Counters */}
            <div className="grid grid-cols-6 gap-2 text-center">
              {STEPS.map((step, i) => {
                const Icon = step.icon
                const count =
                  i === 0 ? batchStatus.files_uploaded :
                  i === 1 ? batchStatus.files_embedded :
                  i === 2 ? batchStatus.files_inserted :
                  i === 3 ? batchStatus.files_pass1 :
                  i === 4 ? batchStatus.files_pass2 :
                  batchStatus.files_complete
                const pct = batchStatus.total_files > 0 ? (count / batchStatus.total_files) * 100 : 0
                const done = pct === 100
                return (
                  <div key={step.label} className="flex flex-col items-center">
                    <Icon className={`h-4 w-4 mb-1 ${done ? 'text-green-500' : 'text-gray-400 dark:text-gray-500'}`} />
                    <span className="text-xs text-gray-500 dark:text-gray-400 mb-1">{step.label}</span>
                    <div className="w-full bg-gray-200 dark:bg-gray-700 rounded-full h-1.5 mb-1">
                      <div
                        className={`h-1.5 rounded-full transition-all duration-500 ${
                          done ? 'bg-green-500' : 'bg-blue-500'
                        }`}
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                    <span className="text-xs font-medium text-gray-700 dark:text-gray-300">
                      {count}/{batchStatus.total_files}
                    </span>
                  </div>
                )
              })}
            </div>

            {/* Output Path */}
            {phase === 'complete' && (
              <div className="mt-4 pt-4 border-t border-gray-100 dark:border-gray-700 flex items-center justify-between">
                <div className="flex items-center gap-2 text-sm text-gray-600 dark:text-gray-400">
                  <FolderOutput className="h-4 w-4" />
                  <span>Output: <code className="bg-gray-100 dark:bg-gray-700 px-2 py-0.5 rounded text-xs">s3://.../{batchStatus.batch_id}/</code> → <code className="bg-gray-100 dark:bg-gray-700 px-2 py-0.5 rounded text-xs">processed/</code></span>
                </div>
                <Link
                  to="/dashboard"
                  className="text-sm text-blue-600 dark:text-blue-400 hover:underline flex items-center gap-1"
                >
                  View Dashboard <ArrowRight className="h-3 w-3" />
                </Link>
              </div>
            )}
          </div>

          {/* Per-file Status */}
          {batchStatus.files && batchStatus.files.length > 0 && (
            <div className="bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-lg">
              <div className="px-4 py-3 border-b border-gray-100 dark:border-gray-700">
                <span className="text-sm font-medium text-gray-700 dark:text-gray-300">File Details</span>
              </div>
              <div className="divide-y divide-gray-100 dark:divide-gray-700 max-h-80 overflow-y-auto">
                {batchStatus.files.map((f) => (
                    <div key={f.filename} className="flex items-center justify-between px-4 py-2.5">
                      <div className="flex items-center gap-2 min-w-0">
                        {f.status === 'complete' ? (
                          <CheckCircle className="h-4 w-4 text-green-500 flex-shrink-0" />
                        ) : f.status === 'error' ? (
                          <XCircle className="h-4 w-4 text-red-500 flex-shrink-0" />
                        ) : f.status === 'pending' ? (
                          <div className="h-4 w-4 rounded-full border-2 border-gray-300 dark:border-gray-600 flex-shrink-0" />
                        ) : (
                          <Loader2 className="h-4 w-4 text-blue-500 animate-spin flex-shrink-0" />
                        )}
                        <span className="text-sm text-gray-800 dark:text-gray-200 truncate">{f.filename}</span>
                      </div>
                      <div className="flex items-center gap-3">
                        {f.invoices_count > 0 && (
                          <span className="text-xs text-gray-500">{f.invoices_count} invoices</span>
                        )}
                        {f.pairs_flagged > 0 && (
                          <span className="text-xs text-amber-600 dark:text-amber-400 font-medium">
                            {f.pairs_flagged} flagged
                          </span>
                        )}
                        {f.error_message && (
                          <span className="text-xs text-red-500 max-w-[200px] truncate" title={f.error_message}>
                            {f.error_message}
                          </span>
                        )}
                        {f.status !== 'complete' && f.status !== 'error' && f.status !== 'pending' && (
                          <span className="text-xs text-blue-600 dark:text-blue-400">
                            {stepLabel(f.status)}
                          </span>
                        )}
                      </div>
                    </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Pipeline Explainer Accordion */}
      {(phase === 'processing' || phase === 'complete' || phase === 'idle') && (
        <div className="mt-6 bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-lg overflow-hidden">
          <button
            onClick={() => setExplainerOpen(!explainerOpen)}
            className="w-full flex items-center justify-between px-5 py-3 hover:bg-gray-50 dark:hover:bg-gray-750 transition-colors"
          >
            <div className="flex items-center gap-2 text-sm font-medium text-gray-700 dark:text-gray-300">
              <Info className="h-4 w-4 text-blue-500" />
              How does duplicate detection work?
            </div>
            {explainerOpen ? (
              <ChevronDown className="h-4 w-4 text-gray-400" />
            ) : (
              <ChevronRight className="h-4 w-4 text-gray-400" />
            )}
          </button>
          {explainerOpen && (
            <div className="px-5 pb-5 border-t border-gray-100 dark:border-gray-700 pt-4 space-y-4">
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                {/* Phase 1: Ingest */}
                <div className="bg-blue-50 dark:bg-blue-900/20 rounded-lg p-4">
                  <div className="flex items-center gap-2 mb-2">
                    <Database className="h-4 w-4 text-blue-600 dark:text-blue-400" />
                    <span className="text-sm font-semibold text-blue-800 dark:text-blue-300">Ingest</span>
                  </div>
                  <p className="text-xs text-gray-600 dark:text-gray-400 leading-relaxed">
                    Each invoice is embedded into a 1024-dimension vector using Amazon Titan Embeddings and stored in Amazon Aurora PostgreSQL.
                  </p>
                </div>
                {/* Phase 2: Filter */}
                <div className="bg-purple-50 dark:bg-purple-900/20 rounded-lg p-4">
                  <div className="flex items-center gap-2 mb-2">
                    <Filter className="h-4 w-4 text-purple-600 dark:text-purple-400" />
                    <span className="text-sm font-semibold text-purple-800 dark:text-purple-300">Filter (Pass 1)</span>
                  </div>
                  <p className="text-xs text-gray-600 dark:text-gray-400 leading-relaxed">
                    pgvector cosine similarity narrows the field. From ~50 historical invoices (same vendor, site, 60-day window), only the top candidates above
                    the 50% similarity threshold advance. <strong>~90% eliminated here at near-zero cost.</strong>
                  </p>
                </div>
                {/* Phase 3: Judge */}
                <div className="bg-amber-50 dark:bg-amber-900/20 rounded-lg p-4">
                  <div className="flex items-center gap-2 mb-2">
                    <Scale className="h-4 w-4 text-amber-600 dark:text-amber-400" />
                    <span className="text-sm font-semibold text-amber-800 dark:text-amber-300">Judge (Pass 2)</span>
                  </div>
                  <p className="text-xs text-gray-600 dark:text-gray-400 leading-relaxed">
                    Surviving candidates undergo pairwise GenAI analysis (Claude). The model reads full invoice details and reasons about whether the work is truly duplicated or just superficially similar.
                  </p>
                </div>
              </div>

              {/* Funnel visual */}
              <div className="bg-gray-50 dark:bg-gray-900/40 rounded-lg p-4">
                <p className="text-xs font-medium text-gray-500 dark:text-gray-400 uppercase tracking-wide mb-3">Example funnel</p>
                <div className="flex items-center justify-between text-center text-xs text-gray-600 dark:text-gray-400">
                  <div className="flex-1">
                    <div className="text-2xl font-bold text-gray-800 dark:text-gray-200">50</div>
                    <div className="mt-1">Candidates<br />(same vendor + site)</div>
                  </div>
                  <ArrowRight className="h-4 w-4 text-gray-400 flex-shrink-0" />
                  <div className="flex-1">
                    <div className="text-2xl font-bold text-purple-700 dark:text-purple-300">5</div>
                    <div className="mt-1">Pass Filter<br />(&ge; 50% similarity)</div>
                  </div>
                  <ArrowRight className="h-4 w-4 text-gray-400 flex-shrink-0" />
                  <div className="flex-1">
                    <div className="text-2xl font-bold text-amber-700 dark:text-amber-300">10</div>
                    <div className="mt-1">Pair comparisons<br />(5 &times; 4 / 2)</div>
                  </div>
                  <ArrowRight className="h-4 w-4 text-gray-400 flex-shrink-0" />
                  <div className="flex-1">
                    <div className="text-2xl font-bold text-red-700 dark:text-red-300">2</div>
                    <div className="mt-1">Flagged as<br />likely duplicates</div>
                  </div>
                </div>
              </div>

              {/* Key insight */}
              <p className="text-xs text-gray-500 dark:text-gray-400 italic">
                <strong>Why two passes?</strong> Without the Filter step, every new invoice would require 500 GenAI calls (one per historical invoice).
                The Filter reduces this to ~10 calls — same detection quality, 50&times; lower cost.
              </p>
            </div>
          )}
        </div>
      )}

      {/* Error State */}
      {phase === 'error' && (
        <div className="mt-6 bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg p-6">
          <div className="flex items-center gap-3 mb-2">
            <AlertTriangle className="h-5 w-5 text-red-600" />
            <span className="font-medium text-red-800 dark:text-red-300">Upload failed</span>
          </div>
          <p className="text-sm text-red-700 dark:text-red-400">{errorMessage}</p>
          <button
            onClick={clearFiles}
            className="mt-3 text-sm text-red-600 dark:text-red-400 hover:underline"
          >
            Try again
          </button>
        </div>
      )}

      {/* Recent Batches */}
      {phase === 'idle' && recentBatches?.batches && recentBatches.batches.length > 0 && (
        <div className="mt-8">
          <h2 className="text-lg font-semibold text-gray-900 dark:text-gray-100 mb-3">Recent Uploads</h2>
          <div className="bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-lg overflow-hidden">
            <table className="min-w-full divide-y divide-gray-200 dark:divide-gray-700">
              <thead className="bg-gray-50 dark:bg-gray-750">
                <tr>
                  <th className="px-4 py-2.5 text-left text-xs font-medium text-gray-500 dark:text-gray-400 uppercase">Batch</th>
                  <th className="px-4 py-2.5 text-left text-xs font-medium text-gray-500 dark:text-gray-400 uppercase">Files</th>
                  <th className="px-4 py-2.5 text-left text-xs font-medium text-gray-500 dark:text-gray-400 uppercase">Flagged</th>
                  <th className="px-4 py-2.5 text-left text-xs font-medium text-gray-500 dark:text-gray-400 uppercase">Status</th>
                  <th className="px-4 py-2.5 text-left text-xs font-medium text-gray-500 dark:text-gray-400 uppercase">Date</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100 dark:divide-gray-700">
                {recentBatches.batches.map((b) => (
                  <tr key={b.batch_id}>
                    <td className="px-4 py-2.5 text-sm text-gray-800 dark:text-gray-200 font-mono">{b.batch_id.slice(-12)}</td>
                    <td className="px-4 py-2.5 text-sm text-gray-600 dark:text-gray-400">{b.files_complete}/{b.total_files}</td>
                    <td className="px-4 py-2.5 text-sm">
                      {b.pairs_flagged > 0 ? (
                        <span className="text-amber-600 dark:text-amber-400 font-medium">{b.pairs_flagged}</span>
                      ) : (
                        <span className="text-gray-400">0</span>
                      )}
                    </td>
                    <td className="px-4 py-2.5">
                      <span className={`inline-flex px-2 py-0.5 text-xs font-medium rounded-full ${
                        b.status === 'complete' ? 'bg-green-100 text-green-700 dark:bg-green-900/40 dark:text-green-300' :
                        b.status === 'error' ? 'bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-300' :
                        'bg-blue-100 text-blue-700 dark:bg-blue-900/40 dark:text-blue-300'
                      }`}>
                        {b.status}
                      </span>
                    </td>
                    <td className="px-4 py-2.5 text-sm text-gray-500 dark:text-gray-400">
                      {new Date(b.created_at).toLocaleDateString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}
