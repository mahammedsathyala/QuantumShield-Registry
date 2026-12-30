import React, { useState } from "react";
import { Check, Copy } from "lucide-react";
import { truncateHash } from "../utils/format";

interface HashDisplayProps {
  value: string | null | undefined;
  full?: boolean;
  label?: string;
}

export const HashDisplay: React.FC<HashDisplayProps> = ({ value, full = false, label }) => {
  const [copied, setCopied] = useState(false);

  if (!value) return <span className="text-slate-400 font-mono text-xs">—</span>;

  const handleCopy = async () => {
    await navigator.clipboard.writeText(value);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  return (
    <div className="inline-flex items-center gap-2 max-w-full">
      {label && <span className="text-xs font-medium text-slate-500">{label}</span>}
      <code
        title={value}
        className={`font-mono text-xs bg-slate-100 border border-slate-200 rounded px-2 py-0.5 text-slate-800 ${
          full ? "break-all" : "whitespace-nowrap"
        }`}
      >
        {full ? value : truncateHash(value, 10, 8)}
      </code>
      <button
        type="button"
        onClick={handleCopy}
        className="text-slate-400 hover:text-blue-600 transition-colors shrink-0"
        title="Copy value"
      >
        {copied ? <Check className="h-3.5 w-3.5 text-emerald-600" /> : <Copy className="h-3.5 w-3.5" />}
      </button>
    </div>
  );
};
