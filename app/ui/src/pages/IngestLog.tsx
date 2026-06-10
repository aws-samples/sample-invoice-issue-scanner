// Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
// SPDX-License-Identifier: MIT-0

import { useState } from 'react'
import { FileJson, Upload, HardDrive, AlertTriangle, CheckCircle, Clock, Filter, RefreshCw } from 'lucide-react'
import { useIngestLog } from '../api/client'
import { useQueryClient } from '@tanstack/react-query'

type SourceFilter = 'all' | 'ui_upload' | 'direct_s3'

function formatDuration(ms: number): string {
  if (ms < 1000) return `${ms}ms`
  if (ms < 60_000) return `${(ms / 1000).toFixed(1)}s`
  return `${(ms / 60_000).toFixed(1)}m`
}


export default function IngestLog() {
  const [filter, setFilter] = useState<SourceFilter>('all')
  const [page, setPage] = useState(0)
  const pageSize = 50
  const queryClient = useQueryClient()

  const { data, isLoading, isError } = useIngestLog(
    pageSize,
    page * pageSize,
    filter === 'all' ? undefined : filter,
  )

  const entries = data?.entries || []
  const summary = data?.summary
  const total = data?.total || 0
  const totalPages = Math.ceil(total / pageSize)

  return (
    <div>
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-bold text-gray-900 dark:text-gray-100">Ingest Log</h1>
        <button
          onClick={() => queryClient.invalidateQueries({ queryKey: ['ingest-log'] })}
          className="flex items-center gap-1.5 text-sm text-gray-500 hover:text-gray-700 dark:text-gray-400 dark:hover:text-gray-200 transition-colors"
        >
          <RefreshCw className="h-4 w-4" /> Refresh
        </button>
      </div>

      {/* Summary Cards */}
      {summary && (
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mb-6">
          <div className="bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-lg p-4">
            <div className="flex items-center gap-3">
              <FileJson className="h-8 w-8 text-blue-600 dark:text-blue-400" />
              <div>
                <p className="text-2xl font-bold text-gray-900 dark:text-gray-100">{summary.total_files_processed}</p>
                <p className="text-sm text-gray-500 dark:text-gray-400">Files processed</p>
              </div>
            </div>
          </div>
          <div className="bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-lg p-4">
            <div className="flex items-center gap-3">
              <CheckCircle className="h-8 w-8 text-green-600 dark:text-green-400" />
              <div>
                <p className="text-2xl font-bold text-gray-900 dark:text-gray-100">{summary.total_invoices}</p>
                <p className="text-sm text-gray-500 dark:text-gray-400">Invoices ingested</p>
              </div>
            </div>
          </div>
          <div className="bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-lg p-4">
            <div className="flex items-center gap-3">
              <AlertTriangle className="h-8 w-8 text-amber-600 dark:text-amber-400" />
              <div>
                <p className="text-2xl font-bold text-gray-900 dark:text-gray-100">{summary.total_pairs_flagged}</p>
                <p className="text-sm text-gray-500 dark:text-gray-400">Pairs flagged</p>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Filter Bar */}
      <div className="flex items-center gap-2 mb-4">
        <Filter className="h-4 w-4 text-gray-400" />
        <span className="text-sm text-gray-500 dark:text-gray-400">Source:</span>
        {(['all', 'ui_upload', 'direct_s3'] as SourceFilter[]).map((f) => (
          <button
            key={f}
            onClick={() => { setFilter(f); setPage(0) }}
            className={`px-3 py-1 text-sm rounded-full transition-colors ${
              filter === f
                ? 'bg-blue-100 text-blue-700 dark:bg-blue-900/40 dark:text-blue-300 font-medium'
                : 'text-gray-600 hover:bg-gray-100 dark:text-gray-400 dark:hover:bg-gray-700'
            }`}
          >
            {f === 'all' ? 'All' : f === 'ui_upload' ? 'UI Upload' : 'Direct S3'}
          </button>
        ))}
        {total > 0 && (
          <span className="ml-auto text-xs text-gray-400">{total} entries</span>
        )}
      </div>

      {/* Loading / Error */}
      {isLoading && (
        <div className="text-center py-12 text-gray-500 dark:text-gray-400">Loading...</div>
      )}
      {isError && (
        <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg p-4 text-sm text-red-700 dark:text-red-300">
          Failed to load ingest log. Ensure the API server is running and the ingest_log table exists.
        </div>
      )}

      {/* Log Table */}
      {!isLoading && !isError && entries.length > 0 && (
        <div className="bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-lg overflow-hidden">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-gray-200 dark:divide-gray-700">
              <thead className="bg-gray-50 dark:bg-gray-750">
                <tr>
                  <th className="px-4 py-2.5 text-left text-xs font-medium text-gray-500 dark:text-gray-400 uppercase">File</th>
                  <th className="px-4 py-2.5 text-left text-xs font-medium text-gray-500 dark:text-gray-400 uppercase">Source</th>
                  <th className="px-4 py-2.5 text-right text-xs font-medium text-gray-500 dark:text-gray-400 uppercase">Invoices</th>
                  <th className="px-4 py-2.5 text-right text-xs font-medium text-gray-500 dark:text-gray-400 uppercase">Flagged</th>
                  <th className="px-4 py-2.5 text-right text-xs font-medium text-gray-500 dark:text-gray-400 uppercase">Duration</th>
                  <th className="px-4 py-2.5 text-left text-xs font-medium text-gray-500 dark:text-gray-400 uppercase">Status</th>
                  <th className="px-4 py-2.5 text-left text-xs font-medium text-gray-500 dark:text-gray-400 uppercase">Ingested</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100 dark:divide-gray-700">
                {entries.map((entry) => (
                  <tr key={entry.id} className={entry.status === 'error' ? 'bg-red-50/50 dark:bg-red-900/10' : ''}>
                    <td className="px-4 py-2.5">
                      <div className="flex items-center gap-2">
                        <FileJson className="h-4 w-4 text-gray-400 flex-shrink-0" />
                        <span className="text-sm text-gray-800 dark:text-gray-200 truncate max-w-[200px]" title={entry.s3_key}>
                          {entry.filename}
                        </span>
                      </div>
                    </td>
                    <td className="px-4 py-2.5">
                      <span className={`inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded-full font-medium ${
                        entry.source === 'ui_upload'
                          ? 'bg-purple-100 text-purple-700 dark:bg-purple-900/40 dark:text-purple-300'
                          : 'bg-gray-100 text-gray-700 dark:bg-gray-700 dark:text-gray-300'
                      }`}>
                        {entry.source === 'ui_upload' ? (
                          <><Upload className="h-3 w-3" /> UI</>
                        ) : (
                          <><HardDrive className="h-3 w-3" /> S3</>
                        )}
                      </span>
                    </td>
                    <td className="px-4 py-2.5 text-right text-sm text-gray-700 dark:text-gray-300">
                      {entry.invoices_count}
                    </td>
                    <td className="px-4 py-2.5 text-right text-sm">
                      {entry.pairs_flagged > 0 ? (
                        <span className="text-amber-600 dark:text-amber-400 font-medium">{entry.pairs_flagged}</span>
                      ) : (
                        <span className="text-gray-400">0</span>
                      )}
                    </td>
                    <td className="px-4 py-2.5 text-right text-sm text-gray-600 dark:text-gray-400 font-mono">
                      {entry.duration_ms ? formatDuration(entry.duration_ms) : '—'}
                    </td>
                    <td className="px-4 py-2.5">
                      {entry.status === 'complete' ? (
                        <span className="inline-flex items-center gap-1 text-xs text-green-700 dark:text-green-400">
                          <CheckCircle className="h-3.5 w-3.5" /> Complete
                        </span>
                      ) : entry.status === 'error' ? (
                        <span className="inline-flex items-center gap-1 text-xs text-red-600 dark:text-red-400" title={entry.error_message || ''}>
                          <AlertTriangle className="h-3.5 w-3.5" /> Error
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-xs text-blue-600 dark:text-blue-400">
                          <Clock className="h-3.5 w-3.5" /> {entry.status}
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-2.5 text-sm text-gray-600 dark:text-gray-400" title={entry.processed_at}>
                      {new Date(entry.processed_at).toLocaleString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit' })}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Pagination */}
          {totalPages > 1 && (
            <div className="flex items-center justify-between px-4 py-3 border-t border-gray-200 dark:border-gray-700">
              <button
                onClick={() => setPage((p) => Math.max(0, p - 1))}
                disabled={page === 0}
                className="text-sm text-gray-600 dark:text-gray-400 disabled:opacity-40 hover:text-gray-900 dark:hover:text-gray-200"
              >
                &larr; Previous
              </button>
              <span className="text-xs text-gray-500 dark:text-gray-400">
                Page {page + 1} of {totalPages}
              </span>
              <button
                onClick={() => setPage((p) => Math.min(totalPages - 1, p + 1))}
                disabled={page >= totalPages - 1}
                className="text-sm text-gray-600 dark:text-gray-400 disabled:opacity-40 hover:text-gray-900 dark:hover:text-gray-200"
              >
                Next &rarr;
              </button>
            </div>
          )}
        </div>
      )}

      {/* Empty State */}
      {!isLoading && !isError && entries.length === 0 && (
        <div className="text-center py-12">
          <FileJson className="h-12 w-12 mx-auto text-gray-300 dark:text-gray-600 mb-3" />
          <p className="text-gray-500 dark:text-gray-400">No ingestion activity yet</p>
          <p className="text-sm text-gray-400 dark:text-gray-500 mt-1">
            Upload invoices or drop files into the S3 inbox to see activity here
          </p>
        </div>
      )}
    </div>
  )
}
