import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppLayout } from "./layouts/AppLayout";
import { AuditTrailPage } from "./pages/AuditTrailPage";
import { BenchmarkPage } from "./pages/BenchmarkPage";
import { CryptoSecurityPage } from "./pages/CryptoSecurityPage";
import { DocumentationPage } from "./pages/DocumentationPage";
import { HomePage } from "./pages/HomePage";
import { OverviewPage } from "./pages/OverviewPage";
import { PublicVerifyPage } from "./pages/PublicVerifyPage";
import { QrVerificationPage } from "./pages/QrVerificationPage";
import { RecordDetailPage } from "./pages/RecordDetailPage";
import { RecordsPage } from "./pages/RecordsPage";
import { RegistrationPage } from "./pages/RegistrationPage";
import { SettingsPage } from "./pages/SettingsPage";
import { TransfersPage } from "./pages/TransfersPage";
import { VerificationPage } from "./pages/VerificationPage";

export const App: React.FC = () => {
  return (
    <BrowserRouter>
      <Routes>
        {/* Full-bleed public landing page */}
        <Route path="/" element={<HomePage />} />

        {/* Standalone public QR verification route */}
        <Route path="/verify/:registryId" element={<PublicVerifyPage />} />

        {/* Main authenticated-style administrative console */}
        <Route element={<AppLayout />}>
          <Route path="/dashboard" element={<OverviewPage />} />
          <Route path="/register" element={<RegistrationPage />} />
          <Route path="/records" element={<RecordsPage />} />
          <Route path="/records/:registryId" element={<RecordDetailPage />} />
          <Route path="/transfers" element={<TransfersPage />} />
          <Route path="/verify" element={<VerificationPage />} />
          <Route path="/qr-verify" element={<QrVerificationPage />} />
          <Route path="/audit" element={<AuditTrailPage />} />
          <Route path="/crypto" element={<CryptoSecurityPage />} />
          <Route path="/benchmarks" element={<BenchmarkPage />} />
          <Route path="/docs" element={<DocumentationPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
};

export default App;
