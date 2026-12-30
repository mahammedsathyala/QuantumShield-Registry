import React from "react";
import { Navigate } from "react-router-dom";
import { LoadingState } from "./FeedbackStates";
import { useGovAuth } from "../context/GovAuthContext";
import { getRoleDashboardPath, type GovRoleCode } from "../services/govApi";

interface GovProtectedRouteProps {
  allowedRoles?: GovRoleCode[];
  allowPasswordChangePending?: boolean;
  children: React.ReactNode;
}

export const GovProtectedRoute: React.FC<GovProtectedRouteProps> = ({
  allowedRoles,
  allowPasswordChangePending = false,
  children,
}) => {
  const { user, loading } = useGovAuth();

  if (loading) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center p-6">
        <LoadingState label="Verifying authenticated government session..." />
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" replace />;
  }

  if (user.must_change_password && !allowPasswordChangePending) {
    return <Navigate to="/gov/change-password" replace />;
  }

  if (allowedRoles && !allowedRoles.includes(user.role)) {
    return <Navigate to={getRoleDashboardPath(user.role)} replace />;
  }

  return <>{children}</>;
};
