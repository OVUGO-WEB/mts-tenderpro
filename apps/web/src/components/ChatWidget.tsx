import { useState, useEffect, useRef, useCallback } from 'react'
import { MessageSquare, X, Send, Phone, Wifi, WifiOff } from 'lucide-react'
import api from '../lib/api'

interface Message {
  id: string
  role: 'user' | 'assistant'
  content: string
  sources?: { label: string; page?: number; section?: string }[]
  confidence?: number
  timestamp: number
}

const STORAGE_KEY = 'tenderpro_chat_thread'
const PHONE_FALLBACK = '+264 81 692 8097'

const QUICK_SUGGESTIONS = [
  'Show my active tenders',
  'What deadlines are this week?',
  'How is our win rate?',
  'Which suppliers are verified?',
]

function loadThread(): Message[] {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY)
    return raw ? JSON.parse(raw) : []
  } catch {
    return []
  }
}

function saveThread(messages: Message[]) {
  sessionStorage.setItem(STORAGE_KEY, JSON.stringify(messages))
}

export default function ChatWidget() {
  const [open, setOpen] = useState(false)
  const [messages, setMessages] = useState<Message[]>(loadThread)
  const [input, setInput] = useState('')
  const [streaming, setStreaming] = useState(false)
  const [online, setOnline] = useState(navigator.onLine)
  const scrollRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    const onOnline = () => setOnline(true)
    const onOffline = () => setOnline(false)
    window.addEventListener('online', onOnline)
    window.addEventListener('offline', onOffline)
    return () => {
      window.removeEventListener('online', onOnline)
      window.removeEventListener('offline', onOffline)
    }
  }, [])

  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if (e.shiftKey && e.key === '/') {
        e.preventDefault()
        setOpen(prev => !prev)
      }
      if (e.key === 'Escape' && open) setOpen(false)
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [open])

  useEffect(() => {
    saveThread(messages)
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight
    }
  }, [messages])

  const sendMessage = useCallback(async (text: string) => {
    if (!text.trim() || streaming) return

    const userMsg: Message = {
      id: crypto.randomUUID(),
      role: 'user',
      content: text.trim(),
      timestamp: Date.now(),
    }

    setMessages(prev => [...prev, userMsg])
    setInput('')
    setStreaming(true)

    const assistantMsg: Message = {
      id: crypto.randomUUID(),
      role: 'assistant',
      content: '',
      timestamp: Date.now(),
      confidence: 0.85,
      sources: [],
    }

    setMessages(prev => [...prev, assistantMsg])

    try {
      const token = localStorage.getItem('tenderpro_token')
      const resp = await fetch('/api/v1/assistant/chat', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': token ? `Bearer ${token}` : '',
        },
        body: JSON.stringify({ message: text }),
      })

      if (!resp.ok || !resp.body) throw new Error('Network error')

      const reader = resp.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''

      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })

        const lines = buffer.split('\n')
        buffer = lines.pop() || ''

        for (const line of lines) {
          if (!line.trim()) continue
          try {
            const chunk = JSON.parse(line)
            setMessages(prev =>
              prev.map(m =>
                m.id === assistantMsg.id
                  ? {
                      ...m,
                      content: m.content + (chunk.delta || ''),
                      confidence: chunk.confidence ?? m.confidence,
                      sources: chunk.sources ?? m.sources,
                    }
                  : m
              )
            )
          } catch { /* skip malformed */ }
        }
      }
    } catch {
      setMessages(prev =>
        prev.map(m =>
          m.id === assistantMsg.id
            ? {
                ...m,
                content: `I'm having trouble connecting. For immediate assistance, please call **${PHONE_FALLBACK}**.`,
                confidence: 0,
              }
            : m
        )
      )
    } finally {
      setStreaming(false)
    }
  }, [streaming])

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    sendMessage(input)
  }

  return (
    <>
      {/* Chat bubble */}
      {!open && (
        <button
          onClick={() => { setOpen(true); setTimeout(() => inputRef.current?.focus(), 250) }}
          className="fixed bottom-6 right-6 z-50 w-14 h-14 rounded-full bg-navy-700 text-white shadow-lg hover:shadow-xl hover:scale-105 active:scale-95 flex items-center justify-center chat-bubble-enter"
          aria-label="Open chat (Shift + /)"
        >
          <MessageSquare size={22} strokeWidth={2} />
        </button>
      )}

      {/* Chat panel */}
      {open && (
        <div className="fixed bottom-6 right-6 z-50 w-[380px] max-h-[520px] flex flex-col bg-white rounded-2xl shadow-2xl border border-slate-200/60 overflow-hidden chat-panel-enter">
          {/* Header */}
          <div className="flex items-center justify-between px-4 py-3 bg-navy-700 text-white shrink-0">
            <div className="flex items-center gap-2.5">
              <div className="w-2 h-2 rounded-full bg-emerald-400" />
              <span className="font-semibold text-sm">TenderPro AI</span>
              {!online && <span className="text-[10px] font-bold bg-amber-500/20 text-amber-300 px-1.5 py-0.5 rounded-full uppercase tracking-wide">Offline</span>}
            </div>
            <button
              onClick={() => setOpen(false)}
              className="w-7 h-7 rounded-full hover:bg-white/15 flex items-center justify-center transition-colors"
              aria-label="Close chat"
            >
              <X size={16} />
            </button>
          </div>

          {/* Offline banner */}
          {!online && (
            <div className="flex items-center gap-2 px-4 py-2 bg-amber-50 border-b border-amber-100 text-amber-800 text-xs shrink-0">
              <WifiOff size={13} />
              <span>You're offline. </span>
              <a href={`tel:${PHONE_FALLBACK.replace(/\s/g, '')}`} className="font-semibold underline">Call {PHONE_FALLBACK}</a>
            </div>
          )}

          {/* Messages */}
          <div ref={scrollRef} className="flex-1 overflow-y-auto px-4 py-3 space-y-3 min-h-0">
            {messages.length === 0 && (
              <div className="text-center py-6 space-y-4">
                <p className="text-sm text-slate-500 font-medium">How can I help you today?</p>
                <div className="flex flex-wrap gap-1.5 justify-center">
                  {QUICK_SUGGESTIONS.map(s => (
                    <button
                      key={s}
                      onClick={() => sendMessage(s)}
                      className="px-3 py-1.5 text-xs font-medium border border-slate-200 rounded-full text-slate-600 hover:border-navy-700 hover:text-navy-700 hover:bg-navy-50 transition-colors"
                    >
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map(msg => (
              <div key={msg.id} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'} chat-msg-enter`}>
                <div className={`max-w-[85%] rounded-2xl px-3.5 py-2.5 text-sm leading-relaxed ${
                  msg.role === 'user'
                    ? 'bg-navy-700 text-white rounded-br-md'
                    : 'bg-slate-100 text-slate-800 rounded-bl-md'
                }`}>
                  <p className="whitespace-pre-wrap">{msg.content || '…'}</p>

                  {/* Low confidence fallback */}
                  {msg.role === 'assistant' && msg.confidence !== undefined && msg.confidence < 0.5 && (
                    <div className="mt-2 pt-2 border-t border-slate-200/60">
                      <a
                        href={`tel:${PHONE_FALLBACK.replace(/\s/g, '')}`}
                        className="flex items-center gap-1.5 text-xs font-semibold text-amber-700 hover:text-amber-900"
                      >
                        <Phone size={12} />
                        Call {PHONE_FALLBACK} for accurate help
                      </a>
                    </div>
                  )}

                  {/* Sources */}
                  {msg.sources && msg.sources.length > 0 && (
                    <div className="mt-2 pt-2 border-t border-slate-200/60 space-y-0.5">
                      {msg.sources.map((s, i) => (
                        <p key={i} className="text-[10px] text-slate-500">
                          {s.label}{s.page ? ` · p.${s.page}` : ''}{s.section ? ` · ${s.section}` : ''}
                        </p>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))}

            {/* Typing indicator */}
            {streaming && !messages[messages.length - 1]?.content && (
              <div className="flex justify-start chat-msg-enter">
                <div className="bg-slate-100 rounded-2xl rounded-bl-md px-4 py-3 flex gap-1">
                  <span className="w-1.5 h-1.5 rounded-full bg-slate-400 typing-dot" />
                  <span className="w-1.5 h-1.5 rounded-full bg-slate-400 typing-dot" style={{ animationDelay: '0.15s' }} />
                  <span className="w-1.5 h-1.5 rounded-full bg-slate-400 typing-dot" style={{ animationDelay: '0.3s' }} />
                </div>
              </div>
            )}
          </div>

          {/* Input */}
          <form onSubmit={handleSubmit} className="flex items-center gap-2 px-3 py-3 border-t border-slate-100 shrink-0">
            <input
              ref={inputRef}
              type="text"
              value={input}
              onChange={e => setInput(e.target.value)}
              placeholder="Ask anything..."
              disabled={streaming}
              className="flex-1 text-sm bg-slate-50 border border-slate-200 rounded-full px-3.5 py-2 placeholder:text-slate-400 focus:outline-none focus:border-navy-700 focus:ring-2 focus:ring-navy-700/10 transition-all disabled:opacity-50"
            />
            <button
              type="submit"
              disabled={!input.trim() || streaming}
              className="w-9 h-9 rounded-full bg-navy-700 text-white flex items-center justify-center hover:bg-navy-600 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
              aria-label="Send message"
            >
              <Send size={15} />
            </button>
          </form>
        </div>
      )}
    </>
  )
}
