"""Idempotent seeding of government RBAC roles, permissions, jurisdictions, demo users & records.

Passwords are NEVER hardcoded in source code. On first initialization, demo
account passwords are generated securely via `secrets` (or loaded from the
`QS_DEMO_USER_PASSWORD` environment variable when explicitly supplied) and
stored only inside the git-ignored file:
  backend/instance/keys/.gov_demo_credentials.json
"""

from __future__ import annotations

import json
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

from flask import current_app

from app.extensions import db
from app.models.gov_models import (
    GovApprovalHistory,
    GovNotification,
    GovPermission,
    GovPropertyRegistration,
    GovRole,
    GovRolePermission,
    GovUser,
    GovUserJurisdiction,
    GovVerificationRecord,
)
from app.utils.gov_auth import (
    generate_unique_officer_id,
    hash_identity_ref,
    hash_password,
    log_gov_audit,
)

PERMISSIONS = [
    ("property.create", "Create new land/property registration applications"),
    ("property.update_own_scope", "Update permitted draft/returned applications in jurisdiction"),
    ("property.submit_to_mro", "Submit village-level records to MRO"),
    ("property.verify_vro", "Perform initial VRO village-level verification"),
    ("property.verify_mro", "Verify mandal records and forward to district review"),
    ("property.review_district", "Review pending/verified records across assigned district"),
    ("property.approve_district", "Approve district-level registrations (signs with ML-DSA-65)"),
    ("property.reject_district", "Reject district-level registrations with reason"),
    ("property.request_info", "Request additional verification or corrections"),
    ("property.view_village", "View records in assigned village"),
    ("property.view_mandal", "View records in assigned mandal"),
    ("property.view_district", "View records in assigned district"),
    ("property.view_state", "View consolidated records across authorized districts"),
    ("property.monitor_state", "Flag suspicious/duplicate records for state monitoring"),
    ("document.upload", "Upload supporting land documents"),
    ("document.download", "Download supporting land documents within jurisdiction"),
    ("reports.district", "Generate district-level analytical CSV reports"),
    ("reports.state", "Generate statewide analytical CSV reports"),
    ("audit.view", "View government RBAC and workflow audit trail"),
    ("users.manage", "Create, update, activate/deactivate users and assign jurisdictions"),
    ("system.monitor", "Monitor statewide activities, collectors, MROs, VROs, and metrics"),
]

ROLE_DEFS = [
    {
        "code": "VRO",
        "name": "Village Revenue Officer",
        "description": "Enters village-level land records, uploads supporting documents, verifies initial details, and submits to MRO.",
        "hierarchy_level": 1,
        "permissions": [
            "property.create",
            "property.update_own_scope",
            "property.verify_vro",
            "property.submit_to_mro",
            "property.view_village",
            "document.upload",
            "document.download",
        ],
    },
    {
        "code": "MRO",
        "name": "Mandal Revenue Officer",
        "description": "Enters/updates mandal records, reviews VRO submissions, verifies mandal records, and forwards to District Collector.",
        "hierarchy_level": 2,
        "permissions": [
            "property.create",
            "property.update_own_scope",
            "property.verify_mro",
            "property.request_info",
            "property.view_mandal",
            "document.upload",
            "document.download",
        ],
    },
    {
        "code": "DISTRICT_COLLECTOR",
        "name": "District Collector",
        "description": "Monitors mandals and villages in assigned district, reviews/approves/rejects registrations, detects duplicates, and views audit logs.",
        "hierarchy_level": 3,
        "permissions": [
            "property.review_district",
            "property.approve_district",
            "property.reject_district",
            "property.request_info",
            "property.view_district",
            "document.download",
            "reports.district",
            "audit.view",
        ],
    },
    {
        "code": "STATE_HQ",
        "name": "Head of Government / State Headquarters",
        "description": "Statewide consolidated monitoring, analytics, duplicate tracking, audit oversight, and administrative user/jurisdiction management.",
        "hierarchy_level": 4,
        "permissions": [
            "property.view_state",
            "property.monitor_state",
            "document.download",
            "reports.state",
            "audit.view",
            "users.manage",
            "system.monitor",
        ],
    },
]

