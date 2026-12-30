import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { GovProtectedRoute } from "./components/GovProtectedRoute";
import { GovAuthProvider, useGovAuth } from "./context/GovAuthContext";
import { AppLayout } from "./layouts/AppLayout";
import { GovLayout } from "./layouts/GovLayout";
import { AuditTrailPage } from "./pages/AuditTrailPage";
import { BenchmarkPage } from "./pages/BenchmarkPage";
import { CryptoSecurityPage } from "./pages/CryptoSecurityPage";
import { GovLoginPage } from "./pages/GovLoginPage";
import { GuidedDemoPage } from "./pages/GuidedDemoPage";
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
import { AdminUsersPage } from "./pages/gov/AdminUsersPage";
import { CollectorDashboardPage } from "./pages/gov/CollectorDashboardPage";
import { DocumentManagementPage } from "./pages/gov/DocumentManagementPage";
import { GovAuditLogsPage } from "./pages/gov/GovAuditLogsPage";
import { GovChangePasswordPage } from "./pages/gov/GovChangePasswordPage";
import { GovProfileSettingsPage } from "./pages/gov/GovProfileSettingsPage";
import { MroDashboardPage } from "./pages/gov/MroDashboardPage";
import { NewPropertyPage } from "./pages/gov/NewPropertyPage";
import { NotificationsPage } from "./pages/gov/NotificationsPage";
import { PropertyDetailPage } from "./pages/gov/PropertyDetailPage";
import { PropertyRegistryPage } from "./pages/gov/PropertyRegistryPage";
import { ReportsAnalyticsPage } from "./pages/gov/ReportsAnalyticsPage";
import { StateHqDashboardPage } from "./pages/gov/StateHqDashboardPage";
import { VerificationWorkspacePage } from "./pages/gov/VerificationWorkspacePage";
import { VroDashboardPage } from "./pages/gov/VroDashboardPage";
import { getRoleDashboardPath } from "./services/govApi";

const GovIndexRedirect: React.FC = () => {
  const { user } = useGovAuth();
  return <Navigate to={getRoleDashboardPath(user?.role)} replace />;
};

export const App: React.FC = () => {
  return (
    <GovAuthProvider>
      <BrowserRouter>
        <Routes>
          {/* Full-bleed public landing page */}
          <Route path="/" element={<HomePage />} />

          {/* Enterprise multi-role government login (unchanged) */}
          <Route path="/login" element={<GovLoginPage />} />

          {/* Standalone public QR verification route */}
          <Route path="/verify/:registryId" element={<PublicVerifyPage />} />

          {/* Forced first-login password change */}
          <Route
            path="/gov/change-password"
            element={
              <GovProtectedRoute allowPasswordChangePending>
                <GovChangePasswordPage />
              </GovProtectedRoute>
            }
          />

          {/* Role-based, DB-authenticated government enterprise portal */}
          <Route
            path="/gov"
            element={
              <GovProtectedRoute>
                <GovLayout />
              </GovProtectedRoute>
            }
          >
            <Route index element={<GovIndexRedirect />} />
            <Route
              path="vro"
              element={
                <GovProtectedRoute allowedRoles={["VRO"]}>
                  <VroDashboardPage />
                </GovProtectedRoute>
              }
            />
            <Route
              path="mro"
              element={
                <GovProtectedRoute allowedRoles={["MRO"]}>
                  <MroDashboardPage />
                </GovProtectedRoute>
              }
            />
            <Route
              path="collector"
              element={
                <GovProtectedRoute allowedRoles={["DISTRICT_COLLECTOR"]}>
                  <CollectorDashboardPage />
                </GovProtectedRoute>
              }
            />
            <Route
              path="state-hq"
              element={
                <GovProtectedRoute allowedRoles={["STATE_HQ"]}>
                  <StateHqDashboardPage />
                </GovProtectedRoute>
              }
            />
            <Route path="registry" element={<PropertyRegistryPage />} />
            <Route
              path="register"
              element={
                <GovProtectedRoute allowedRoles={["VRO", "MRO"]}>
                  <NewPropertyPage />
                </GovProtectedRoute>
              }
            />
            <Route path="properties/:id" element={<PropertyDetailPage />} />
            <Route path="verification" element={<VerificationWorkspacePage />} />
            <Route path="documents" element={<DocumentManagementPage />} />
            <Route path="reports" element={<ReportsAnalyticsPage />} />
            <Route path="notifications" element={<NotificationsPage />} />
            <Route
              path="audit"
              element={
                <GovProtectedRoute allowedRoles={["DISTRICT_COLLECTOR", "STATE_HQ"]}>
                  <GovAuditLogsPage />
                </GovProtectedRoute>
              }
            />
            <Route path="settings" element={<GovProfileSettingsPage />} />
            <Route
              path="admin/users"
              element={
                <GovProtectedRoute allowedRoles={["STATE_HQ"]}>
                  <AdminUsersPage />
                </GovProtectedRoute>
              }
            />
          </Route>

          {/* Cryptographic registry & verification console (public verify/qr-verify; officer routes protected) */}
          <Route element={<AppLayout />}>
            <Route path="/verify" element={<VerificationPage />} />
            <Route path="/qr-verify" element={<QrVerificationPage />} />
            <Route path="/try-demo" element={<GuidedDemoPage />} />
            <Route
              path="/dashboard"
              element={
                <GovProtectedRoute>
                  <OverviewPage />
                </GovProtectedRoute>
              }
            />
            <Route
              path="/register"
              element={
                <GovProtectedRoute>
                  <RegistrationPage />
                </GovProtectedRoute>
              }
            />
            <Route
              path="/records"
              element={
                <GovProtectedRoute>
                  <RecordsPage />
                </GovProtectedRoute>
              }
            />
            <Route
              path="/records/:registryId"
              element={
                <GovProtectedRoute>
                  <RecordDetailPage />
                </GovProtectedRoute>
              }
            />
            <Route
              path="/transfers"
              element={
                <GovProtectedRoute>
                  <TransfersPage />
                </GovProtectedRoute>
              }
            />
            <Route
              path="/audit"
              element={
                <GovProtectedRoute>
                  <AuditTrailPage />
                </GovProtectedRoute>
              }
            />
            <Route
              path="/crypto"
              element={
                <GovProtectedRoute>
                  <CryptoSecurityPage />
                </GovProtectedRoute>
              }
            />
            <Route
              path="/benchmarks"
              element={
                <GovProtectedRoute>
                  <BenchmarkPage />
                </GovProtectedRoute>
              }
            />
            <Route
              path="/settings"
              element={
                <GovProtectedRoute>
                  <SettingsPage />
                </GovProtectedRoute>
              }
            />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </GovAuthProvider>
  );
};

export default App;
