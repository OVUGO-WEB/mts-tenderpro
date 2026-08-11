import { Component, lazy, Suspense } from 'react'
import { Routes, Route, Navigate, useLocation } from 'react-router-dom'
import Layout from './components/Layout'

// Eagerly loaded (critical path)
import Login from './pages/Login'
import Landing from './pages/Landing'
import Signup from './pages/Signup'

// Lazy-loaded (code-splitting for smaller initial bundle)
const Dashboard = lazy(() => import('./pages/Dashboard'))
const Companies = lazy(() => import('./pages/Companies'))
const Suppliers = lazy(() => import('./pages/Suppliers'))
const Tenders = lazy(() => import('./pages/Tenders'))
const TenderDetail = lazy(() => import('./pages/TenderDetail'))
const Calendar = lazy(() => import('./pages/Calendar'))
const Analytics = lazy(() => import('./pages/Analytics'))
const Assistant = lazy(() => import('./pages/Assistant'))
const Awards = lazy(() => import('./pages/Awards'))
const Search = lazy(() => import('./pages/Search'))
const Directory = lazy(() => import('./pages/Directory'))
const DocumentVault = lazy(() => import('./pages/DocumentVault'))
const Scan = lazy(() => import('./pages/Scan'))
const Logistics = lazy(() => import('./pages/Logistics'))
const DraftReport = lazy(() => import('./pages/DraftReport'))
const PriceMemory = lazy(() => import('./pages/PriceMemory'))
const Discovery = lazy(() => import('./pages/Discovery'))
const Providers = lazy(() => import('./pages/Providers'))
const Billing = lazy(() => import('./pages/Billing'))

class ErrorBoundary extends Component<any, {error: Error | null}> {
  state = { error: null as Error | null }
  static getDerivedStateFromError(error: Error) { return { error } }
  render() {
    if (this.state.error) {
      return (
        <div className="min-h-screen grid place-items-center p-6 bg-slate-50">
          <div className="max-w-md text-center">
            <div className="w-16 h-16 rounded-full bg-red-100 grid place-items-center mx-auto mb-4">
              <span className="text-red-600 text-2xl">!</span>
            </div>
            <h1 className="text-lg font-bold text-slate-900">Something went wrong</h1>
            <p className="text-sm text-slate-500 mt-2">An unexpected error occurred. Please reload the page.</p>
            <button onClick={() => { this.setState({ error: null }); window.location.reload() }}
              className="mt-4 bg-navy-700 text-white rounded-xl px-4 py-2 text-sm font-bold hover:bg-navy-800">
              Reload
            </button>
          </div>
        </div>
      )
    }
    return this.props.children
  }
}

function RequireAuth({children}:{children:React.ReactNode}){
  const token = localStorage.getItem('tenderpro_token')
  const loc = useLocation()
  if(!token) return <Navigate to="/login" state={{from: loc}} replace />
  return <>{children}</>
}

export default function App(){
  return (
    <ErrorBoundary>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/login" element={<Login />} />
        <Route path="/signup" element={<Signup />} />
        <Route element={<RequireAuth><Layout /></RequireAuth>}>
          <Suspense fallback={<div className="p-10 text-center text-sm text-slate-400">Loading…</div>}>
            <Routes>
              <Route path="/dashboard" element={<Dashboard />} />
              <Route path="/companies" element={<Companies />} />
              <Route path="/suppliers" element={<Suppliers />} />
              <Route path="/calendar" element={<Calendar />} />
              <Route path="/analytics" element={<Analytics />} />
              <Route path="/assistant" element={<Assistant />} />
              <Route path="/awards" element={<Awards />} />
              <Route path="/search" element={<Search />} />
              <Route path="/directory" element={<Directory />} />
              <Route path="/vault" element={<DocumentVault />} />
              <Route path="/documents" element={<DocumentVault />} />
              <Route path="/scan" element={<Scan />} />
              <Route path="/logistics" element={<Logistics />} />
              <Route path="/prices" element={<PriceMemory />} />
              <Route path="/discovery" element={<Discovery />} />
              <Route path="/providers" element={<Providers />} />
              <Route path="/billing" element={<Billing />} />
              <Route path="/tenders" element={<Tenders />} />
              <Route path="/tenders/:id" element={<TenderDetail />} />
              <Route path="/tenders/:id/draft-report" element={<DraftReport />} />
            </Routes>
          </Suspense>
        </Route>
        <Route path="*" element={<Navigate to="/dashboard" />} />
      </Routes>
    </ErrorBoundary>
  )
}
