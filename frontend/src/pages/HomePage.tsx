import React, { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  Activity,
  ArrowRight,
  ArrowRightLeft,
  BookOpen,
  CheckCircle2,
  ChevronDown,
  Cloud,
  Database,
  FilePlus2,
  Fingerprint,
  Gauge,
  Handshake,
  Info,
  Landmark,
  LayoutDashboard,
  Lock,
  Menu,
  Play,
  QrCode,
  Rocket,
  Settings2,
  Shield,
  ShieldCheck,
  X,
} from "lucide-react";
import { api, setStoredRoleToken } from "../services/api";
import { DemoVideo } from "../components/DemoVideo";

const MODULES = [
  {
    to: "/dashboard",
    title: "Overview Dashboard",
    desc: "Live SQLite registry stats, verification charts, and crypto health.",
    icon: LayoutDashboard,
  },
  {
    to: "/register",
    title: "Land Registration",
    desc: "Register parcels with duplicate detection and ML-DSA-65 / Hybrid signing.",
    icon: FilePlus2,
  },
  {
    to: "/records",
    title: "Registry Records",
    desc: "Browse, search, filter, inspect canonical JSON, and export proof bundles.",
    icon: Database,
  },
  {
    to: "/transfers",
    title: "Ownership Transfers",
    desc: "Two-step Pending → Approve / Reject workflow with version chaining.",
    icon: ArrowRightLeft,
  },
  {
    to: "/verify",
    title: "Record Verification",
    desc: "Live SHA-256 + ML-DSA-65 check, tamper sandbox, and offline proof verifier.",
    icon: ShieldCheck,
  },
  {
    to: "/qr-verify",
    title: "QR Verification",
    desc: "Privacy-masked public verification links containing zero personal data.",
    icon: QrCode,
  },
  {
    to: "/audit",
    title: "Audit Trail",
    desc: "Hash-linked log, signed chain-head checkpoints, and rewrite simulation.",
    icon: Activity,
  },
  {
    to: "/crypto",
    title: "Cryptographic Security",
    desc: "FIPS 204 self-tests, key rotation/revocation, and interactive signing lab.",
    icon: Lock,
  },
  {
    to: "/benchmarks",
    title: "Performance Benchmark",
    desc: "100-trial live latency (incl. p95) and byte overhead comparison.",
    icon: Gauge,
  },
  {
    to: "/docs",
    title: "System Documentation",
    desc: "Architecture, API reference, security boundaries, and SRS traceability.",
    icon: BookOpen,
  },
];

const HERO_PILLS = [
  "Tamper-Evident Records",
  "Post-Quantum Security",
  "Instant Verification",
  "Transparent Audit Trail",
];

const FEATURE_STRIP = [
  {
    icon: Shield,
    title: "Post-Quantum Cryptography",
    subtitle: "ML-DSA-65 (FIPS 204)",
  },
  {
    icon: Fingerprint,
    title: "Tamper Detection",
    subtitle: "Hash-Linked Audit Trail",
  },
  {
    icon: QrCode,
    title: "QR Verification",
    subtitle: "Instant Public Check",
  },
  {
    icon: Cloud,
    title: "Secure & Scalable",
    subtitle: "Modular API Layer",
  },
  {
    icon: Landmark,
    title: "Transparent Governance",
    subtitle: "Builds Public Trust",
  },
];

const DEMO_STEPS = [
  {
    step: "1",
    title: "Register & Canonicalize",
    detail: "Validate fields, block duplicates, normalize Unicode NFC, and build deterministic JSON.",
    link: "/register",
  },
  {
    step: "2",
    title: "Hash (SHA-256) & Sign (ML-DSA-65)",
    detail: "Sign canonical payload with FIPS 204 ML-DSA-65 (or Hybrid Ed25519 + ML-DSA-65).",
    link: "/crypto",
  },
  {
    step: "3",
    title: "Transfer with Approval",
    detail: "Two-step Pending → Approved/Rejected transfer creates hash-chained immutable versions.",
    link: "/transfers",
  },
  {
    step: "4",
    title: "Verify by QR or Offline Proof",
    detail: "Check integrity live with masked public owner name or statelessly via exported JSON.",
    link: "/verify",
  },
  {
    step: "5",
    title: "Audit & Benchmark (100 Trials)",
    detail: "Detect full DB rewrites via signed checkpoints and measure real p95 latency.",
    link: "/benchmarks",
  },
];

