// Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
// SPDX-License-Identifier: MIT-0

import axios from 'axios'
import { useMutation, useQuery } from '@tanstack/react-query'

const API_PORT = import.meta.env.VITE_API_PORT || '8000'
const API_BASE = import.meta.env.VITE_API_URL
  ? `${import.meta.env.VITE_API_URL}/api`
  : `http://localhost:${API_PORT}/api`

const api = axios.create({
  baseURL: API_BASE,
})

export default api

export interface SimilarityAnalysis {
  similarityScore: number
  pass1Score: number
  overview: string
  similarities: { category: string; description: string }[]
  differences: { field: string; invoice1: string; invoice2: string }[]
  conclusion: string
  recommendation: string
  cached: boolean
  inv1: InvoiceDetail
  inv2: InvoiceDetail
}

export interface InvoiceDetail {
  invoiceId: string
  invoiceNum: string
  vendor: string
  siteId: string
  date: string
  serviceDate: string
  amount: number
  status: string
  workOrders: string[]
  description: string
}

export interface CandidatePairInvoice {
  invoiceNum: string
  date: string
  amount: number
  status: string
  dateIngested: string
}

export interface CandidatePair {
  invoice_id_1: string
  invoice_id_2: string
  vendor: string
  site: string
  cosine_similarity: number
  ai_score: number | null
  recommendation: string | null
  inv1: CandidatePairInvoice
  inv2: CandidatePairInvoice
}

export function useAISimilarity(id1: string, id2: string, forceRerun = false) {
  return useQuery<SimilarityAnalysis>({
    queryKey: ['ai-similarity', id1, id2, forceRerun],
    queryFn: async () => {
      const params = forceRerun ? { force_rerun: 'true' } : {}
      const { data } = await api.get(`/ai-similarity/${id1}/${id2}`, { params })
      return data
    },
    staleTime: 5 * 60 * 1000,
    retry: 1,
  })
}

export function useCandidates() {
  return useQuery<{ total: number; flagged_count: number; pairs: CandidatePair[] }>({
    queryKey: ['ai-similarity-candidates'],
    queryFn: async () => {
      const { data } = await api.get('/ai-similarity/candidates', { timeout: 5000 })
      return data
    },
    staleTime: 30 * 1000,
    retry: 0,
  })
}

export function useInvoices() {
  return useQuery({
    queryKey: ['invoices'],
    queryFn: async () => {
      const { data } = await api.get('/invoices')
      return data
    },
  })
}

export function useHealthCheck() {
  return useQuery({
    queryKey: ['health'],
    queryFn: async () => {
      const { data } = await api.get('/health')
      return data
    },
    staleTime: 60 * 1000,
  })
}

export function useGenerateClarification() {
  return useMutation<{ email: string; model: string }, Error, SimilarityAnalysis>({
    mutationFn: async (analysis) => {
      const { data } = await api.post('/ai-similarity/generate-clarification', {
        invoice_id_1: analysis.inv1.invoiceId,
        invoice_id_2: analysis.inv2.invoiceId,
        similarity_score: analysis.similarityScore,
        overview: analysis.overview,
        similarities: analysis.similarities,
        differences: analysis.differences,
        conclusion: analysis.conclusion,
        inv1: analysis.inv1,
        inv2: analysis.inv2,
      })
      return data
    },
  })
}

// --- Ingest / Upload ---

export interface PresignedUrl {
  filename: string
  url: string
  key: string
}

export interface PresignResponse {
  batch_id: string
  bucket: string
  prefix: string
  urls: PresignedUrl[]
}

export interface BatchFileStatus {
  filename: string
  status: string
  invoices_count: number
  pairs_flagged: number
  error_message: string | null
}

export interface BatchStatus {
  batch_id: string
  status: string
  total_files: number
  files_uploaded: number
  files_embedded: number
  files_inserted: number
  files_pass1: number
  files_pass2: number
  files_complete: number
  pairs_flagged: number
  files: BatchFileStatus[]
  done?: boolean
  error?: string
}

export interface BatchSummary {
  batch_id: string
  total_files: number
  files_complete: number
  pairs_flagged: number
  status: string
  s3_prefix: string
  created_at: string
}

export async function requestPresignedUrls(filenames: string[]): Promise<PresignResponse> {
  const { data } = await api.post('/ingest/presign', { filenames })
  return data
}

export async function uploadFileToS3(url: string, file: File): Promise<void> {
  await fetch(url, {
    method: 'PUT',
    body: file,
    headers: { 'Content-Type': 'application/json' },
  })
}

export async function startBatch(batchId: string, fileCount: number): Promise<void> {
  await api.post(`/ingest/${batchId}/start`, { batch_id: batchId, file_count: fileCount })
}

export function subscribeToBatchStream(
  batchId: string,
  onUpdate: (status: BatchStatus) => void,
  onError: (error: string) => void,
  onDone: () => void,
): () => void {
  let cancelled = false
  const POLL_INTERVAL = 3000

  async function poll() {
    while (!cancelled) {
      try {
        const { data } = await api.get(`/ingest/${batchId}/status`)
        if (cancelled) return
        onUpdate(data as BatchStatus)
        if (data.status === 'complete') {
          onDone()
          return
        }
        if (data.status === 'error') {
          onError(data.error_message || 'Processing failed')
          return
        }
      } catch (err: any) {
        if (cancelled) return
        onError(err?.message || 'Failed to check batch status')
        return
      }
      await new Promise((r) => setTimeout(r, POLL_INTERVAL))
    }
  }

  poll()
  return () => { cancelled = true }
}

export function useRecentBatches() {
  return useQuery<{ batches: BatchSummary[] }>({
    queryKey: ['ingest-batches'],
    queryFn: async () => {
      const { data } = await api.get('/ingest/batches')
      return data
    },
    staleTime: 10 * 1000,
  })
}

// --- Ingest Log ---

export interface IngestLogEntry {
  id: number
  s3_key: string
  bucket: string
  filename: string
  source: 'ui_upload' | 'direct_s3'
  invoices_count: number
  pairs_flagged: number
  duration_ms: number
  status: string
  error_message: string | null
  processed_at: string
}

export interface IngestLogResponse {
  entries: IngestLogEntry[]
  total: number
  summary: {
    total_files_processed: number
    total_invoices: number
    total_pairs_flagged: number
  }
}

export function useIngestLog(limit = 100, offset = 0, source?: string) {
  return useQuery<IngestLogResponse>({
    queryKey: ['ingest-log', limit, offset, source],
    queryFn: async () => {
      const params: Record<string, string | number> = { limit, offset }
      if (source) params.source = source
      const { data } = await api.get('/ingest/log', { params })
      return data
    },
    staleTime: 10 * 1000,
    refetchInterval: 15 * 1000,
  })
}