DEMO_USERS = [
    {
        "username": "vro_gachibowli",
        "full_name": "K. Ravi Teja (Demo VRO)",
        "email": "vro.gachibowli@demo.quantumshield.local",
        "employee_code": "VRO-HYD-0001",
        "identity_ref": "TS-DEMO-REV-0001",
        "role": "VRO",
        "jurisdiction": {"state": "Telangana", "district": "Hyderabad", "mandal": "Serilingampally", "village": "Gachibowli"},
    },
    {
        "username": "vro_madhapur",
        "full_name": "S. Lakshmi Priya (Demo VRO)",
        "email": "vro.madhapur@demo.quantumshield.local",
        "employee_code": "VRO-HYD-0002",
        "identity_ref": "TS-DEMO-REV-0002",
        "role": "VRO",
        "jurisdiction": {"state": "Telangana", "district": "Hyderabad", "mandal": "Serilingampally", "village": "Madhapur"},
    },
    {
        "username": "mro_serilingampally",
        "full_name": "P. Venkatesh Rao (Demo MRO)",
        "email": "mro.serilingampally@demo.quantumshield.local",
        "employee_code": "MRO-HYD-0001",
        "identity_ref": "TS-DEMO-REV-0010",
        "role": "MRO",
        "jurisdiction": {"state": "Telangana", "district": "Hyderabad", "mandal": "Serilingampally", "village": None},
    },
    {
        "username": "mro_shamshabad",
        "full_name": "M. Srinivasulu (Demo MRO)",
        "email": "mro.shamshabad@demo.quantumshield.local",
        "employee_code": "MRO-RRD-0001",
        "identity_ref": "TS-DEMO-REV-0020",
        "role": "MRO",
        "jurisdiction": {"state": "Telangana", "district": "Rangareddy", "mandal": "Shamshabad", "village": None},
    },
    {
        "username": "collector_hyderabad",
        "full_name": "IAS A. Anitha Reddy (Demo Collector)",
        "email": "collector.hyderabad@demo.quantumshield.local",
        "employee_code": "DC-TS-0001",
        "identity_ref": "TS-DEMO-IAS-0101",
        "role": "DISTRICT_COLLECTOR",
        "jurisdiction": {"state": "Telangana", "district": "Hyderabad", "mandal": None, "village": None},
    },
    {
        "username": "collector_rangareddy",
        "full_name": "IAS R. Mohan Krishna (Demo Collector)",
        "email": "collector.rangareddy@demo.quantumshield.local",
        "employee_code": "DC-TS-0002",
        "identity_ref": "TS-DEMO-IAS-0102",
        "role": "DISTRICT_COLLECTOR",
        "jurisdiction": {"state": "Telangana", "district": "Rangareddy", "mandal": None, "village": None},
    },
    {
        "username": "state_hq_admin",
        "full_name": "Dr. N. Harish Chandra (Demo State HQ)",
        "email": "hq.admin@demo.quantumshield.local",
        "employee_code": "STATE-ADMIN-0001",
        "identity_ref": "TS-DEMO-HQ-0900",
        "role": "STATE_HQ",
        "jurisdiction": {"state": "Telangana", "district": None, "mandal": None, "village": None},
    },
]


JUDGE_USERS = [
    {
        "username": "judge_vro",
        "full_name": "Judge Demo VRO (Synthetic)",
        "email": "judge.vro@demo.quantumshield.local",
        "employee_code": "JUDGE-VRO-0001",
        "identity_ref": "TS-JUDGE-VRO-0001",
        "role": "VRO",
        "env_var": "QS_JUDGE_VRO_PASSWORD",
        "jurisdiction": {"state": "Telangana", "district": "Hyderabad", "mandal": "Serilingampally", "village": "Gachibowli"},
    },
    {
        "username": "judge_mro",
        "full_name": "Judge Demo MRO (Synthetic)",
        "email": "judge.mro@demo.quantumshield.local",
        "employee_code": "JUDGE-MRO-0001",
        "identity_ref": "TS-JUDGE-MRO-0001",
        "role": "MRO",
        "env_var": "QS_JUDGE_MRO_PASSWORD",
        "jurisdiction": {"state": "Telangana", "district": "Hyderabad", "mandal": "Serilingampally", "village": None},
    },
    {
        "username": "judge_collector",
        "full_name": "Judge Demo Collector (Synthetic)",
        "email": "judge.collector@demo.quantumshield.local",
        "employee_code": "JUDGE-DC-0001",
        "identity_ref": "TS-JUDGE-DC-0001",
        "role": "DISTRICT_COLLECTOR",
        "env_var": "QS_JUDGE_COLLECTOR_PASSWORD",
        "jurisdiction": {"state": "Telangana", "district": "Hyderabad", "mandal": None, "village": None},
    },
    {
        "username": "judge_state_hq",
        "full_name": "Judge Demo State HQ (Synthetic)",
        "email": "judge.hq@demo.quantumshield.local",
        "employee_code": "JUDGE-HQ-0001",
        "identity_ref": "TS-JUDGE-HQ-0001",
        "role": "STATE_HQ",
        "env_var": "QS_JUDGE_STATE_HQ_PASSWORD",
        "jurisdiction": {"state": "Telangana", "district": None, "mandal": None, "village": None},
    },
]


