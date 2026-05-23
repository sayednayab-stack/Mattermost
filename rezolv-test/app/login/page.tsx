'use client'
import { useState } from 'react'
import { useRouter } from 'next/navigation'
import api from '@/lib/api'

export default function LoginPage() {
  const router = useRouter()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const handleLogin = async () => {
    setLoading(true)
    setError('')
    try {
      const res = await api.post('/api/auth/login', { email, password })
      localStorage.setItem('access_token', res.data.access_token)
      localStorage.setItem('refresh_token', res.data.refresh_token)
      localStorage.setItem('user', JSON.stringify(res.data.user))
      router.push('/chat')
    } catch (err: any) {
      const status = err.response?.status
      if (status === 401) setError('Incorrect email or password')
      else if (status === 403) setError(err.response.data.message)
      else setError('Something went wrong')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-gray-950">
      <div className="bg-gray-900 p-8 rounded-lg w-full max-w-sm border border-gray-800">
        <h1 className="text-white text-xl font-bold mb-6">Rezolv — Staff Login</h1>

        {error && (
          <div className="bg-red-900/30 border border-red-700 text-red-400
                          text-sm p-3 rounded mb-4">
            {error}
          </div>
        )}

        <input
          id="email"
          name="email"
          type="email"
          placeholder="Email"
          value={email}
          onChange={e => setEmail(e.target.value)}
          className="w-full bg-gray-800 border border-gray-700 text-white
                     rounded p-3 mb-3 text-sm outline-none"
        />
        <input
          id="password"
          name="password"
          type="password"
          placeholder="Password"
          value={password}
          onChange={e => setPassword(e.target.value)}
          onKeyDown={e => e.key === 'Enter' && handleLogin()}
          className="w-full bg-gray-800 border border-gray-700 text-white
                     rounded p-3 mb-4 text-sm outline-none"
        />
        <button
          onClick={handleLogin}
          disabled={loading}
          className="w-full bg-yellow-600 hover:bg-yellow-500 text-black
                     font-semibold rounded p-3 text-sm disabled:opacity-50"
        >
          {loading ? 'Checking...' : 'Sign in'}
        </button>

        <div className="text-center mt-4">
          <a href="/pax" className="text-gray-500 text-xs hover:text-gray-400">
            Passenger? Click here
          </a>
        </div>
      </div>
    </div>
  )
}