export const HomePage: React.FC = () => {
  const navigate = useNavigate();
  const [modulesOpen, setModulesOpen] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [demoModalOpen, setDemoModalOpen] = useState(false);
  const [loginModalOpen, setLoginModalOpen] = useState(false);
  const [roles, setRoles] = useState<Array<{ role: string; description: string }>>([
    { role: "REGISTRAR", description: "Register parcels, initiate transfers, rotate keys." },
    { role: "APPROVER", description: "Review and approve/reject pending transfers." },
    { role: "AUDITOR", description: "Audit hash chains, checkpoints, and rewrite tests." },
    { role: "CITIZEN", description: "Public read-only verification and QR checks." },
  ]);
  const [loginStatus, setLoginStatus] = useState<string | null>(null);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const demoVideoRef = useRef<HTMLVideoElement>(null);

  const closeDemoModal = () => {
    const video = demoVideoRef.current;
    if (video) {
      video.pause();
      video.currentTime = 0;
    }
    setDemoModalOpen(false);
  };

  useEffect(() => {
    if (!demoModalOpen) return;

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        closeDemoModal();
      }
    };

    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    document.addEventListener("keydown", handleKeyDown);

    const video = demoVideoRef.current;
    if (video) {
      video.currentTime = 0;
      const playPromise = video.play();
      if (playPromise !== undefined) {
        playPromise.catch(() => {});
      }
    }

    return () => {
      document.body.style.overflow = previousOverflow;
      document.removeEventListener("keydown", handleKeyDown);
      if (video) {
        video.pause();
        video.currentTime = 0;
      }
    };
  }, [demoModalOpen]);

  useEffect(() => {
    api
      .getAuthRoles()
      .then((res) => setRoles(res.roles))
      .catch(() => {});
  }, []);

  useEffect(() => {
    const onClickOutside = (e: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
        setModulesOpen(false);
      }
    };
    document.addEventListener("mousedown", onClickOutside);
    return () => document.removeEventListener("mousedown", onClickOutside);
  }, []);

  const scrollTo = (id: string) => {
    setMobileMenuOpen(false);
    setModulesOpen(false);
    const el = document.getElementById(id);
    if (el) el.scrollIntoView({ behavior: "smooth" });
  };

  const handleRoleLogin = async (role: string) => {
    setLoginStatus(null);
    try {
      const session = await api.createAuthSession(role, `Console ${role}`);
      setStoredRoleToken(session.token);
      setLoginModalOpen(false);
      navigate("/dashboard");
    } catch (err) {
      setLoginStatus(err instanceof Error ? err.message : "Unable to start role session.");
    }
  };

  return (
    <div className="min-h-screen bg-[#020c22] text-slate-900 font-sans">
      {/* ─── TOP NAVIGATION BAR ─── */}
      <header className="sticky top-0 z-40 border-b border-blue-500/20 bg-[#030f27]/90 backdrop-blur-md">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 h-[72px] flex items-center justify-between gap-4">
          {/* Brand Logo */}
          <Link to="/" className="flex items-center gap-2.5 shrink-0">
            <div className="h-10 w-10 rounded-xl bg-gradient-to-br from-cyan-400 via-blue-500 to-indigo-600 p-[2px] shadow-lg shadow-blue-500/30">
              <div className="h-full w-full rounded-[10px] bg-[#041433] flex items-center justify-center">
                <Lock className="h-5 w-5 text-cyan-300" />
              </div>
            </div>
            <div className="leading-tight">
              <p className="text-[16px] font-bold tracking-tight text-white">QuantumShield</p>
              <p className="text-[11px] font-semibold tracking-wider text-sky-400 uppercase">
                Registry
              </p>
            </div>
          </Link>

          {/* Center Desktop Navigation */}
          <nav className="hidden lg:flex items-center gap-1.5 text-[13px] font-medium text-slate-200">
            <Link
              to="/"
              className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-white shadow-md shadow-blue-600/30"
            >
              <ShieldCheck className="h-3.5 w-3.5" />
              Home
            </Link>
            <button
              type="button"
              onClick={() => scrollTo("about")}
              className="rounded-lg px-3.5 py-2 hover:bg-white/10 hover:text-white transition-colors"
            >
              About
            </button>
            <button
              type="button"
              onClick={() => scrollTo("features")}
              className="rounded-lg px-3.5 py-2 hover:bg-white/10 hover:text-white transition-colors"
            >
              Features
            </button>

            <div className="relative" ref={dropdownRef}>
              <button
                type="button"
                onClick={() => setModulesOpen((prev) => !prev)}
                className="inline-flex items-center gap-1 rounded-lg px-3.5 py-2 hover:bg-white/10 hover:text-white transition-colors"
              >
                Modules
                <ChevronDown
                  className={`h-3.5 w-3.5 transition-transform ${modulesOpen ? "rotate-180" : ""}`}
                />
              </button>
              {modulesOpen && (
                <div className="absolute left-0 mt-2 w-80 rounded-xl border border-blue-400/25 bg-[#07193c]/95 p-2 shadow-2xl backdrop-blur-xl z-50">
                  <div className="grid grid-cols-1 gap-0.5 max-h-[70vh] overflow-y-auto">
                    {MODULES.map(({ to, title, desc, icon: Icon }) => (
                      <Link
                        key={to}
                        to={to}
                        onClick={() => setModulesOpen(false)}
                        className="flex items-start gap-3 rounded-lg px-3 py-2 text-left hover:bg-blue-600/20 transition-colors"
                      >
                        <Icon className="h-4 w-4 text-cyan-300 mt-0.5 shrink-0" />
                        <div>
                          <p className="text-xs font-semibold text-white">{title}</p>
                          <p className="text-[11px] text-slate-300/80 line-clamp-1">{desc}</p>
                        </div>
                      </Link>
                    ))}
                  </div>
                </div>
              )}
            </div>

            <Link
              to="/docs"
              className="rounded-lg px-3.5 py-2 hover:bg-white/10 hover:text-white transition-colors"
            >
              Documentation
            </Link>
            <button
              type="button"
              onClick={() => scrollTo("contact")}
              className="rounded-lg px-3.5 py-2 hover:bg-white/10 hover:text-white transition-colors"
            >
              Contact
            </button>
          </nav>

          {/* Right Status & Login CTA */}
          <div className="flex items-center gap-4 shrink-0">
            <span className="hidden xl:inline-flex items-center text-[11px] font-medium text-slate-300/90 border-l border-white/15 pl-4">
              Secure • Trusted • Post-Quantum Ready
            </span>
            <button
              type="button"
              onClick={() => setLoginModalOpen(true)}
              className="hidden sm:inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-sky-500 to-blue-600 px-5 py-2 text-[13px] font-semibold text-white shadow-lg shadow-blue-500/30 hover:from-sky-400 hover:to-blue-500 transition-all"
            >
              Login <ArrowRight className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={() => setMobileMenuOpen((prev) => !prev)}
              className="lg:hidden rounded-lg p-2 text-slate-200 hover:bg-white/10"
              aria-label="Toggle menu"
            >
              {mobileMenuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </button>
          </div>
        </div>

        {/* Mobile Drawer */}
        {mobileMenuOpen && (
          <div className="lg:hidden border-t border-white/10 bg-[#041230] px-4 py-4 space-y-2 text-sm text-slate-200">
            <button
              type="button"
              onClick={() => scrollTo("about")}
              className="block w-full text-left px-3 py-2 rounded-lg hover:bg-white/10"
            >
              About
            </button>
            <button
              type="button"
              onClick={() => scrollTo("features")}
              className="block w-full text-left px-3 py-2 rounded-lg hover:bg-white/10"
            >
              Features
            </button>
            <Link
              to="/dashboard"
              className="block px-3 py-2 rounded-lg hover:bg-white/10"
            >
              Open Platform Console
            </Link>
            <Link to="/docs" className="block px-3 py-2 rounded-lg hover:bg-white/10">
              Documentation
            </Link>
            <button
              type="button"
              onClick={() => {
                setMobileMenuOpen(false);
                setLoginModalOpen(true);
              }}
              className="mt-2 w-full rounded-lg bg-blue-600 px-4 py-2.5 text-center font-semibold text-white"
            >
              Login / Select Role →
            </button>
          </div>
        )}
      </header>

      {/* ─── HERO SECTION ─── */}
      <section className="relative overflow-hidden bg-[#020c22] text-white">
        {/* Background Cyber Grid + Generated Illustration */}
        <div
          className="absolute inset-0 pointer-events-none"
          style={{
            backgroundImage:
              "radial-gradient(circle at 72% 45%, rgba(14,165,233,0.22), transparent 48%), radial-gradient(circle at 20% 20%, rgba(37,99,235,0.22), transparent 45%)",
          }}
        />
        <img
          src="/images/hero-quantum-shield.jpg"
          alt="Digital India post-quantum land record shield illustration"
          className="hidden md:block absolute inset-0 h-full w-full object-cover object-[62%_center] opacity-95 pointer-events-none select-none"
        />
        {/* Smooth gradient fade so left typography always has razor-sharp contrast */}
        <div
          className="hidden md:block absolute inset-0 pointer-events-none"
          style={{
            background:
              "linear-gradient(90deg, #020c22 0%, rgba(2,12,34,0.92) 34%, rgba(2,12,34,0.45) 56%, rgba(2,12,34,0.08) 100%)",
          }}
        />
        <div className="absolute inset-x-0 bottom-0 h-28 bg-gradient-to-t from-[#020c22] to-transparent pointer-events-none" />

        <div className="relative mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 pt-12 sm:pt-16 pb-10">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-center min-h-[430px]">
            {/* Left Content */}
            <div className="lg:col-span-7 space-y-6">
              <div className="inline-flex items-center gap-2 rounded-full border border-cyan-400/35 bg-blue-950/60 px-4 py-1.5 text-xs font-medium text-cyan-200 backdrop-blur-sm">
                <ShieldCheck className="h-3.5 w-3.5 text-cyan-300" />
                Next-Gen Security for Digital Land Records
              </div>

              <h1 className="text-4xl sm:text-5xl lg:text-[58px] font-extrabold tracking-tight leading-[1.08]">
                <span className="text-white">QuantumShield </span>
                <span className="bg-gradient-to-r from-sky-300 via-cyan-300 to-blue-400 bg-clip-text text-transparent">
                  Registry
                </span>
              </h1>

              <p className="text-lg sm:text-xl font-semibold text-slate-100 leading-snug max-w-2xl">
                Post-Quantum Secure Land-Title Signing, Verification and Tamper-Evident Auditing
              </p>

              <p className="text-sm sm:text-[15px] text-slate-300/90 leading-relaxed max-w-xl">
                A modern prototype protecting synthetic land records with{" "}
                <strong className="text-cyan-200">ML-DSA-65 (FIPS 204)</strong> cryptography,
                deterministic SHA-256 hashing, and hash-linked audit trails for a quantum-ready
                digital India.
              </p>

              <div className="flex flex-wrap items-center gap-3.5 pt-2">
                <Link
                  to="/dashboard"
                  className="inline-flex items-center gap-2 rounded-full bg-gradient-to-r from-sky-500 to-indigo-600 px-6 py-3 text-sm font-semibold text-white shadow-xl shadow-blue-600/35 hover:from-sky-400 hover:to-indigo-500 transition-all"
                >
                  <Rocket className="h-4 w-4" />
                  Explore Platform
                  <ArrowRight className="h-4 w-4" />
                </Link>
                <button
                  type="button"
                  onClick={() => setDemoModalOpen(true)}
                  className="inline-flex items-center gap-2 rounded-full border border-white/30 bg-white/5 px-6 py-3 text-sm font-semibold text-white backdrop-blur-sm hover:bg-white/15 transition-colors"
                >
                  <Play className="h-4 w-4 text-cyan-300" />
                  Watch Demo
                </button>
              </div>
            </div>

            {/* Right Floating Checklist Badges (matching mockup) */}
            <div className="hidden lg:flex lg:col-span-5 flex-col items-end justify-center gap-3.5 pr-1">
              {HERO_PILLS.map((text) => (
                <div
                  key={text}
                  className="inline-flex items-center gap-2.5 rounded-full border border-cyan-300/30 bg-[#05183d]/70 px-4 py-2 text-xs font-medium text-slate-100 backdrop-blur-md shadow-lg shadow-black/20"
                >
                  <CheckCircle2 className="h-4 w-4 text-emerald-400 shrink-0" />
                  {text}
                </div>
              ))}
            </div>
          </div>

          {/* Mobile Hero Image Fallback */}
          <div className="md:hidden mt-6 rounded-2xl overflow-hidden border border-blue-400/20">
            <img
              src="/images/hero-quantum-shield.jpg"
              alt="Digital India post-quantum land record shield illustration"
              className="w-full h-56 object-cover"
            />
          </div>

          {/* ─── 5-ITEM GLASS FEATURE STRIP ─── */}
          <div
            id="features"
            className="mt-10 rounded-2xl border border-blue-400/25 bg-[#06183b]/80 backdrop-blur-xl shadow-2xl shadow-black/40 p-4 sm:p-5"
          >
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 divide-y sm:divide-y-0 lg:divide-x divide-blue-300/15">
              {FEATURE_STRIP.map(({ icon: Icon, title, subtitle }) => (
                <div
                  key={title}
                  className="flex items-center gap-3.5 px-4 py-3 first:pl-2 last:pr-2"
                >
                  <div className="h-11 w-11 rounded-xl bg-gradient-to-br from-blue-500/25 to-cyan-400/15 border border-cyan-300/25 flex items-center justify-center shrink-0">
                    <Icon className="h-5 w-5 text-cyan-300" />
                  </div>
                  <div className="min-w-0">
                    <p className="text-[13px] font-bold text-white leading-tight">{title}</p>
                    <p className="text-[11px] text-sky-200/80 mt-0.5">{subtitle}</p>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* ─── ABOUT SECTION (LIGHT CONTRAST BAND) ─── */}
      <section id="about" className="bg-gradient-to-b from-[#f1f6fc] to-white py-16 sm:py-20">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
            {/* Left Copy */}
            <div className="lg:col-span-6 space-y-5">
              <div className="inline-flex items-center gap-2 rounded-full bg-blue-100 border border-blue-200 px-3.5 py-1 text-xs font-semibold text-blue-700">
                <Info className="h-3.5 w-3.5" />
                About QuantumShield Registry
              </div>

              <h2 className="text-3xl sm:text-4xl font-extrabold tracking-tight text-slate-900 leading-tight">
                Building a Secure &amp; Trustworthy{" "}
                <span className="text-blue-600">Digital Land Record</span> Ecosystem
              </h2>

              <p className="text-sm sm:text-base text-slate-600 leading-relaxed">
                QuantumShield Registry is a post-quantum security layer designed to work alongside
                existing land-record systems rather than replace them. It converts records to a
                canonical form, fingerprints with SHA-256, signs with FIPS 204 ML-DSA-65 (or Hybrid
                Ed25519 + ML-DSA-65), and enables privacy-masked QR verification for citizens,
                banks, and legal verifiers.
              </p>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 pt-2">
                <div className="flex items-center gap-2.5">
                  <div className="h-9 w-9 rounded-lg bg-blue-50 border border-blue-200 flex items-center justify-center text-blue-600 shrink-0">
                    <ShieldCheck className="h-4.5 w-4.5" />
                  </div>
                  <p className="text-xs font-bold text-slate-800 leading-tight">
                    Quantum-Safe
                    <br />
                    Security
                  </p>
                </div>
                <div className="flex items-center gap-2.5">
                  <div className="h-9 w-9 rounded-lg bg-blue-50 border border-blue-200 flex items-center justify-center text-blue-600 shrink-0">
                    <Handshake className="h-4.5 w-4.5" />
                  </div>
                  <p className="text-xs font-bold text-slate-800 leading-tight">
                    Transparent
                    <br />
                    Process
                  </p>
                </div>
                <div className="flex items-center gap-2.5">
                  <div className="h-9 w-9 rounded-lg bg-blue-50 border border-blue-200 flex items-center justify-center text-blue-600 shrink-0">
                    <Settings2 className="h-4.5 w-4.5" />
                  </div>
                  <p className="text-xs font-bold text-slate-800 leading-tight">
                    Reliable
                    <br />
                    Technology
                  </p>
                </div>
              </div>
            </div>

            {/* Right Land Photo Banner */}
            <div className="lg:col-span-6">
              <div className="relative rounded-2xl overflow-hidden shadow-2xl shadow-blue-900/15 border border-slate-200">
                <img
                  src="/images/about-land-grid.jpg"
                  alt="Aerial farmland with digital parcel grid overlay"
                  className="w-full h-64 sm:h-80 object-cover"
                />
                <div className="absolute top-4 right-4 max-w-[230px] rounded-xl bg-[#041433]/80 backdrop-blur-md border border-white/15 px-4 py-3 text-right shadow-lg">
                  <p className="text-sm font-bold text-white leading-snug">
                    Secure Land Records for a Prosperous India
                  </p>
                  <div className="mt-2 ml-auto w-24 h-1 rounded-full bg-gradient-to-r from-orange-500 via-white to-emerald-500" />
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* ─── MODULES DIRECTORY ─── */}
      <section className="bg-white py-14 border-t border-slate-200">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 mb-8">
            <div>
              <p className="text-xs font-bold uppercase tracking-wider text-blue-600">
                Interactive Prototype Console
              </p>
              <h2 className="text-2xl sm:text-3xl font-extrabold text-slate-900 mt-1">
                Explore Platform Modules
              </h2>
            </div>
            <Link
              to="/verify"
              className="inline-flex items-center gap-1.5 text-sm font-semibold text-blue-600 hover:text-blue-700"
            >
              Quick Verify by Registry ID <ArrowRight className="h-4 w-4" />
            </Link>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
            {MODULES.map(({ to, title, desc, icon: Icon }) => (
              <Link
                key={to}
                to={to}
                className="group rounded-xl border border-slate-200 bg-slate-50/70 p-4 hover:border-blue-400 hover:bg-blue-50/40 hover:shadow-md transition-all flex flex-col justify-between"
              >
                <div>
                  <div className="h-9 w-9 rounded-lg bg-white border border-slate-200 text-blue-600 flex items-center justify-center group-hover:bg-blue-600 group-hover:text-white group-hover:border-blue-600 transition-colors">
                    <Icon className="h-4 w-4" />
                  </div>
                  <h3 className="text-sm font-bold text-slate-900 mt-3">{title}</h3>
                  <p className="text-xs text-slate-600 mt-1 leading-relaxed">{desc}</p>
                </div>
                <span className="mt-3 inline-flex items-center gap-1 text-[11px] font-semibold text-blue-600 group-hover:translate-x-0.5 transition-transform">
                  Open <ArrowRight className="h-3 w-3" />
                </span>
              </Link>
            ))}
          </div>
        </div>
      </section>

      {/* ─── FOOTER / CONTACT ─── */}
      <footer id="contact" className="bg-[#030f27] text-slate-300 border-t border-blue-500/20">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 py-10 flex flex-col md:flex-row justify-between gap-6 text-xs">
          <div className="space-y-1.5 max-w-md">
            <p className="text-sm font-bold text-white">QuantumShield Registry — Team NEXORA</p>
            <p className="text-slate-400">
              ABHINAVA 2K26 Hackathon • Problem Statement{" "}
              <span className="font-mono text-sky-300">ABH26-QNT-G22</span> • Bhimavaram Institute
              of Engineering and Technology
            </p>
            <p className="text-amber-300/90 pt-1">
              Notice: Synthetic demonstration prototype only — not connected to any government land
              database. Cryptographic verification confirms data integrity since signing, not legal
              land ownership.
            </p>
          </div>
          <div className="space-y-1 text-slate-400 md:text-right">
            <p className="font-semibold text-white">Team Members</p>
            <p>Sathyala Mahammed (Lead) • Y. Bhanu Venkat</p>
            <p>V. Jahnavi • M. Alivelu Manga</p>
            <p className="pt-1 font-mono text-[11px] text-slate-500">
              MIT License • ML-DSA-65 (FIPS 204) + SHA-256
            </p>
          </div>
        </div>
      </footer>

      {/* ─── DEMO VIDEO MODAL ─── */}
      {demoModalOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="demo-video-modal-title"
          onClick={(e) => {
            if (e.target === e.currentTarget) closeDemoModal();
          }}
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 sm:p-6 backdrop-blur-md"
        >
          <div className="w-full max-w-4xl rounded-2xl border border-blue-400/30 bg-[#041433]/95 text-white shadow-2xl shadow-blue-950/70 overflow-hidden">
            <div className="px-5 py-3.5 border-b border-blue-400/20 flex items-center justify-between gap-4">
              <div className="flex items-center gap-2.5 min-w-0">
                <div className="h-7 w-7 rounded-lg bg-blue-600/25 border border-blue-400/40 flex items-center justify-center shrink-0">
                  <Play className="h-3.5 w-3.5 text-cyan-300" />
                </div>
                <h3 id="demo-video-modal-title" className="text-sm sm:text-base font-bold truncate">
                  QuantumShield Registry Demo
                </h3>
              </div>
              <button
                type="button"
                onClick={closeDemoModal}
                aria-label="Close demo video"
                className="p-1.5 rounded-lg text-slate-300 hover:text-white hover:bg-blue-500/20 transition-colors"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="p-4 sm:p-6 bg-gradient-to-b from-[#041433] to-[#020c22]">
              <DemoVideo ref={demoVideoRef} autoPlay variant="dark" />
            </div>
          </div>
        </div>
      )}

      {/* ─── LOGIN / ROLE SELECTION MODAL ─── */}
      {loginModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 p-4 backdrop-blur-sm">
          <div className="w-full max-w-md rounded-2xl border border-blue-400/25 bg-[#06183b] text-white shadow-2xl overflow-hidden">
            <div className="relative h-28 overflow-hidden border-b border-white/10">
              <img
                src="/images/tabs/tab-login-auth.jpg"
                alt="Secure biometric shield authentication portal illustration"
                loading="lazy"
                decoding="async"
                className="h-full w-full object-cover object-center opacity-90"
              />
              <div
                className="absolute inset-0"
                style={{
                  background:
                    "linear-gradient(180deg, rgba(4,20,51,0.2) 0%, rgba(6,24,59,0.92) 100%)",
                }}
              />
              <button
                type="button"
                onClick={() => setLoginModalOpen(false)}
                aria-label="Close login modal"
                className="absolute top-3 right-3 p-1.5 rounded-lg bg-[#030f27]/70 text-slate-200 hover:bg-blue-600/40"
              >
                <X className="h-4 w-4" />
              </button>
              <div className="absolute bottom-3 left-5">
                <h3 className="text-base font-bold text-white">Select Governance Role</h3>
                <p className="text-[11px] text-sky-200/90">
                  Issues an HMAC-SHA256 role session and opens the console
                </p>
              </div>
            </div>
            <div className="p-5 space-y-2.5">
              {loginStatus && (
                <div className="rounded-lg bg-red-500/20 border border-red-400/40 p-2.5 text-xs text-red-200">
                  {loginStatus}
                </div>
              )}
              {roles.map((r) => (
                <button
                  key={r.role}
                  type="button"
                  onClick={() => handleRoleLogin(r.role)}
                  className="w-full text-left rounded-xl border border-white/15 bg-white/5 p-3.5 hover:bg-blue-600/30 hover:border-cyan-400/50 transition-colors"
                >
                  <p className="font-mono text-sm font-bold text-cyan-200">{r.role}</p>
                  <p className="text-xs text-slate-300 mt-0.5">{r.description}</p>
                </button>
              ))}
              <Link
                to="/dashboard"
                onClick={() => setLoginModalOpen(false)}
                className="block text-center text-xs text-sky-300 hover:underline pt-2"
              >
                Continue without role token →
              </Link>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
