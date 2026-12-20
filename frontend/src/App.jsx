import { useEffect, useState } from 'react'
import TransactionForm from './TransactionForm.jsx'
import Dashboard from './Dashboard.jsx'
import TokenWidget from './TokenWidget.jsx'
import LoginPage from './LoginPage.jsx'

export default function App() {
  const [userId, setUserId] = useState(null)
  const [users, setUsers] = useState([])
  const [refreshTick, setRefreshTick] = useState(0)

  useEffect(() => {
    if (userId) {
      fetch('/api/users').then(r => r.json()).then(setUsers).catch(() => {})
    }
  }, [userId])

  const triggerRefresh = () => setRefreshTick(t => t + 1)

  const handleLogout = async () => {
    await fetch('/api/auth/logout', { method: 'POST', credentials: 'include' })
    setUserId(null)
  }

  if (!userId) {
    return <LoginPage onLogin={setUserId} />
  }

  return (
    <div className="min-h-screen flex flex-col">
      {/* Top bar */}
      <header className="flex items-center justify-between px-6 py-3 border-b border-gray-200 bg-white">
        <span className="font-bold text-gray-900">Sentinel</span>
        <div className="flex items-center gap-4">
          <span className="text-xs text-gray-500">Signed in as <span className="font-mono">{userId}</span></span>
          <button onClick={handleLogout} className="text-xs text-red-600 hover:underline">Logout</button>
        </div>
      </header>

      <div className="flex flex-1 min-h-0">
        {/* Left sidebar */}
        <aside className="w-80 shrink-0 border-r border-gray-200 bg-white p-5 flex flex-col gap-5 overflow-y-auto">
          <TransactionForm users={users} onResult={triggerRefresh} />
          <TokenWidget onAction={triggerRefresh} />
        </aside>

        {/* Main dashboard */}
        <main className="flex-1 min-w-0 p-6">
          <Dashboard refreshTick={refreshTick} />
        </main>
      </div>
    </div>
  )
}