def _resolve_judge_password(env_var: str) -> str | None:
    """Resolve judge demo password strictly from env vars; CSPRNG file only in dev/test."""
    specific = (os.environ.get(env_var) or "").strip()
    if len(specific) >= 8:
        return specific
    shared = (os.environ.get("QS_JUDGE_PASSWORD") or "").strip()
    if len(shared) >= 8:
        return shared
    env_name = str(current_app.config.get("ENVIRONMENT", "")).lower()
    if env_name in {"production", "prod", "prototype-production"} and not current_app.config.get("TESTING"):
        return None
    return f"Qs#{secrets.token_hex(4).capitalize()}!9"


def _judge_credentials_file() -> Path:
    return Path(current_app.config["KEYS_DIR"]) / ".gov_judge_credentials.json"


def _generate_demo_password() -> str:
    env_pw = os.environ.get("QS_DEMO_USER_PASSWORD")
    if env_pw and len(env_pw) >= 8:
        return env_pw
    # Strong random password meeting complexity policy (no hardcoded literal password in repo)
    return f"Qs#{secrets.token_hex(4).capitalize()}!9"


def _credentials_file() -> Path:
    return Path(current_app.config["KEYS_DIR"]) / ".gov_demo_credentials.json"


def ensure_gov_roles_and_permissions() -> dict[str, GovRole]:
    perm_map: dict[str, GovPermission] = {}
    for code, desc in PERMISSIONS:
        perm = GovPermission.query.filter_by(code=code).first()
        if not perm:
            perm = GovPermission(code=code, description=desc)
            db.session.add(perm)
            db.session.flush()
        perm_map[code] = perm

    role_map: dict[str, GovRole] = {}
    for rdef in ROLE_DEFS:
        role = GovRole.query.filter_by(code=rdef["code"]).first()
        if not role:
            role = GovRole(
                code=rdef["code"],
                name=rdef["name"],
                description=rdef["description"],
                hierarchy_level=rdef["hierarchy_level"],
            )
            db.session.add(role)
            db.session.flush()
        existing_perm_ids = {rp.permission_id for rp in role.permissions}
        for pcode in rdef["permissions"]:
            pid = perm_map[pcode].id
            if pid not in existing_perm_ids:
                db.session.add(GovRolePermission(role_id=role.id, permission_id=pid))
        role_map[role.code] = role

    db.session.commit()
    return role_map


