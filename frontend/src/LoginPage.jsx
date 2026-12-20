import { useState } from 'react'

export default function LoginPage({ onLogin }) {
  const [step, setStep] = useState('login') // 'login' | 'otp'
  const [form, setForm] = useState({ user_id: 'user_001', password: '', device_id: 'device_abc', location: 'Kolkata' })
  const [otp, setOtp] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [riskInfo, setRiskInfo] = useState(null)

  const set = (k, v) => setForm(f => ({ ...f, [k]: v }))

  const submitLogin = async (e) => {
    e.preventDefault()
    setLoading(true)
    setError('')
    try {
      const res = await fetch('/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify(form),
      })
      const data = await res.json()
      if (!res.ok) { setError(data.error || 'Login failed'); return }

      if (data.status === 'otp_required') {
        setRiskInfo(data)
        setStep('otp')
      } else {
        onLogin(data.user_id)
      }
    } catch {
      setError('Cannot reach server.')
    } finally {
      setLoading(false)
    }
  }

  const submitOtp = async (e) => {
    e.preventDefault()
    setLoading(true)
    setError('')
    try {
      const res = await fetch('/api/auth/verify-otp', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({ user_id: form.user_id, otp }),
      })
      const data = await res.json()
      if (!res.ok) { setError(data.error || 'OTP verification failed'); return }
      onLogin(data.user_id)
    } catch {
      setError('Cannot reach server.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-gray-50">
      <div className="w-full max-w-sm bg-white border border-gray-200 rounded-xl p-8 shadow-sm">
        <div className="mb-6">
          <h1 className="text-xl font-bold text-gray-900">Sentinel</h1>
          <p className="text-sm text-gray-500 mt-1">
            {step === 'login' ? 'Sign in to your account' : 'Verify your identity'}
          </p>
        </div>

        {step === 'login' ? (
          <form onSubmit={submitLogin} className="flex flex-col gap-4">
            <div>
              <label className="text-xs text-gray-500 block mb-1">User ID</label>
              <select
                value={form.user_id}
                onChange={e => set('user_id', e.target.value)}
                className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-green-800"
              >
                <option value="user_001">user_001 (Arjun)</option>
                <option value="user_002">user_002 (Priya)</option>
                <option value="user_003">user_003 (Rahul)</option>
              </select>
            </div>
            <div>
              <label className="text-xs text-gray-500 block mb-1">Password</label>
              <input
                type="password" required
                value={form.password}
                onChange={e => set('password', e.target.value)}
                placeholder="demo123"
                className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-green-800"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-xs text-gray-500 block mb-1">Device ID</label>
                <input
                  type="text"
                  value={form.device_id}
                  onChange={e => set('device_id', e.target.value)}
                  className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-green-800"
                />
              </div>
              <div>
                <label className="text-xs text-gray-500 block mb-1">Location</label>
                <input
                  type="text"
                  value={form.location}
                  onChange={e => set('location', e.target.value)}
                  className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-green-800"
                />
              </div>
            </div>
            {error && <p className="text-xs text-red-600">{error}</p>}
            <button
              type="submit" disabled={loading}
              className="w-full py-2.5 rounded bg-green-800 hover:bg-green-900 disabled:opacity-50 text-white font-semibold text-sm"
            >
              {loading ? 'Checking...' : 'Sign In'}
            </button>
            <p className="text-xs text-gray-400 text-center">Demo password: <span className="font-mono">demo123</span></p>
          </form>
        ) : (
          <form onSubmit={submitOtp} className="flex flex-col gap-4">
            <div className="rounded bg-yellow-50 border border-yellow-200 p-3 text-xs text-yellow-800">
              <strong>High-risk login detected</strong> (score: {riskInfo?.login_risk}/100)
              <br />OTP sent to your hardware token. <strong>Expires in 30 seconds.</strong>
            </div>
            <div>
              <label className="text-xs text-gray-500 block mb-1">Enter OTP</label>
              <input
                type="text" required maxLength={6} pattern="\d{6}"
                value={otp}
                onChange={e => setOtp(e.target.value)}
                placeholder="6-digit code"
                className="w-full border border-gray-300 rounded px-3 py-2 text-sm font-mono tracking-widest focus:outline-none focus:ring-1 focus:ring-green-800"
              />
            </div>
            {error && <p className="text-xs text-red-600">{error}</p>}
            <button
              type="submit" disabled={loading}
              className="w-full py-2.5 rounded bg-green-800 hover:bg-green-900 disabled:opacity-50 text-white font-semibold text-sm"
            >
              {loading ? 'Verifying...' : 'Verify OTP'}
            </button>
            <button type="button" onClick={() => { setStep('login'); setError('') }}
              className="text-xs text-gray-500 hover:underline text-center"
            >
              Back to login
            </button>
          </form>
        )}
      </div>
    </div>
  )
}
