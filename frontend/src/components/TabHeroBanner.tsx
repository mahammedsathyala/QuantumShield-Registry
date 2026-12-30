import React from "react";

interface TabHeroBannerProps {
  eyebrow: string;
  title: string;
  description: string;
  imageSrc: string;
  imageAlt: string;
  badge?: string;
  actions?: React.ReactNode;
  compact?: boolean;
}

export const TabHeroBanner: React.FC<TabHeroBannerProps> = ({
  eyebrow,
  title,
  description,
  imageSrc,
  imageAlt,
  badge,
  actions,
  compact = true,
}) => {
  return (
    <section
      className={`relative overflow-hidden rounded-xl border border-blue-500/25 bg-[#031029] text-white shadow-lg shadow-slate-900/10 ${
        compact ? "min-h-[152px] sm:min-h-[168px]" : "min-h-[196px]"
      } flex items-center`}
    >
      {/* Tab-specific visual illustration positioned on the right */}
      <img
        src={imageSrc}
        alt={imageAlt}
        loading="lazy"
        decoding="async"
        className="pointer-events-none select-none absolute inset-0 h-full w-full object-cover object-[72%_center] opacity-95"
      />
      {/* Left-to-right navy gradient fade for crisp typography contrast across all widths */}
      <div
        className="pointer-events-none absolute inset-0"
        style={{
          background:
            "linear-gradient(90deg, rgba(3,16,41,0.97) 0%, rgba(3,16,41,0.92) 38%, rgba(3,16,41,0.52) 66%, rgba(3,16,41,0.12) 100%)",
        }}
      />
      {/* Subtle bottom border highlight */}
      <div className="pointer-events-none absolute inset-x-0 bottom-0 h-px bg-gradient-to-r from-cyan-400/50 via-blue-500/30 to-transparent" />

      <div className="relative z-10 w-full px-5 py-5 sm:px-7 sm:py-6 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div className="max-w-2xl space-y-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[11px] font-semibold uppercase tracking-widest text-cyan-300">
              {eyebrow}
            </span>
            {badge && (
              <span className="rounded-full border border-cyan-400/35 bg-blue-950/75 px-2.5 py-0.5 text-[10px] font-semibold text-sky-200 backdrop-blur-sm">
                {badge}
              </span>
            )}
          </div>
          <h2 className="text-lg sm:text-xl lg:text-2xl font-bold tracking-tight text-white">
            {title}
          </h2>
          <p className="text-xs sm:text-sm text-slate-200/90 leading-relaxed max-w-xl">
            {description}
          </p>
        </div>

        {actions && (
          <div className="flex flex-wrap items-center gap-2.5 shrink-0">{actions}</div>
        )}
      </div>
    </section>
  );
};
