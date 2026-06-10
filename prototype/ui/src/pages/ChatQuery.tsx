// Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
// SPDX-License-Identifier: MIT-0

import { useState, useRef, useEffect } from 'react'
import { Send, BrainCircuit, User, Loader2 } from 'lucide-react'

interface Message {
  id: number
  role: 'user' | 'assistant'
  content: string
  table?: { headers: string[]; rows: string[][] }
}

const suggestedQueries = [
  'Show me all flagged invoices for Subtech HVAC',
  'Why was invoice 7697 flagged?',
  "What's the pipeline health today?",
  'Show me Subtech HVAC billing history at BRED-1',
  'Draft a clarification email for the BRED-1 duplicates',
  'Are there any spending patterns for Subtech HVAC?',
]

// Simulated agent responses keyed by query pattern
function getAgentResponse(query: string): { content: string; table?: Message['table'] } {
  const q = query.toLowerCase()

  if (q.includes('flagged') && q.includes('subtech')) {
    return {
      content: 'Found **7 flagged invoices** for Subtech HVAC across 3 sites:',
      table: {
        headers: ['Invoice #', 'Site', 'Rule', 'Amount', 'AP Status', 'Error Condition'],
        rows: [
          ['6130', 'POOG-1001', '2', '$3,921.00', 'PENDING', 'Dup Work Order #86341'],
          ['6135', 'POOG-1001', '2', '$3,821.00', 'COMPLETE', 'Dup Work Order #86341'],
          ['7454', 'DENNYS-7802', '3', '$840.00', 'PENDING', 'Keyword: "Revised"'],
          ['7455', 'DENNYS-7802', '4', '$840.00', 'PENDING', 'Dup Date + Amount'],
          ['7456', 'DENNYS-7802', '4', '$840.00', 'COMPLETE', 'Dup Date + Amount'],
          ['7697', 'BRED-1', '5', '$1,975.00', 'PENDING', 'AI Similarity (92%)'],
          ['7698', 'BRED-1', '5', '$1,245.00', 'PENDING', 'AI Similarity (92%)'],
        ],
      },
    }
  }

  if (q.includes('7697') && (q.includes('why') || q.includes('flag'))) {
    return {
      content: `**Invoice #7697** was flagged by **Rule 5 — AI Similarity** with a **92% similarity score** against Invoice #7698.

Both invoices are from Subtech HVAC for site BRED-1 under Work Order #116165. The AI analysis found:

**Similarities:**
- Same complaint: Excessive water dripping from HVAC unit
- Same fix: New 70x30 metal secondary drain pan installed
- Same materials: 3/4" PVC pipe, 90/45 elbows, insulation
- Same result: Pan watertight, no active leaks

**Key Differences:**
- Service dates: 09/08/2025 vs 09/12/2025 (4 days apart)
- Labor hours: 7 hrs vs 4 hrs
- Total: $1,975.00 vs $1,245.00

**Recommendation:** These invoices describe the same repair. Recommend vendor clarification on why two separate service calls were needed.`,
    }
  }

  if (q.includes('pipeline') || q.includes('health')) {
    return {
      content: `**Pipeline Health — Today's Run (10/15/2025 06:00 AM)**

✅ **Status: OK**

| Metric | Count |
|---|---|
| Total Processed | 142 |
| Passed Quality Gate | 134 (94.4%) |
| Failed Quality Gate | 8 (5.6%) |
| In Manual Review | 3 |

**Failure Breakdown:**
- Unknown Vendor: 1 (SubTech HVAC Refrigeration → closest match: SUBTECH_HVAC at 85%)
- OCR Failed: 1 (scanned image below 30% confidence threshold)
- Missing Work Order: 1 (clean invoice, no WO# extractable)

**Detection Results:**
- 12 invoices flagged across all 3 engines
- 4 keyword matches (Rules 1 & 3)
- 6 duplicate data matches (Rules 2 & 4)
- 2 AI similarity matches (Rule 5)

Pipeline is operating within normal parameters. Failure rate (5.6%) is below the 10% alert threshold.`,
    }
  }

  if (q.includes('history') || q.includes('billing') && q.includes('bred')) {
    return {
      content: 'Here is Subtech HVAC\'s billing history at **BRED-1** over the last 60 days:',
      table: {
        headers: ['Invoice #', 'Date', 'Amount', 'AP Status', 'WO#', 'Description'],
        rows: [
          ['7698', '09/12/2025', '$1,245.00', 'PENDING', '116165', 'Drain pan replacement (flagged — 92% AI similarity)'],
          ['7697', '09/08/2025', '$1,975.00', 'PENDING', '116165', 'Drain pan replacement (flagged — 92% AI similarity)'],
          ['7301', '07/10/2025', '$1,120.00', 'PAID', '108342', 'Condenser cleaning and inspection'],
          ['7198', '06/28/2025', '$650.00', 'PAID', '106799', 'Thermostat calibration'],
        ],
      },
    }
  }

  if (q.includes('clarification') || q.includes('email') || q.includes('draft')) {
    return {
      content: `Here's a draft clarification email for the BRED-1 duplicates:

---

**Subject:** Clarification Requested — Invoice #7697 and #7698

Dear Subtech HVAC,

During our routine invoice review, our system flagged the following two invoices as potentially describing the same work:

- Invoice #7697 — 09/08/2025 — $1,975.00
- Invoice #7698 — 09/12/2025 — $1,245.00

Both invoices were submitted for site BRED-1 under Work Order #116165. Our analysis found a 92% similarity between the two invoice descriptions. Both describe installing a new 70x30 metal secondary drain pan, remaking the condensate drain, and insulating piping — with identical results (pan watertight, no active leaks).

Could you please clarify:
1. Were these two separate service visits, or does one replace the other?
2. If separate visits, what additional work was performed on the second visit?
3. Can you provide service logs or technician notes for each visit date?

We would appreciate a response within 5 business days.

Thank you,
[Your Name]
Invoice Review Team

---

You can copy this and edit before sending, or I can adjust the tone/details.`,
    }
  }

  if (q.includes('pattern') || q.includes('spending') || q.includes('trend')) {
    return {
      content: `**Spending Pattern Analysis — Subtech HVAC (last 90 days)**

**Summary:** 9 invoices totaling **$17,437.00** across 3 sites.

**By Site:**

**Flags Detected:**
- 🔴 **BRED-1:** 2 invoices (7697 & 7698) flagged for AI similarity — same repair billed twice across two visits 4 days apart. Combined: $3,220.
- 🟡 **POOG-1001:** 2 invoices (6130 & 6135) share Work Order #86341, 1 day apart, $100 difference. Likely duplicate submission.
- 🟡 **DENNYS-7802:** Invoice 7454 contains "Revised" keyword. Invoice 7455/7456 share same date + amount ($840).

**Observation:** 7 of 9 Subtech HVAC invoices were flagged — a **78% flag rate**. This vendor warrants closer scrutiny. Consider scheduling a vendor review meeting.`,
      table: {
        headers: ['Site', 'Invoices', 'Total', 'Avg per Invoice'],
        rows: [
          ['POOG-1001', '2', '$7,742.00', '$3,871.00'],
          ['BRED-1', '4', '$4,990.00', '$1,247.50'],
          ['DENNYS-7802', '3', '$2,520.00', '$840.00'],
        ],
      },
    }
  }

  // Default response for unrecognized queries
  return {
    content: `I can help you with invoice review queries. Here are some things I can do:

- **Search flagged invoices** — "Show me all flagged invoices for [vendor]"
- **Explain flags** — "Why was invoice [number] flagged?"
- **Pipeline health** — "What's the pipeline health today?"
- **Billing history** — "Show me [vendor] billing history at [site]"
- **Draft emails** — "Draft a clarification email for the [site] duplicates"
- **Spending analysis** — "Are there any spending patterns for [vendor]?"

Try one of the suggested queries below, or ask your own question about the invoice data.`,
  }
}

