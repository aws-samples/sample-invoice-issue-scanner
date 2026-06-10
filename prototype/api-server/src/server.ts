// Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
// SPDX-License-Identifier: MIT-0

import express from 'express'
import cors from 'cors'
import path from 'path'
import fs from 'fs'

const app = express()
const PORT = 8000

app.use(cors())
app.use(express.json())

// Data directory — JSON files in prototype/data/
const DATA_DIR = path.resolve(__dirname, '../../data')

function loadJson(filename: string) {
  const filePath = path.join(DATA_DIR, filename)
  if (!fs.existsSync(filePath)) return null
  return JSON.parse(fs.readFileSync(filePath, 'utf-8'))
}

// --- Health Check ---
app.get('/api/health', (_req, res) => {
  res.json({ status: 'ok', timestamp: new Date().toISOString() })
})

// --- Dashboard: Flagged invoices ---
app.get('/api/flagged-invoices', (_req, res) => {
  const data = loadJson('flagged-invoices.json')
  if (!data) return res.json({ invoices: [], summary: {} })
  res.json(data)
})

// --- Invoice Detail ---
app.get('/api/invoices/:id', (req, res) => {
  const data = loadJson('invoices.json')
  if (!data) return res.status(404).json({ error: 'No invoice data' })
  const invoice = data.find((inv: { id: string }) => inv.id === req.params.id)
  if (!invoice) return res.status(404).json({ error: 'Invoice not found' })
  res.json(invoice)
})

// --- Side-by-Side Comparison Pair ---
app.get('/api/comparisons/:id1/:id2', (req, res) => {
  const data = loadJson('comparisons.json')
  if (!data) return res.status(404).json({ error: 'No comparison data' })
  const key = `${req.params.id1}|${req.params.id2}`
  const pair = data[key]
  if (!pair) return res.status(404).json({ error: 'Comparison not found' })
  res.json(pair)
})

// --- AI Similarity Analysis ---
app.get('/api/ai-similarity/:id1/:id2', (req, res) => {
  const data = loadJson('ai-similarity.json')
  if (!data) return res.status(404).json({ error: 'No AI similarity data' })
  const key = `${req.params.id1}|${req.params.id2}`
  const analysis = data[key]
  if (!analysis) return res.status(404).json({ error: 'AI analysis not found' })
  res.json(analysis)
})

// --- Pipeline Admin ---
app.get('/api/pipeline/summary', (_req, res) => {
  const data = loadJson('pipeline-summary.json')
  if (!data) return res.json({ summary: {}, runHistory: [] })
  res.json(data)
})

// --- Manual Review Queue ---
app.get('/api/pipeline/review-queue', (_req, res) => {
  const data = loadJson('review-queue.json')
  if (!data) return res.json({ items: [] })
  res.json(data)
})

// --- Exception Detail ---
app.get('/api/pipeline/exceptions/:id', (req, res) => {
  const data = loadJson('exceptions.json')
  if (!data) return res.status(404).json({ error: 'No exception data' })
  const exc = data[req.params.id]
  if (!exc) return res.status(404).json({ error: 'Exception not found' })
  res.json(exc)
})

// --- Historical Search ---
app.get('/api/search/invoices', (req, res) => {
  const data = loadJson('historical-invoices.json')
  if (!data) return res.json({ results: [] })

  let results = data as Array<Record<string, string | number>>
  const { vendor, site, invoiceNum, workOrder } = req.query
  if (vendor) results = results.filter((inv) => inv.vendor === vendor)
  if (site) results = results.filter((inv) => inv.siteId === site)
  if (invoiceNum) results = results.filter((inv) => String(inv.invoiceNum).includes(String(invoiceNum)))
  if (workOrder) results = results.filter((inv) => inv.workOrder === workOrder)

  res.json({ results })
})

app.listen(PORT, () => {
  console.log(`API server running on http://localhost:${PORT}`)
})

export default app
