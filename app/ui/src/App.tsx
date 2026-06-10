// Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
// SPDX-License-Identifier: MIT-0

import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import Layout from './components/Layout'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'
import InvoiceDetail from './pages/InvoiceDetail'
import SideBySide from './pages/SideBySide'
import AISimilarity from './pages/AISimilarity'
import PipelineAdmin from './pages/PipelineAdmin'
import ManualReviewQueue from './pages/ManualReviewQueue'
import ExceptionDetail from './pages/ExceptionDetail'
import HistoricalSearch from './pages/HistoricalSearch'
import ChatQuery from './pages/ChatQuery'
import Upload from './pages/Upload'
import IngestLog from './pages/IngestLog'
import { useAuth } from './hooks/useAuth'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
      throwOnError: false,
    },
  },
})

function App() {
  const { authenticated, login, logout } = useAuth()

  if (!authenticated) {
    return <Login onLogin={login} />
  }

  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route element={<Layout onLogout={logout} />}>
            <Route path="/" element={<Navigate to="/dashboard" replace />} />
            <Route path="/dashboard" element={<Dashboard />} />
            <Route path="/invoice/:id" element={<InvoiceDetail />} />
            <Route path="/compare/:id1/:id2" element={<SideBySide />} />
            <Route path="/ai-similarity/:id1/:id2" element={<AISimilarity />} />
            <Route path="/admin" element={<PipelineAdmin />} />
            <Route path="/admin/upload" element={<Upload />} />
            <Route path="/admin/ingest-log" element={<IngestLog />} />
            <Route path="/admin/review" element={<ManualReviewQueue />} />
            <Route path="/admin/review/:id" element={<ExceptionDetail />} />
            <Route path="/search" element={<HistoricalSearch />} />
            <Route path="/query" element={<ChatQuery />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  )
}

export default App