def ensure_gov_demo_seed(force_refresh_records: bool = False) -> dict:
    """Idempotently seed roles, permissions, 7 demo gov users, and 8 demo applications."""
    role_map = ensure_gov_roles_and_permissions()
    creds_path = _credentials_file()
    creds_path.parent.mkdir(parents=True, exist_ok=True)
    saved_creds: dict[str, dict] = {}
    if creds_path.exists():
        try:
            saved_creds = json.loads(creds_path.read_text(encoding="utf-8"))
        except Exception:
            saved_creds = {}

    users_by_name: dict[str, GovUser] = {}
    created_users = 0
    creds_updated = False
    for udef in DEMO_USERS:
        jur = udef["jurisdiction"]
        ref_hash, ref_mask = hash_identity_ref(udef["identity_ref"])
        user = GovUser.query.filter_by(username=udef["username"]).first()
        if not user:
            plain_pw = _generate_demo_password()
            officer_id = generate_unique_officer_id(udef["role"], jur["state"], jur["district"])
            user = GovUser(
                username=udef["username"],
                full_name=udef["full_name"],
                email=udef["email"],
                employee_code=officer_id,
                state=jur["state"],
                district=jur["district"],
                mandal=jur["mandal"],
                village=jur["village"],
                password_hash=hash_password(plain_pw),
                role_id=role_map[udef["role"]].id,
                account_status="ACTIVE",
                is_active=True,
                must_change_password=False,
                identity_ref_hash=ref_hash,
                identity_ref_last4=ref_mask,
                is_demo_account=True,
            )
            db.session.add(user)
            db.session.flush()
            db.session.add(
                GovUserJurisdiction(
                    user_id=user.id,
                    state=jur["state"],
                    district=jur["district"],
                    mandal=jur["mandal"],
                    village=jur["village"],
                )
            )
            saved_creds[udef["username"]] = {
                "officer_id": officer_id,
                "username": udef["username"],
                "password": plain_pw,
                "role": udef["role"],
                "employee_code": officer_id,
                "email": udef["email"],
                "identity_ref": udef["identity_ref"],
                "jurisdiction": jur,
            }
            created_users += 1
            creds_updated = True
        else:
            # Backfill legacy demo accounts in existing SQLite DBs to new unique Officer ID format
            if user.employee_code != udef["employee_code"]:
                if not GovUser.query.filter_by(employee_code=udef["employee_code"]).first():
                    # Advance sequence counter cleanly so future generated IDs never collide
                    generate_unique_officer_id(udef["role"], jur["state"], jur["district"])
                    user.employee_code = udef["employee_code"]
                    creds_updated = True
            if not user.state:
                user.state = jur["state"]
            if user.district is None:
                user.district = jur["district"]
            if user.mandal is None:
                user.mandal = jur["mandal"]
            if user.village is None:
                user.village = jur["village"]
            if not user.account_status:
                user.account_status = "ACTIVE" if user.is_active else "DEACTIVATED"
            if not user.identity_ref_hash:
                user.identity_ref_hash = ref_hash
                user.identity_ref_last4 = ref_mask
            if udef["username"] in saved_creds:
                saved_creds[udef["username"]]["officer_id"] = user.employee_code
                saved_creds[udef["username"]]["employee_code"] = user.employee_code
                saved_creds[udef["username"]]["identity_ref"] = udef["identity_ref"]
        users_by_name[udef["username"]] = user

    if created_users > 0 or creds_updated or not creds_path.exists():
        creds_path.write_text(json.dumps(saved_creds, indent=2), encoding="utf-8")
        try:
            os.chmod(creds_path, 0o600)
        except OSError:
            pass

    # Seed restricted judge-demo accounts (is_judge_account=True; cannot rotate/revoke keys)
    judge_creds_path = _judge_credentials_file()
    saved_judge_creds: dict[str, dict] = {}
    if judge_creds_path.exists():
        try:
            saved_judge_creds = json.loads(judge_creds_path.read_text(encoding="utf-8"))
        except Exception:
            saved_judge_creds = {}
    judge_creds_updated = False
    for jdef in JUDGE_USERS:
        j_jur = jdef["jurisdiction"]
        j_ref_hash, j_ref_mask = hash_identity_ref(jdef["identity_ref"])
        j_user = GovUser.query.filter_by(username=jdef["username"]).first()
        if not j_user:
            j_pw = _resolve_judge_password(jdef["env_var"])
            if not j_pw:
                current_app.logger.info(
                    "Skipping judge account '%s': set %s or QS_JUDGE_PASSWORD to enable.",
                    jdef["username"],
                    jdef["env_var"],
                )
                continue
            j_officer_id = jdef["employee_code"]
            j_user = GovUser(
                username=jdef["username"],
                full_name=jdef["full_name"],
                email=jdef["email"],
                employee_code=j_officer_id,
                state=j_jur["state"],
                district=j_jur["district"],
                mandal=j_jur["mandal"],
                village=j_jur["village"],
                password_hash=hash_password(j_pw),
                role_id=role_map[jdef["role"]].id,
                account_status="ACTIVE",
                is_active=True,
                must_change_password=False,
                identity_ref_hash=j_ref_hash,
                identity_ref_last4=j_ref_mask,
                is_demo_account=True,
                is_judge_account=True,
            )
            db.session.add(j_user)
            db.session.flush()
            db.session.add(
                GovUserJurisdiction(
                    user_id=j_user.id,
                    state=j_jur["state"],
                    district=j_jur["district"],
                    mandal=j_jur["mandal"],
                    village=j_jur["village"],
                )
            )
            saved_judge_creds[jdef["username"]] = {
                "officer_id": j_officer_id,
                "username": jdef["username"],
                "password": j_pw,
                "role": jdef["role"],
                "employee_code": j_officer_id,
                "email": jdef["email"],
                "is_judge_account": True,
                "jurisdiction": j_jur,
            }
            created_users += 1
            judge_creds_updated = True
        else:
            if not j_user.is_judge_account:
                j_user.is_judge_account = True

    if judge_creds_updated or (saved_judge_creds and not judge_creds_path.exists()):
        judge_creds_path.write_text(json.dumps(saved_judge_creds, indent=2), encoding="utf-8")
        try:
            os.chmod(judge_creds_path, 0o600)
        except OSError:
            pass

    db.session.commit()

    # Seed realistic demo property workflow applications (clearly marked is_demo_data=True)
    created_apps = 0
    if force_refresh_records or GovPropertyRegistration.query.count() == 0:
        now = datetime.now(timezone.utc)
        demo_apps = [
            {
                "application_id": "APP-2026-DEMO01",
                "state": "Telangana",
                "district": "Hyderabad",
                "mandal": "Serilingampally",
                "village": "Gachibowli",
                "survey_number": "310/A",
                "subdivision_no": "1",
                "plot_number": "P-12",
                "land_area": "320",
                "land_unit": "Sq. Yards",
                "land_classification": "Residential",
                "owner_full_name": "K. Ananya Rao",
                "guardian_name": "K. Srinivas Rao",
                "document_reference_number": "DEMO-GOV-2026-001",
                "registration_date": "2026-12-10",
                "notes": "Demo VRO draft awaiting field verification.",
                "workflow_status": "DRAFT_VRO",
                "submitted_by": "vro_gachibowli",
                "remarks": "Initial draft entered by Gachibowli VRO (demo).",
                "age_hours": 8,
            },
            {
                "application_id": "APP-2026-DEMO02",
                "state": "Telangana",
                "district": "Hyderabad",
                "mandal": "Serilingampally",
                "village": "Gachibowli",
                "survey_number": "311/B",
                "subdivision_no": "",
                "plot_number": "P-21",
                "land_area": "450",
                "land_unit": "Sq. Yards",
                "land_classification": "Residential",
                "owner_full_name": "R. Karthik Reddy",
                "guardian_name": "R. Prakash Reddy",
                "document_reference_number": "DEMO-GOV-2026-002",
                "registration_date": "2026-12-12",
                "notes": "Submitted to Serilingampally MRO after initial check (demo).",
                "workflow_status": "SUBMITTED_TO_MRO",
                "submitted_by": "vro_gachibowli",
                "vro_verified_by": "vro_gachibowli",
                "remarks": "Village survey sheet matches boundaries.",
                "age_hours": 24,
            },
            {
                "application_id": "APP-2026-DEMO03",
                "state": "Telangana",
                "district": "Hyderabad",
                "mandal": "Serilingampally",
                "village": "Madhapur",
                "survey_number": "402/C",
                "subdivision_no": "2",
                "plot_number": "CM-08",
                "land_area": "600",
                "land_unit": "Sq. Yards",
                "land_classification": "Commercial",
                "owner_full_name": "Meera Nair",
                "guardian_name": "Raghavan Nair",
                "document_reference_number": "DEMO-GOV-2026-003",
                "registration_date": "2026-12-14",
                "notes": "MRO verified and forwarded to Hyderabad Collector (demo).",
                "workflow_status": "MRO_VERIFIED",
                "submitted_by": "vro_madhapur",
                "vro_verified_by": "vro_madhapur",
                "mro_verified_by": "mro_serilingampally",
                "remarks": "Mandal ledger and tax receipts verified; ready for Collector review.",
                "age_hours": 36,
            },
            {
                "application_id": "APP-2026-DEMO04",
                "state": "Telangana",
                "district": "Hyderabad",
                "mandal": "Serilingampally",
                "village": "Gachibowli",
                "survey_number": "315/A",
                "subdivision_no": "",
                "plot_number": "P-05",
                "land_area": "280",
                "land_unit": "Sq. Yards",
                "land_classification": "Residential",
                "owner_full_name": "Arjun Deshmukh",
                "guardian_name": "Mahesh Deshmukh",
                "document_reference_number": "DEMO-GOV-2026-004",
                "registration_date": "2026-12-16",
                "notes": "Approved at district level (demo record).",
                "workflow_status": "APPROVED_DISTRICT",
                "submitted_by": "vro_gachibowli",
                "vro_verified_by": "vro_gachibowli",
                "mro_verified_by": "mro_serilingampally",
                "district_reviewer": "collector_hyderabad",
                "remarks": "District Collector approved; eligible for PQC title certificate.",
                "age_hours": 72,
            },
            {
                "application_id": "APP-2026-DEMO05",
                "state": "Telangana",
                "district": "Hyderabad",
                "mandal": "Serilingampally",
                "village": "Madhapur",
                "survey_number": "409/D",
                "subdivision_no": "",
                "plot_number": "P-34",
                "land_area": "500",
                "land_unit": "Sq. Yards",
                "land_classification": "Mixed Use",
                "owner_full_name": "V. Nikhil Sharma",
                "guardian_name": "V. Rajendra Sharma",
                "document_reference_number": "DEMO-GOV-2026-005",
                "registration_date": "2026-12-17",
                "notes": "Rejected due to inconsistent supporting deed reference (demo).",
                "workflow_status": "REJECTED_DISTRICT",
                "rejection_reason": "Boundary sketch mismatch against cadastral map.",
                "submitted_by": "vro_madhapur",
                "vro_verified_by": "vro_madhapur",
                "mro_verified_by": "mro_serilingampally",
                "district_reviewer": "collector_hyderabad",
                "remarks": "Rejected pending resurvey.",
                "age_hours": 60,
            },
            {
                "application_id": "APP-2026-DEMO06",
                "state": "Telangana",
                "district": "Hyderabad",
                "mandal": "Serilingampally",
                "village": "Gachibowli",
                "survey_number": "315/A",
                "subdivision_no": "",
                "plot_number": "P-05-DUP",
                "land_area": "280",
                "land_unit": "Sq. Yards",
                "land_classification": "Residential",
                "owner_full_name": "Duplicate Test Claimant",
                "guardian_name": "Unknown Demo",
                "document_reference_number": "DEMO-GOV-2026-006",
                "registration_date": "2026-12-19",
                "notes": "Duplicate parcel suspect flagged automatically (demo).",
                "workflow_status": "MRO_VERIFIED",
                "is_duplicate_suspect": True,
                "duplicate_of_application_id": "APP-2026-DEMO04",
                "state_monitoring_flag": "FLAGGED_DUPLICATE",
                "submitted_by": "vro_gachibowli",
                "vro_verified_by": "vro_gachibowli",
                "mro_verified_by": "mro_serilingampally",
                "remarks": "Auto-flagged duplicate survey number matching APP-2026-DEMO04.",
                "age_hours": 18,
            },
            {
                "application_id": "APP-2026-DEMO07",
                "state": "Telangana",
                "district": "Rangareddy",
                "mandal": "Shamshabad",
                "village": "Mamidpally",
                "survey_number": "88/E",
                "subdivision_no": "",
                "plot_number": "AG-11",
                "land_area": "3.5",
                "land_unit": "Acres",
                "land_classification": "Agricultural",
                "owner_full_name": "P. Narasimha Rao",
                "guardian_name": "P. Balaiah",
                "document_reference_number": "DEMO-GOV-2026-007",
                "registration_date": "2026-12-20",
                "notes": "Rangareddy district application awaiting Collector review (demo).",
                "workflow_status": "MRO_VERIFIED",
                "submitted_by": "mro_shamshabad",
                "mro_verified_by": "mro_shamshabad",
                "remarks": "Submitted and verified at Shamshabad Mandal office.",
                "age_hours": 16,
            },
            {
                "application_id": "APP-2026-DEMO08",
                "state": "Telangana",
                "district": "Rangareddy",
                "mandal": "Shamshabad",
                "village": "Mamidpally",
                "survey_number": "92/A",
                "subdivision_no": "1",
                "plot_number": "AG-19",
                "land_area": "2.25",
                "land_unit": "Acres",
                "land_classification": "Agricultural",
                "owner_full_name": "K. Swathi Devi",
                "guardian_name": "K. Gopal Rao",
                "document_reference_number": "DEMO-GOV-2026-008",
                "registration_date": "2026-12-21",
                "notes": "Additional verification requested by Collector (demo).",
                "workflow_status": "ADDITIONAL_INFO_REQUESTED",
                "submitted_by": "mro_shamshabad",
                "mro_verified_by": "mro_shamshabad",
                "district_reviewer": "collector_rangareddy",
                "remarks": "Upload updated pattadar passbook copy before approval.",
                "age_hours": 12,
            },
        ]

        for item in demo_apps:
            if GovPropertyRegistration.query.filter_by(application_id=item["application_id"]).first():
                continue
            ts = now - timedelta(hours=item["age_hours"])
            submitter = users_by_name[item["submitted_by"]]
            vro_v = users_by_name.get(item.get("vro_verified_by", ""))
            mro_v = users_by_name.get(item.get("mro_verified_by", ""))
            dc_v = users_by_name.get(item.get("district_reviewer", ""))

            reg = GovPropertyRegistration(
                application_id=item["application_id"],
                state=item["state"],
                district=item["district"],
                mandal=item["mandal"],
                village=item["village"],
                survey_number=item["survey_number"],
                subdivision_no=item["subdivision_no"],
                plot_number=item["plot_number"],
                land_area=item["land_area"],
                land_unit=item["land_unit"],
                land_classification=item["land_classification"],
                owner_full_name=item["owner_full_name"],
                guardian_name=item["guardian_name"],
                document_reference_number=item["document_reference_number"],
                registration_date=item["registration_date"],
                notes=item["notes"],
                workflow_status=item["workflow_status"],
                state_monitoring_flag=item.get("state_monitoring_flag", "NORMAL"),
                requires_state_approval=False,
                is_duplicate_suspect=item.get("is_duplicate_suspect", False),
                duplicate_of_application_id=item.get("duplicate_of_application_id"),
                submitted_by_id=submitter.id,
                submitted_at=ts,
                vro_verified_by_id=vro_v.id if vro_v else None,
                vro_verified_at=(ts + timedelta(hours=1)) if vro_v else None,
                mro_verified_by_id=mro_v.id if mro_v else None,
                mro_verified_at=(ts + timedelta(hours=2)) if mro_v else None,
                district_reviewer_id=dc_v.id if dc_v else None,
                district_reviewed_at=(ts + timedelta(hours=4)) if dc_v else None,
                current_remarks=item["remarks"],
                rejection_reason=item.get("rejection_reason"),
                is_demo_data=True,
                created_at=ts,
                updated_at=ts,
            )
            db.session.add(reg)
            db.session.flush()

            db.session.add(
                GovVerificationRecord(
                    registration_id=reg.id,
                    stage="VRO_ENTRY" if submitter.role.code == "VRO" else "MRO_VERIFY",
                    status="SUBMITTED",
                    reviewer_id=submitter.id,
                    reviewer_role=submitter.role.code,
                    remarks=item["remarks"],
                    reason=item.get("rejection_reason"),
                    timestamp=ts,
                )
            )
            db.session.add(
                GovApprovalHistory(
                    registration_id=reg.id,
                    action="DEMO_SEEDED",
                    from_status=None,
                    to_status=item["workflow_status"],
                    actor_id=submitter.id,
                    actor_username=submitter.username,
                    actor_role=submitter.role.code,
                    remarks=item["remarks"],
                    reason=item.get("rejection_reason"),
                    created_at=ts,
                )
            )
            created_apps += 1

        # Seed initial notifications
        if created_apps > 0:
            db.session.add(
                GovNotification(
                    user_id=users_by_name["mro_serilingampally"].id,
                    title="Pending VRO Verification",
                    message="APP-2026-DEMO02 from Gachibowli VRO is awaiting your verification.",
                    severity="INFO",
                )
            )
            db.session.add(
                GovNotification(
                    user_id=users_by_name["collector_hyderabad"].id,
                    title="Duplicate Parcel Alert",
                    message="APP-2026-DEMO06 matches survey 315/A (APP-2026-DEMO04). Review required.",
                    severity="WARNING",
                )
            )
            db.session.add(
                GovNotification(
                    user_id=users_by_name["state_hq_admin"].id,
                    title="Statewide Monitoring Summary",
                    message="1 duplicate suspect parcel flagged across Telangana demo districts.",
                    severity="WARNING",
                )
            )
            log_gov_audit(
                action="GOV_DEMO_DATA_SEEDED",
                target_type="SYSTEM",
                outcome="SUCCESS",
                actor=users_by_name["state_hq_admin"],
                jurisdiction_scope="Telangana (All Districts)",
                details={"created_users": created_users, "created_applications": created_apps, "demo": True},
                commit=False,
            )
        db.session.commit()

    return {
        "created_users": created_users,
        "created_applications": created_apps,
        "credentials_file": str(creds_path),
    }
