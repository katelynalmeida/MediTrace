import React from 'react';

export default function MediTraceLogo({ size = 36, darkText = true }) {
  return (
    <div className="inline-flex items-center gap-2.5 select-none">
      <div
        className="relative flex items-center justify-center rounded-xl bg-gradient-to-br from-teal-500 via-teal-600 to-blue-700 shadow-md shadow-teal-500/20"
        style={{ width: size, height: size }}
      >
        <svg
          width={size * 0.62}
          height={size * 0.62}
          viewBox="0 0 24 24"
          fill="none"
          stroke="white"
          strokeWidth="2.2"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <path d="M3 12h4l2.5-6 4 12 2.5-6H21" />
          <circle cx="12" cy="12" r="9.5" strokeOpacity="0.28" strokeWidth="1.5" />
        </svg>
      </div>
      <div className="flex flex-col leading-none">
        <span
          className={`font-display text-lg font-bold tracking-tight ${
            darkText ? 'text-slate-900' : 'text-white'
          }`}
        >
          Medi<span className="text-teal-500">Trace</span>
        </span>
        <span
          className={`text-[10px] font-medium tracking-wider uppercase ${
            darkText ? 'text-slate-500' : 'text-slate-300'
          }`}
        >
          Clinical AI
        </span>
      </div>
    </div>
  );
}
