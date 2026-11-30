import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider, useAuth } from './auth/AuthContext'
import Layout from './components/Layout'
import { Spinner } from './components/ui'
import { MetaProvider } from './lib/MetaContext'
import Automations from './pages/Automations'
import Import from './pages/Import'
import Integrations from './pages/Integrations'
import LeadDetail from './pages/LeadDetail'
import Leads from './pages/Leads'
import Login from './pages/Login'
import Pipeline from './pages/Pipeline'
import Today from './pages/Today'

function Protected() {
  const { user, loading } = useAuth()
  if (loading) return <div className="px-6"><Spinner /></div>
  if (!user) return <Navigate to="/login" replace />
  return (
    <MetaProvider>
      <Layout />
    </MetaProvider>
  )
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route element={<Protected />}>
            <Route index element={<Today />} />
            <Route path="leads" element={<Leads />} />
            <Route path="leads/:id" element={<LeadDetail />} />
            <Route path="pipeline" element={<Pipeline />} />
            <Route path="import" element={<Import />} />
            <Route path="automations" element={<Automations />} />
            <Route path="integrations" element={<Integrations />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  )
}
