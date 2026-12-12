import { lazy, Suspense } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router'
import AppLayout from './layouts/AppLayout.jsx'
import AirportOverview from './pages/AirportOverview/AirportOverview.jsx'
import AirportStatistics from './pages/AirportStatistics.jsx'
import LiveRadar from './pages/LiveRadar/LiveRadar.jsx'

const WeatherIntelligence = lazy(() => import('./pages/WeatherIntelligence/WeatherIntelligence.jsx'))

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<AppLayout />}>
          <Route index element={<LiveRadar />} />
          <Route
            path="weather"
            element={(
              <Suspense fallback={<p role="status">Loading Weather Intelligence…</p>}>
                <WeatherIntelligence />
              </Suspense>
            )}
          />
          <Route path="overview" element={<AirportOverview />} />
          <Route path="statistics" element={<AirportStatistics />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
