import { forwardRef } from "react";

interface DemoVideoProps {
  src?: string;
  autoPlay?: boolean;
  variant?: "dark" | "light";
  className?: string;
}

export const DemoVideo = forwardRef<HTMLVideoElement, DemoVideoProps>(
  ({ src = "/QuantumShield_Demo_Music.mp4", autoPlay = false, variant = "dark", className = "" }, ref) => {
    const isDark = variant === "dark";

    return (
      <figure className={`w-full ${className}`}>
        <div
          className={`relative w-full aspect-video overflow-hidden rounded-xl border bg-[#020c22] shadow-xl ${
            isDark
              ? "border-blue-400/35 shadow-blue-950/60"
              : "border-blue-900/20 ring-1 ring-blue-500/10 shadow-blue-950/10"
          }`}
        >
          <video
            ref={ref}
            src={src}
            controls
            playsInline
            preload="metadata"
            autoPlay={autoPlay}
            className="h-full w-full object-contain"
          >
            Your browser does not support HTML5 video playback.
          </video>
        </div>
        <figcaption
          className={`mt-2.5 text-center text-xs font-medium tracking-wide ${
            isDark ? "text-sky-200/80" : "text-slate-600"
          }`}
        >
          Concept demo: proposed workflow
        </figcaption>
      </figure>
    );
  }
);

DemoVideo.displayName = "DemoVideo";