export default function ChatQuery() {
  const [messages, setMessages] = useState<Message[]>([
    {
      id: 0,
      role: 'assistant',
      content:
        "Welcome to the Invoice Query Engine. I can help you explore flagged invoices, understand why invoices were flagged, check pipeline health, search billing history, draft vendor emails, and analyze spending patterns.\n\nTry one of the suggested queries below, or type your own question.",
    },
  ])
  const [input, setInput] = useState('')
  const [isTyping, setIsTyping] = useState(false)
  const messagesEndRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  function handleSend(text?: string) {
    const query = (text || input).trim()
    if (!query || isTyping) return

    const userMsg: Message = { id: Date.now(), role: 'user', content: query }
    setMessages((prev) => [...prev, userMsg])
    setInput('')
    setIsTyping(true)

    // Simulate agent thinking delay
    setTimeout(() => {
      const response = getAgentResponse(query)
      const assistantMsg: Message = {
        id: Date.now() + 1,
        role: 'assistant',
        content: response.content,
        table: response.table,
      }
      setMessages((prev) => [...prev, assistantMsg])
      setIsTyping(false)
    }, 1200 + Math.random() * 800)
  }

  function renderMarkdown(text: string) {
    // Simple markdown rendering for bold and line breaks
    const lines = text.split('\n')
    return lines.map((line, i) => {
      if (line.startsWith('---')) {
        return <hr key={i} className="my-3 border-gray-200" />
      }
      if (line.startsWith('**') && line.endsWith('**') && !line.includes(':**')) {
        return (
          <p key={i} className="font-semibold text-gray-900 mt-3 mb-1">
            {line.replace(/\*\*/g, '')}
          </p>
        )
      }
      if (line.startsWith('- ')) {
        const content = line.slice(2)
        return (
          <li key={i} className="ml-4 list-disc">
            {renderInlineBold(content)}
          </li>
        )
      }
      if ((line.startsWith('|') && line.includes('|')) || /^\|[-| :]+\|$/.test(line.trim())) {
        return null // Tables rendered via the structured table property
      }
      if (line.trim() === '') {
        return <br key={i} />
      }
      return (
        <p key={i} className="leading-relaxed">
          {renderInlineBold(line)}
        </p>
      )
    })
  }

  function renderInlineBold(text: string) {
    const parts = text.split(/(\*\*[^*]+\*\*)/g)
    return parts.map((part, i) =>
      part.startsWith('**') && part.endsWith('**') ? (
        <strong key={i} className="font-semibold text-gray-900">
          {part.slice(2, -2)}
        </strong>
      ) : (
        <span key={i}>{part}</span>
      )
    )
  }

  return (
    <div className="flex flex-col h-[calc(100vh-7rem)]">
      {/* Header */}
      <div className="flex items-center gap-3 mb-4">
        <div className="flex items-center gap-2">
          <BrainCircuit className="h-6 w-6 text-purple-600" />
          <h1 className="text-2xl font-bold text-gray-900">Invoice Query Engine</h1>
        </div>
        <span className="inline-flex items-center gap-1 px-2.5 py-0.5 text-xs font-medium rounded-full bg-purple-100 text-purple-700">
          Optional — Powered by Strands Agent + Claude on Amazon Bedrock
        </span>
      </div>

      {/* Chat Messages */}
      <div className="flex-1 overflow-y-auto bg-white rounded-lg border border-gray-200 p-4 space-y-4">
        {messages.map((msg) => (
          <div
            key={msg.id}
            className={`flex gap-3 ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
          >
            {msg.role === 'assistant' && (
              <div className="w-8 h-8 rounded-full bg-purple-100 flex items-center justify-center shrink-0">
                <BrainCircuit className="h-4 w-4 text-purple-600" />
              </div>
            )}
            <div
              className={`max-w-[75%] rounded-lg px-4 py-3 text-sm ${
                msg.role === 'user'
                  ? 'bg-blue-600 text-white'
                  : 'bg-gray-50 text-gray-700 border border-gray-200'
              }`}
            >
              {msg.role === 'assistant' ? renderMarkdown(msg.content) : msg.content}

              {msg.table && (
                <div className="mt-3 overflow-x-auto">
                  <table className="min-w-full text-xs border border-gray-200 rounded">
                    <thead className="bg-gray-100">
                      <tr>
                        {msg.table.headers.map((h) => (
                          <th
                            key={h}
                            className="px-3 py-2 text-left font-medium text-gray-600 border-b border-gray-200"
                          >
                            {h}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {msg.table.rows.map((row, ri) => (
                        <tr key={ri} className="border-b border-gray-100 hover:bg-gray-50">
                          {row.map((cell, ci) => (
                            <td key={ci} className="px-3 py-2 text-gray-700">
                              {cell}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
            {msg.role === 'user' && (
              <div className="w-8 h-8 rounded-full bg-blue-100 flex items-center justify-center shrink-0">
                <User className="h-4 w-4 text-blue-600" />
              </div>
            )}
          </div>
        ))}

        {isTyping && (
          <div className="flex gap-3 justify-start">
            <div className="w-8 h-8 rounded-full bg-purple-100 flex items-center justify-center shrink-0">
              <BrainCircuit className="h-4 w-4 text-purple-600" />
            </div>
            <div className="bg-gray-50 border border-gray-200 rounded-lg px-4 py-3 text-sm text-gray-500 flex items-center gap-2">
              <Loader2 className="h-4 w-4 animate-spin" />
              Querying invoice data...
            </div>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      {/* Suggested Queries */}
      <div className="flex flex-wrap gap-2 mt-3">
        {suggestedQueries.map((sq) => (
          <button
            key={sq}
            type="button"
            onClick={() => handleSend(sq)}
            disabled={isTyping}
            className="px-3 py-1.5 text-xs bg-purple-50 text-purple-700 rounded-full border border-purple-200 hover:bg-purple-100 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {sq}
          </button>
        ))}
      </div>

      {/* Input */}
      <div className="flex items-center gap-3 mt-3">
        <input
          ref={inputRef}
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && handleSend()}
          placeholder="Ask a question about invoices, flags, pipeline health, or vendor billing..."
          className="flex-1 rounded-lg border border-gray-300 px-4 py-2.5 text-sm focus:border-purple-400 focus:ring-1 focus:ring-purple-400 focus:outline-none"
          disabled={isTyping}
        />
        <button
          type="button"
          onClick={() => handleSend()}
          disabled={!input.trim() || isTyping}
          className="inline-flex items-center gap-2 px-4 py-2.5 bg-purple-600 text-white text-sm font-medium rounded-lg hover:bg-purple-700 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
        >
          <Send className="h-4 w-4" />
          Send
        </button>
      </div>
    </div>
  )
}
