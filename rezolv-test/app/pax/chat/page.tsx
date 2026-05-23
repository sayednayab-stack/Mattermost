'use client'
import { useState, useEffect, useRef } from 'react'
import { useRouter } from 'next/navigation'
import api from '@/lib/api'

export default function PaxChatPage() {
  const router = useRouter()
  const [messages, setMessages] = useState<any[]>([])
  const [text, setText] = useState('')
  const [session, setSession] = useState<any>(null)
  const messagesEndRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const token = localStorage.getItem('pax_token')
    if (!token) { router.push('/pax'); return }
    const s = localStorage.getItem('pax_session')
    if (!s) { router.push('/pax'); return }
    const parsed = JSON.parse(s)
    setSession(parsed)
    loadMessages(parsed.channel_id)
  }, [])

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  const loadMessages = async (channelId: string) => {
    try {
      const res = await api.get(`/api/messages/${channelId}`)
      setMessages(res.data.messages)
    } catch {
      setMessages([])
    }
  }

  const sendMessage = async () => {
    if (!text.trim() || !session) return
    try {
      await api.post('/api/messages/send', {
        channel_id: session.channel_id,
        message:    text,
        event_id:   session.event_id
      })
      setText('')
      loadMessages(session.channel_id)
    } catch (err: any) {
      console.error('Send failed', err)
    }
  }

  return (
    <div className="h-screen flex flex-col bg-gray-950 text-white max-w-md mx-auto">

      {/* Header */}
      <div className="h-12 bg-gray-900 border-b border-gray-800
                      flex items-center px-4 gap-3 flex-shrink-0">
        <button onClick={() => router.push('/pax/home')}
                className="text-gray-400 hover:text-white text-sm">
          ← Back
        </button>
        <div>
          <div className="text-sm font-medium">Rezolv Support</div>
          <div className="text-xs text-green-400">● Online</div>
        </div>
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto p-4 space-y-3">
        {messages.map((m, i) => {
          const isMe = m.sender?.type === 'PAX'
          return (
            <div key={i} className={`flex ${isMe ? 'justify-end' : 'justify-start'}`}>
              <div className="max-w-xs">
                {!isMe && (
                  <div className="text-xs text-gray-500 mb-1">
                    Rezolv Support
                  </div>
                )}
                <div className={`px-3 py-2 rounded-lg text-sm leading-relaxed ${
                  isMe
                    ? 'bg-gray-700 text-white rounded-tr-sm'
                    : 'bg-gray-800 text-gray-200 rounded-tl-sm'
                }`}>
                  {m.text}
                </div>
              </div>
            </div>
          )
        })}
        <div ref={messagesEndRef} />
      </div>

      {/* Composer */}
      <div className="border-t border-gray-800 p-3 flex gap-2 flex-shrink-0">
        <textarea
          value={text}
          onChange={e => setText(e.target.value)}
          onKeyDown={e => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault()
              sendMessage()
            }
          }}
          placeholder="Type your message..."
          rows={1}
          className="flex-1 bg-gray-800 border border-gray-700 text-white
                     rounded p-2 text-sm resize-none outline-none"
        />
        <button
          onClick={sendMessage}
          disabled={!text.trim()}
          className="bg-yellow-600 hover:bg-yellow-500 text-black font-semibold
                     px-4 rounded text-sm disabled:opacity-50"
        >
          Send
        </button>
      </div>
    </div>
  )
}
