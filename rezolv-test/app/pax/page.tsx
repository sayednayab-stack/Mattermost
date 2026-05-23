'use client'
import { useState } from 'react'
import { useRouter } from 'next/navigation'
import api from '@/lib/api'

export default function PaxLoginPage() {
  const router = useRouter()
  const [pnr, setPnr] = useState('')
  const [firstName, setFirstName] = useState('')
  const [lastName, setLastName] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [checks, setChecks] = useState<string[]>([])

  const handleLogin = async () => {
    setLoading(true)
    setError('')
    setChecks([])
    try {
      const res = await api.post('/api/pax/login', {
        pnr: pnr.toUpperCase(),
        first_name: firstName,
        last_name: lastName
      })

      const msgs = [
        `PNR ${pnr.toUpperCase()} found`,
        `Name ${firstName} ${lastName} matches`,
        `Active disruption found`,
        `Session created`
      ]
      for (let i = 0; i < msgs.length; i++) {
        await new Promise(r => setTimeout(r, 500))
        setChecks(prev => [...prev, msgs[i]])
      }

      await new Promise(r => setTimeout(r, 600))
      const session = {
        session_id: res.data.session_id,
        pnr: res.data.pnr,
        flight: res.data.flight,
        event_id: res.data.event_id,
        channel_id: res.data.mattermost_channel_id,
        first_name: res.data.first_name,
        last_name: res.data.last_name,
        expires_at: res.data.expires_at,
        status: res.data.status,
      }
      localStorage.setItem('pax_token', res.data.pax_token)
      localStorage.setItem('pax_session', JSON.stringify(session))
      router.push('/pax/home')
    } catch (err: any) {
      const status = err.response?.status
      if (status === 401) setError('PNR or name does not match our records')
      else if (status === 403) setError(err.response?.data?.message || 'Access denied')
      else setError('Something went wrong')
      setLoading(false)
    }
  }

  if (loading && checks.length > 0) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gray-950">
        <div className="bg-gray-900 p-8 rounded-lg w-full max-w-sm border border-gray-800">
          <h2 className="text-white text-lg font-semibold mb-6">
            Checking your booking...
          </h2>
          <div className="space-y-3">
            {checks.map((c, i) => (
              <div key={i} className="flex items-center gap-3 text-sm text-gray-300">
                <span className="text-green-400">✓</span> {c}
              </div>
            ))}
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-gray-950">
      <div className="bg-gray-900 p-8 rounded-lg w-full max-w-sm border border-gray-800">
        <h1 className="text-white text-xl font-bold mb-1">Rezolv</h1>
        <p className="text-gray-400 text-sm mb-6">Passenger Support</p>

        {error && (
          <div className="bg-red-900/30 border border-red-700 text-red-400
                          text-sm p-3 rounded mb-4">
            {error}
          </div>
        )}

        <label className="text-gray-400 text-xs mb-1 block">
          Booking Reference (PNR)
        </label>
        <input
          id="pnr"
          name="pnr"
          placeholder="e.g. QKL7RM"
          value={pnr}
          onChange={e => setPnr(e.target.value.toUpperCase())}
          className="w-full bg-gray-800 border border-gray-700 text-white
                     rounded p-3 mb-3 text-sm font-mono tracking-widest outline-none"
          maxLength={6}
        />

        <label className="text-gray-400 text-xs mb-1 block">First name</label>
        <input
          id="firstName"
          name="firstName"
          placeholder="As on your ticket"
          value={firstName}
          onChange={e => setFirstName(e.target.value)}
          className="w-full bg-gray-800 border border-gray-700 text-white
                     rounded p-3 mb-3 text-sm outline-none"
        />

        <label className="text-gray-400 text-xs mb-1 block">Last name</label>
        <input
          id="lastName"
          name="lastName"
          placeholder="As on your ticket"
          value={lastName}
          onChange={e => setLastName(e.target.value)}
          className="w-full bg-gray-800 border border-gray-700 text-white
                     rounded p-3 mb-3 text-sm outline-none"
        />

        <label className="text-gray-400 text-xs mb-1 block">
          OTP — optional
        </label>
        <input
          placeholder="6-digit code"
          className="w-full bg-gray-800 border border-gray-700 text-white
                     rounded p-3 mb-4 text-sm font-mono outline-none"
          maxLength={6}
        />

        <p className="text-gray-600 text-xs mb-3">
          Try: QKL7RM · Amit · Mehta
        </p>

        <button
          onClick={handleLogin}
          disabled={loading}
          className="w-full bg-yellow-600 hover:bg-yellow-500 text-black
                     font-semibold rounded p-3 text-sm disabled:opacity-50"
        >
          {loading ? 'Checking...' : 'Access my booking'}
        </button>

        <div className="text-center mt-4">
          <a href="/login" className="text-gray-500 text-xs hover:text-gray-400">
            Staff login
          </a>
        </div>
      </div>
    </div>
  )
}
