import { Routes, Route, Navigate, useLocation } from 'react-router-dom'
import Layout from './components/Layout'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'
import Companies from './pages/Companies'
import Suppliers from './pages/Suppliers'
import Tenders from './pages/Tenders'
import TenderDetail from './pages/TenderDetail'
import Calendar from './pages/Calendar'
import Analytics from './pages/Analytics'
import Assistant from './pages/Assistant'
import Awards from './pages/Awards'
import Search from './pages/Search'
import Directory from './pages/Directory'
import DocumentVault from './pages/DocumentVault'
import Scan from './pages/Scan'
import Logistics from './pages/Logistics'
import DraftReport from './pages/DraftReport'
import Landing from './pages/Landing'
import Signup from './pages/Signup'
import PriceMemory from './pages/PriceMemory'
import Discovery from './pages/Discovery'
import Providers from './pages/Providers'
import Billing from './pages/Billing'

function RequireAuth({children}:{children:React.ReactNode}){
  const token = localStorage.getItem('tenderpro_token')
  const loc = useLocation()
  if(!token) return <Navigate to="/login" state={{from: loc}} replace />
  return <>{children}</>
}

export default function App(){
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/login" element={<Login />} />
      <Route path="/signup" element={<Signup />} />
      <Route element={<RequireAuth><Layout /></RequireAuth>}>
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
      </Route>
      <Route path="*" element={<Navigate to="/dashboard" />} />
    </Routes>
  )
}
