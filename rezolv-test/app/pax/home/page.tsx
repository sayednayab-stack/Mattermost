'use client'
import { useState, useEffect } from 'react'
import { useRouter } from 'next/navigation'
import api from '@/lib/api'

export default function PaxHomePage() {
  const router = useRouter()
  const [session, setSession] = useState<any>(null)
  const [flight, setFlight] = useState<any>(null)

  useEffect(() => {
    const token = localStorage.getItem('pax_token')
    if (!token) { router.push('/pax'); return }
    const s = localStorage.getItem('pax_session')
    if (!s) { router.push('/pax'); return }
    const parsed = JSON.parse(s)
    setSession(parsed)
    loadFlight(parsed.session_id)
  }, [])

  const loadFlight = async (sessionId: string) => {
    try {
      const res = await api.get(`/api/pax/flight?session_id=${sessionId}`)
      setFlight(res.data)
    } catch { router.push('/pax') }
  }

  const logout = () => {
    localStorage.removeItem('pax_token')
    localStorage.removeItem('pax_session')
    router.push('/pax')
  }

  return (
    <div className="min-h-screen bg-gray-950 text-white p-4 max-w-md mx-auto">

      {/* Header */}
      <div className="flex items-center justify-between mb-4">
        <div>
          <span className="font-bold text-yellow-500 text-lg">Rezolv</span>
          <span className="text-gray-400 text-sm ml-2">Passenger Support</span>
        </div>
        {session && (
          <span className="text-xs font-mono text-gray-500">
            {session.pnr}
          </span>
        )}
      </div>

      {/* Disruption banner */}
      <div className="bg-red-900/20 border border-red-800 rounded-lg p-3 mb-4 text-sm">
        <div className="text-red-400 font-semibold mb-1">
          ⚠️ Flight {session?.flight} Cancelled
        </div>
        <div className="text-gray-400 text-xs">
          Severe weather at London Heathrow. Support has been arranged.
        </div>
      </div>

      {/* Flight card */}
      {flight && (
        <div className="bg-gray-900 border border-gray-800 rounded-lg p-4 mb-4">
          <div className="flex items-center gap-4 mb-3">
            <div>
              <div className="text-2xl font-bold">{flight.origin}</div>
              <div className="text-xs text-gray-500">{flight.origin_city}</div>
            </div>
            <div className="flex-1 text-center text-xs text-gray-500">
              ✈ {flight.flight_number}
            </div>
            <div className="text-right">
              <div className="text-2xl font-bold">{flight.destination}</div>
              <div className="text-xs text-gray-500">{flight.destination_city}</div>
            </div>
          </div>
          <div className="flex gap-2 flex-wrap">
            <span className="bg-red-900/30 text-red-400 text-xs px-2 py-1 rounded">
              Cancelled
            </span>
            <span className="bg-gray-800 text-gray-400 text-xs px-2 py-1 rounded">
              {flight.seat} · {flight.cabin}
            </span>
          </div>
        </div>
      )}

      {/* Arrangements */}
      <div className="bg-gray-900 border border-gray-800 rounded-lg overflow-hidden mb-4">
        <div className="text-xs text-gray-500 px-4 py-2 border-b border-gray-800
                        font-mono uppercase tracking-wider">
          Your arrangements
        </div>

        {[
          { icon: '🏨', title: 'Hotel', sub: 'Novotel Dubai Al Barsha', status: 'Confirmed', color: 'text-green-400' },
          { icon: '🚌', title: 'Transfer bus', sub: 'Gate D7 · 15:30', status: 'Ready', color: 'text-green-400' },
          { icon: '✈️', title: 'Rebooking', sub: 'QR716 · Tomorrow 09:15', status: 'Confirm?', color: 'text-yellow-400' },
          { icon: '🎫', title: 'Meal voucher', sub: 'Collect at hotel', status: 'Pending', color: 'text-gray-400' },
        ].map((item, i) => (
          <div key={i} className="flex items-center gap-3 px-4 py-3
                                   border-b border-gray-800 last:border-0">
            <span className="text-xl">{item.icon}</span>
            <div className="flex-1">
              <div className="text-sm font-medium">{item.title}</div>
              <div className="text-xs text-gray-500">{item.sub}</div>
            </div>
            <span className={`text-xs font-medium ${item.color}`}>
              {item.status}
            </span>
          </div>
        ))}
      </div>

      {/* Actions */}
      <button
        onClick={() => router.push('/pax/chat')}
        className="w-full bg-yellow-600 hover:bg-yellow-500 text-black
                   font-semibold rounded-lg p-3 text-sm mb-3"
      >
        💬 Chat with support
      </button>

      <button
        onClick={logout}
        className="w-full bg-transparent border border-gray-700 text-gray-400
                   hover:text-gray-300 rounded-lg p-3 text-sm"
      >
        Sign out
      </button>
    </div>
  )
}
