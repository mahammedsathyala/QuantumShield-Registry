import React from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowLeft, ShieldCheck } from "lucide-react";
import { GovPropertyForm } from "../../components/GovPropertyComponents";
import { GovPageHeader } from "../../components/gov/GovUiKit";
import { useGovAuth } from "../../context/GovAuthContext";
import { getRoleDashboardPath } from "../../services/govApi";

export const NewPropertyPage: React.FC = () => {
  const { user } = useGovAuth();
  const navigate = useNavigate();

  if (!user) return null;

  return (
    <div className="space-y-6">
      <GovPageHeader
        breadcrumbs={[
          { label: "Dashboard", to: getRoleDashboardPath(user.role) },
          { label: "Property Registry", to: "/gov/registry" },
          { label: "New Registration" },
        ]}
        title="New Property Registration"
        badge={user.role}
        subtitle="Enter land parcel details within your assigned jurisdiction. Duplicate survey numbers are automatically flagged for District and State review."
        actions={
          <Link to="/gov/registry" className="btn-secondary text-xs">
            <ArrowLeft className="h-3.5 w-3.5" /> Back to Registry
          </Link>
        }
      />

      <div className="rounded-xl border border-blue-200 bg-blue-50/70 px-4 py-3 text-xs text-blue-900 flex items-center gap-2.5">
        <ShieldCheck className="h-4 w-4 text-blue-700 shrink-0" />
        <span>
          Upon saving, you will be directed to the Property Details page to attach supporting deeds
          (PDF/PNG/JPG) and forward the application into the verification queue.
        </span>
      </div>

      <GovPropertyForm
        user={user}
        title="Parcel & Ownership Entry Form"
        onCreated={(prop) => navigate(`/gov/properties/${prop.id}`)}
      />
    </div>
  );
};
