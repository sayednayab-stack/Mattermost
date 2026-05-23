'use client'
import { useState, useEffect, useRef } from 'react'
import { useRouter } from 'next/navigation'
import api from '@/lib/api'

export default function ChatPage() {
  const router = useRouter()
  const [channels, setChannels] = useState<any[]>([])
  const [activeChannel, setActiveChannel] = useState<any>(null)
  const [messages, setMessages] = useState<any[]>([])
  const [text, setText] = useState('')
  const [user, setUser] = useState<any>(null)
  const [sending, setSending] = useState(false)
  const messagesEndRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const stored = localStorage.getItem('user')
    if (!stored) { router.push('/login'); return }
    setUser(JSON.parse(stored))
    loadChannels()
  }, [])

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  const loadChannels = async () => {
    try {
      const res = await api.get('/api/channels')
      setChannels(res.data.channels)
      if (res.data.channels.length > 0) {
        selectChannel(res.data.channels[0])
      }
    } catch { router.push('/login') }
  }

  const selectChannel = async (channel: any) => {
    setActiveChannel(channel)
    try {
      const res = await api.get(`/api/messages/${channel.id}`)
      setMessages(res.data.messages)
    } catch {
      setMessages([])
    }
  }

  const sendMessage = async () => {
    if (!text.trim() || !activeChannel) return
    setSending(true)
    try {
      await api.post('/api/messages/send', {
        channel_id: activeChannel.id,
        message:    text,
        event_id:   activeChannel.event_id
      })
      setText('')
      const res = await api.get(`/api/messages/${activeChannel.id}`)
      setMessages(res.data.messages)
    } catch (err: any) {
      console.error('Send failed', err)
    } finally { setSending(false) }
  }

  const logout = () => {
    localStorage.clear()
    router.push('/login')
  }

  return (
    <div className="h-screen flex flex-col bg-gray-950 text-white">

      {/* Topbar */}
      <div className="h-12 bg-gray-900 border-b border-gray-800
                      flex items-center px-4 gap-4 flex-shrink-0">
        <span className="font-bold text-yellow-500">Rezolv</span>
        <span className="text-xs text-gray-400 font-mono">
          {user?.name} · {user?.role} · {user?.company}
        </span>
        <div className="ml-auto flex gap-3">
          {user?.role === 'REZOLV_OPS' && (
            <a href="/admin" className="text-xs text-gray-500 hover:text-gray-300">
              Admin
            </a>
          )}
          <button
            onClick={logout}
            className="text-xs text-gray-500 hover:text-gray-300"
          >
            Sign out
          </button>
        </div>
      </div>

      <div className="flex flex-1 overflow-hidden">

        {/* Sidebar */}
        <div className="w-60 bg-gray-900 border-r border-gray-800
                        flex flex-col flex-shrink-0 overflow-y-auto">
          <div className="p-3 text-xs text-gray-500 font-mono uppercase tracking-wider">
            Channels
          </div>
          {channels.map(ch => (
            <div
              key={ch.id}
              onClick={() => selectChannel(ch)}
              className={`px-3 py-2 cursor-pointer text-sm border-l-2 ${
                activeChannel?.id === ch.id
                  ? 'border-yellow-500 bg-gray-800 text-white'
                  : 'border-transparent text-gray-400 hover:bg-gray-800'
              }`}
            >
              <div className="font-medium">{ch.name}</div>
              <div className="text-xs text-gray-600 mt-0.5">{ch.type}</div>
              {ch.unread_count > 0 && (
                <span className="ml-2 bg-yellow-600 text-black text-xs
                                 rounded-full px-1.5 py-0.5 font-mono">
                  {ch.unread_count}
                </span>
              )}
            </div>
          ))}
        </div>

        {/* Chat area */}
        <div className="flex-1 flex flex-col overflow-hidden">

          {/* Chat header */}
          {activeChannel && (
            <div className="h-11 bg-gray-900 border-b border-gray-800
                            flex items-center px-4 text-sm text-gray-300
                            flex-shrink-0">
              <span className="font-medium">{activeChannel.name}</span>
              <span className="ml-3 text-gray-600 text-xs font-mono">
                {activeChannel.type}
              </span>
            </div>
          )}

          {/* Messages */}
          <div className="flex-1 overflow-y-auto p-4 space-y-3">
            {messages.map((m, i) => {
              const isMe = m.sender?.name === user?.name
              return (
                <div key={i} className={`flex ${isMe ? 'justify-end' : 'justify-start'}`}>
                  <div className={`max-w-lg ${isMe ? 'items-end' : 'items-start'} flex flex-col`}>
                    {!isMe && (
                      <div className="text-xs text-gray-500 mb-1 flex items-center gap-2">
                        <span className="font-medium text-gray-300">
                          {m.sender?.name}
                        </span>
                        <span className="text-gray-600">{m.sender?.role}</span>
                        {m.source === 'WHATSAPP' && (
                          <span className="text-green-400 text-xs">● WA</span>
                        )}
                        <span>{m.timestamp}</span>
                      </div>
                    )}
                    <div className={`px-3 py-2 rounded-lg text-sm leading-relaxed ${
                      isMe
                        ? 'bg-gray-700 text-white rounded-tr-sm'
                        : 'bg-gray-800 text-gray-200 rounded-tl-sm'
                    }`}>
                      {m.text}
                    </div>
                    {isMe && (
                      <div className="text-xs text-gray-600 mt-1">{m.timestamp} · ✓✓</div>
                    )}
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
              placeholder="Type a message... (Enter to send)"
              rows={1}
              className="flex-1 bg-gray-800 border border-gray-700 text-white
                         rounded p-2 text-sm resize-none outline-none"
            />
            <button
              onClick={sendMessage}
              disabled={sending || !text.trim()}
              className="bg-yellow-600 hover:bg-yellow-500 text-black
                         font-semibold px-4 rounded text-sm disabled:opacity-50"
            >
              Send
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
