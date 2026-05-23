'use client'
import { useState, useEffect } from 'react'
import { useRouter } from 'next/navigation'
import api from '@/lib/api'

export default function AdminPage() {
  const router = useRouter()
  const [staff, setStaff] = useState<any[]>([])
  const [form, setForm] = useState({
    email: '', first_name: '', last_name: '', role: 'HOTEL', company: ''
  })
  const [msg, setMsg] = useState('')
  const [msgType, setMsgType] = useState<'success' | 'error'>('success')

  useEffect(() => {
    const user = JSON.parse(localStorage.getItem('user') || '{}')
    if (user.role !== 'REZOLV_OPS') { router.push('/chat'); return }
    loadStaff()
  }, [])

  const loadStaff = async () => {
    try {
      const res = await api.get('/api/staff/list')
      setStaff(Array.isArray(res.data) ? res.data : res.data.users || res.data.staff || res.data.results || [])
    } catch (err: any) {
      setMsg('Failed to load staff list')
      setMsgType('error')
    }
  }

  const createStaff = async () => {
    try {
      await api.post('/api/staff', form)
      setMsg('Account created. Welcome email sent.')
      setMsgType('success')
      setForm({ email: '', first_name: '', last_name: '', role: 'HOTEL', company: '' })
      loadStaff()
    } catch (err: any) {
      setMsg(err.response?.data?.message || 'Failed to create account')
      setMsgType('error')
    }
  }

  const deactivate = async (id: string) => {
    if (!confirm('Deactivate this account?')) return
    try {
      await api.delete(`/api/staff/${id}`)
      loadStaff()
    } catch (err: any) {
      setMsg(err.response?.data?.message || 'Failed to deactivate')
      setMsgType('error')
    }
  }

  return (
    <div className="min-h-screen bg-gray-950 text-white p-6">

      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-xl font-bold text-yellow-500">Rezolv Admin</h1>
          <p className="text-gray-400 text-sm">Staff management</p>
        </div>
        <button onClick={() => router.push('/chat')}
                className="text-sm text-gray-400 hover:text-white">
          ← Back to chat
        </button>
      </div>

      {/* Create form */}
      <div className="bg-gray-900 border border-gray-800 rounded-lg p-5 mb-6">
        <h2 className="text-sm font-semibold mb-4 text-gray-300">Add staff member</h2>

        {msg && (
          <div className={`text-sm mb-3 ${msgType === 'success' ? 'text-green-400' : 'text-red-400'}`}>
            {msg}
          </div>
        )}

        <div className="grid grid-cols-2 gap-3 mb-3">
          <input placeholder="Email" value={form.email}
            onChange={e => setForm({...form, email: e.target.value})}
            className="bg-gray-800 border border-gray-700 text-white
                       rounded p-2 text-sm outline-none" />
          <input placeholder="First name" value={form.first_name}
            onChange={e => setForm({...form, first_name: e.target.value})}
            className="bg-gray-800 border border-gray-700 text-white
                       rounded p-2 text-sm outline-none" />
          <input placeholder="Last name" value={form.last_name}
            onChange={e => setForm({...form, last_name: e.target.value})}
            className="bg-gray-800 border border-gray-700 text-white
                       rounded p-2 text-sm outline-none" />
          <input placeholder="Company" value={form.company}
            onChange={e => setForm({...form, company: e.target.value})}
            className="bg-gray-800 border border-gray-700 text-white
                       rounded p-2 text-sm outline-none" />
        </div>

        <select value={form.role}
          onChange={e => setForm({...form, role: e.target.value})}
          className="bg-gray-800 border border-gray-700 text-white
                     rounded p-2 text-sm outline-none mb-3 w-full">
          <option value="REZOLV_OPS">Rezolv Ops</option>
          <option value="AIRLINE_OCC">Airline OCC</option>
          <option value="HOTEL">Hotel</option>
          <option value="TRANSPORT">Transport</option>
          <option value="CREW">Crew</option>
        </select>

        <button onClick={createStaff}
          className="bg-yellow-600 hover:bg-yellow-500 text-black
                     font-semibold rounded px-4 py-2 text-sm">
          Create account + send invite
        </button>
      </div>

      {/* Staff table */}
      <div className="bg-gray-900 border border-gray-800 rounded-lg overflow-hidden">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-gray-800 text-gray-500 text-xs">
              <th className="text-left p-3 font-mono uppercase">Name</th>
              <th className="text-left p-3 font-mono uppercase">Email</th>
              <th className="text-left p-3 font-mono uppercase">Role</th>
              <th className="text-left p-3 font-mono uppercase">Company</th>
              <th className="text-left p-3 font-mono uppercase">Status</th>
              <th className="text-left p-3 font-mono uppercase">Action</th>
            </tr>
          </thead>
          <tbody>
            {staff.length === 0 && (
              <tr>
                <td colSpan={6} className="p-6 text-center text-gray-500 text-sm">
                  Loading staff list...
                </td>
              </tr>
            )}
            {staff.map((s: any) => (
              <tr key={s.id} className="border-b border-gray-800 hover:bg-gray-800/50">
                <td className="p-3">{s.first_name} {s.last_name}</td>
                <td className="p-3 text-gray-400">{s.email}</td>
                <td className="p-3">
                  <span className="bg-gray-800 text-gray-300 text-xs px-2 py-1 rounded">
                    {s.role}
                  </span>
                </td>
                <td className="p-3 text-gray-400">{s.company}</td>
                <td className="p-3">
                  <span className={`text-xs font-medium ${
                    s.status === 'ACTIVE'      ? 'text-green-400' :
                    s.status === 'PENDING'     ? 'text-yellow-400' :
                                                 'text-gray-500'
                  }`}>
                    ● {s.status}
                  </span>
                </td>
                <td className="p-3">
                  {s.status !== 'DEACTIVATED' && (
                    <button onClick={() => deactivate(s.id)}
                      className="text-xs text-red-400 hover:text-red-300">
                      Deactivate
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
