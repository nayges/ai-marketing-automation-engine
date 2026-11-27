import { useEffect, useState } from 'react'
import { Route, Routes } from 'react-router-dom'
import { api } from './api'
import { Layout } from './components/Layout'
import { Empty } from './components/ui'
import type { Meta } from './types'
import Approvals from './pages/Approvals'
import AssetDetail from './pages/AssetDetail'
import Audit from './pages/Audit'
import BrandRules from './pages/BrandRules'
import Calendar from './pages/Calendar'
import CampaignDetail from './pages/CampaignDetail'
import Campaigns from './pages/Campaigns'
import Dashboard from './pages/Dashboard'
import Evaluation from './pages/Evaluation'
import ExperimentDetail from './pages/ExperimentDetail'
import Experiments from './pages/Experiments'
import Metrics from './pages/Metrics'
import Segments from './pages/Segments'
import Settings from './pages/Settings'
import Utm from './pages/Utm'

export default function App() {
  const [meta, setMeta] = useState<Meta | null>(null)
  const [metaError, setMetaError] = useState('')
  useEffect(() => { api.meta().then(setMeta).catch((e) => setMetaError(e.message)) }, [])
  return (
    <Layout meta={meta} metaError={metaError}>
      <Routes>
        <Route path="/" element={<Dashboard />} />
        <Route path="/campaigns" element={<Campaigns meta={meta} />} />
        <Route path="/campaigns/:id" element={<CampaignDetail />} />
        <Route path="/assets/:id" element={<AssetDetail />} />
        <Route path="/approvals" element={<Approvals />} />
        <Route path="/calendar" element={<Calendar />} />
        <Route path="/experiments" element={<Experiments />} />
        <Route path="/experiments/:id" element={<ExperimentDetail />} />
        <Route path="/metrics" element={<Metrics />} />
        <Route path="/segments" element={<Segments meta={meta} />} />
        <Route path="/utm" element={<Utm meta={meta} />} />
        <Route path="/brand" element={<BrandRules />} />
        <Route path="/evaluation" element={<Evaluation />} />
        <Route path="/audit" element={<Audit />} />
        <Route path="/settings" element={<Settings meta={meta} />} />
        <Route path="*" element={<Empty title="Page not found" />} />
      </Routes>
    </Layout>
  )
}
